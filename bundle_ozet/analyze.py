from __future__ import annotations

import json
import os
import re
from pathlib import Path

from openai import OpenAI

from bundle_ozet.config import CategoriesConfig, LlmConfig, TranslationConfig
from bundle_ozet.models import AnalysisResult, NewsItem, ResearchSource


def _normalize_categories(raw: list[str], cfg: CategoriesConfig) -> list[str]:
    max_n = max(0, min(cfg.max_per_item, 10))
    out: list[str] = []
    allowed = cfg.allowed_labels
    allow_set = set(allowed) if allowed else None
    for x in raw:
        if len(out) >= max_n:
            break
        s = str(x).strip()
        if not s:
            continue
        if allow_set is not None:
            if s in allow_set and s not in out:
                out.append(s)
        elif s not in out:
            out.append(s)
    if allow_set is not None and not out and "Diğer" in allow_set:
        return ["Diğer"]
    return out


def _normalize_highlight_bullets(raw: list[str]) -> list[str]:
    out: list[str] = []
    for x in raw[:5]:
        s = str(x).strip()
        if s and s not in out:
            out.append(s[:220])
    return out


def _normalize_investors(raw: list[str]) -> list[str]:
    out: list[str] = []
    for x in raw[:12]:
        s = str(x).strip()
        if s and s not in out:
            out.append(s[:120])
    return out


def _normalize_research_queries(raw: list[str]) -> list[str]:
    out: list[str] = []
    for x in raw[:5]:
        s = str(x).strip()
        if s and s not in out:
            out.append(s)
    return out


def _normalize_research_sources(raw: list[ResearchSource]) -> list[ResearchSource]:
    out: list[ResearchSource] = []
    seen: set[str] = set()
    for src in raw[:8]:
        if not src.url or src.url in seen:
            continue
        seen.add(src.url)
        out.append(
            ResearchSource(
                title=src.title[:180],
                url=src.url[:500],
                snippet=src.snippet[:400],
            )
        )
    return out


def _build_user_content(
    item: NewsItem,
    categories_cfg: CategoriesConfig,
    research_sources: list[ResearchSource] | None = None,
) -> str:
    cat_block = ""
    if categories_cfg.enabled:
        if categories_cfg.allowed_labels:
            labels_json = json.dumps(
                categories_cfg.allowed_labels, ensure_ascii=False
            )
            cat_block = f"""
Kategoriler: Aşağıdaki JSON dizisindeki etiketlerden en fazla {categories_cfg.max_per_item} tanesini seç.
Yalnızca tam bu metinleri kullan (birebir eşleşme).
İzin verilen etiketler: {labels_json}
"""
        else:
            cat_block = f"""
Kategoriler: Haberi en fazla {categories_cfg.max_per_item} kısa Türkçe etiketle sınıflandır
(ör. \"Yapay zeka\", \"Fintech\"). Serbest etiket; kısa ve öz olsun.
"""

    research_block = ""
    if research_sources:
        lines = []
        for idx, src in enumerate(research_sources, start=1):
            lines.append(
                f"{idx}. {src.title}\nURL: {src.url}\nNot: {src.snippet or '(özet yok)'}"
            )
        research_block = "Ek web araştırması:\n" + "\n\n".join(lines) + "\n"

    return f"""Aşağıdaki haberi analiz et ve yalnızca JSON üret.
Tüm metinsel alanları Türkçe yaz.
İngilizce veya başka dil kullanma.
Yalnızca kategori etiketleri izin verilen listedeyse onları aynen kullan.
{cat_block}
Kaynak: {item.source_name}
Başlık: {item.title}
Özet: {item.summary or "(yok)"}
Link: {item.link}
{research_block}

Şema:
{{
  "opportunity_thesis": "string",
  "should_build_verdict": "string",
  "detailed_analysis": "string",
  "why_now": "string",
  "competitors": ["string"],
  "monetization_ideas": ["string"],
  "market_opportunities": ["string"],
  "watch_out": ["string"],
  "distraction_risk": "string",
  "next_actions": ["string"],
  "research_queries": ["string"],
  "auto_research_summary": "string",
  "research_sources": [{{"title": "string", "url": "string", "snippet": "string"}}],
  "priority_score": 0-10,
  "categories": ["string"],
  "primary_company": "string (ana şirket/kurum adı; yoksa boş)",
  "funding_stage_guess": "string (örn. tohum, A turu, büyüme; bilinmiyorsa boş)",
  "funding_amount_text": "string (tutar metni; yoksa boş)",
  "investors_mentioned": ["string"],
  "geography": "string (bölge/ülke; yoksa boş)",
  "signal_type": "string (örn. yatırım turu, ürün lansmanı, M&A, regülasyon, pazar trendi)",
  "highlight_bullets": ["string — kurucunun 10 sn'de okuyacağı 3-5 kritik madde; kısa, fiil ile başlayan veya net özet cümle"]
}}
"""


