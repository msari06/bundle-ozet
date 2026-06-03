from bundle_ozet.config import ResearchConfig
from bundle_ozet.models import NewsItem
from bundle_ozet.research import _build_research_query, _parse_duckduckgo_html


def test_build_research_query_joins_title_summary_and_truncates() -> None:
    item = NewsItem(
        source_name="X",
        title="Grammarly saga",
        link="https://example.com/a",
        summary="AI writing assistant market " + ("word " * 80),
    )
    cfg = ResearchConfig(query_max_chars=50, append_to_query="news")
    q = _build_research_query(item, cfg)
    assert q.startswith("Grammarly saga")
    assert "news" in q
    assert len(q) <= 50


def test_build_research_query_title_only_when_no_summary() -> None:
    item = NewsItem(source_name="X", title="Only title", link="https://x")
    cfg = ResearchConfig()
    assert _build_research_query(item, cfg) == "Only title"


def test_parse_duckduckgo_html_extracts_results() -> None:
    raw_html = """
    <a class="result__a" href="https://duckduckgo.com/l/?uddg=https%3A%2F%2Fexample.com%2Fa">
      Ornek sonuc
    </a>
    <a class="result__snippet">Bu bir ozet metnidir.</a>
    """
    out = _parse_duckduckgo_html(raw_html, max_results=3, max_snippet_chars=100)
    assert len(out) == 1
    assert out[0].title == "Ornek sonuc"
    assert out[0].url == "https://example.com/a"
    assert "ozet" in out[0].snippet.lower()
