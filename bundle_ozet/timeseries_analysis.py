"""Zaman serisi tanı analizi: trend, mevsimsellik, durağanlık, hafta sonu etkisi."""

from __future__ import annotations

import math
from datetime import date
from typing import Any

from bundle_ozet.timeseries import DailySeriesRow, series_counts

_DOW_TR = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"]


def _acf(values: list[float], max_lag: int) -> list[float]:
    n = len(values)
    if n < 2:
        return [1.0] + [0.0] * max_lag
    mean = sum(values) / n
    var = sum((x - mean) ** 2 for x in values) / n
    if var < 1e-12:
        return [1.0] + [0.0] * max_lag
    out: list[float] = []
    for lag in range(max_lag + 1):
        if lag == 0:
            out.append(1.0)
            continue
        cov = sum((values[i] - mean) * (values[i - lag] - mean) for i in range(lag, n)) / n
        out.append(round(cov / var, 4))
    return out


def _linreg_slope(xs: list[float], ys: list[float]) -> tuple[float, float]:
    n = len(xs)
    if n < 2:
        return 0.0, 0.0
    mx = sum(xs) / n
    my = sum(ys) / n
    num = sum((xs[i] - mx) * (ys[i] - my) for i in range(n))
    den = sum((xs[i] - mx) ** 2 for i in range(n))
    if abs(den) < 1e-12:
        return 0.0, my
    slope = num / den
    intercept = my - slope * mx
    return slope, intercept


def _stationarity_tests(values: list[float]) -> dict[str, Any]:
    out: dict[str, Any] = {
        "adf": None,
        "kpss": None,
        "interpretation": "",
        "library": None,
    }
    if len(values) < 20:
        out["interpretation"] = (
            "Durağanlık testleri için en az ~20 gün veri gerekir; mevcut örneklem kısa."
        )
        return out
    try:
        from statsmodels.tsa.stattools import adfuller, kpss
    except ImportError:
        out["interpretation"] = (
            "ADF/KPSS için statsmodels yüklü değil (`uv sync --extra ds`). "
            "Aşağıdaki ACF ve haftalık ortalama bulgularına bakın."
        )
        return out

    out["library"] = "statsmodels"
    try:
        adf = adfuller(values, autolag="AIC")
        out["adf"] = {
            "statistic": round(float(adf[0]), 4),
            "pvalue": round(float(adf[1]), 4),
            "used_lag": int(adf[2]),
            "nobs": int(adf[3]),
            "stationary_at_5pct": bool(adf[1] < 0.05),
        }
    except Exception as e:
        out["adf"] = {"error": str(e)[:120]}

    try:
        kpss_res = kpss(values, regression="c", nlags="auto")
        out["kpss"] = {
            "statistic": round(float(kpss_res[0]), 4),
            "pvalue": round(float(kpss_res[1]), 4),
            "lags": int(kpss_res[2]),
            "stationary_at_5pct": bool(kpss_res[1] > 0.05),
        }
    except Exception as e:
        out["kpss"] = {"error": str(e)[:120]}

    parts: list[str] = []
    adf = out.get("adf") or {}
    kpss = out.get("kpss") or {}
    if adf.get("stationary_at_5pct") is True:
        parts.append("ADF: durağanlık reddedilmedi (p<0.05 → seri durağan olabilir).")
    elif adf.get("pvalue") is not None:
        parts.append(
            f"ADF: durağan değil sinyali (p={adf.get('pvalue')}); fark alma (I) düşünülebilir."
        )
    if kpss.get("stationary_at_5pct") is True:
        parts.append("KPSS: trend/stationarity uyumlu (p>0.05).")
    elif kpss.get("pvalue") is not None:
        parts.append(f"KPSS: durağanlık zayıf (p={kpss.get('pvalue')}).")
    out["interpretation"] = " ".join(parts) if parts else "Test sonuçları yorumlanamadı."
    return out


def _decomposition_summary(values: list[float], dates: list[date]) -> dict[str, Any]:
    if len(values) < 28:
        return {
            "available": False,
            "note": "Mevsimsel ayrıştırma için en az ~28 gün önerilir.",
        }
    try:
        import pandas as pd
        from statsmodels.tsa.seasonal import seasonal_decompose
    except ImportError:
        return {
            "available": False,
            "note": "Ayrıştırma için pandas+statsmodels gerekir (`uv sync --extra ds`).",
        }

    idx = pd.DatetimeIndex([d.isoformat() for d in dates])
    s = pd.Series(values, index=idx).asfreq("D", fill_value=0)
    decomp = seasonal_decompose(s, model="additive", period=7)
    trend = decomp.trend.dropna()
    seasonal = decomp.seasonal.dropna()
    resid = decomp.resid.dropna()
    return {
        "available": True,
        "period": 7,
        "trend_mean_change": round(float(trend.iloc[-1] - trend.iloc[0]), 2)
        if len(trend) >= 2
        else 0.0,
        "seasonal_amplitude": round(float(seasonal.max() - seasonal.min()), 2),
        "residual_std": round(float(resid.std()), 2),
        "note": (
            "7 günlük additive ayrıştırma: trend eğilim, seasonal haftalık ritim, "
            "residual gürültü bileşeni."
        ),
    }


