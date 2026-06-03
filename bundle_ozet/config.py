from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field


def _default_keywords() -> list[str]:
    return [
        "yapay zeka",
        "yapayzeka",
        "ai",
        "artificial intelligence",
        "llm",
        "agent",
        "agents",
        "automation",
        "otomasyon",
        "chatgpt",
        "openai",
        "claude",
        "gemini",
        "copilot",
        "girişim",
        "girisim",
        "startup",
        "founder",
        "kurucu",
        "yatırım",
        "yatirim",
        "yatırım turu",
        "tohum yatırım",
        "seed",
        "pre-seed",
        "seri a",
        "series a",
        "funding",
        "m&a",
        "acquisition",
        "merger",
        "unicorn",
        "saas",
        "scale-up",
        "accelerator",
        "venture",
        "venture capital",
        "vc",
        "fintech",
        "e-commerce",
        "ecommerce",
        "marketplace",
        "analytics",
        "data platform",
        "developer tools",
        "productivity",
        "b2b",
        "techcrunch",
        "silikon vadisi",
        "melek yatırım",
    ]


class BundlePagesConfig(BaseModel):
    locale: str = "tr"
    pages: list[str] = Field(
        default_factory=lambda: ["/gundem", "/bilim", "/finans", "/teknoloji"]
    )
    poll_seconds: int = 180


class RssSourceConfig(BaseModel):
    name: str
    url: str


_DEFAULT_RSS_FEED_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:128.0) "
    "Gecko/20100101 Firefox/128.0"
)


class RssConfig(BaseModel):
    sources: list[RssSourceConfig] = Field(default_factory=list)
    poll_seconds: int = 600
    # RSS GET istekleri için User-Agent (bazı siteler bundle-ozet gibi kısa UA’ya 403 verir).
    feed_user_agent: str = Field(default=_DEFAULT_RSS_FEED_UA)


class PreLlmFilterConfig(BaseModel):
    """Anahtar kelime sonrası, LLM öncesi ek süzgeç."""

    enabled: bool = True
    min_title_length: int = 8
    exclude_title_substrings: list[str] = Field(
        default_factory=lambda: [
            "süper lig",
            "maç özeti",
            "iddaa",
            "magazin",
        ]
    )


class FetchArticleConfig(BaseModel):
    """LLM öncesi haber linkinden gövde metni çek (trafilatura)."""

    enabled: bool = False
    max_chars: int = 8000
    timeout_seconds: float = 18.0
    # Doluysa: yalnızca başlık/özet/kaynak bu kelimelerden en az birine uyuyorsa gövde çekilir.
    only_when_keywords: list[str] = Field(default_factory=list)


class ResearchConfig(BaseModel):
    """Haber için web üstünden ek araştırma bağlamı topla."""

    enabled: bool = True
    max_results: int = 5
    timeout_seconds: float = 12.0
    max_snippet_chars: int = 280
    # DuckDuckGo sorgusu: başlık + kısaltılmış özet (metaphorik başlıklarda bağlam için)
    query_max_chars: int = 240
    # Bölge/dil; null veya boş string = parametre gönderilmez
    duckduckgo_kl: str | None = "us-en"
    # Sorgu sonuna eklenir (ör. " technology news"); boş bırakılabilir
    append_to_query: str = ""


class TranslationConfig(BaseModel):
    """Yabancı haberleri Türkçeye çevirme davranışı."""

    enabled: bool = True
    quality_mode: str = "high"


class LlmConfig(BaseModel):
    provider: str = "openai"
    model: str = "gpt-4o-mini"
    anthropic_model: str = "claude-3-5-haiku-20241022"
    base_url: str | None = None
    min_priority_to_notify: int = 5
    max_analyses_per_cycle: int = 8
    daily_max_analyses: int = 200
    # Bu turda işlenemeyen haber kaldıysa bir sonraki uyku en fazla bu kadar (sn); kuyruk eritilir.
    backlog_resleep_seconds: float = 15.0


class CategoriesConfig(BaseModel):
    """LLM ile haber etiketleme; allowed_labels doluysa yalnızca bu listeden seçilir."""

    enabled: bool = True
    allowed_labels: list[str] = Field(
        default_factory=lambda: [
            "Yapay zeka",
            "Girişim / Startup",
            "Yatırım / M&A",
            "Ürün / SaaS",
            "Regülasyon / Politika",
            "Pazar / Trend",
            "Donanım / Altyapı",
            "Diğer",
        ]
    )
    max_per_item: int = 3


