from datetime import datetime, timezone

from bundle_ozet.config import AppConfig
from bundle_ozet.models import NewsItem
from bundle_ozet.pipeline import (
    filter_new_items,
    keyword_match,
    keyword_match_any,
    sort_newsitems_newest_first,
)


def test_sort_newsitems_newest_first() -> None:
    old = datetime(2020, 1, 1, tzinfo=timezone.utc)
    new = datetime(2026, 1, 1, tzinfo=timezone.utc)
    a = NewsItem(source_name="S", title="eski", link="http://a", published_at=old)
    b = NewsItem(source_name="S", title="yeni", link="http://b", published_at=new)
    c = NewsItem(source_name="S", title="tarihsiz", link="http://c")
    items = [a, c, b]
    sort_newsitems_newest_first(items)
    assert [x.title for x in items] == ["yeni", "eski", "tarihsiz"]


def test_keyword_match_any_subset() -> None:
    item = NewsItem(
        source_name="Test",
        title="Series A funding round announced",
        link="https://example.com/x",
        summary="",
    )
    assert keyword_match_any(item, ["series", "seed"], True) is True
    assert keyword_match_any(item, ["magazine"], True) is False


def test_keyword_match_ai() -> None:
    cfg = AppConfig()
    item = NewsItem(
        source_name="Test",
        title="OpenAI yeni model duyurdu",
        link="https://example.com/x",
        summary="",
    )
    assert keyword_match(item, cfg) is True


def test_keyword_match_handles_punctuation_boundaries() -> None:
    cfg = AppConfig()
    item = NewsItem(
        source_name="Test",
        title="Yeni AI, otomasyon ve analytics araci tanitildi",
        link="https://example.com/z",
        summary="",
    )
    assert keyword_match(item, cfg) is True


def test_filter_new_respects_seen() -> None:
    cfg = AppConfig()
    item = NewsItem(
        source_name="Test",
        title="Startup yatırım turu",
        link="https://example.com/y",
        summary="",
        external_id="e1",
    )
    seen: set[str] = set()

    def is_seen(sid: str) -> bool:
        return sid in seen

    fresh = filter_new_items([item], cfg, is_seen)
    assert len(fresh) == 1
    seen.add(item.stable_id())
    fresh2 = filter_new_items([item], cfg, is_seen)
    assert len(fresh2) == 0
