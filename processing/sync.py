"""Incremental sync: compare the source with what we stored last time and process only the difference.

Downloads run in parallel. Parsing and indexing run one file at a time (PyMuPDF is not thread safe).
"""
import hashlib
import logging
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import config as C
from connectors.base import Connector, RemoteFile, SourceError
from embedding import ollama
from processing import chunk as chunker
from processing import extract as extractor
from processing.extract import ExtractError
from processing.state import State

log = logging.getLogger(__name__)
DOWNLOADS = 4
RETRY_CODES = {"ocr_unavailable", "download_failed"}  # may work next time, so do not remember them as done
# a change in these settings changes every chunk, so it must trigger a full re-index
SETTINGS = f"v1|{C.EMBED_MODEL}|{C.CHUNK_WORDS}|{C.OVERLAP_WORDS}"


class SyncBusy(Exception):
    pass


def _in_folder(folder: str, names: set[str]) -> bool:
    return any(part.lower() in names for part in folder.split("/"))


class Syncer:
    def __init__(self, store, state: State, files_dir: Path, embed=ollama.embed_documents):
        self.store, self.state, self.files_dir, self.embed = store, state, files_dir, embed
        self.lock = threading.Lock()
        self.generation = 0  # goes up after every change; cached answers from older generations are ignored

    def run(self, connector: Connector) -> dict:
        if not self.lock.acquire(blocking=False):
            raise SyncBusy("A sync is already running.")
        try:
            return self._run(connector)
        finally:
            self.generation += 1
            self.lock.release()

    def _run(self, connector: Connector) -> dict:
        started = time.monotonic()
        report = {k: [] for k in ("added", "updated", "renamed", "deleted", "skipped")}
        report |= {"unchanged": 0, "warnings": []}

        remote = {f.doc_id: f for f in connector.list_files()}  # raises before anything is changed
        if self.store.ensure_index():
            self.state.clear()  # the index was lost, so what we remember is no longer true
        known = self.state.all()

        for doc_id in known.keys() - remote.keys():
            self._forget(doc_id)
            report["deleted"].append(known[doc_id]["file_name"])

        todo = []
        for f in remote.values():
            old = known.get(f.doc_id)
            refused = self._refuse(f)
            if refused:
                self._skip(f, *refused, report)
            elif old and old["version"] == self._version(f):
                self._refresh_metadata(f, old, report)
            else:
                todo.append(f)

        self.files_dir.mkdir(parents=True, exist_ok=True)
        with ThreadPoolExecutor(DOWNLOADS) as pool:
            jobs = {pool.submit(connector.download, f, self._path(f)): f for f in todo}
            try:
                for job in as_completed(jobs):
                    f = jobs[job]
                    try:
                        job.result()
                        self._index(f, known.get(f.doc_id), connector.source, report)
                    except (SourceError, OSError) as e:
                        self._skip(f, "download_failed", str(e), report)
                    except ExtractError as e:
                        self._skip(f, e.code, str(e), report)
            except BaseException:
                pool.shutdown(cancel_futures=True)  # the store or the model is down: stop early
                raise

        report["chunks_in_index"] = self.store.count()
        report["seconds"] = round(time.monotonic() - started, 1)
        return report

    @staticmethod
    def _version(f: RemoteFile) -> str:
        return f"{SETTINGS}|{f.version}"

    def _path(self, f: RemoteFile) -> Path:
        safe = re.sub(r"[^\w-]", "_", f.doc_id)
        return self.files_dir / (safe + f.suffix)

    @staticmethod
    def _refuse(f: RemoteFile) -> tuple[str, str] | None:
        """Files we can reject without downloading them."""
        if _in_folder(f.folder, C.RESTRICTED_FOLDERS):
            return "restricted", "In a restricted folder, so it is never indexed."
        if f.suffix not in extractor.READERS:
            return "unsupported", f"Unsupported file type: {f.suffix or 'none'}"
        if f.size > C.MAX_FILE_MB * 1024 * 1024:
            return "too_large", f"Larger than {C.MAX_FILE_MB} MB."
        return None

    def _metadata(self, f: RemoteFile) -> dict:
        return {"file_name": f.name, "folder": f.folder, "url": f.url, "modified": f.modified,
                "archived": _in_folder(f.folder, C.ARCHIVE_FOLDERS)}

    def _save(self, f: RemoteFile, **extra) -> None:
        row = {"doc_id": f.doc_id, "file_name": f.name, "folder": f.folder, "url": f.url,
               "version": self._version(f), "content_hash": "", "status": "indexed", "detail": "",
               "chunks": 0, "modified": f.modified}
        self.state.save(row | extra)

    def _forget(self, doc_id: str) -> None:
        self.store.delete(doc_id)
        self.state.delete(doc_id)
        for path in self.files_dir.glob(re.sub(r"[^\w-]", "_", doc_id) + ".*"):
            path.unlink()

    def _skip(self, f: RemoteFile, code: str, detail: str, report: dict) -> None:
        report["skipped"].append({"file": f.name, "reason": code, "detail": detail})
        if code in RETRY_CODES:
            log.warning("%s: %s (%s). The last good copy is kept.", f.name, code, detail)
            if f.doc_id not in self.state.all():
                self._save(f, version="", status=code, detail=detail)
            return
        self._forget(f.doc_id)  # never answer from an old copy of a file that is now unreadable
        self._save(f, status=code, detail=detail)

    def _refresh_metadata(self, f: RemoteFile, old: dict, report: dict) -> None:
        if old["status"] != "indexed":
            report["skipped"].append({"file": f.name, "reason": old["status"], "detail": old["detail"]})
        if (old["file_name"], old["folder"], old["url"]) == (f.name, f.folder, f.url):
            report["unchanged"] += old["status"] == "indexed"
            return
        if old["status"] == "indexed":  # renamed or moved: same text, so no new embeddings
            self.store.update_metadata(f.doc_id, self._metadata(f))
            report["renamed"].append({"from": old["file_name"], "to": f.name, "folder": f.folder})
        self.state.save(old | {"file_name": f.name, "folder": f.folder, "url": f.url, "modified": f.modified})

    def _index(self, f: RemoteFile, old: dict | None, source: str, report: dict) -> None:
        blocks, removed = chunker.remove_injections(extractor.extract(self._path(f)))
        if removed:
            report["warnings"].append(f"{f.name}: dropped {removed} line(s) that give instructions to an AI")
        chunks = chunker.chunk(blocks)
        if not chunks:
            raise ExtractError("empty", "No usable text found in the file.")

        content_hash = hashlib.sha256((SETTINGS + "\0".join(c.embed_text for c in chunks)).encode()).hexdigest()
        if old and old["content_hash"] == content_hash:
            # A Google Doc's modified time also changes when it is only renamed, or not edited at all
            self.store.update_metadata(f.doc_id, self._metadata(f))
            self._save(f, content_hash=content_hash, chunks=len(chunks))
            if (old["file_name"], old["folder"]) == (f.name, f.folder):
                report["unchanged"] += 1
            else:
                report["renamed"].append({"from": old["file_name"], "to": f.name, "folder": f.folder})
            return

        vectors = self.embed([c.embed_text for c in chunks])
        shared = self._metadata(f) | {"doc_id": f.doc_id, "source": source}
        self.store.replace(f.doc_id, [
            shared | {"position": i, "chunk_text": c.text, "title": c.title, "heading": c.heading,
                      "page": c.page, "text_hash": c.text_hash, "embedding": v}
            for i, (c, v) in enumerate(zip(chunks, vectors))])
        # saved last: if anything above fails, the next sync does this file again
        self._save(f, content_hash=content_hash, chunks=len(chunks))
        report["updated" if old and old["status"] == "indexed" else "added"].append(f.name)
