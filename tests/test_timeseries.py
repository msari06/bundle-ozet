from datetime import datetime
from pathlib import Path

import pytest

from bundle_ozet.models import AnalysisResult
from bundle_ozet.store import SeenStore
from bundle_ozet.timeseries import build_daily_series, export_daily_csv, series_counts


@pytest.fixture
def tmp_store(tmp_path: Path) -> SeenStore:
    return SeenStore(tmp_path / "ts.sqlite3")


def _save(store: SeenStore, title: str, created_ts: float, cats: list[str]) -> None:
    an = AnalysisResult(
        opportunity_thesis="t",
        priority_score=7,
        categories=cats,
    )
    store.save_alert(
        stable_id=f"id:{title}",
        source_name="TechCrunch",
        title=title,
        link="http://x",
        summary="",
        published_at=None,
        analysis_json=an.model_dump_json(),
        priority_score=7,
        notified=False,
    )
    row = store._conn.execute("SELECT id FROM alerts ORDER BY id DESC LIMIT 1").fetchone()
    if row:
        store._conn.execute(
            "UPDATE alerts SET created_at = ? WHERE id = ?",
            (created_ts, row[0]),
        )
        store._conn.commit()


def test_build_daily_series_fills_gaps(tmp_store: SeenStore) -> None:
    base = datetime(2026, 4, 1).timestamp()
    _save(tmp_store, "a", base, ["Yapay zeka"])
    _save(tmp_store, "b", base + 2 * 86400, ["Girişim / Startup"])
    series = build_daily_series(tmp_store, max_rows=100, fill_gaps=True)
    assert len(series) == 3
    assert series[0].count == 1
    assert series[1].count == 0
    assert series[2].count == 1
    assert series[0].ai_count == 1


def test_export_daily_csv(tmp_store: SeenStore, tmp_path: Path) -> None:
    base = datetime(2026, 4, 10).timestamp()
    _save(tmp_store, "x", base, [])
    series = build_daily_series(tmp_store, max_rows=50)
    out = tmp_path / "daily.csv"
    export_daily_csv(series, out)
    text = out.read_text(encoding="utf-8")
    assert "date,count" in text
    assert "2026-04-10" in text


def test_series_counts(tmp_store: SeenStore) -> None:
    base = datetime(2026, 4, 5).timestamp()
    _save(tmp_store, "1", base, [])
    _save(tmp_store, "2", base, [])
    series = build_daily_series(tmp_store, max_rows=50, fill_gaps=False)
    assert series_counts(series) == [2.0]
