from __future__ import annotations

import logging

import httpx

from bundle_ozet.models import NewsItem

log = logging.getLogger("bundle_ozet.article_fetch")


async def enrich_article_summary(
    client: httpx.AsyncClient,
    item: NewsItem,
    max_chars: int,
    timeout: float,
) -> NewsItem:
    """Haber URL'sinden gövde metni çıkarıp özete ekler (trafilatura)."""
    try:
        import trafilatura

        r = await client.get(item.link, timeout=timeout)
        r.raise_for_status()
        extracted = trafilatura.extract(
            r.text,
            include_comments=False,
            include_tables=False,
        )
        if not extracted:
            return item
        chunk = extracted.strip()[:max_chars]
        base = (item.summary or "").strip()
        if base:
            combined = f"{base}\n\n---\n{chunk}"[:max_chars]
        else:
            combined = chunk[:max_chars]
        return item.model_copy(update={"summary": combined})
    except Exception:
        log.debug("Gövde çekilemedi: %s", item.link[:80], exc_info=True)
        return item
