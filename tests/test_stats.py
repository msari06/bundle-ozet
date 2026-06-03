from datetime import datetime
from pathlib import Path

import pytest

from bundle_ozet.models import AnalysisResult
from bundle_ozet.stats import build_dashboard_stats
from bundle_ozet.store import SeenStore


@pytest.fixture
def tmp_store(tmp_path: Path) -> SeenStore:
    return SeenStore(tmp_path / "s.sqlite3")


def _save(
    store: SeenStore,
    *,
    title: str,
    source: str,
    priority: int,
    cats: list[str],
    signal: str = "",
    stage: str = "",
    geo: str = "",
    company: str = "",
    investors: list[str] | None = None,
    created_ts: float = 0.0,
) -> None:
    an = AnalysisResult(
        opportunity_thesis="t",
        priority_score=priority,
        categories=cats,
        signal_type=signal,
        funding_stage_guess=stage,
        geography=geo,
        primary_company=company,
        investors_mentioned=investors or [],
    )
    store.save_alert(
        stable_id=f"u:{title}",
        source_name=source,
        title=title,
        link="http://x",
        summary="",
        published_at=None,
        analysis_json=an.model_dump_json(),
        priority_score=priority,
        notified=False,
    )
    # created_at set at insert time — patch by raw SQL for test stability
    row = store._conn.execute("SELECT id FROM alerts ORDER BY id DESC LIMIT 1").fetchone()
    if row:
        store._conn.execute(
            "UPDATE alerts SET created_at = ? WHERE id = ?",
            (created_ts, row[0]),
        )
        store._conn.commit()


def test_build_dashboard_stats_structure(tmp_store: SeenStore) -> None:
    base = datetime(2026, 4, 1).timestamp()
    _save(
        tmp_store,
        title="A",
        source="Bundle:x:y",
        priority=7,
        cats=["Yapay zeka"],
        signal="yatırım turu",
        stage="Seri A",
        geo="ABD",
        company="Acme",
        investors=["VC1"],
        created_ts=base,
    )
    _save(
        tmp_store,
        title="B",
        source="TechCrunch",
        priority=4,
        cats=["Girişim / Startup"],
        created_ts=base + 86400,
    )

    s = build_dashboard_stats(tmp_store, max_rows=100)
    assert "time_series_daily" in s
    assert "priority_histogram" in s
    assert "categories" in s
    assert "sources" in s
    assert "signal_types" in s
    assert "funding_stages" in s
    assert "geographies" in s
    assert "top_companies" in s
    assert "top_investors" in s
    assert "bundle_vs_global_totals" in s
    assert "correlation_hint" in s
    assert s["bundle_vs_global_totals"]["bundle"] >= 1
    assert s["bundle_vs_global_totals"]["global"] >= 1
    assert len(s["priority_histogram"]) == 11
