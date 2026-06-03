from datetime import datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bundle_ozet.config import AppConfig, CategoriesConfig, DashboardConfig, UiConfig
from bundle_ozet.models import AnalysisResult, NewsItem, ResearchSource
from bundle_ozet.store import SeenStore
from bundle_ozet.web.app import create_app


@pytest.fixture
def tmp_store(tmp_path: Path) -> SeenStore:
    return SeenStore(tmp_path / "db.sqlite3")


def test_index_and_detail(tmp_store: SeenStore) -> None:
    item = NewsItem(
        source_name="Bundle:bilim:Test",
        title="Startup ve AI",
        link="https://example.com/h",
        summary="Özet metin",
    )
    an = AnalysisResult(
        opportunity_thesis="Tez cümlesi",
        highlight_bullets=["Kritik madde bir", "İkinci aksiyon"],
        should_build_verdict="Evet, ama niş bir segmentle başla.",
        detailed_analysis="Daha detayli yorum",
        why_now="Pazar hizlaniyor",
        original_language="en",
        original_title="Startup and AI",
        original_summary="Original English summary",
        competitors=["Rakip A", "Rakip B"],
        monetization_ideas=["Aylik abonelik", "Kullanim bazli plan"],
        market_opportunities=["Dikey SaaS"],
        watch_out=["U1"],
        distraction_risk="orta",
        next_actions=["A1"],
        research_queries=["Startup ve AI"],
        auto_research_summary="Benzer urunler ve rakip hareketleri bulundu.",
        research_sources=[
            ResearchSource(
                title="Rakip analiz yazisi",
                url="https://example.com/research",
                snippet="Rakipler belli bir segmente odaklaniyor.",
            )
        ],
        priority_score=6,
        categories=["Yapay zeka", "Diğer"],
    )
    aid = tmp_store.save_alert(
        stable_id="bundle:x",
        source_name=item.source_name,
        title=item.title,
        link=item.link,
        summary=item.summary,
        published_at=datetime.now(),
        analysis_json=an.model_dump_json(),
        priority_score=6,
        notified=False,
    )
    assert aid >= 1

    cc = CategoriesConfig(enabled=True, allowed_labels=["Yapay zeka", "Diğer"], max_per_item=3)
    cfg = AppConfig(categories=cc, ui=UiConfig(page_size=50, list_limit=50))
    app = create_app(tmp_store, cfg)
    c = TestClient(app)
    r = c.get("/")
    assert r.status_code == 200
    assert "Startup ve AI" in r.text
    assert "Kritik madde bir" in r.text
    assert "Yapay zeka" in r.text
    assert "EN" in r.text

    r_cat = c.get("/", params={"cat": "Yapay zeka"})
    assert r_cat.status_code == 200
    assert "Startup ve AI" in r_cat.text

    r_q = c.get("/", params={"q": "Startup"})
    assert r_q.status_code == 200
    assert "Startup ve AI" in r_q.text

    h = c.get("/health")
    assert h.status_code == 200
    assert h.json().get("ok") is True
    assert h.json().get("alerts_total") == 1

    r2 = c.get(f"/a/{aid}")
    assert r2.status_code == 200
    assert "Tez cümlesi" in r2.text
    assert "Evet, ama niş bir segmentle başla." in r2.text
    assert "Daha detayli yorum" in r2.text
    assert "Startup and AI" in r2.text
    assert "Rakip A" in r2.text
    assert "Aylik abonelik" in r2.text
    assert "Rakip analiz yazisi" in r2.text
    assert "Özet metin" in r2.text
    assert "Habere git" in r2.text
    assert "Öne çıkan noktalar" in r2.text
    assert "Kritik madde bir" in r2.text

    assert c.get("/a/99999").status_code == 404


def test_min_priority_and_export_json(tmp_store: SeenStore) -> None:
    for score, title in [(3, "Düşük"), (8, "Yüksek")]:
        tmp_store.save_alert(
            stable_id=f"id{score}",
            source_name="S",
            title=title,
            link="http://x",
            summary="",
            published_at=None,
            analysis_json=AnalysisResult(
                priority_score=score,
                opportunity_thesis="t",
            ).model_dump_json(),
            priority_score=score,
            notified=False,
        )
    cfg = AppConfig(ui=UiConfig(page_size=50, list_limit=50))
    app = create_app(tmp_store, cfg)
    c = TestClient(app)
    r = c.get("/", params={"min_priority": 8})
    assert r.status_code == 200
    assert "Yüksek" in r.text
    assert "Düşük" not in r.text

    ex = c.get("/export.json", params={"limit": 10, "min_priority": 8})
    assert ex.status_code == 200
    data = ex.json()
    assert len(data) == 1
    assert data[0]["title"] == "Yüksek"

    assert c.get("/", params={"min_priority": ""}).status_code == 200


