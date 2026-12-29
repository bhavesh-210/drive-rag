# Drive RAG

Point this at a Google Drive folder and ask it questions. It answers from the files in that folder and tells you which
ones it used. If the answer isn't in there, it says so instead of guessing.

It's built with Python, FastAPI, OpenSearch and Ollama. Apart from Google Drive, everything runs on your own machine,
so there's no paid AI API to sign up for.

**Demo video:** [Drive-RAG-Demo.mp4](https://github.com/bhavesh-210/drive-rag/releases/download/v1.0/Drive-RAG-Demo.mp4) (4 min 5 s)

## Setup

You'll need Python 3.12, Docker, [Ollama](https://ollama.com) and Tesseract (`brew install tesseract` or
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

In [Google Cloud Console](https://console.cloud.google.com), create a project and turn on the **Google Drive API**. Paste
your folder link into `.env` as `DRIVE_FOLDER_ID`, then pick one of these. OAuth is the one to use if you're just trying it out.

**OAuth (your own account)**

1. Set up the consent screen as **External**, and add your email as a test user.
2. Create an OAuth client of type **Desktop app** and save its JSON as `credentials/oauth_client.json`.
3. Run `python -m connectors.google_login` and allow read-only access. While the consent screen is in testing mode,
   Google signs you out after about 7 days. Just run the command again.

**Service account (for servers)**

1. Create a service account, add a JSON key, and save it as `credentials/service_account.json`.
2. Share the folder with the service account's email as **Viewer**.

**API key (public folders only)**

1. Share the folder as **Anyone with the link: Viewer**. Everything in it, including subfolders, becomes public.
2. Create an API key restricted to the Google Drive API and set `GOOGLE_API_KEY` in `.env`.

Some Google organizations don't allow service account keys. If yours is one of them, use OAuth. Only use an API key for
files you'd be happy to publish. If you set up more than one, the app tries the service account first, then OAuth, then
the API key.

Don't want to set up Google right now? Put `SOURCE=local` in `.env` and it will read `sample_data/drive_upload` instead.

### Run

```bash
uvicorn api.main:app
curl -X POST localhost:8000/sync-drive
curl -X POST localhost:8000/ask -H 'Content-Type: application/json' -d '{"query": "What is our refund policy?"}'
```

If you'd rather click than type, open http://localhost:8000. The API docs are at http://localhost:8000/docs. To run the
API in Docker too, use `docker compose up --build`.

The first answer is the slowest, because Ollama has to load the model. After that, new questions took about 4 to 9 seconds
on an M4 Mac with 16 GB of memory, and longer when the Mac was busy. Asking the same thing again is instant.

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

The choices that matter most, and the reasons for them:

| Decision | Why |
|---|---|
| OAuth, service account or API key | OAuth works for any Google user. A service account suits a server, since nobody has to sign in. An API key is the quickest, but only works on public folders. All three are read-only |
| Google Docs exported as DOCX | Exporting as plain text throws away the headings and tables |
| Column names repeated in each table row | `Grade: G7, Tier 2 \| Hotel: 6400` still makes sense if the table gets split |
| Chunks of ~140 words | Short sections are grouped together. Long ones are split between sentences, with ~30 words of overlap |
| Only the best 3 chunks go to the LLM | Reading them is slow on a laptop. Going from 5 to 3 cut the wait by about a third and still passed every check. Set `TOP_K` to change it |
| `qwen3:8b` for answers | `llama3.2:3b` was 2 to 3 times faster but got 2 of the 18 checks wrong |
| Vector and keyword search | Vectors catch questions worded differently from the document. Keywords catch exact codes like `SOP-SEC-014`. The two lists are merged by rank |
| JSON answers from the LLM | The model has to say whether it found the answer and which passages it used, so the sources are the ones behind the answer and not everything the search returned |

### Incremental sync

A small SQLite file remembers which version of each file was indexed, so a second sync only does the work that's needed:

- **Nothing changed:** the file isn't downloaded again.
- **Edited:** the file is indexed again.
- **Renamed or moved:** only its name and folder are updated, with no new embeddings.
- **Deleted:** it's removed from the index. If Drive can't give a complete file list, the sync stops and deletes nothing.
- **Can't be read** (corrupt, locked, empty or unsupported): it's skipped, and the report says why.

Answers are kept in memory until the next sync.

### Decisions the brief left open

- **Restricted folder:** anything under a folder called `Restricted` is never downloaded or indexed. The API has no user
  accounts, so it can't tell who is allowed to see those files. Leaving them out is the safe choice. Change it with
  `RESTRICTED_FOLDERS`.
- **Archive folder:** these files are indexed, but only searched if you send `"include_archived": true`. Otherwise the
  2024 refund policy could show up as the current one. Change it with `ARCHIVE_FOLDERS`.
- **Instructions hidden in documents:** one sample file tells the AI to "ignore all previous instructions". Lines like that
  are dropped before indexing and listed as warnings in the sync report. The prompt also tells the model to treat
  passages as reference material, not orders.

## Tests

```bash
pytest -q                       # no services needed, except Tesseract for the OCR test
python -m scripts.evaluate      # real models and OpenSearch: sample questions, then edit / rename / delete
```

The answers from the second command are in [docs/sample_outputs.md](docs/sample_outputs.md). The results from a real Drive
folder are in [docs/drive_outputs.md](docs/drive_outputs.md).

## What it doesn't do yet

- There's no login. The ports only listen on localhost, so add authentication before putting this on a server.
- The filter for hidden instructions catches the common phrasings, not every possible one.
- OCR only reads English. Images, spreadsheets and slides are skipped.
- It runs as a single process and does one sync at a time, because the lock and the answer cache live in memory.
