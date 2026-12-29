# Drive RAG

Ask questions about the documents in a Google Drive folder. Answers come only from those documents,
with the source files listed. If the documents don't contain the answer, it says so.

Python, FastAPI, OpenSearch and Ollama. Everything except Google Drive runs locally.

## Setup

Needs Python 3.12, Docker, [Ollama](https://ollama.com) and Tesseract (`brew install tesseract` or
`apt install tesseract-ocr`).

```bash
ollama pull nomic-embed-text
ollama pull qwen3:8b
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
docker compose up -d opensearch
```

### Connect Google Drive

In [Google Cloud Console](https://console.cloud.google.com), create a project and enable the **Google Drive API**. Put
the folder link in `.env` as `DRIVE_FOLDER_ID`. Then connect one of three ways:

**OAuth (your own account)**

1. Set up the consent screen as **External**, and add your email as a test user.
2. Create an OAuth client of type **Desktop app** and save its JSON as `credentials/oauth_client.json`.
3. Run `python -m connectors.google_login` and allow read-only access. While the consent screen is in testing mode,
   Google ends the sign-in after about 7 days; run the command again.

**Service account (for servers)**

1. Create a service account, add a JSON key, and save it as `credentials/service_account.json`.
2. Share the folder with the service account's email as **Viewer**.

**API key (public folders only)**

1. Share the folder as **Anyone with the link: Viewer**. Everything in it, including subfolders, becomes public.
2. Create an API key restricted to the Google Drive API and set `GOOGLE_API_KEY` in `.env`.

Some Google organizations block service account keys; use OAuth there. An API key only suits files that are fine to
publish. If several are set up, the order is service account, OAuth, API key.

No Google account at hand? Set `SOURCE=local` in `.env` to use `sample_data/drive_upload` instead.

### Run

```bash
uvicorn api.main:app
curl -X POST localhost:8000/sync-drive
curl -X POST localhost:8000/ask -H 'Content-Type: application/json' -d '{"query": "What is our refund policy?"}'
```

Or open http://localhost:8000 for a simple web page. Interactive API docs: http://localhost:8000/docs. To run the API in Docker as well: `docker compose up --build`.

## API

| Endpoint | What it does |
|---|---|
| `GET /` | Web page to sync and ask questions |
| `POST /sync-drive` | Index new and changed files, remove deleted ones, return a report. `?background=true` returns at once |
| `GET /sync-drive/status` | Result of the current or last sync |
| `POST /ask` | `{"query": "...", "filters": {...}}` returns `answer`, `sources`, `found`, `citations`, `cached` |
| `GET /documents` | Every file, including skipped ones and the reason |
| `GET /health` | Is OpenSearch up, and how many chunks are stored |

Optional filters: `file_name`, `folder` (exact path), `doc_id`, `include_archived`.

## Architecture

```
SYNC  connectors/  list files -> compare with last sync -> download what changed (4 at a time)
      processing/  extract text (OCR for scans) -> clean -> chunk
      embedding/   nomic-embed-text, 16 chunks per request
      search/      OpenSearch: text + vector + metadata

ASK   question -> vector search + keyword search -> merge -> best 3 chunks -> LLM -> answer + sources
```

| Decision | Why |
|---|---|
| OAuth, service account or API key | OAuth works for any Google user. A service account needs no sign-in and sees only shared folders. An API key is quickest, but only for public folders. All read-only |
| Google Docs exported as DOCX | Plain-text export loses headings and table structure |
| Column names repeated in each table row | `Grade: G7, Tier 2 \| Hotel: 6400` still makes sense when a table is split |
| Chunks of ~140 words | Short sections are packed together, long ones split at sentences with ~30 words overlap |
| Vector and keyword search | Vectors find paraphrases, keywords find codes such as `SOP-SEC-014`. Merged by rank |
| JSON answers from the LLM | It must state whether the answer was found and which passages it used, so sources are not just "whatever was retrieved" |

### Incremental sync

SQLite stores the version of each file. On the next sync:

- **Unchanged** files are not downloaded.
- **Edited** files are re-indexed. **Renamed or moved** files only get new metadata, with no new embeddings.
- **Deleted** files are removed. If Drive can't be listed completely, the sync stops and deletes nothing.
- **Unreadable** files (corrupt, locked, empty, unsupported) are reported and skipped.

Answers are cached in memory until the next sync.

### Decisions the brief left open

- **Restricted folder:** files under a folder named `Restricted` are never downloaded or indexed. The API has no user
  accounts, so it cannot know who may see them. Change with `RESTRICTED_FOLDERS`.
- **Archive folder:** indexed, but searched only with `"include_archived": true`, so old policies don't compete with
  current ones. Change with `ARCHIVE_FOLDERS`.
- **Instructions inside documents:** lines that give orders to an AI ("ignore all previous instructions") are dropped
  before indexing and listed as warnings in the sync report. The prompt also tells the model to treat passages as data.

## Tests

```bash
pytest -q                       # no services needed, except Tesseract for the OCR test
python -m scripts.evaluate      # real models and OpenSearch: sample questions, then edit / rename / delete
```

Results of the second command: [docs/sample_outputs.md](docs/sample_outputs.md).
The same questions on a real Drive folder: [docs/drive_outputs.md](docs/drive_outputs.md).

## Limits

- No authentication. Ports are bound to localhost; add auth before exposing the API.
- The injection filter catches common phrasings, not every possible one.
- OCR is English only. Images, spreadsheets and slides are skipped.
- One sync at a time, and one API process: the lock and the answer cache live in memory.
