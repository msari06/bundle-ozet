from __future__ import annotations

from collections.abc import Callable
import re

from bundle_ozet.config import AppConfig
from bundle_ozet.models import NewsItem


def sort_newsitems_newest_first(items: list[NewsItem]) -> None:
    """Yayın zamanı bilinen haberleri önce işle (anlık sinyal için; tarihsizler sonda)."""

    def pub_ts(x: NewsItem) -> float:
        try:
            if x.published_at:
                return x.published_at.timestamp()
        except (OSError, OverflowError, ValueError):
            pass
        return 0.0

    items.sort(key=pub_ts, reverse=True)


def text_for_match(item: NewsItem) -> str:
    parts = [item.title, item.summary, item.source_name]
    return "\n".join(p for p in parts if p)


def keyword_match_any(item: NewsItem, keywords: list[str], case_insensitive: bool) -> bool:
    """Verilen kelime listesinden herhangi biri başlık/özet/kaynakta eşleşirse True."""
    hay = text_for_match(item)
    if case_insensitive:
        hay = hay.lower()
    for kw in keywords:
        k = kw.lower() if case_insensitive else kw
        if not k:
            continue
        if any(ch.isalnum() for ch in k):
            pattern = rf"(?<!\w){re.escape(k)}(?!\w)"
            if re.search(pattern, hay):
                return True
        if k in hay:
            return True
    return False


def keyword_match(item: NewsItem, cfg: AppConfig) -> bool:
    hay = text_for_match(item)
    if cfg.keyword_case_insensitive:
        hay = hay.lower()
    return keyword_match_any(item, cfg.keywords, cfg.keyword_case_insensitive)


def pre_llm_filter_pass(item: NewsItem, cfg: AppConfig) -> bool:
    """LLM öncesi: çok kısa başlık veya hariç tutulan kalıplar."""
    p = cfg.pre_llm
    if not p.enabled:
        return True
    title = item.title.strip()
    if len(title) < p.min_title_length:
        return False
    t = title.lower() if cfg.keyword_case_insensitive else title
    for ex in p.exclude_title_substrings:
        needle = ex.lower() if cfg.keyword_case_insensitive else ex
        if needle in t:
            return False
    return True


def filter_new_items(
    items: list[NewsItem],
    cfg: AppConfig,
    is_seen: Callable[[str], bool],
) -> list[NewsItem]:
    """Anahtar kelime + daha önce işlenmemiş öğeler."""
    out: list[NewsItem] = []
    seen_batch: set[str] = set()
    for item in items:
        if not keyword_match(item, cfg):
            continue
        sid = item.stable_id()
        if sid in seen_batch:
            continue
        seen_batch.add(sid)
        if is_seen(sid):
            continue
        out.append(item)
    return out
