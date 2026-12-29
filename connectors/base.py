"""What every document source must provide. The sync only knows this interface."""
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol


class SourceError(Exception):
    """The source cannot be read: bad credentials, folder not shared, network down."""


@dataclass(frozen=True)
class RemoteFile:
    doc_id: str  # stays the same when the file is renamed, moved or edited
    name: str
    folder: str  # path inside the synced folder, "" at the top
    version: str  # changes when the content changes, not when the file is renamed
    modified: str  # ISO 8601
    suffix: str  # type to parse it as: ".pdf", ".docx", ".txt"; anything else is unsupported
    size: int = 0
    url: str = ""


class Connector(Protocol):
    source: str

    def list_files(self) -> list[RemoteFile]:
        """Every file, or SourceError. Never a partial list: missing files are treated as deleted."""

    def download(self, file: RemoteFile, target: Path) -> None: ...
