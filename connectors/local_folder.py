"""A folder on disk that behaves like Drive. For demos and tests without a Google account."""
import hashlib
import shutil
from datetime import datetime, timezone
from pathlib import Path

import config as C
from connectors.base import RemoteFile, SourceError


class LocalFolderConnector:
    source = "local"

    def __init__(self, root: Path = C.LOCAL_FOLDER):
        self.root = Path(root)

    def list_files(self) -> list[RemoteFile]:
        if not self.root.is_dir():
            raise SourceError(f"Folder not found: {self.root}")
        files = []
        for p in sorted(self.root.rglob("*")):
            if not p.is_file() or p.name.startswith("."):
                continue
            stat = p.stat()
            folder = p.parent.relative_to(self.root).as_posix()
            files.append(RemoteFile(
                doc_id=f"local-{stat.st_ino}",  # like a Drive id, the inode survives a rename
                name=p.name, folder="" if folder == "." else folder,
                version=hashlib.md5(p.read_bytes()).hexdigest(),
                modified=datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat(),
                suffix=p.suffix.lower(), size=stat.st_size))
        return files

    def download(self, file: RemoteFile, target: Path) -> None:
        shutil.copyfile(self.root / file.folder / file.name, target)
