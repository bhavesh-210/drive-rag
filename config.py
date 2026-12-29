"""All settings in one place. Every value can be overridden with an environment variable or .env."""
import os
from pathlib import Path

ROOT = Path(__file__).parent


def _load_dotenv() -> None:
    env = ROOT / ".env"
    if not env.exists():
        return
    for line in env.read_text("utf-8").splitlines():
        key, sep, value = line.partition("=")
        if sep and not key.strip().startswith("#"):
            os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


def _names(value: str) -> set[str]:
    return {v.strip().lower() for v in value.split(",") if v.strip()}


_load_dotenv()
_get = os.environ.get

# Source: "gdrive" for Google Drive, "local" to read a folder on disk (demo and tests, no Google account)
SOURCE = _get("SOURCE", "gdrive")
DRIVE_FOLDER_ID = _get("DRIVE_FOLDER_ID", "")
# Three ways to connect, tried in this order: service account key, OAuth token, API key (public folders only).
_KEYS = ROOT / "credentials"
GOOGLE_CREDENTIALS = Path(_get("GOOGLE_CREDENTIALS", str(_KEYS / "service_account.json")))
GOOGLE_OAUTH_CLIENT = Path(_get("GOOGLE_OAUTH_CLIENT", str(_KEYS / "oauth_client.json")))
GOOGLE_TOKEN = Path(_get("GOOGLE_TOKEN", str(_KEYS / "token.json")))
GOOGLE_API_KEY = _get("GOOGLE_API_KEY", "")
LOCAL_FOLDER = Path(_get("LOCAL_FOLDER", str(ROOT / "sample_data" / "drive_upload")))

DATA_DIR = Path(_get("DATA_DIR", str(ROOT / "data")))
MAX_FILE_MB = int(_get("MAX_FILE_MB", "50"))

# Folder names, matched anywhere in the path
RESTRICTED_FOLDERS = _names(_get("RESTRICTED_FOLDERS", "Restricted"))  # never downloaded or indexed
ARCHIVE_FOLDERS = _names(_get("ARCHIVE_FOLDERS", "Archive"))  # indexed, searched only when asked for

OLLAMA_URL = _get("OLLAMA_URL", "http://localhost:11434")
EMBED_MODEL = _get("EMBED_MODEL", "nomic-embed-text")
EMBED_DIM = int(_get("EMBED_DIM", "768"))
CHAT_MODEL = _get("CHAT_MODEL", "qwen3:8b")

OPENSEARCH_URL = _get("OPENSEARCH_URL", "http://localhost:9200")
INDEX_NAME = _get("INDEX_NAME", "drive_chunks")

CHUNK_WORDS = int(_get("CHUNK_WORDS", "140"))
OVERLAP_WORDS = int(_get("OVERLAP_WORDS", "30"))
TOP_K = int(_get("TOP_K", "3"))  # reading passages is the slowest step on a laptop, so send only the best
MIN_SIM = float(_get("MIN_SIM", "0.5"))  # below this cosine similarity we refuse without calling the LLM
