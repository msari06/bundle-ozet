"""Klasik zaman serisi tahmin ve walk-forward değerlendirme (günlük count)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any, Callable

from bundle_ozet.timeseries import DailySeriesRow, series_counts
from bundle_ozet.timeseries_analysis import analyze_daily_series


@dataclass
class ForecastPoint:
    date: str
    value: float


@dataclass
class ModelMetrics:
    model: str
    mae: float
    rmse: float
    mape: float
    n_test: int


def mae(y_true: list[float], y_pred: list[float]) -> float:
    if not y_true:
        return 0.0
    return sum(abs(a - b) for a, b in zip(y_true, y_pred)) / len(y_true)


def rmse(y_true: list[float], y_pred: list[float]) -> float:
    if not y_true:
        return 0.0
    return math.sqrt(sum((a - b) ** 2 for a, b in zip(y_true, y_pred)) / len(y_true))


def mape(y_true: list[float], y_pred: list[float]) -> float:
    pairs = [(a, b) for a, b in zip(y_true, y_pred) if abs(a) > 1e-9]
    if not pairs:
        return 0.0
    return 100.0 * sum(abs((a - b) / a) for a, b in pairs) / len(pairs)


def predict_sma(history: list[float], window: int = 7) -> float:
    if not history:
        return 0.0
    w = history[-window:]
    return sum(w) / len(w)


def predict_ses(history: list[float], alpha: float = 0.35) -> float:
    if not history:
        return 0.0
    level = history[0]
    for x in history[1:]:
        level = alpha * x + (1.0 - alpha) * level
    return level


def predict_naive(history: list[float]) -> float:
    if not history:
        return 0.0
    return history[-1]


def _try_arima_fit_predict(history: list[float], horizon: int = 1) -> list[float] | None:
    try:
        from statsmodels.tsa.statespace.sarimax import SARIMAX
    except ImportError:
        return None
    if len(history) < 21:
        return None
    try:
        model = SARIMAX(
            history,
            order=(1, 1, 1),
            seasonal_order=(0, 0, 0, 0),
            enforce_stationarity=False,
            enforce_invertibility=False,
        )
        fit = model.fit(disp=False)
        fc = fit.forecast(steps=horizon)
        return [max(0.0, float(x)) for x in fc]
    except Exception:
        return None


def walk_forward_evaluate(
    values: list[float],
    predict_one: Callable[[list[float]], float],
    *,
    min_train: int = 14,
    test_size: int | None = None,
) -> tuple[list[float], list[float]]:
    """İleriye dönük doğrulama: her adımda yalnızca geçmişi kullan."""
    n = len(values)
    if n <= min_train:
        return [], []
    holdout = test_size if test_size is not None else max(7, n // 5)
    holdout = min(holdout, n - min_train)
    start = n - holdout
    y_true: list[float] = []
    y_pred: list[float] = []
    for t in range(start, n):
        hist = values[:t]
        y_pred.append(max(0.0, predict_one(hist)))
        y_true.append(values[t])
    return y_true, y_pred


def evaluate_models(
    series: list[DailySeriesRow],
    *,
    min_train: int = 14,
    test_size: int | None = None,
) -> list[ModelMetrics]:
    values = series_counts(series)
    specs: list[tuple[str, Callable[[list[float]], float]]] = [
        ("naive_last", predict_naive),
        ("sma_7", lambda h: predict_sma(h, 7)),
        ("ses_0.35", lambda h: predict_ses(h, 0.35)),
    ]
    out: list[ModelMetrics] = []
    for name, fn in specs:
        yt, yp = walk_forward_evaluate(
            values, fn, min_train=min_train, test_size=test_size
        )
        if not yt:
            continue
        out.append(
            ModelMetrics(
                model=name,
                mae=round(mae(yt, yp), 3),
                rmse=round(rmse(yt, yp), 3),
                mape=round(mape(yt, yp), 3),
                n_test=len(yt),
            )
        )

    yt_arima: list[float] = []
    yp_arima: list[float] = []
    n = len(values)
    holdout = test_size if test_size is not None else max(7, n // 5)
    holdout = min(holdout, max(0, n - min_train))
    start = n - holdout
    for t in range(start, n):
        hist = values[:t]
        fc = _try_arima_fit_predict(hist, horizon=1)
        if fc is None:
            break
        yp_arima.append(fc[0])
        yt_arima.append(values[t])
    if yt_arima:
        out.append(
            ModelMetrics(
                model="arima_111",
                mae=round(mae(yt_arima, yp_arima), 3),
                rmse=round(rmse(yt_arima, yp_arima), 3),
                mape=round(mape(yt_arima, yp_arima), 3),
                n_test=len(yt_arima),
            )
        )
    return out


def forecast_next_days(
    series: list[DailySeriesRow],
    *,
    horizon: int = 7,
    model: str = "sma_7",
) -> list[ForecastPoint]:
    if not series:
        return []
    values = series_counts(series)
    last_date = series[-1].date
    preds: list[float] = []
    hist = list(values)

    for _ in range(horizon):
        if model == "naive_last":
            p = predict_naive(hist)
        elif model.startswith("ses"):
            p = predict_ses(hist, 0.35)
        elif model.startswith("arima"):
            fc = _try_arima_fit_predict(hist, horizon=1)
            p = fc[0] if fc else predict_sma(hist, 7)
        else:
            p = predict_sma(hist, 7)
        p = max(0.0, round(p, 2))
        preds.append(p)
        hist.append(p)

    out: list[ForecastPoint] = []
    for i, val in enumerate(preds, start=1):
        d = last_date + timedelta(days=i)
        out.append(ForecastPoint(date=d.isoformat(), value=val))
    return out


def build_forecast_report(
    series: list[DailySeriesRow],
    *,
    horizon: int = 7,
) -> dict[str, Any]:
    metrics = evaluate_models(series)
    best = min(metrics, key=lambda m: m.rmse) if metrics else None
    best_name = best.model if best else "sma_7"
    return {
        "target": "daily_news_count",
        "n_days": len(series),
        "date_from": series[0].date.isoformat() if series else None,
        "date_to": series[-1].date.isoformat() if series else None,
        "history": [{"date": r.date.isoformat(), "count": r.count} for r in series],
        "pattern_analysis": analyze_daily_series(series),
        "metrics": [m.__dict__ for m in metrics],
        "best_model": best_name,
        "forecast": [
            fp.__dict__
            for fp in forecast_next_days(series, horizon=horizon, model=best_name)
        ],
    }
