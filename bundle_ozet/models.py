from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator

from bundle_ozet.urlutil import canonicalize_news_url


class NewsItem(BaseModel):
    """Ortak haber modeli (Bundle + RSS)."""

    source_name: str
    title: str
    link: str
    summary: str = ""
    published_at: datetime | None = None
    external_id: str = ""

    @field_validator("title", "link", "summary", mode="before")
    @classmethod
    def strip_str(cls, v: Any) -> Any:
        if isinstance(v, str):
            return v.strip()
        return v

    def stable_id(self) -> str:
        # Aynı haber birden fazla Bundle sayfasında listelenebilir; rssDataId tekilleştirir.
        if self.external_id and self.source_name.startswith("Bundle"):
            return f"bundle:{self.external_id}"
        if self.external_id:
            return f"{self.source_name}:{self.external_id}"
        return f"{self.source_name}:{canonicalize_news_url(self.link)}"


class ResearchSource(BaseModel):
    title: str = ""
    url: str = ""
    snippet: str = ""


class AnalysisResult(BaseModel):
    opportunity_thesis: str = ""
    should_build_verdict: str = ""
    detailed_analysis: str = ""
    why_now: str = ""
    original_language: str = ""
    original_title: str = ""
    original_summary: str = ""
    competitors: list[str] = Field(default_factory=list)
    monetization_ideas: list[str] = Field(default_factory=list)
    market_opportunities: list[str] = Field(default_factory=list)
    watch_out: list[str] = Field(default_factory=list)
    distraction_risk: str = ""
    next_actions: list[str] = Field(default_factory=list)
    research_queries: list[str] = Field(default_factory=list)
    auto_research_summary: str = ""
    research_sources: list[ResearchSource] = Field(default_factory=list)
    priority_score: int = Field(ge=0, le=10, default=0)
    categories: list[str] = Field(default_factory=list)
    primary_company: str = ""
    funding_stage_guess: str = ""
    funding_amount_text: str = ""
    investors_mentioned: list[str] = Field(default_factory=list)
    geography: str = ""
    signal_type: str = ""
    highlight_bullets: list[str] = Field(default_factory=list)

    @field_validator(
        "market_opportunities",
        "competitors",
        "monetization_ideas",
        "watch_out",
        "next_actions",
        "research_queries",
        "categories",
        "investors_mentioned",
        "highlight_bullets",
        mode="before",
    )
    @classmethod
    def coerce_str_list(cls, v: Any) -> Any:
        if v is None:
            return []
        if isinstance(v, str):
            return [v] if v.strip() else []
        return v

    @field_validator("research_sources", mode="before")
    @classmethod
    def coerce_research_sources(cls, v: Any) -> Any:
        if v is None:
            return []
        if isinstance(v, dict):
            return [v]
        return v
