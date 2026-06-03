from bundle_ozet.analyze import _calibrate_priority_score, _normalize_categories
from bundle_ozet.config import CategoriesConfig
from bundle_ozet.models import AnalysisResult, NewsItem


def test_normalize_respects_allowed_and_max() -> None:
    cfg = CategoriesConfig(
        enabled=True,
        allowed_labels=["A", "B", "Diğer"],
        max_per_item=2,
    )
    out = _normalize_categories(["A", "X", "B", "A"], cfg)
    assert out == ["A", "B"]


def test_normalize_unknown_maps_to_diger() -> None:
    cfg = CategoriesConfig(
        enabled=True,
        allowed_labels=["Yapay zeka", "Diğer"],
        max_per_item=3,
    )
    out = _normalize_categories(["yok böyle"], cfg)
    assert out == ["Diğer"]


def test_normalize_freeform_when_no_allowed() -> None:
    cfg = CategoriesConfig(enabled=True, allowed_labels=[], max_per_item=2)
    out = _normalize_categories(["  Foo ", "Bar", "Foo"], cfg)
    assert out == ["Foo", "Bar"]


def test_calibrate_priority_score_spreads_dense_scores() -> None:
    item = NewsItem(
        source_name="TechCrunch",
        title="X",
        link="https://x",
        summary="Uzun bir özet " * 40,
    )
    rich = AnalysisResult(
        priority_score=8,
        signal_type="yatırım turu",
        funding_stage_guess="Seri A",
        funding_amount_text="20M$",
        investors_mentioned=["A", "B"],
        primary_company="Acme",
        geography="ABD",
        categories=["Yapay zeka", "Girişim / Startup"],
        highlight_bullets=["h1", "h2", "h3"],
        opportunity_thesis="t" * 220,
        detailed_analysis="d" * 600,
        why_now="w" * 180,
        distraction_risk="düşük",
    )
    sparse = AnalysisResult(
        priority_score=8,
        categories=["Diğer"],
        opportunity_thesis="kısa",
        detailed_analysis="kısa",
        why_now="kısa",
        distraction_risk="yüksek",
    )
    rich_score = _calibrate_priority_score(item, rich)
    sparse_score = _calibrate_priority_score(
        item.model_copy(update={"summary": ""}),
        sparse,
    )
    assert 0 <= sparse_score <= 10
    assert 0 <= rich_score <= 10
    assert rich_score > sparse_score
