import dataclasses
import shutil
from pathlib import Path

import pytest

from connectors.base import SourceError
from connectors.local_folder import LocalFolderConnector
from processing import sync as sync_module
from processing.state import State
from processing.sync import Syncer
from tests.fakes import FakeEmbedder, FakeStore

SAMPLE = Path(__file__).parent.parent / "sample_data"


_real_extract, _parsed = sync_module.extractor.extract, {}


def _extract_once(path):
    """Really parse each distinct file, but only once per test run: OCR takes seconds."""
    key = (path.suffix, path.read_bytes())
    if key not in _parsed:
        _parsed[key] = _real_extract(path)
    return list(_parsed[key])


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(sync_module.extractor, "extract", _extract_once)
    drive = tmp_path / "drive"
    shutil.copytree(SAMPLE / "drive_upload", drive)
    store, embed = FakeStore(), FakeEmbedder()
    syncer = Syncer(store, State(tmp_path / "state.db"), tmp_path / "files", embed)
    return drive, store, embed, syncer, LocalFolderConnector(drive)


def test_first_sync(env):
    drive, store, _, syncer, source = env
    report = syncer.run(source)
    assert len(report["added"]) == 11
    assert {s["file"]: s["reason"] for s in report["skipped"]} == {
        "Corrupt_Report.pdf": "corrupt", "Board_Minutes_Locked.pdf": "encrypted", "Empty_Notes.txt": "empty",
        "Office_Photo.png": "unsupported", "Leadership_Compensation.txt": "restricted"}
    assert len(report["warnings"]) == 1
    chunk = next(d[0] for d in store.docs.values() if d[0]["file_name"] == "Refund_Policy.pdf")
    assert chunk["source"] == "local" and chunk["doc_id"] and not chunk["archived"]


def test_restricted_file_never_touches_disk_or_index(env):
    _, store, _, syncer, source = env
    syncer.run(source)
    assert "Chief Executive" not in str(store.docs)
    assert not any(b"Chief Executive" in p.read_bytes() for p in syncer.files_dir.iterdir())


def test_second_sync_does_no_work(env):
    _, _, embed, syncer, source = env
    syncer.run(source)
    calls = embed.calls
    report = syncer.run(source)
    assert embed.calls == calls and report["unchanged"] == 11
    assert not (report["added"] or report["updated"] or report["renamed"] or report["deleted"])


def test_edit_rename_delete(env):
    drive, store, embed, syncer, source = env
    syncer.run(source)
    calls = embed.calls
    shutil.copyfile(SAMPLE / "sync_changes/Refund_Policy.pdf", drive / "Policies/Refund_Policy.pdf")
    (drive / "SOPs/IT_Security_SOP.txt").rename(drive / "SOPs/SOP-SEC-014.txt")
    (drive / "HR/Leave_Policy.docx").unlink()

    report = syncer.run(source)
    assert report["updated"] == ["Refund_Policy.pdf"] and report["deleted"] == ["Leave_Policy.docx"]
    assert report["renamed"] == [{"from": "IT_Security_SOP.txt", "to": "SOP-SEC-014.txt", "folder": "SOPs"}]
    assert embed.calls == calls + 1  # only the edited file was embedded again
    assert "10 days" in store.text_of("Refund_Policy.pdf") and "14 days" not in store.text_of("Refund_Policy.pdf")
    assert store.text_of("SOP-SEC-014.txt") and not store.text_of("IT_Security_SOP.txt")
    assert not store.text_of("Leave_Policy.docx")


def test_renamed_google_doc_is_reported_as_renamed(env, monkeypatch):
    """Drive gives a renamed Google Doc a new modified time, so its version changes too."""
    drive, store, embed, syncer, source = env
    syncer.run(source)
    calls, files = embed.calls, source.list_files()
    (drive / "HR/Leave_Policy.docx").rename(drive / "HR/Time_Off.docx")
    doc = next(f for f in files if f.name == "Leave_Policy.docx")
    renamed = dataclasses.replace(doc, name="Time_Off.docx", version="new")
    monkeypatch.setattr(source, "list_files", lambda: [renamed if f is doc else f for f in files])
    report = syncer.run(source)
    assert [r["to"] for r in report["renamed"]] == ["Time_Off.docx"] and not report["updated"]
    assert report["unchanged"] == 10 and embed.calls == calls
    assert store.docs[doc.doc_id][0]["file_name"] == "Time_Off.docx"


def test_moving_a_file_to_restricted_removes_it(env):
    drive, store, _, syncer, source = env
    syncer.run(source)
    (drive / "HR/Leave_Policy.docx").rename(drive / "Restricted/Leave_Policy.docx")
    syncer.run(source)
    assert not store.text_of("Leave_Policy.docx")


def test_file_that_becomes_unreadable_is_removed(env):
    drive, store, _, syncer, source = env
    syncer.run(source)
    (drive / "Policies/Refund_Policy.pdf").write_bytes(b"broken")
    syncer.run(source)
    assert not store.text_of("Refund_Policy.pdf")


def test_failed_listing_deletes_nothing(env):
    _, store, _, syncer, source = env
    syncer.run(source)
    before = store.count()

    class Down:
        source = "gdrive"

        def list_files(self):
            raise SourceError("network down")

    with pytest.raises(SourceError):
        syncer.run(Down())
    assert store.count() == before


def test_failed_download_keeps_old_copy_and_is_retried(env, monkeypatch):
    drive, store, _, syncer, source = env
    syncer.run(source)
    shutil.copyfile(SAMPLE / "sync_changes/Refund_Policy.pdf", drive / "Policies/Refund_Policy.pdf")
    with monkeypatch.context() as m:
        def fail(*_):
            raise SourceError("timeout")
        m.setattr(source, "download", fail)
        assert syncer.run(source)["skipped"][-1]["reason"] == "download_failed"
    assert "14 days" in store.text_of("Refund_Policy.pdf")
    assert syncer.run(source)["updated"] == ["Refund_Policy.pdf"]


def test_lost_index_is_rebuilt(env):
    _, store, _, syncer, source = env
    syncer.run(source)
    store.docs, store.is_new = {}, True
    assert len(syncer.run(source)["added"]) == 11


def test_new_settings_reindex_everything(env, monkeypatch):
    _, _, _, syncer, source = env
    syncer.run(source)
    monkeypatch.setattr(sync_module, "SETTINGS", "other model")
    assert len(syncer.run(source)["updated"]) == 11
