"""Girişim Fabrikası: dönemsel haberlerden 2 aşamalı fırsat üretimi."""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING, Any

from bundle_ozet.analyze import _call_provider_json

if TYPE_CHECKING:
    from bundle_ozet.config import AppConfig
    from bundle_ozet.store import AlertRow, SeenStore


def _window_days(period: str) -> int:
    p = (period or "").strip().lower()
    if p == "daily":
        return 1
    if p == "monthly":
        return 30
    return 7


def _max_rows_for_period(cfg: "AppConfig", period: str) -> int:
    p = (period or "").strip().lower()
    sf = cfg.startup_factory
    if p == "daily":
        return max(20, min(sf.max_alerts_daily, 500))
    if p == "monthly":
        return max(40, min(sf.max_alerts_monthly, 1200))
    return max(30, min(sf.max_alerts_weekly, 800))


def _row_date(row: "AlertRow") -> date:
    return datetime.fromtimestamp(row.created_at).date()


def _collect_period_rows(store: "SeenStore", cfg: "AppConfig", period: str) -> list["AlertRow"]:
    rows = store.list_alerts(limit=2000)
    days = _window_days(period)
    start = date.today() - timedelta(days=days - 1)
    filtered = [r for r in rows if _row_date(r) >= start]
    cap = _max_rows_for_period(cfg, period)
    return filtered[:cap]


def _categories_summary(rows: list["AlertRow"]) -> list[dict[str, Any]]:
    counts: dict[str, int] = {}
    for r in rows:
        cats = r.analysis_dict().get("categories") or []
        for c in cats:
            if isinstance(c, str):
                t = c.strip()
                if t:
                    counts[t] = counts.get(t, 0) + 1
    top = sorted(counts.items(), key=lambda x: (-x[1], x[0]))[:12]
    total = max(1, len(rows))
    return [
        {"category": label, "count": cnt, "share_pct": round((cnt / total) * 100, 1)}
        for label, cnt in top
    ]


def _rows_context(rows: list["AlertRow"], limit: int = 60) -> str:
    lines: list[str] = []
    for r in rows[:limit]:
        ad = r.analysis_dict()
        cats = ", ".join(str(c) for c in (ad.get("categories") or []) if c)[:120]
        lines.append(
            f"- [skor {r.priority_score}] {r.title[:120]} | kategori: {cats or '-'} | "
            f"sinyal: {str(ad.get('signal_type') or '')[:90]} | tez: {str(ad.get('opportunity_thesis') or '')[:180]}"
        )
    return "\n".join(lines)


def _normalize_opportunities(raw: Any) -> list[dict[str, str]]:
    if not isinstance(raw, list):
        return []
    out: list[dict[str, str]] = []
    for item in raw[:8]:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "").strip()[:160]
        problem = str(item.get("problem") or "").strip()[:260]
        solution = str(item.get("solution") or "").strip()[:260]
        target = str(item.get("target_customer") or "").strip()[:180]
        if not title:
            continue
        out.append(
            {
                "title": title,
                "problem": problem,
                "solution": solution,
                "target_customer": target,
            }
        )
    return out


def generate_startup_factory_report(store: "SeenStore", cfg: "AppConfig", period: str) -> dict[str, Any]:
    if not cfg.startup_factory.enabled:
        raise RuntimeError("Girişim Fabrikası yapılandırmada kapalı.")

    rows = _collect_period_rows(store, cfg, period)
    cats = _categories_summary(rows)
    if not rows:
        return {
            "period": period,
            "rows_used": 0,
            "categories": [],
            "opportunities": [],
            "analysis": "Seçilen dönemde analiz edilecek kayıt bulunamadı.",
        }

    if cfg.dry_run_llm:
        return {
            "period": period,
            "rows_used": len(rows),
            "categories": cats,
            "opportunities": [
                {
                    "title": "(dry_run) Dikey AI onboarding copilotu",
                    "problem": "KOBİ'lerde onboarding süreci tutarsız ve manueldir.",
                    "solution": "Sektöre özel AI görev akışları ve hazır playbook sunar.",
                    "target_customer": "20-200 çalışanlı SaaS ekipleri",
                }
            ],
            "analysis": "(dry_run) Önerilen fırsatlar B2B workflow verimliliğine odaklı. Dağıtım kanalı olarak partner ekosistemi ve PLG birlikte kullanılabilir; ticari potansiyel orta-yüksek.",
        }

    period_map = {"daily": "günlük", "weekly": "haftalık", "monthly": "aylık"}
    period_tr = period_map.get((period or "").strip().lower(), "haftalık")
    categories_json = json.dumps(cats, ensure_ascii=False)
    context = _rows_context(rows)

    system_1 = (
        "Sen deneyimli bir venture studio stratejistisin. Verilen haber kategorisi yoğunluklarına ve "
        "örnek sinyallere dayanarak uygulanabilir yeni startup fırsatları üret. Yalnızca geçerli JSON nesnesi dön."
    )
    user_1 = f"""Dönem: {period_tr}
Top kategori yoğunluğu (count ve share_pct):
{categories_json}

Örnek haber sinyalleri:
{context}

Görev:
- Önce kategori desenlerini ve sinyal kümelerini özetle.
- Bu desenlere uygun 4-6 yeni girişim fırsatı üret.
- Fırsatlar gerçekçi, niş, uygulanabilir ve ticari olmalı.

JSON şeması:
{{
  "category_insights": ["string"],
  "opportunities": [
    {{
      "title": "string",
      "problem": "string",
      "solution": "string",
      "target_customer": "string"
    }}
  ]
}}
"""
    phase1 = _call_provider_json(system_1, user_1, cfg.llm)
    opportunities = _normalize_opportunities(phase1.get("opportunities"))
    if not opportunities:
        raise RuntimeError("LLM aşama-1 fırsat üretimi boş döndü.")

    opp_json = json.dumps(opportunities, ensure_ascii=False)
    system_2 = (
        "Sen erken aşama yatırım ve ürün stratejisi analistisin. Verilen startup fırsatlarını pazar, "
        "ticari model, büyüme ve risk boyutlarında analiz et. Türkçe, net, aksiyon odaklı yaz."
    )
    user_2 = f"""Dönem: {period_tr}
Kategori yoğunluğu: {categories_json}

Aşama-1 fırsat çıktısı:
{opp_json}

Görev:
- Önce genel pazar resmi (2-3 paragraf)
- Sonra fırsat bazında ticari potansiyel, rekabet riski, GTM önerisi, ilk 90 gün aksiyonu
- Sonunda en uygulanabilir 2 fırsatı nedenleriyle seç

Biçim:
- Markdown metin üret (başlıklar ve kısa maddeler kullanabilirsin).
- Finansal iddiaları temkinli ifade et.
"""
    analysis = _call_provider_json(
        "Yanıtını JSON olarak ver: {\"analysis_markdown\": \"string\"}",
        user_2,
        cfg.llm,
    )
    analysis_text = str(analysis.get("analysis_markdown") or "").strip()
    if not analysis_text:
        raise RuntimeError("LLM aşama-2 analiz metni boş döndü.")

    return {
        "period": period,
        "rows_used": len(rows),
        "categories": cats,
        "opportunities": opportunities,
        "analysis": analysis_text,
    }
