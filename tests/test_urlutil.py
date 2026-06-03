from bundle_ozet.models import NewsItem
from bundle_ozet.urlutil import canonicalize_news_url


def test_canonicalize_strips_utm() -> None:
    u = "https://example.com/a/b?utm_source=x&utm_campaign=y&id=1"
    assert "utm_" not in canonicalize_news_url(u)
    assert canonicalize_news_url(u).endswith("id=1") or "id=1" in canonicalize_news_url(u)


def test_stable_id_uses_canonical_link_without_external_id() -> None:
    item = NewsItem(
        source_name="TC",
        title="T",
        link="https://x.com/y?utm_medium=social",
        external_id="",
    )
    item2 = NewsItem(
        source_name="TC",
        title="T",
        link="https://x.com/y?utm_source=other",
        external_id="",
    )
    assert item.stable_id() == item2.stable_id()
