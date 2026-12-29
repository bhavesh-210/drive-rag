"""HTTP API and a small web page at /. Interactive API docs are at /docs."""
import logging
import threading
from datetime import datetime, timezone

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field, field_validator

import config as C
from api.answer import Answerer
from connectors import SourceError, get_connector
from embedding.ollama import ModelUnavailable
from processing.state import State
from processing.sync import Syncer, SyncBusy
from search.opensearch_store import OpenSearchStore, StoreUnavailable

logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)

app = FastAPI(title="Drive RAG", description="Ask questions about the documents in a Google Drive folder.")
store = OpenSearchStore()
state = State(C.DATA_DIR / "state.db")
syncer = Syncer(store, state, C.DATA_DIR / "files")
answerer = Answerer(store)
last_sync: dict = {"status": "never_run"}


@app.exception_handler(StoreUnavailable)
@app.exception_handler(ModelUnavailable)
def dependency_down(_: Request, e: Exception):
    return JSONResponse({"detail": str(e)}, status_code=503)


@app.exception_handler(SourceError)
def source_failed(_: Request, e: SourceError):
    return JSONResponse({"detail": str(e)}, status_code=502)


@app.exception_handler(SyncBusy)
def sync_busy(_: Request, e: SyncBusy):
    return JSONResponse({"detail": str(e)}, status_code=409)


def _sync() -> dict:
    global last_sync
    connector = get_connector()
    if syncer.lock.locked():
        raise SyncBusy("A sync is already running.")
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    last_sync = {"status": "running", "started_at": started}
    try:
        report = syncer.run(connector)
    except Exception as e:
        last_sync = {"status": "failed", "started_at": started, "error": str(e)}
        raise
    last_sync = {"status": "done", "started_at": started, **report}
    return last_sync


def _sync_quietly() -> None:
    try:
        _sync()
    except Exception:
        log.exception("Background sync failed")


@app.get("/", include_in_schema=False)
def page():
    return FileResponse(C.ROOT / "api" / "index.html")


# Plain def: these calls are slow, and FastAPI runs plain functions in worker threads.
@app.post("/sync-drive")
def sync_drive(response: Response, background: bool = False):
    """Fetch new and changed files and index them. background=true returns at once."""
    if not background:
        return _sync()
    get_connector()  # report missing credentials now, not later in a log
    if syncer.lock.locked():
        raise SyncBusy("A sync is already running.")
    threading.Thread(target=_sync_quietly, daemon=True).start()
    response.status_code = 202
    return {"status": "started", "check": "/sync-drive/status"}


@app.get("/sync-drive/status")
def sync_status():
    return last_sync


class Filters(BaseModel):
    model_config = {"extra": "forbid"}

    file_name: str | None = None
    folder: str | None = None
    doc_id: str | None = None
    include_archived: bool = False


class Question(BaseModel):
    query: str = Field(max_length=1000)
    filters: Filters = Filters()

    @field_validator("query")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if len(value.strip()) < 2:
            raise ValueError("Ask a question.")
        return value.strip()


@app.post("/ask")
def ask(body: Question):
    return answerer.ask(body.query, body.filters.model_dump(), syncer.generation)


@app.get("/documents")
def documents():
    """Every file seen by the last sync, including the ones that were skipped and why."""
    fields = ("doc_id", "file_name", "folder", "status", "detail", "chunks", "modified", "url")
    return [{k: row[k] for k in fields} for row in state.all().values()]


@app.get("/health")
def health():
    try:
        return {"status": "ok", "chunks": store.count()}
    except StoreUnavailable as e:
        raise HTTPException(503, str(e))
