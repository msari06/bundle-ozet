from bundle_ozet.config import AppConfig
from bundle_ozet.fetchers.rss import _rss_get_headers


def test_rss_headers_include_feed_ua_and_accept() -> None:
    cfg = AppConfig()
    h = _rss_get_headers(cfg)
    assert "User-Agent" in h
    assert len(h["User-Agent"]) > 20
    assert "rss+xml" in h["Accept"] or "atom+xml" in h["Accept"]
    assert "Accept-Language" in h