def enrich_day_metadata(series: list[DailySeriesRow]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for r in series:
        dow = r.date.weekday()
        is_weekend = dow >= 5
        out.append(
            {
                "date": r.date.isoformat(),
                "count": r.count,
                "dow": dow,
                "dow_name": _DOW_TR[dow],
                "is_weekend": is_weekend,
            }
        )
    return out


def analyze_daily_series(series: list[DailySeriesRow]) -> dict[str, Any]:
    """Günlük count serisi için tanı raporu (sunum / pano)."""
    if not series:
        return {"empty": True, "summary": "Veri yok."}

    values = series_counts(series)
    dates = [r.date for r in series]
    n = len(values)
    active = [v for v in values if v > 0]
    zero_days = sum(1 for v in values if v == 0)

    mean_all = sum(values) / n
    mean_active = sum(active) / len(active) if active else 0.0
    std_all = math.sqrt(sum((v - mean_all) ** 2 for v in values) / n) if n else 0.0

    # Haftalık örüntü
    dow_buckets: dict[int, list[float]] = {i: [] for i in range(7)}
    for r in series:
        dow_buckets[r.date.weekday()].append(float(r.count))
    dow_avg = {
        _DOW_TR[i]: round(sum(dow_buckets[i]) / len(dow_buckets[i]), 2)
        if dow_buckets[i]
        else 0.0
        for i in range(7)
    }
    weekend_vals = [v for r, v in zip(series, values, strict=True) if r.date.weekday() >= 5]
    weekday_vals = [v for r, v in zip(series, values, strict=True) if r.date.weekday() < 5]
    wknd_mean = sum(weekend_vals) / len(weekend_vals) if weekend_vals else 0.0
    wkdy_mean = sum(weekday_vals) / len(weekday_vals) if weekday_vals else 0.0
    weekend_ratio = round(wknd_mean / wkdy_mean, 3) if wkdy_mean > 1e-9 else None

    xs = list(range(n))
    slope, _ = _linreg_slope(xs, values)
    trend_label = "sabit"
    if slope > 0.35:
        trend_label = "yükselen"
    elif slope < -0.35:
        trend_label = "düşen"

    acf = _acf(values, max_lag=min(14, max(1, n // 2)))
    acf1 = acf[1] if len(acf) > 1 else 0.0
    acf7 = acf[7] if len(acf) > 7 else 0.0
    weekly_signal = acf7 > 0.25 and acf7 >= acf1 * 0.85

    half = n // 2
    first_half_mean = sum(values[:half]) / half if half else mean_all
    second_half_mean = sum(values[half:]) / (n - half) if n - half else mean_all

    stationarity = _stationarity_tests(values)
    decomp = _decomposition_summary(values, dates)

    findings: list[str] = []
    findings.append(
        f"Ortalama günlük hacim {mean_all:.1f} haber (σ={std_all:.1f}); "
        f"{zero_days} gün sıfır kayıt."
    )
    if weekend_ratio is not None:
        if weekend_ratio < 0.75:
            findings.append(
                f"Hafta sonu ortalaması ({wknd_mean:.1f}) hafta içinden ({wkdy_mean:.1f}) "
                f"düşük — hafta içi yoğunluk (oran {weekend_ratio})."
            )
        elif weekend_ratio > 1.15:
            findings.append(
                f"Hafta sonu ortalaması ({wknd_mean:.1f}) hafta içinden ({wkdy_mean:.1f}) "
                f"yüksek (oran {weekend_ratio})."
            )
        else:
            findings.append("Hafta sonu / hafta içi farkı belirgin değil.")
    findings.append(f"Trend: {trend_label} (günlük ~{slope:+.2f} haber/gün).")
    if weekly_signal:
        findings.append(
            f"ACF lag-7 ({acf7:.2f}) haftalık örüntüye işaret eder; SARIMA/haftalık özellik mantıklı."
        )
    else:
        findings.append(
            f"Haftalık ACF zayıf (lag-7={acf7:.2f}); kısa dönem bellek lag-1={acf1:.2f} daha baskın olabilir."
        )
    if second_half_mean > first_half_mean * 1.15:
        findings.append(
            f"İkinci yarı ortalaması ({second_half_mean:.1f}) birinci yarıdan ({first_half_mean:.1f}) yüksek."
        )
    elif second_half_mean < first_half_mean * 0.85:
        findings.append(
            f"İkinci yarı ortalaması ({second_half_mean:.1f}) birinci yarıdan ({first_half_mean:.1f}) düşük."
        )
    if stationarity.get("interpretation"):
        findings.append(stationarity["interpretation"])

    return {
        "empty": False,
        "n_days": n,
        "zero_days": zero_days,
        "summary_stats": {
            "mean": round(mean_all, 2),
            "std": round(std_all, 2),
            "min": int(min(values)),
            "max": int(max(values)),
            "mean_active_days_only": round(mean_active, 2),
        },
        "trend": {
            "label": trend_label,
            "slope_per_day": round(slope, 3),
            "first_half_mean": round(first_half_mean, 2),
            "second_half_mean": round(second_half_mean, 2),
        },
        "seasonality": {
            "weekly_pattern_detected": weekly_signal,
            "acf": [{"lag": i, "value": acf[i]} for i in range(len(acf))],
            "dow_averages": dow_avg,
        },
        "weekend_effect": {
            "weekday_mean": round(wkdy_mean, 2),
            "weekend_mean": round(wknd_mean, 2),
            "weekend_to_weekday_ratio": weekend_ratio,
            "highlight_weekends_in_chart": True,
        },
        "stationarity": stationarity,
        "decomposition": decomp,
        "days": enrich_day_metadata(series),
        "findings": findings,
        "methodology_note": (
            "Hedef: günlük analiz edilen haber sayısı (count). Durağanlık: ADF/KPSS; "
            "örüntü: ACF ve haftanın günü ortalamaları; trend: doğrusal regresyon eğimi."
        ),
    }
