from bundle_ozet.forecast import (
    build_forecast_report,
    evaluate_models,
    forecast_next_days,
    mae,
    predict_sma,
    walk_forward_evaluate,
)
from bundle_ozet.timeseries import DailySeriesRow
from datetime import date


def _series(counts: list[int]) -> list[DailySeriesRow]:
    start = date(2026, 1, 1)
    out: list[DailySeriesRow] = []
    for i, c in enumerate(counts):
        d = date.fromordinal(start.toordinal() + i)
        out.append(
            DailySeriesRow(
                date=d,
                count=c,
                avg_priority=6.0,
                ai_count=0,
                high_priority_count=0,
                bundle_count=c,
                global_count=0,
            )
        )
    return out


def test_metrics_and_walk_forward() -> None:
    values = [float(x) for x in range(1, 31)]
    yt, yp = walk_forward_evaluate(values, lambda h: predict_sma(h, 7), min_train=14)
    assert len(yt) == len(yp)
    assert len(yt) > 0
    assert mae(yt, yp) >= 0.0


def test_evaluate_models_returns_ranked() -> None:
    s = _series([3, 5, 4, 6, 5, 7, 6, 8, 7, 9, 8, 10, 9, 11, 10, 12, 11, 13, 12, 14])
    metrics = evaluate_models(s, min_train=10, test_size=5)
    names = {m.model for m in metrics}
    assert "sma_7" in names
    assert "naive_last" in names


def test_forecast_next_days() -> None:
    s = _series([5] * 20)
    fc = forecast_next_days(s, horizon=3, model="sma_7")
    assert len(fc) == 3
    assert all(fp.value >= 0 for fp in fc)


def test_build_forecast_report_includes_pattern_analysis() -> None:
    s = _series([3, 5, 4, 6, 5, 7, 6, 8, 7, 9, 8, 10, 9, 11, 10, 12, 11, 13, 12, 14])
    report = build_forecast_report(s, horizon=3)
    pa = report["pattern_analysis"]
    assert pa["empty"] is False
    assert "findings" in pa
    assert "seasonality" in pa
    assert len(report["forecast"]) == 3
