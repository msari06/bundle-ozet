from bundle_ozet.analyze import _looks_turkish, maybe_translate_item_to_turkish
from bundle_ozet.config import LlmConfig, TranslationConfig
from bundle_ozet.models import NewsItem


def test_looks_turkish_detects_basic_text() -> None:
    assert _looks_turkish("Yeni yatırım turu ve yapay zeka haberi") is True
    assert _looks_turkish("Startup raises Series A for AI automation") is False


def test_maybe_translate_dry_run_keeps_original_but_marks_meta() -> None:
    item = NewsItem(
        source_name="TechCrunch",
        title="Startup raises Series A for AI automation",
        link="https://example.com/a",
        summary="The company plans to expand globally.",
    )
    translated, meta = maybe_translate_item_to_turkish(
        item,
        LlmConfig(),
        TranslationConfig(enabled=True, quality_mode="high"),
        dry_run=True,
    )
    assert translated.title == item.title
    assert meta["original_title"] == item.title
    assert meta["original_language"] == "unknown"


def test_maybe_translate_skips_when_disabled() -> None:
    item = NewsItem(
        source_name="TechCrunch",
        title="Startup raises Series A for AI automation",
        link="https://example.com/a",
        summary="The company plans to expand globally.",
    )
    translated, meta = maybe_translate_item_to_turkish(
        item,
        LlmConfig(),
        TranslationConfig(enabled=False),
        dry_run=True,
    )
    assert translated.title == item.title
    assert meta == {}
