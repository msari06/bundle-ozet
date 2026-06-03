import json

from bundle_ozet.store import AlertRow


def test_alert_row_analysis_dict_invalid_json() -> None:
    row = AlertRow(
        id=1,
        stable_id="x",
        source_name="S",
        title="T",
        link="http://x",
        summary="",
        published_at=None,
        analysis_json="not json {",
        priority_score=5,
        notified=False,
        created_at=0.0,
    )
    d = row.analysis_dict()
    assert "categories" in d
    assert "okunamadı" in d.get("opportunity_thesis", "")


def test_alert_row_analysis_dict_empty() -> None:
    row = AlertRow(
        id=1,
        stable_id="x",
        source_name="S",
        title="T",
        link="http://x",
        summary="",
        published_at=None,
        analysis_json="",
        priority_score=5,
        notified=False,
        created_at=0.0,
    )
    assert row.analysis_dict() == {}


def test_alert_row_analysis_dict_list_not_dict() -> None:
    row = AlertRow(
        id=1,
        stable_id="x",
        source_name="S",
        title="T",
        link="http://x",
        summary="",
        published_at=None,
        analysis_json=json.dumps([1, 2]),
        priority_score=5,
        notified=False,
        created_at=0.0,
    )
    d = row.analysis_dict()
    assert "formatta değil" in d.get("opportunity_thesis", "")
