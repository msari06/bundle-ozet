"""Dashboard için tek seferlik yönetici özeti (LLM)."""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from bundle_ozet.config import AppConfig
    from bundle_ozet.store import SeenStore


def build_summary_context(store: "SeenStore", max_items: int) -> str:
    rows = store.list_alerts(limit=max(5, min(max_items, 80)))
    lines: list[str] = []
    for r in rows:
        ad = r.analysis_dict()
        cats = ", ".join(str(c) for c in (ad.get("categories") or []) if c)[:120]
        thesis = str(ad.get("opportunity_thesis") or "")[:220].replace("\n", " ")
        lines.append(
            f"- [skor {r.priority_score}] {r.title[:100]} | "
            f"kategori: {cats} | sinyal: {ad.get('signal_type', '')} | "
            f"şirket: {ad.get('primary_company', '')} | özet: {thesis}"
        )
    return "\n".join(lines)


def generate_executive_summary(store: "SeenStore", cfg: "AppConfig") -> str:
    from anthropic import Anthropic
    from openai import OpenAI

    if cfg.dry_run_llm:
        return (
            "(dry_run) Örnek yönetici özeti: Son kayıtlar yapay zeka ve yatırım "
            "temalarında yoğunlaşıyor; yüksek skorlu öğelerde B2B SaaS sinyalleri öne çıkıyor."
        )

    ctx = build_summary_context(store, cfg.dashboard.summary_max_alerts)
    system = (
        "Sen bir startup istihbarat analistisin. Aşağıdaki son haber/analiz satırlarına "
        "dayanarak kurucu için kısa bir yönetici özeti yaz: 5-8 madde madde, Türkçe, "
        "tekrar ve gürültüyü birleştir, risk ve fırsatları ayır. Yatırım tavsiyesi verme."
    )
    user = f"Son kayıtlar (yeniden eskiye yakın):\n{ctx}"

    provider = (cfg.llm.provider or "openai").lower().strip()
    if provider == "anthropic":
        key = (os.environ.get("ANTHROPIC_API_KEY") or "").strip()
        if not key:
            raise RuntimeError("ANTHROPIC_API_KEY tanımlı değil")
        client = Anthropic(api_key=key)
        msg = client.messages.create(
            model=cfg.llm.anthropic_model,
            max_tokens=1200,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        text = ""
        for block in msg.content:
            if hasattr(block, "text"):
                text += block.text
        return (text or "").strip() or "(Boş yanıt)"

    key = (os.environ.get("OPENAI_API_KEY") or "").strip()
    if not key:
        raise RuntimeError("OPENAI_API_KEY tanımlı değil")
    kwargs: dict = {"api_key": key}
    if cfg.llm.base_url:
        kwargs["base_url"] = cfg.llm.base_url
    client = OpenAI(**kwargs)
    resp = client.chat.completions.create(
        model=cfg.llm.model,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    )
    raw = (resp.choices[0].message.content or "").strip()
    return raw or "(Boş yanıt)"
