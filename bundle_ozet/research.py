from __future__ import annotations

import html
import re
from urllib.parse import parse_qs, urlparse

import httpx

from bundle_ozet.config import ResearchConfig
from bundle_ozet.models import NewsItem, ResearchSource


def _strip_tags(text: str) -> str:
    return re.sub(r"<[^>]+>", " ", text)


def _clean_text(text: str) -> str:
    value = html.unescape(_strip_tags(text))
    value = re.sub(r"\s+", " ", value).strip()
    return value


def _decode_ddg_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.netloc.endswith("duckduckgo.com") and parsed.path.startswith("/l/"):
        uddg = parse_qs(parsed.query).get("uddg")
        if uddg and uddg[0]:
            return html.unescape(uddg[0])
    return url


def _build_research_query(item: NewsItem, cfg: ResearchConfig) -> str:
    parts: list[str] = [item.title.strip()]
    summary = (item.summary or "").strip()
    if summary:
        parts.append(summary)
    base = " ".join(parts)
    base = re.sub(r"\s+", " ", base).strip()
    suffix = (cfg.append_to_query or "").strip()
    max_len = cfg.query_max_chars
    fallback = item.title.strip()

    if max_len <= 0:
        q = f"{base} {suffix}".strip() if suffix else base
        return q or fallback

    if suffix:
        if len(suffix) >= max_len:
            return suffix[:max_len].rstrip()
        room = max_len - len(suffix) - 1
        if room < 1:
            return suffix[:max_len].rstrip()
        truncated = base[:room].rstrip()
        q = f"{truncated} {suffix}".strip()
        return q or fallback

    if len(base) > max_len:
        return base[:max_len].rstrip()
    return base or fallback


def _parse_duckduckgo_html(raw_html: str, max_results: int, max_snippet_chars: int) -> list[ResearchSource]:
    results: list[ResearchSource] = []
    seen: set[str] = set()
    pattern = re.compile(
        r'<a[^>]+class="[^"]*result__a[^"]*"[^>]+href="([^"]+)"[^>]*>(.*?)</a>(.*?)(?=<a[^>]+class="[^"]*result__a|$)',
        re.S,
    )
    for href, title_html, tail in pattern.findall(raw_html):
        url = _decode_ddg_url(html.unescape(href))
        if not url or url in seen:
            continue
        snippet_match = re.search(
            r'class="[^"]*(?:result__snippet|result-snippet)[^"]*"[^>]*>(.*?)</',
            tail,
            re.S,
        )
        snippet = _clean_text(snippet_match.group(1) if snippet_match else "")[:max_snippet_chars]
        title = _clean_text(title_html)
        if not title:
            continue
        seen.add(url)
        results.append(ResearchSource(title=title, url=url, snippet=snippet))
        if len(results) >= max_results:
            break
    return results


async def gather_research_context(
    client: httpx.AsyncClient,
    item: NewsItem,
    cfg: ResearchConfig,
) -> list[ResearchSource]:
    if not cfg.enabled:
        return []
    query = _build_research_query(item, cfg)
    params: dict[str, str] = {"q": query}
    kl = (cfg.duckduckgo_kl or "").strip()
    if kl:
        params["kl"] = kl
    resp = await client.get(
        "https://html.duckduckgo.com/html/",
        params=params,
        timeout=cfg.timeout_seconds,
        headers={"Referer": "https://duckduckgo.com/"},
    )
    resp.raise_for_status()
    return _parse_duckduckgo_html(
        resp.text,
        max_results=cfg.max_results,
        max_snippet_chars=cfg.max_snippet_chars,
    )
