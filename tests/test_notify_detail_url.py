from bundle_ozet.models import AnalysisResult, NewsItem
from bundle_ozet.notify import format_notification_body


def test_format_notification_includes_detail_url() -> None:
    item = NewsItem(
        source_name="X",
        title="T",
        link="https://news.example/x",
        summary="",
    )
    an = AnalysisResult(
        opportunity_thesis="O",
        watch_out=["w"],
        distraction_risk="d",
        next_actions=["n"],
        priority_score=7,
    )
    body = format_notification_body(
        item, an, detail_url="http://127.0.0.1:8743/a/5"
    )
    assert "Detay (pano):" in body
    assert "/a/5" in body
    assert "news.example" in body
