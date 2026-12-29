"""Remembers what was synced (SQLite), so that the next sync only touches what changed."""
import sqlite3
from pathlib import Path

COLUMNS = ("doc_id", "file_name", "folder", "url", "version", "content_hash", "status", "detail", "chunks",
           "modified")


class State:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        # the sync lock allows one writer at a time, so sharing the connection between threads is safe
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute(f"CREATE TABLE IF NOT EXISTS files ({', '.join(COLUMNS)}, PRIMARY KEY (doc_id))")

    def all(self) -> dict[str, dict]:
        return {r["doc_id"]: dict(r) for r in self.db.execute("SELECT * FROM files ORDER BY folder, file_name")}

    def save(self, row: dict) -> None:
        with self.db:
            self.db.execute(f"INSERT OR REPLACE INTO files VALUES ({', '.join('?' * len(COLUMNS))})",
                            [row[c] for c in COLUMNS])

    def delete(self, doc_id: str) -> None:
        with self.db:
            self.db.execute("DELETE FROM files WHERE doc_id = ?", [doc_id])

    def clear(self) -> None:
        with self.db:
            self.db.execute("DELETE FROM files")