class ChannelsConfig(BaseModel):
    """İkincil kanallar (masaüstü bildirimine ek)."""

    slack_webhook_url: str | None = None
    slack_min_priority: int | None = None
    telegram_bot_token: str | None = None
    telegram_chat_id: str | None = None
    telegram_min_priority: int | None = None
    email_enabled: bool = False
    email_min_priority: int | None = None
    smtp_host: str = "localhost"
    smtp_port: int = 587
    smtp_use_tls: bool = True
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_to: list[str] = Field(default_factory=list)
    email_subject_prefix: str = "[Bundle Özet] "


class NotifyConfig(BaseModel):
    use_notify_send: bool = True
    desktop_entry: str = "Bundle Özet"
    show_popup_window: bool = False
    popup_min_priority: int = 8
    quiet_hours_start: str | None = None
    quiet_hours_end: str | None = None
    hint_transient: bool = True
    try_action_button: bool = False


class UiConfig(BaseModel):
    enabled: bool = True
    host: str = "127.0.0.1"
    port: int = 8743
    open_browser_on_start: bool = False
    public_base_url: str | None = None
    list_limit: int = 100
    page_size: int = 20


class DigestConfig(BaseModel):
    """Haftalık/günlük özet çıktısı (--digest-text); cron ile çalıştırılabilir."""

    enabled: bool = False
    list_limit: int = 50


class DashboardConfig(BaseModel):
    """Grafik panosu (/dashboard) ve isteğe bağlı LLM yönetici özeti."""

    max_rows_scan: int = 5000
    summary_max_alerts: int = 35
    summary_enabled: bool = True


class StartupFactoryConfig(BaseModel):
    """Girişim Fabrikası: dönemsel fırsat üretimi ve ikinci aşama analiz."""

    enabled: bool = True
    max_alerts_daily: int = 80
    max_alerts_weekly: int = 180
    max_alerts_monthly: int = 350


class AppConfig(BaseModel):
    user_agent: str = "bundle-ozet/0.1 (+local; opportunity alerts)"
    keywords: list[str] = Field(default_factory=_default_keywords)
    keyword_case_insensitive: bool = True
    bundle: BundlePagesConfig = Field(default_factory=BundlePagesConfig)
    rss: RssConfig = Field(default_factory=RssConfig)
    pre_llm: PreLlmFilterConfig = Field(default_factory=PreLlmFilterConfig)
    fetch_article: FetchArticleConfig = Field(default_factory=FetchArticleConfig)
    research: ResearchConfig = Field(default_factory=ResearchConfig)
    translation: TranslationConfig = Field(default_factory=TranslationConfig)
    llm: LlmConfig = Field(default_factory=LlmConfig)
    notify: NotifyConfig = Field(default_factory=NotifyConfig)
    channels: ChannelsConfig = Field(default_factory=ChannelsConfig)
    categories: CategoriesConfig = Field(default_factory=CategoriesConfig)
    ui: UiConfig = Field(default_factory=UiConfig)
    data_dir: str = "~/.local/share/bundle-ozet"
    system_prompt_file: str = "system_prompt.md"
    # Kurucu/tez bağlamı: system prompt ile birleştirilir (boşsa yok sayılır).
    founder_context: str = ""
    founder_context_file: str | None = None
    founder_context_max_chars: int = 8000
    digest: DigestConfig = Field(default_factory=DigestConfig)
    dashboard: DashboardConfig = Field(default_factory=DashboardConfig)
    startup_factory: StartupFactoryConfig = Field(default_factory=StartupFactoryConfig)
    dry_run_llm: bool = False


def load_config(path: Path | None = None) -> AppConfig:
    raw: dict[str, Any] = {}
    if path and path.is_file():
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    cfg = AppConfig.model_validate(raw)
    return cfg


def resolve_data_dir(cfg: AppConfig) -> Path:
    p = Path(os.path.expanduser(cfg.data_dir))
    p.mkdir(parents=True, exist_ok=True)
    return p


def resolve_system_prompt_path(cfg: AppConfig, project_root: Path) -> Path:
    p = Path(cfg.system_prompt_file)
    if not p.is_absolute():
        p = project_root / p
    return p


def resolve_founder_context_path(cfg: AppConfig, project_root: Path) -> Path | None:
    if not cfg.founder_context_file:
        return None
    p = Path(cfg.founder_context_file)
    if not p.is_absolute():
        p = project_root / p
    return p if p.is_file() else None


def load_founder_context_text(cfg: AppConfig, project_root: Path) -> str:
    parts: list[str] = []
    inline = (cfg.founder_context or "").strip()
    if inline:
        parts.append(inline)
    p = resolve_founder_context_path(cfg, project_root)
    if p is not None:
        parts.append(p.read_text(encoding="utf-8").strip())
    return "\n\n".join(parts)


def ui_base_url(cfg: AppConfig) -> str:
    if cfg.ui.public_base_url:
        return str(cfg.ui.public_base_url).rstrip("/")
    return f"http://{cfg.ui.host}:{cfg.ui.port}"
