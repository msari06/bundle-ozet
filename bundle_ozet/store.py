from __future__ import annotations

import json
import sqlite3
import time
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any


@dataclass
class AlertRow:
    id: int
    stable_id: str
    source_name: str
    title: str
    link: str
    summary: str
    published_at: str | None
    analysis_json: str
    priority_score: int
    notified: bool
    created_at: float

    def analysis_dict(self) -> dict[str, Any]:
        raw = self.analysis_json
        if not (raw or "").strip():
            return {}
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            return {
                "opportunity_thesis": (
                    "Bu kaydın analiz verisi okunamadı (geçersiz JSON). "
                    "İsterseniz veritabanından bu satırı kaldırın veya haberi yeniden işleyin."
                ),
                "categories": [],
            }
        if not isinstance(data, dict):
            return {
                "opportunity_thesis": "Analiz verisi beklenen formatta değil.",
                "categories": [],
            }
        return data


class SeenStore:
    """SQLite: seen kimlikleri + alerts panosu."""

    def __init__(self, db_path: Path) -> None:
        self._path = db_path
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS seen (
              id TEXT PRIMARY KEY,
              seen_at REAL NOT NULL
            )
            """
        )
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS alerts (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              stable_id TEXT NOT NULL UNIQUE,
              source_name TEXT NOT NULL,
              title TEXT NOT NULL,
              link TEXT NOT NULL,
              summary TEXT NOT NULL DEFAULT '',
              published_at TEXT,
              analysis_json TEXT NOT NULL,
              priority_score INTEGER NOT NULL,
              notified INTEGER NOT NULL DEFAULT 0,
              created_at REAL NOT NULL
            )
            """
        )
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS worker_meta (
              k TEXT PRIMARY KEY,
              v TEXT NOT NULL,
              updated REAL NOT NULL
            )
            """
        )
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def is_seen(self, item_id: str) -> bool:
        row = self._conn.execute(
            "SELECT 1 FROM seen WHERE id = ? LIMIT 1", (item_id,)
        ).fetchone()
        return row is not None

    def mark_seen(self, item_id: str) -> None:
        self._conn.execute(
            "INSERT OR REPLACE INTO seen (id, seen_at) VALUES (?, ?)",
            (item_id, time.time()),
        )
        self._conn.commit()

    def meta_get(self, key: str) -> str | None:
        row = self._conn.execute(
            "SELECT v FROM worker_meta WHERE k = ? LIMIT 1", (key,)
        ).fetchone()
        return row[0] if row else None

    def meta_set(self, key: str, value: str) -> None:
        self._conn.execute(
            """
            INSERT OR REPLACE INTO worker_meta (k, v, updated)
            VALUES (?, ?, ?)
            """,
            (key, value, time.time()),
        )
        self._conn.commit()

    def llm_daily_count(self) -> int:
        today = date.today().isoformat()
        if self.meta_get("llm_day") != today:
            return 0
        try:
            return int(self.meta_get("llm_count") or "0")
        except ValueError:
            return 0

    def llm_daily_increment(self) -> None:
        today = date.today().isoformat()
        if self.meta_get("llm_day") != today:
            self.meta_set("llm_day", today)
            self.meta_set("llm_count", "1")
        else:
            self.meta_set("llm_count", str(self.llm_daily_count() + 1))

    def llm_daily_under_cap(self, cap: int) -> bool:
        if cap <= 0:
            return True
        return self.llm_daily_count() < cap

    def count_alerts(self) -> int:
        row = self._conn.execute("SELECT COUNT(*) FROM alerts").fetchone()
        return int(row[0]) if row else 0

    def _row_to_alert(self, r: tuple) -> AlertRow:
        return AlertRow(
            id=int(r[0]),
            stable_id=r[1],
            source_name=r[2],
            title=r[3],
            link=r[4],
            summary=r[5] or "",
            published_at=r[6],
            analysis_json=r[7],
            priority_score=int(r[8]),
            notified=bool(r[9]),
            created_at=float(r[10]),
        )

    def list_alerts_page(
        self,
        limit: int,
        offset: int,
        query: str | None = None,
    ) -> list[AlertRow]:
        q = (query or "").strip()
        if q:
            like = f"%{q}%"
            cur = self._conn.execute(
                """
                SELECT id, stable_id, source_name, title, link, summary, published_at,
                       analysis_json, priority_score, notified, created_at
                FROM alerts
                WHERE title LIKE ? OR summary LIKE ? OR analysis_json LIKE ?
                ORDER BY created_at DESC
                LIMIT ? OFFSET ?
                """,
                (like, like, like, limit, offset),
            )
        else:
            cur = self._conn.execute(
                """
                SELECT id, stable_id, source_name, title, link, summary, published_at,
                       analysis_json, priority_score, notified, created_at
                FROM alerts
                ORDER BY created_at DESC
                LIMIT ? OFFSET ?
                """,
                (limit, offset),
            )
        return [self._row_to_alert(r) for r in cur.fetchall()]

    def count_alerts_matching(self, query: str | None = None) -> int:
        q = (query or "").strip()
        if not q:
            return self.count_alerts()
        like = f"%{q}%"
        row = self._conn.execute(
            """
            SELECT COUNT(*) FROM alerts
            WHERE title LIKE ? OR summary LIKE ? OR analysis_json LIKE ?
            """,
            (like, like, like),
        ).fetchone()
        return int(row[0]) if row else 0

    def save_alert(
        self,
        stable_id: str,
        source_name: str,
        title: str,
        link: str,
        summary: str,
        published_at: datetime | None,
        analysis_json: str,
        priority_score: int,
        notified: bool,
    ) -> int:
        pub = published_at.isoformat() if published_at else None
        n = 1 if notified else 0
        now = time.time()
        cur = self._conn.execute(
            "SELECT id FROM alerts WHERE stable_id = ? LIMIT 1", (stable_id,)
        )
        row = cur.fetchone()
        if row:
            rid = int(row[0])
            self._conn.execute(
                """
                UPDATE alerts SET
                  source_name = ?, title = ?, link = ?, summary = ?,
                  published_at = ?, analysis_json = ?, priority_score = ?,
                  notified = ?, created_at = ?
                WHERE id = ?
                """,
                (
                    source_name,
                    title,
                    link,
                    summary,
                    pub,
                    analysis_json,
                    priority_score,
                    n,
                    now,
                    rid,
                ),
            )
            self._conn.commit()
            return rid
        self._conn.execute(
            """
            INSERT INTO alerts (
              stable_id, source_name, title, link, summary, published_at,
              analysis_json, priority_score, notified, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                stable_id,
                source_name,
                title,
                link,
                summary,
                pub,
                analysis_json,
                priority_score,
                n,
                now,
            ),
        )
        self._conn.commit()
        return int(self._conn.execute("SELECT last_insert_rowid()").fetchone()[0])

    def list_alerts(self, limit: int = 100) -> list[AlertRow]:
        return self.list_alerts_page(limit=limit, offset=0, query=None)

    def get_alert(self, alert_id: int) -> AlertRow | None:
        cur = self._conn.execute(
            """
            SELECT id, stable_id, source_name, title, link, summary, published_at,
                   analysis_json, priority_score, notified, created_at
            FROM alerts WHERE id = ? LIMIT 1
            """,
            (alert_id,),
        )
        r = cur.fetchone()
        if not r:
            return None
        return self._row_to_alert(r)