def _parse_json_response(raw: str) -> dict:
    s = raw.strip()
    if s.startswith("```"):
        parts = s.split("```", 2)
        if len(parts) >= 2:
            s = parts[1]
            if s.lstrip().startswith("json"):
                s = s.lstrip()[4:].lstrip()
    m = re.search(r"\{[\s\S]*\}\s*$", s)
    if m:
        s = m.group(0)
    return json.loads(s)


def _call_openai_json(
    system_prompt: str,
    user: str,
    llm_cfg: LlmConfig,
) -> dict:
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY tanımlı değil")
    kwargs: dict = {"api_key": api_key}
    if llm_cfg.base_url:
        kwargs["base_url"] = llm_cfg.base_url
    client = OpenAI(**kwargs)
    resp = client.chat.completions.create(
        model=llm_cfg.model,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user},
        ],
    )
    raw = (resp.choices[0].message.content or "").strip()
    return _parse_json_response(raw)


def _call_anthropic_json(
    system_prompt: str,
    user: str,
    llm_cfg: LlmConfig,
) -> dict:
    from anthropic import Anthropic

    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        raise RuntimeError("ANTHROPIC_API_KEY tanımlı değil")
    client = Anthropic(api_key=api_key)
    msg = client.messages.create(
        model=llm_cfg.anthropic_model,
        max_tokens=2048,
        system=system_prompt + "\nYanıtın yalnızca geçerli bir JSON nesnesi olsun; markdown kullanma.",
        messages=[{"role": "user", "content": user}],
    )
    text = ""
    for block in msg.content:
        if hasattr(block, "text"):
            text += block.text
    return _parse_json_response(text.strip() or "{}")


def _call_provider_json(
    system_prompt: str,
    user: str,
    llm_cfg: LlmConfig,
) -> dict:
    provider = (llm_cfg.provider or "openai").lower().strip()
    if provider == "anthropic":
        return _call_anthropic_json(system_prompt, user, llm_cfg)
    return _call_openai_json(system_prompt, user, llm_cfg)


def _looks_turkish(text: str) -> bool:
    sample = text.lower()
    if any(ch in sample for ch in "çğıöşü"):
        return True
    common_tr = [
        " ve ",
        " için ",
        " ile ",
        " yeni ",
        " yatırım ",
        " girişim ",
        " şirket ",
        " haber ",
        " teknoloji ",
    ]
    return any(tok in f" {sample} " for tok in common_tr)


def _calibrate_priority_score(item: NewsItem, result: AnalysisResult) -> int:
    base = int(result.priority_score)
    signal_points = 0.0

    # LLM alanları çoğu haberde dolu olabildiği için yalnızca daha somut sinyallere
    # düşük ağırlık ver; aksi halde skorlar 9-10'a yapışıyor.
    if result.signal_type.strip():
        signal_points += 0.2
    if result.funding_stage_guess.strip():
        signal_points += 0.2
    amount_text = result.funding_amount_text.strip()
    if amount_text and re.search(r"\d", amount_text):
        signal_points += 0.35
    inv_n = len(result.investors_mentioned)
    if inv_n >= 2:
        signal_points += 0.35
    elif inv_n == 1:
        signal_points += 0.2
    if result.primary_company.strip():
        signal_points += 0.1

    text_depth = (
        len(result.opportunity_thesis.strip())
        + len(result.why_now.strip())
        + len(result.detailed_analysis.strip())
    )
    if text_depth < 260:
        signal_points -= 0.4

    item_summary_len = len((item.summary or "").strip())
    if item_summary_len < 70:
        signal_points -= 0.35
    elif item_summary_len > 450:
        signal_points += 0.25

    risk = result.distraction_risk.strip().lower()
    if any(x in risk for x in ("yüksek", "high")):
        signal_points -= 0.4

    signal_points = max(-1.2, min(1.2, signal_points))
    adjusted = float(base) + signal_points

    score = int(round(max(0.0, min(10.0, adjusted))))
    return score


def maybe_translate_item_to_turkish(
    item: NewsItem,
    llm_cfg: LlmConfig,
    translation_cfg: TranslationConfig,
    dry_run: bool,
) -> tuple[NewsItem, dict[str, str]]:
    if not translation_cfg.enabled:
        return item, {}
    combined = f"{item.title}\n{item.summary}".strip()
    if not combined or _looks_turkish(combined):
        return item, {}

    if dry_run:
        return (
            item,
            {
                "original_language": "unknown",
                "original_title": item.title,
                "original_summary": item.summary,
            },
        )

    if translation_cfg.quality_mode == "high":
        system = (
            "You are a precise senior news translator. Detect the source language and "
            "translate the given news title and summary into fluent, natural Turkish. "
            "Preserve product names, company names, model names, funding terms, and technical "
            "accuracy. Rewrite awkward literal phrasing into readable Turkish while keeping the "
            "meaning intact. The final title_tr and summary_tr must be Turkish. Output valid JSON only."
        )
    else:
        system = (
            "You are a precise news translator. Detect the source language and translate "
            "the given news title and summary into natural Turkish. The final title_tr and "
            "summary_tr must be Turkish. Output valid JSON only."
        )
    user = f"""Metni Türkçeye çevir.
Başlık: {item.title}
Özet: {item.summary or "(yok)"}
Sonuçtaki title_tr ve summary_tr alanları mutlaka Türkçe olmalı.

Şema:
{{
  "language": "string",
  "title_tr": "string",
  "summary_tr": "string"
}}
"""
    data = _call_provider_json(system, user, llm_cfg)
    title_tr = str(data.get("title_tr") or "").strip() or item.title
    summary_tr = str(data.get("summary_tr") or "").strip()
    language = str(data.get("language") or "unknown").strip()
    translated = item.model_copy(
        update={
            "title": title_tr,
            "summary": summary_tr or item.summary,
        }
    )
    meta = {
        "original_language": language,
        "original_title": item.title,
        "original_summary": item.summary,
    }
    return translated, meta