def test_detail_signal_card(tmp_store: SeenStore) -> None:
    an = AnalysisResult(
        opportunity_thesis="x",
        primary_company="Acme",
        signal_type="yatırım turu",
        funding_stage_guess="Seri A",
        funding_amount_text="10 M$",
        geography="AB",
        investors_mentioned=["VC1"],
    )
    aid = tmp_store.save_alert(
        stable_id="sig",
        source_name="S",
        title="H",
        link="http://h",
        summary="",
        published_at=None,
        analysis_json=an.model_dump_json(),
        priority_score=7,
        notified=False,
    )
    app = create_app(tmp_store, AppConfig(ui=UiConfig(page_size=20)))
    r = TestClient(app).get(f"/a/{aid}")
    assert r.status_code == 200
    assert "Sinyal özeti" in r.text
    assert "Acme" in r.text
    assert "VC1" in r.text


def test_index_survives_corrupt_analysis_json(tmp_store: SeenStore) -> None:
    tmp_store.save_alert(
        stable_id="bad",
        source_name="S",
        title="Bozuk kayıt",
        link="http://x",
        summary="",
        published_at=None,
        analysis_json="{broken",
        priority_score=5,
        notified=False,
    )
    app = create_app(tmp_store, AppConfig(ui=UiConfig(page_size=20)))
    r = TestClient(app).get("/")
    assert r.status_code == 200
    assert "Bozuk kayıt" in r.text


def test_forecast_api(tmp_store: SeenStore) -> None:
    from datetime import datetime

    from bundle_ozet.models import AnalysisResult

    base = datetime(2026, 4, 1).timestamp()
    for i in range(20):
        tmp_store.save_alert(
            stable_id=f"fc{i}",
            source_name="S",
            title=f"H{i}",
            link=f"http://x/{i}",
            summary="",
            published_at=None,
            analysis_json=AnalysisResult(priority_score=5, opportunity_thesis="t").model_dump_json(),
            priority_score=5,
            notified=False,
        )
        row = tmp_store._conn.execute("SELECT id FROM alerts ORDER BY id DESC LIMIT 1").fetchone()
        if row:
            tmp_store._conn.execute(
                "UPDATE alerts SET created_at = ? WHERE id = ?",
                (base + i * 86400, row[0]),
            )
            tmp_store._conn.commit()
    cfg = AppConfig(ui=UiConfig(page_size=20), dashboard=DashboardConfig(max_rows_scan=100))
    app = create_app(tmp_store, cfg)
    r = TestClient(app).get("/api/forecast.json", params={"horizon": 5})
    assert r.status_code == 200
    body = r.json()
    assert body["target"] == "daily_news_count"
    assert "metrics" in body
    assert len(body["forecast"]) == 5
    assert "history" in body
    pa = body.get("pattern_analysis") or {}
    assert pa.get("empty") is False
    assert isinstance(pa.get("findings"), list)
    assert len(pa.get("findings", [])) >= 1


def test_timeseries_csv_api(tmp_store: SeenStore) -> None:
    from datetime import datetime

    from bundle_ozet.models import AnalysisResult

    base = datetime(2026, 4, 1).timestamp()
    for i in range(20):
        tmp_store.save_alert(
            stable_id=f"csv{i}",
            source_name="S",
            title=f"H{i}",
            link=f"http://x/{i}",
            summary="",
            published_at=None,
            analysis_json=AnalysisResult(priority_score=5, opportunity_thesis="t").model_dump_json(),
            priority_score=5,
            notified=False,
        )
        row = tmp_store._conn.execute("SELECT id FROM alerts ORDER BY id DESC LIMIT 1").fetchone()
        if row:
            tmp_store._conn.execute(
                "UPDATE alerts SET created_at = ? WHERE id = ?",
                (base + i * 86400, row[0]),
            )
            tmp_store._conn.commit()
    cfg = AppConfig(ui=UiConfig(page_size=20), dashboard=DashboardConfig(max_rows_scan=100))
    r = TestClient(create_app(tmp_store, cfg)).get("/api/timeseries.csv")
    assert r.status_code == 200
    assert "date,count" in r.text
    assert "2026-04" in r.text


