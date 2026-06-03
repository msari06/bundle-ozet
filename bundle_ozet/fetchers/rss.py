from __future__ import annotations

import asyncio
import logging
from datetime import datetime

import feedparser
import httpx

from bundle_ozet.config import AppConfig, RssSourceConfig
from bundle_ozet.models import NewsItem

log = logging.getLogger("bundle_ozet.rss")


def _rss_get_headers(cfg: AppConfig) -> dict[str, str]:
    return {
        "User-Agent": (cfg.rss.feed_user_agent or "").strip() or cfg.user_agent,
        "Accept": (
            "application/rss+xml, application/atom+xml, application/xml, "
            "text/xml;q=0.9, */*;q=0.5"
        ),
        "Accept-Language": "en-US,en;q=0.9,tr;q=0.8",
    }


def _published(entry: dict) -> datetime | None:
    t = entry.get("published_parsed") or entry.get("updated_parsed")
    if not t:
        return None
    try:
        return datetime(*t[:6])
    except (TypeError, ValueError):
        return None


def fetch_rss_feed(
    client: httpx.Client,
    source: RssSourceConfig,
    cfg: AppConfig,
) -> list[NewsItem]:
    r = client.get(source.url, headers=_rss_get_headers(cfg))
    r.raise_for_status()
    parsed = feedparser.parse(r.content)
    out: list[NewsItem] = []
    for entry in parsed.entries:
        title = (entry.get("title") or "").strip()
        link = (entry.get("link") or "").strip()
        if not title or not link:
            continue
        summary = (entry.get("summary") or entry.get("description") or "").strip()
        eid = str(entry.get("id") or link)
        out.append(
            NewsItem(
                source_name=source.name,
                title=title,
                link=link,
                summary=summary[:4000],
                published_at=_published(entry),
                external_id=eid,
            )
        )
    return out


async def fetch_rss_feed_async(
    client: httpx.AsyncClient,
    source: RssSourceConfig,
    cfg: AppConfig,
) -> list[NewsItem]:
    r = await client.get(source.url, headers=_rss_get_headers(cfg))
    r.raise_for_status()
    parsed = feedparser.parse(r.content)
    out: list[NewsItem] = []
    for entry in parsed.entries:
        title = (entry.get("title") or "").strip()
        link = (entry.get("link") or "").strip()
        if not title or not link:
            continue
        summary = (entry.get("summary") or entry.get("description") or "").strip()
        eid = str(entry.get("id") or link)
        out.append(
            NewsItem(
                source_name=source.name,
                title=title,
                link=link,
                summary=summary[:4000],
                published_at=_published(entry),
                external_id=eid,
            )
        )
    return out


async def fetch_all_rss_async(
    client: httpx.AsyncClient,
    cfg: AppConfig,
) -> list[NewsItem]:
    if not cfg.rss.sources:
        return []
    parts = await asyncio.gather(
        *[fetch_rss_feed_async(client, src, cfg) for src in cfg.rss.sources],
        return_exceptions=True,
    )
    out: list[NewsItem] = []
    for src, res in zip(cfg.rss.sources, parts, strict=True):
        if isinstance(res, Exception):
            log.warning("RSS kaynağı atlandı (%s): %s", src.name, res)
            continue
        out.extend(res)
    return out
