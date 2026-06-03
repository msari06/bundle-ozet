import json
from pathlib import Path

import pytest

from bundle_ozet.config import AppConfig
from bundle_ozet.fetchers.bundle import parse_bundle_feed_json

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "bundle_get_feed_bilim_sample.json"


def test_parse_bundle_feed_fixture() -> None:
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
    cfg = AppConfig()
    items = parse_bundle_feed_json(payload, "/bilim", cfg)
    assert len(items) >= 1
    first = items[0]
    assert first.title
    assert first.link.startswith("http")
    assert first.external_id
    assert first.stable_id().startswith("bundle:")


def test_stable_id_dedup_across_pages() -> None:
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
    cfg = AppConfig()
    a = parse_bundle_feed_json(payload, "/bilim", cfg)
    b = parse_bundle_feed_json(payload, "/gundem", cfg)
    if a and b:
        assert a[0].stable_id() == b[0].stable_id()
