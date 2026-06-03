from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Any

import httpx

from bundle_ozet.config import AppConfig, BundlePagesConfig
from bundle_ozet.models import NewsItem

BUNDLE_BASE = "https://www.bundle.app"


def _parse_date(raw: str | None) -> datetime | None:
    if not raw or not isinstance(raw, str):
        return None
    s = raw.strip()
    # API bazen "2026-03-28T11:56:00 1 saat" gibi göreli metin ekliyor
    if " " in s and "T" in s.split()[0]:
        s = s.split()[0]
    try:
        if s.endswith("Z"):
            s = s[:-1] + "+00:00"
        return datetime.fromisoformat(s)
    except ValueError:
        pass
    try:
        from email.utils import parsedate_to_datetime

        return parsedate_to_datetime(raw.strip())
    except (TypeError, ValueError):
        return None


def _feed_item_to_news(raw: dict[str, Any], page: str, cfg: AppConfig) -> NewsItem | None:
    title = (raw.get("title") or "").strip()
    link = (raw.get("link") or "").strip()
    if not title or not link:
        return None
    rid = str(raw.get("rssDataId") or link)
    pub = raw.get("pubDate") or raw.get("pubdate")
    pub_dt = _parse_date(pub) if isinstance(pub, str) else None
    channel = (raw.get("channelName") or raw.get("channel_name") or "").strip()
    summary_parts: list[str] = []
    tr = raw.get("translation")
    if isinstance(tr, dict) and tr.get("status") and isinstance(tr.get("text"), str):
        summary_parts.append(tr["text"])
    source = f"Bundle:{page.strip('/') or 'feed'}"
    if channel:
        source = f"{source}:{channel}"
    return NewsItem(
        source_name=source,
        title=title,
        link=link,
        summary="\n".join(summary_parts),
        published_at=pub_dt,
        external_id=rid,
    )


def parse_bundle_feed_json(
    payload: Any,
    page: str,
    cfg: AppConfig,
) -> list[NewsItem]:
    """get-feed yanıtını NewsItem listesine çevir."""
    items: list[NewsItem] = []
    if isinstance(payload, dict):
        payload = payload.get("items") or payload.get("data") or payload.get("feed")
    if not isinstance(payload, list):
        return items
    for row in payload:
        if not isinstance(row, dict):
            continue
        n = _feed_item_to_news(row, page, cfg)
        if n:
            items.append(n)
    return items


def fetch_bundle_feed(
    client: httpx.Client,
    cfg: AppConfig,
    bundle_cfg: BundlePagesConfig | None = None,
) -> list[NewsItem]:
    bc = bundle_cfg or cfg.bundle
    out: list[NewsItem] = []
    for page in bc.pages:
        page_path = page if page.startswith("/") else f"/{page}"
        url = f"{BUNDLE_BASE}/api/main/get-feed"
        params = {"locale": bc.locale, "page": page_path}
        r = client.get(url, params=params)
        r.raise_for_status()
        payload = r.json()
        out.extend(parse_bundle_feed_json(payload, page_path, cfg))
    return out


async def fetch_bundle_feed_async(
    client: httpx.AsyncClient,
    cfg: AppConfig,
    bundle_cfg: BundlePagesConfig | None = None,
) -> list[NewsItem]:
    bc = bundle_cfg or cfg.bundle

    async def one_page(page: str) -> list[NewsItem]:
        page_path = page if page.startswith("/") else f"/{page}"
        url = f"{BUNDLE_BASE}/api/main/get-feed"
        params = {"locale": bc.locale, "page": page_path}
        r = await client.get(url, params=params)
        r.raise_for_status()
        return parse_bundle_feed_json(r.json(), page_path, cfg)

    parts = await asyncio.gather(
        *[one_page(p) for p in bc.pages],
        return_exceptions=True,
    )
    out: list[NewsItem] = []
    for res in parts:
        if isinstance(res, Exception):
            raise res
        out.extend(res)
    return out
