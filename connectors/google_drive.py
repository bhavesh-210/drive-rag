"""Google Drive source, read-only. Connects with a service account key, OAuth (see google_login.py) or an API key."""
import re
import threading
from pathlib import Path

from google.auth.exceptions import GoogleAuthError, RefreshError
from google.auth.transport.requests import AuthorizedSession
from google.oauth2 import service_account
from google.oauth2.credentials import Credentials
from requests import RequestException, Session
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

import config as C
from connectors.base import RemoteFile, SourceError

API = "https://www.googleapis.com/drive/v3/files"
SCOPES = ["https://www.googleapis.com/auth/drive.readonly"]
FOLDER = "application/vnd.google-apps.folder"
GOOGLE_DOC = "application/vnd.google-apps.document"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
SUFFIXES = {"application/pdf": ".pdf", DOCX: ".docx", "text/plain": ".txt", GOOGLE_DOC: ".docx"}
FIELDS = "nextPageToken,incompleteSearch,files(id,name,mimeType,md5Checksum,modifiedTime,size,webViewLink)"


def folder_id(value: str) -> str:
    """Accept a folder id or the whole folder link."""
    match = re.search(r"/folders/([\w-]+)", value)
    return match.group(1) if match else value.strip()


def load_credentials(key: Path, token: Path):
    """Service account or OAuth credentials, or None if neither is set up."""
    try:
        if key.exists():
            return service_account.Credentials.from_service_account_file(str(key), scopes=SCOPES)
        if token.exists():
            return Credentials.from_authorized_user_file(str(token), scopes=SCOPES)  # refreshes itself when used
    except (ValueError, GoogleAuthError) as e:
        raise SourceError("The Google credentials file is not valid.") from e
    return None


class GoogleDriveConnector:
    source = "gdrive"

    def __init__(self, folder: str = C.DRIVE_FOLDER_ID, key: Path = C.GOOGLE_CREDENTIALS,
                 token: Path = C.GOOGLE_TOKEN, api_key: str = C.GOOGLE_API_KEY):
        if not folder:
            raise SourceError("DRIVE_FOLDER_ID is not set.")
        self._credentials = load_credentials(Path(key), Path(token))
        self._api_key = api_key
        if not self._credentials and not api_key:
            raise SourceError("Not signed in to Google. Run: python -m connectors.google_login")
        self.root = folder_id(folder)
        self._local = threading.local()

    @property
    def session(self) -> Session:
        # requests sessions are not thread safe and files are downloaded in parallel
        if not hasattr(self._local, "session"):
            if self._credentials:
                session = AuthorizedSession(self._credentials)
            else:
                session = Session()
                session.headers["X-Goog-Api-Key"] = self._api_key  # a header, so it never shows up in a logged URL
            retry = Retry(total=4, backoff_factor=1, status_forcelist=[429, 500, 502, 503, 504])
            session.mount("https://", HTTPAdapter(max_retries=retry))
            self._local.session = session
        return self._local.session

    def _get(self, url: str, stream: bool = False, **params):
        try:
            r = self.session.get(url, params={"supportsAllDrives": "true", **params}, stream=stream, timeout=60)
        except RefreshError as e:  # expired or revoked
            raise SourceError("Google sign-in has expired. Run: python -m connectors.google_login") from e
        except (RequestException, GoogleAuthError) as e:
            raise SourceError(f"Google Drive is not reachable: {type(e).__name__}") from e
        if r.status_code == 404:
            raise SourceError("Not found in Drive. Can the signed-in account open this folder? An API key needs it shared as 'Anyone with the link'.")
        if not r.ok:
            try:
                reason = r.json()["error"]["message"]
            except (ValueError, KeyError, TypeError):
                reason = r.reason
            raise SourceError(f"Google Drive returned {r.status_code}: {reason}")
        return r

    def list_files(self) -> list[RemoteFile]:
        # An unshared folder lists as empty, which would look like "everything was deleted".
        root = self._get(f"{API}/{self.root}", fields="id,mimeType,trashed").json()
        if root["mimeType"] != FOLDER or root.get("trashed"):
            raise SourceError("DRIVE_FOLDER_ID is not an active folder.")

        found, queue, visited = [], [(self.root, "")], set()
        while queue:
            parent, path = queue.pop()
            if parent in visited:
                continue
            visited.add(parent)
            token = None
            while True:
                page = self._get(API, q=f"'{parent}' in parents and trashed = false", fields=FIELDS,
                                 pageSize=1000, includeItemsFromAllDrives="true",
                                 **({"pageToken": token} if token else {})).json()
                if page.get("incompleteSearch"):
                    raise SourceError("Google Drive returned an incomplete file list. Try again.")
                for f in page.get("files", []):
                    if f["mimeType"] == FOLDER:
                        queue.append((f["id"], f"{path}/{f['name']}".lstrip("/")))
                    else:
                        found.append(self._to_file(f, path))
                token = page.get("nextPageToken")
                if not token:
                    break
        return found

    @staticmethod
    def _to_file(f: dict, path: str) -> RemoteFile:
        return RemoteFile(
            doc_id=f["id"], name=f["name"], folder=path,
            version=f.get("md5Checksum") or f["modifiedTime"],  # Google Docs have no checksum
            modified=f["modifiedTime"],
            suffix=SUFFIXES.get(f["mimeType"], Path(f["name"]).suffix.lower()
                                if f["mimeType"] == "application/octet-stream" else f["mimeType"]),
            size=int(f.get("size", 0)), url=f.get("webViewLink", ""))

    def download(self, file: RemoteFile, target: Path) -> None:
        # Only Google Docs lack a checksum. Exporting to DOCX keeps their headings and tables.
        is_google_doc = file.suffix == ".docx" and file.version == file.modified
        if is_google_doc:
            r = self._get(f"{API}/{file.doc_id}/export", stream=True, mimeType=DOCX)
        else:
            r = self._get(f"{API}/{file.doc_id}", stream=True, alt="media")
        try:
            with r, open(target, "wb") as out:
                for part in r.iter_content(1 << 20):
                    out.write(part)
        except RequestException as e:
            raise SourceError(f"Download failed: {type(e).__name__}") from e
