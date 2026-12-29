"""The Drive connector against a fake Google API that answers like the real one."""
import json

import pytest

from connectors import google_drive as gd
from connectors.base import SourceError

DOC = {"id": "gdoc", "name": "Leave_Policy", "mimeType": gd.GOOGLE_DOC, "modifiedTime": "2026-12-01T10:00:00Z"}
PDF = {"id": "pdf1", "name": "Refund.pdf", "mimeType": "application/pdf", "md5Checksum": "abc", "size": "10",
       "modifiedTime": "2026-12-01T10:00:00Z", "webViewLink": "https://drive.google.com/file/d/pdf1"}
SHEET = {"id": "sheet", "name": "Budget", "mimeType": "application/vnd.google-apps.spreadsheet",
         "modifiedTime": "2026-12-01T10:00:00Z"}
HR = {"id": "hr", "name": "HR", "mimeType": gd.FOLDER, "modifiedTime": "2026-12-01T10:00:00Z"}


class Reply:
    def __init__(self, body, status=200):
        self.body, self.status_code, self.ok, self.reason = body, status, status < 400, "error"

    def json(self):
        return json.loads(json.dumps(self.body))

    def iter_content(self, _):
        yield self.body

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass


class FakeSession:
    def __init__(self, status=200, incomplete=False):
        self.calls, self.status, self.incomplete = [], status, incomplete

    def get(self, url, params, **_):
        self.calls.append((url, params))
        if self.status != 200:
            return Reply({"error": {"message": "nope"}}, self.status)
        if url.endswith("/export"):
            return Reply(b"exported docx")
        if params.get("alt") == "media":
            return Reply(b"raw bytes")
        if url != gd.API:
            return Reply({"id": "root", "mimeType": gd.FOLDER})
        if "'hr'" in params["q"]:
            return Reply({"files": [DOC]})
        if "pageToken" not in params:
            return Reply({"files": [HR, PDF], "nextPageToken": "2", "incompleteSearch": self.incomplete})
        return Reply({"files": [SHEET]})


@pytest.fixture
def make():
    def _make(**kwargs):
        c = gd.GoogleDriveConnector.__new__(gd.GoogleDriveConnector)
        c.root, c._local = "root", gd.threading.local()
        c._local.session = FakeSession(**kwargs)
        return c
    return _make


def test_lists_all_pages_and_subfolders(make):
    files = {f.doc_id: f for f in make().list_files()}
    assert files.keys() == {"gdoc", "pdf1", "sheet"}
    assert (files["gdoc"].folder, files["gdoc"].suffix) == ("HR", ".docx")
    assert files["pdf1"].version == "abc"
    assert files["sheet"].suffix not in (".pdf", ".docx", ".txt")


def test_google_docs_are_exported_and_files_downloaded(make, tmp_path):
    c = make()
    files = {f.doc_id: f for f in c.list_files()}
    c.download(files["gdoc"], tmp_path / "a")
    c.download(files["pdf1"], tmp_path / "b")
    assert (tmp_path / "a").read_bytes() == b"exported docx" and (tmp_path / "b").read_bytes() == b"raw bytes"


@pytest.mark.parametrize("kwargs", [{"status": 404}, {"status": 403}, {"incomplete": True}])
def test_a_partial_or_failed_listing_is_an_error(make, kwargs):
    with pytest.raises(SourceError):
        make(**kwargs).list_files()


def test_missing_settings_are_explained(tmp_path):
    with pytest.raises(SourceError, match="DRIVE_FOLDER_ID"):
        gd.GoogleDriveConnector("")
    with pytest.raises(SourceError, match="google_login"):
        gd.GoogleDriveConnector("abc", tmp_path / "no_key.json", tmp_path / "no_token.json", "")
    (tmp_path / "bad.json").write_text("{}")
    with pytest.raises(SourceError, match="not valid"):
        gd.GoogleDriveConnector("abc", tmp_path / "bad.json")


def test_oauth_token_is_used_when_there_is_no_key(tmp_path):
    token = tmp_path / "token.json"
    token.write_text(json.dumps({"client_id": "id", "client_secret": "x", "refresh_token": "r"}))
    c = gd.GoogleDriveConnector("abc", tmp_path / "no_key.json", token)
    assert c._credentials.refresh_token == "r" and c._credentials.scopes == gd.SCOPES


def test_api_key_is_the_last_choice_and_stays_out_of_the_url(tmp_path):
    c = gd.GoogleDriveConnector("abc", tmp_path / "no_key.json", tmp_path / "no_token.json", "my-key")
    assert c._credentials is None and c.session.headers["X-Goog-Api-Key"] == "my-key"
    assert not c.session.params


def test_expired_sign_in_is_explained(make):
    c = make()

    def expired(*_, **__):
        raise gd.RefreshError("invalid_grant")
    c._local.session.get = expired
    with pytest.raises(SourceError, match="expired"):
        c.list_files()


def test_folder_link_or_id():
    assert gd.folder_id("https://drive.google.com/drive/folders/1AbC-_9?usp=sharing") == "1AbC-_9"
    assert gd.folder_id(" 1AbC ") == "1AbC"
