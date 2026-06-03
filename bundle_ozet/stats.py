"""Pano için toplu istatistikler (grafik verisi)."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from typing import Any

from bundle_ozet.store import AlertRow, SeenStore

_AI_CAT_MARKERS = ("yapay zeka", "ai", "artificial intelligence")


def _normalize_bucket_label(s: str, kind: str) -> str:
    t = (s or "").strip()
    if not t:
        return ""
    low = t.lower().replace("ı", "i")
    if kind == "stage":
        rules = [
            (("pre-seed", "preseed"), "Pre-seed"),
            (("tohum", "seed round"), "Tohum / Seed"),
            (("seed",), "Seed"),
            (("seri a", "series a", "a turu", "a round"), "Seri A"),
            (("seri b", "series b", "b turu"), "Seri B"),
            (("seri c", "series c", "c turu"), "Seri C"),
            (("growth", "büyüme", "late stage"), "Growth"),
            (("ipo", "halka arz"), "IPO"),
        ]
        for keys, label in rules:
            if any(k in low for k in keys):
                return label
    if kind == "signal":
        rules = [
            (("yatırım", "yatirim", "funding", "investment", "tur"), "Yatırım / tur"),
            (("m&a", "acquisition", "satın al", "birleşme"), "M&A"),
            (("ürün", "product", "launch", "lansman"), "Ürün / lansman"),
            (("regülasyon", "regulation", "policy", "yasa"), "Regülasyon"),
            (("trend", "pazar", "market"), "Pazar / trend"),
        ]
        for keys, label in rules:
            if any(k in low for k in keys):
                return label
    return t[:80]


def _tokenize_names(raw: Any, max_len: int = 80) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, str):
        parts = re.split(r"[,;/]| ve | and ", raw)
        return [p.strip()[:max_len] for p in parts if p.strip()]
    if isinstance(raw, list):
        out: list[str] = []
        for x in raw:
            if isinstance(x, str) and x.strip():
                out.append(x.strip()[:max_len])
        return out
    return []


def _week_start(d: date) -> date:
    return d - timedelta(days=d.weekday())


def build_dashboard_stats(store: SeenStore, max_rows: int = 5000) -> dict[str, Any]:
    cap = max(100, min(max_rows, 20_000))
    rows = store.list_alerts(limit=cap)
    n = len(rows)

    daily: dict[date, dict[str, Any]] = defaultdict(
        lambda: {"count": 0, "priority_sum": 0, "bundle": 0, "global": 0}
    )
    priority_hist = Counter({i: 0 for i in range(11)})
    cat_counter: Counter[str] = Counter()
    source_counter: Counter[str] = Counter()
    signal_counter: Counter[str] = Counter()
    stage_counter: Counter[str] = Counter()
    geo_counter: Counter[str] = Counter()
    company_counter: Counter[str] = Counter()
    investor_counter: Counter[str] = Counter()

    pri_with_ai: list[int] = []
    pri_without_ai: list[int] = []

    for r in rows:
        d = datetime.fromtimestamp(r.created_at).date()
        bucket = daily[d]
        bucket["count"] += 1
        bucket["priority_sum"] += r.priority_score
        if r.source_name.startswith("Bundle:"):
            bucket["bundle"] += 1
        else:
            bucket["global"] += 1

        sc = min(10, max(0, r.priority_score))
        priority_hist[sc] += 1

        source_counter[r.source_name or "—"] += 1

        ad = r.analysis_dict()
        cats = ad.get("categories") or []
        if isinstance(cats, list):
            for c in cats:
                if isinstance(c, str) and c.strip():
                    cat_counter[c.strip()] += 1

        st = str(ad.get("signal_type") or "").strip()
        if st:
            nk = _normalize_bucket_label(st, "signal")
            signal_counter[nk or st] += 1

        fs = str(ad.get("funding_stage_guess") or "").strip()
        if fs:
            nk = _normalize_bucket_label(fs, "stage")
            stage_counter[nk or fs] += 1

        geo = str(ad.get("geography") or "").strip()
        if geo:
            geo_counter[geo[:60]] += 1

        co = str(ad.get("primary_company") or "").strip()
        if co:
            company_counter[co[:120]] += 1

        for inv in _tokenize_names(ad.get("investors_mentioned")):
            investor_counter[inv] += 1

        cat_blob = " ".join(str(c) for c in cats if isinstance(c, str)).lower()
        has_ai = any(m in cat_blob for m in _AI_CAT_MARKERS)
        if has_ai:
            pri_with_ai.append(r.priority_score)
        else:
            pri_without_ai.append(r.priority_score)

    # Günlük seri (eskiden yeniye)
    sorted_days = sorted(daily.keys())
    time_series_daily = []
    for d in sorted_days:
        b = daily[d]
        c = b["count"]
        time_series_daily.append(
            {
                "date": d.isoformat(),
                "count": c,
                "avg_priority": round(b["priority_sum"] / c, 2) if c else 0.0,
                "bundle_count": b["bundle"],
                "global_count": b["global"],
            }
        )

    weekly: dict[date, int] = defaultdict(int)
    for d, b in daily.items():
        weekly[_week_start(d)] += b["count"]
    time_series_weekly = [
        {"week_start": ws.isoformat(), "count": cnt}
        for ws, cnt in sorted(weekly.items(), key=lambda x: x[0])
    ]

    priority_histogram = [{"score": s, "count": priority_hist[s]} for s in range(11)]

    def top_items(counter: Counter[str], limit: int = 12) -> list[dict[str, Any]]:
        return [{"label": k, "count": v} for k, v in counter.most_common(limit)]

    def avg(lst: list[int]) -> float | None:
        if not lst:
            return None
        return round(sum(lst) / len(lst), 2)

    correlation = {
        "avg_priority_with_ai_category": avg(pri_with_ai),
        "avg_priority_without_ai_category": avg(pri_without_ai),
        "count_with_ai_tag": len(pri_with_ai),
        "count_without_ai_tag": len(pri_without_ai),
        "note": (
            "Kategori metninde 'Yapay zeka' / 'AI' geçen haberler ile geçmeyenlerin "
            "ortalama öncelik skoru (etiket çoklamasına dikkat)."
        ),
    }

    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "scan": {"rows_used": n, "limit": cap},
        "time_series_daily": time_series_daily,
        "time_series_weekly": time_series_weekly,
        "priority_histogram": priority_histogram,
        "categories": top_items(cat_counter, 15),
        "categories_note": (
            "Her haber birden fazla kategori taşıyabilir; sayılar etiket tekrarıdır "
            "(haber sayısı değil)."
        ),
        "sources": top_items(source_counter, 12),
        "signal_types": top_items(signal_counter, 12),
        "funding_stages": top_items(stage_counter, 12),
        "geographies": top_items(geo_counter, 12),
        "top_companies": top_items(company_counter, 15),
        "top_investors": top_items(investor_counter, 15),
        "bundle_vs_global_totals": {
            "bundle": sum(1 for r in rows if r.source_name.startswith("Bundle:")),
            "global": sum(1 for r in rows if not r.source_name.startswith("Bundle:")),
        },
        "correlation_hint": correlation,
    }