def load_system_prompt(path: Path) -> str:
    if not path.is_file():
        return "You are a concise startup opportunity analyst. Output valid JSON only."
    return path.read_text(encoding="utf-8").strip()


def combine_system_prompts(base: str, founder_block: str, max_chars: int = 8000) -> str:
    """Kurucu bağlamını system prompt ile birleştirir; boş blokta base aynen döner."""
    block = (founder_block or "").strip()
    if not block:
        return base
    if len(block) > max_chars:
        block = block[:max_chars].rstrip() + "\n…"
    return (
        base
        + "\n\n---\nKURUCU BAĞLAMI (yapılandırma; yukarıdaki genel rolle birleştir):\n"
        + block
    )


def analyze_item(
    item: NewsItem,
    system_prompt: str,
    llm_cfg: LlmConfig,
    dry_run: bool,
    categories_cfg: CategoriesConfig | None = None,
    research_sources: list[ResearchSource] | None = None,
) -> AnalysisResult:
    cc = categories_cfg or CategoriesConfig(enabled=False)
    normalized_sources = _normalize_research_sources(research_sources or [])

    if dry_run:
        cats = (
            ["Yapay zeka", "Girişim / Startup"]
            if cc.enabled
            else []
        )
        if cc.enabled:
            cats = _normalize_categories(cats, cc)
        return AnalysisResult(
            opportunity_thesis="(dry_run) Örnek: Bu haber X pazarında boşluk işaret ediyor.",
            should_build_verdict="(dry_run) Evet, ama yalnızca dar bir niş ve hızlı MVP ile denemeye değer.",
            detailed_analysis="(dry_run) Bu gelişme küçük ekiplerin daha hızlı ürün çıkarabileceği, ancak fark yaratmak için niş kullanıcı problemi seçmesi gereken bir alanı işaret ediyor.",
            why_now="(dry_run) Çünkü teknoloji maliyeti düşüyor ve kullanıcı beklentisi yükseliyor.",
            competitors=["Genel amaçlı AI araçları", "Dikey SaaS oyuncuları"],
            monetization_ideas=["Aylık abonelik", "Kullanım bazlı fiyatlama"],
            market_opportunities=["Mikro-SaaS", "İş akışı otomasyonu"],
            watch_out=["Kaynak tek taraflı olabilir."],
            distraction_risk="düşük",
            next_actions=["İlgili ürünü 30 dk araştır"],
            research_queries=["örnek pazar araştırması", item.title],
            auto_research_summary="(dry_run) Otomatik araştırma örnek kaynaklar üzerinden benzer ürünleri ve pazar sinyallerini toparladı.",
            research_sources=normalized_sources,
            priority_score=6,
            categories=cats,
            primary_company="(dry_run) Örnek A.Ş.",
            funding_stage_guess="Seri A",
            funding_amount_text="25 M$",
            investors_mentioned=["Örnek VC"],
            geography="ABD",
            signal_type="yatırım turu",
            highlight_bullets=[
                "(dry_run) Bu tur, B2B otomasyon pazarında erken sinyal.",
                "(dry_run) MVP ile 2 haftada test edilebilir niş.",
                "(dry_run) Büyük oyunculara doğrudan rakip olmaktan kaçının.",
            ],
        )

    user = _build_user_content(item, cc, normalized_sources)
    data = _call_provider_json(system_prompt, user, llm_cfg)

    result = AnalysisResult.model_validate(data)
    updates = {
        "research_queries": _normalize_research_queries(result.research_queries),
        "research_sources": normalized_sources or _normalize_research_sources(result.research_sources),
        "primary_company": str(result.primary_company or "").strip()[:200],
        "funding_stage_guess": str(result.funding_stage_guess or "").strip()[:120],
        "funding_amount_text": str(result.funding_amount_text or "").strip()[:120],
        "investors_mentioned": _normalize_investors(result.investors_mentioned),
        "geography": str(result.geography or "").strip()[:120],
        "signal_type": str(result.signal_type or "").strip()[:120],
        "highlight_bullets": _normalize_highlight_bullets(result.highlight_bullets),
        "priority_score": _calibrate_priority_score(item, result),
    }
    if not cc.enabled:
        updates["categories"] = []
    else:
        updates["categories"] = _normalize_categories(result.categories, cc)
    return result.model_copy(
        update=updates
    )
