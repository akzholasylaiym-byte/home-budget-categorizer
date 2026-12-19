"""SQLite cache: merchant -> category, so each merchant is sent to the LLM only once."""
from __future__ import annotations

import sqlite3
from pathlib import Path


class MerchantCache:
    def __init__(self, path: str | Path = "data/cache.sqlite"):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path)
        self.conn.execute("CREATE TABLE IF NOT EXISTS merchant_category (merchant TEXT PRIMARY KEY, category TEXT)")

    def get(self, merchant: str) -> str | None:
        row = self.conn.execute("SELECT category FROM merchant_category WHERE merchant=?", (merchant,)).fetchone()
        return row[0] if row else None

    def set_many(self, items: dict[str, str]) -> None:
        self.conn.executemany("INSERT OR REPLACE INTO merchant_category VALUES (?, ?)", items.items())
        self.conn.commit()

    def __len__(self) -> int:
        return self.conn.execute("SELECT COUNT(*) FROM merchant_category").fetchone()[0]