def test_dashboard_and_stats_api(tmp_store: SeenStore) -> None:
    cfg = AppConfig(
        ui=UiConfig(page_size=20),
        dashboard=DashboardConfig(max_rows_scan=50, summary_enabled=True),
        dry_run_llm=True,
    )
    app = create_app(tmp_store, cfg)
    c = TestClient(app)
    assert c.get("/dashboard").status_code == 200
    dash = c.get("/dashboard").text
    assert "Grafik pano" in dash
    assert "Zaman serisi tahmini" in dash
    assert "forecast-combined-chart" in dash
    assert "pattern-analysis" in dash
    assert "pattern-dow-chart" in dash
    r = c.get("/api/stats.json")
    assert r.status_code == 200
    assert "priority_histogram" in r.json()
    r307 = c.get("/istatistik", follow_redirects=False)
    assert r307.status_code == 307
    assert r307.headers.get("location") == "/dashboard"
    post = c.post("/api/dashboard-summary")
    assert post.status_code == 200
    assert "summary" in post.json()


def test_global_scope_filter(tmp_store: SeenStore) -> None:
    an = AnalysisResult(priority_score=5, opportunity_thesis="x", original_language="en", original_title="Global title")
    tmp_store.save_alert(
        stable_id="rss:1",
        source_name="TechCrunch",
        title="Global item",
        link="https://example.com/global",
        summary="",
        published_at=datetime.now(),
        analysis_json=an.model_dump_json(),
        priority_score=5,
        notified=False,
    )
    tmp_store.save_alert(
        stable_id="bundle:1",
        source_name="Bundle:teknoloji:Test",
        title="Local item",
        link="https://example.com/local",
        summary="",
        published_at=datetime.now(),
        analysis_json=AnalysisResult(priority_score=5, opportunity_thesis="y").model_dump_json(),
        priority_score=5,
        notified=False,
    )
    app = create_app(tmp_store, AppConfig(ui=UiConfig(page_size=50, list_limit=50)))
    c = TestClient(app)
    r = c.get("/", params={"scope": "global"})
    assert r.status_code == 200
    assert "Global item" in r.text
    assert "Local item" not in r.text
    assert "EN" in r.text


def test_category_chip_counts_follow_scope_filters(tmp_store: SeenStore) -> None:
    an = AnalysisResult(priority_score=5, opportunity_thesis="x", categories=["Yapay zeka"])
    tmp_store.save_alert(
        stable_id="g1",
        source_name="TechCrunch",
        title="Global item",
        link="https://example.com/g1",
        summary="",
        published_at=datetime.now(),
        analysis_json=an.model_dump_json(),
        priority_score=5,
        notified=False,
    )
    tmp_store.save_alert(
        stable_id="l1",
        source_name="Bundle:teknoloji:T",
        title="Local item",
        link="https://example.com/l1",
        summary="",
        published_at=datetime.now(),
        analysis_json=an.model_dump_json(),
        priority_score=5,
        notified=False,
    )
    app = create_app(tmp_store, AppConfig(ui=UiConfig(page_size=50)))
    r = TestClient(app).get("/", params={"scope": "global"})
    assert r.status_code == 200
    assert 'Yapay zeka <span class="chip-count">1</span>' in r.text


def test_startup_factory_page_and_api(tmp_store: SeenStore) -> None:
    tmp_store.save_alert(
        stable_id="sf1",
        source_name="TechCrunch",
        title="AI agent startup raised seed round",
        link="https://example.com/sf1",
        summary="B2B onboarding automation",
        published_at=datetime.now(),
        analysis_json=AnalysisResult(
            priority_score=7,
            categories=["Yapay zeka", "Girişim / Startup"],
            opportunity_thesis="x",
            signal_type="yatırım turu",
        ).model_dump_json(),
        priority_score=7,
        notified=False,
    )
    cfg = AppConfig(ui=UiConfig(page_size=20), dry_run_llm=True)
    app = create_app(tmp_store, cfg)
    c = TestClient(app)
    page = c.get("/girisim-fabrikasi")
    assert page.status_code == 200
    assert "Girişim Fabrikası" in page.text
    api = c.post("/api/startup-factory", params={"period": "weekly"})
    assert api.status_code == 200
    payload = api.json()
    assert payload["rows_used"] >= 1
    assert isinstance(payload.get("opportunities"), list)
    assert "analysis" in payload


def test_save_alert_updates_same_id(tmp_store: SeenStore) -> None:
    an1 = AnalysisResult(priority_score=3, opportunity_thesis="a")
    id1 = tmp_store.save_alert(
        stable_id="same",
        source_name="S",
        title="T",
        link="http://a",
        summary="",
        published_at=None,
        analysis_json=an1.model_dump_json(),
        priority_score=3,
        notified=False,
    )
    an2 = AnalysisResult(priority_score=8, opportunity_thesis="b")
    id2 = tmp_store.save_alert(
        stable_id="same",
        source_name="S",
        title="T2",
        link="http://a",
        summary="",
        published_at=None,
        analysis_json=an2.model_dump_json(),
        priority_score=8,
        notified=True,
    )
    assert id1 == id2
    row = tmp_store.get_alert(id1)
    assert row is not None
    assert row.title == "T2"
    assert row.notified is True
