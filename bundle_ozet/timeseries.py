"""Günlük haber hacmi zaman serisi (Seçenek A: count)."""

from __future__ import annotations

import csv
import io
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from bundle_ozet.store import SeenStore

_AI_CAT_MARKERS = ("yapay zeka", "ai", "artificial intelligence")


@dataclass(frozen=True)
class DailySeriesRow:
    date: date
    count: int
    avg_priority: float
    ai_count: int
    high_priority_count: int
    bundle_count: int
    global_count: int

    @property
    def ai_share(self) -> float:
        if self.count <= 0:
            return 0.0
        return round(self.ai_count / self.count, 4)

    def to_dict(self) -> dict[str, Any]:
        return {
            "date": self.date.isoformat(),
            "count": self.count,
            "avg_priority": self.avg_priority,
            "ai_count": self.ai_count,
            "ai_share": self.ai_share,
            "high_priority_count": self.high_priority_count,
            "bundle_count": self.bundle_count,
            "global_count": self.global_count,
        }


def _row_has_ai_tag(analysis: dict[str, Any]) -> bool:
    cats = analysis.get("categories") or []
    blob = " ".join(str(c) for c in cats if isinstance(c, str)).lower()
    return any(m in blob for m in _AI_CAT_MARKERS)


def build_daily_series(
    store: "SeenStore",
    *,
    max_rows: int = 5000,
    fill_gaps: bool = True,
    high_priority_threshold: int = 7,
) -> list[DailySeriesRow]:
    """Kayıt tarihine göre günlük haber sayısı ve türev metrikler."""
    cap = max(50, min(max_rows, 20_000))
    rows = store.list_alerts(limit=cap)

    daily: dict[date, dict[str, float | int]] = defaultdict(
        lambda: {
            "count": 0,
            "priority_sum": 0,
            "ai_count": 0,
            "high_priority_count": 0,
            "bundle_count": 0,
            "global_count": 0,
        }
    )

    for r in rows:
        d = datetime.fromtimestamp(r.created_at).date()
        b = daily[d]
        b["count"] = int(b["count"]) + 1
        b["priority_sum"] = float(b["priority_sum"]) + r.priority_score
        if r.priority_score >= high_priority_threshold:
            b["high_priority_count"] = int(b["high_priority_count"]) + 1
        if r.source_name.startswith("Bundle:"):
            b["bundle_count"] = int(b["bundle_count"]) + 1
        else:
            b["global_count"] = int(b["global_count"]) + 1
        if _row_has_ai_tag(r.analysis_dict()):
            b["ai_count"] = int(b["ai_count"]) + 1

    if not daily:
        return []

    sorted_days = sorted(daily.keys())
    if fill_gaps:
        start, end = sorted_days[0], sorted_days[-1]
        all_days: list[date] = []
        cur = start
        while cur <= end:
            all_days.append(cur)
            cur += timedelta(days=1)
    else:
        all_days = sorted_days

    out: list[DailySeriesRow] = []
    for d in all_days:
        if d in daily:
            b = daily[d]
            c = int(b["count"])
            out.append(
                DailySeriesRow(
                    date=d,
                    count=c,
                    avg_priority=round(float(b["priority_sum"]) / c, 3) if c else 0.0,
                    ai_count=int(b["ai_count"]),
                    high_priority_count=int(b["high_priority_count"]),
                    bundle_count=int(b["bundle_count"]),
                    global_count=int(b["global_count"]),
                )
            )
        else:
            out.append(
                DailySeriesRow(
                    date=d,
                    count=0,
                    avg_priority=0.0,
                    ai_count=0,
                    high_priority_count=0,
                    bundle_count=0,
                    global_count=0,
                )
            )
    return out


def series_counts(series: list[DailySeriesRow]) -> list[float]:
    return [float(r.count) for r in series]


_CSV_FIELDS = [
    "date",
    "count",
    "avg_priority",
    "ai_count",
    "ai_share",
    "high_priority_count",
    "bundle_count",
    "global_count",
]


def series_to_csv_text(series: list[DailySeriesRow]) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=_CSV_FIELDS)
    w.writeheader()
    for row in series:
        w.writerow(row.to_dict())
    return buf.getvalue()


def export_daily_csv(series: list[DailySeriesRow], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(series_to_csv_text(series), encoding="utf-8")
