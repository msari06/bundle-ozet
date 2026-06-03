from datetime import date

from bundle_ozet.timeseries import DailySeriesRow
from bundle_ozet.timeseries_analysis import analyze_daily_series, enrich_day_metadata


def _row(d: date, count: int) -> DailySeriesRow:
    return DailySeriesRow(
        date=d,
        count=count,
        avg_priority=6.0,
        ai_count=0,
        high_priority_count=0,
        bundle_count=count,
        global_count=0,
    )


def _series_weekly_pattern(n_days: int = 21) -> list[DailySeriesRow]:
    """Hafta içi yüksek, hafta sonu düşük sentetik seri."""
    start = date(2026, 3, 2)  # Pazartesi
    out: list[DailySeriesRow] = []
    for i in range(n_days):
        d = date.fromordinal(start.toordinal() + i)
        wd = d.weekday()
        count = 12 if wd < 5 else 4
        out.append(_row(d, count))
    return out


def test_analyze_daily_series_weekend_effect() -> None:
    series = _series_weekly_pattern(21)
    report = analyze_daily_series(series)
    assert report["empty"] is False
    assert report["n_days"] == 21
    assert len(report["findings"]) >= 3
    assert report["weekend_effect"]["weekend_to_weekday_ratio"] is not None
    assert report["weekend_effect"]["weekend_to_weekday_ratio"] < 0.75
    assert report["seasonality"]["dow_averages"]["Cmt"] < report["seasonality"]["dow_averages"]["Pzt"]


def test_enrich_day_metadata_marks_weekends() -> None:
    series = _series_weekly_pattern(7)
    days = enrich_day_metadata(series)
    assert len(days) == 7
    weekend_days = [d for d in days if d["is_weekend"]]
    assert len(weekend_days) == 2
    assert all(d["dow_name"] in ("Cmt", "Paz") for d in weekend_days)
