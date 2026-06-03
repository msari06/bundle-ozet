"""Rapor ve sunum için figürleri üretir (matplotlib PNG).

Çıktı: assets/figures/*.png
Veri: data/daily_timeseries.csv + bundle_ozet.forecast (walk-forward + tanı).
"""

from __future__ import annotations

import csv
from datetime import date, timedelta
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from bundle_ozet.forecast import (
    evaluate_models,
    forecast_next_days,
)
from bundle_ozet.timeseries import DailySeriesRow
from bundle_ozet.timeseries_analysis import analyze_daily_series

ROOT = Path(__file__).resolve().parent.parent
FIG = ROOT / "assets" / "figures"
FIG.mkdir(parents=True, exist_ok=True)
CSV = ROOT / "data" / "daily_timeseries.csv"

ACCENT = "#2563eb"
ACCENT2 = "#f97316"
GREY = "#64748b"
plt.rcParams.update(
    {
        "figure.dpi": 150,
        "font.size": 11,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "grid.alpha": 0.25,
    }
)


def load_series() -> list[DailySeriesRow]:
    rows: list[DailySeriesRow] = []
    with open(CSV, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            y, m, d = (int(x) for x in r["date"].split("-"))
            rows.append(
                DailySeriesRow(
                    date=date(y, m, d),
                    count=int(r["count"]),
                    avg_priority=float(r["avg_priority"]),
                    ai_count=int(r["ai_count"]),
                    high_priority_count=int(r["high_priority_count"]),
                    bundle_count=int(r["bundle_count"]),
                    global_count=int(r["global_count"]),
                )
            )
    return rows


def fig_series_forecast(series: list[DailySeriesRow]) -> None:
    dates = [r.date for r in series]
    counts = [r.count for r in series]
    fc = forecast_next_days(series, horizon=7, model="sma_7")
    fc_dates = [date.fromisoformat(p.date) for p in fc]
    fc_vals = [p.value for p in fc]

    fig, ax = plt.subplots(figsize=(8.2, 3.4))
    ax.plot(dates, counts, color=ACCENT, lw=1.6, label="Gözlemlenen günlük haber")
    # 7 günlük hareketli ortalama
    ma = [
        float(np.mean(counts[max(0, i - 6) : i + 1])) for i in range(len(counts))
    ]
    ax.plot(dates, ma, color=GREY, lw=1.2, ls="--", label="7 günlük hareketli ort.")
    ax.plot(
        [dates[-1]] + fc_dates,
        [counts[-1]] + fc_vals,
        color=ACCENT2,
        lw=2.0,
        marker="o",
        ms=3,
        label="7 günlük tahmin (SMA-7)",
    )
    # hafta sonlarını vurgula
    for r in series:
        if r.date.weekday() >= 5:
            ax.axvspan(
                r.date - timedelta(hours=12),
                r.date + timedelta(hours=12),
                color=GREY,
                alpha=0.06,
            )
    ax.set_ylabel("Günlük analiz edilen haber")
    ax.set_xlabel("Tarih")
    ax.legend(loc="upper left", fontsize=8, framealpha=0.9)
    fig.autofmt_xdate(rotation=30)
    fig.tight_layout()
    fig.savefig(FIG / "01_series_forecast.png", bbox_inches="tight")
    plt.close(fig)


def fig_model_compare(series: list[DailySeriesRow]) -> None:
    metrics = evaluate_models(series)
    label_map = {
        "naive_last": "Naive",
        "sma_7": "SMA-7",
        "ses_0.35": "SES (α=0.35)",
        "arima_111": "ARIMA(1,1,1)",
    }
    names = [label_map.get(m.model, m.model) for m in metrics]
    mae = [m.mae for m in metrics]
    rmse = [m.rmse for m in metrics]
    x = np.arange(len(names))
    w = 0.38
    fig, ax = plt.subplots(figsize=(6.6, 3.4))
    b1 = ax.bar(x - w / 2, mae, w, label="MAE", color=ACCENT)
    b2 = ax.bar(x + w / 2, rmse, w, label="RMSE", color=ACCENT2)
    best_i = int(np.argmin(rmse))
    ax.bar(x[best_i] + w / 2, rmse[best_i], w, color="#16a34a")
    ax.bar(x[best_i] - w / 2, mae[best_i], w, color="#16a34a")
    for b in list(b1) + list(b2):
        ax.annotate(
            f"{b.get_height():.0f}",
            (b.get_x() + b.get_width() / 2, b.get_height()),
            ha="center",
            va="bottom",
            fontsize=8,
        )
    ax.set_xticks(x)
    ax.set_xticklabels(names, fontsize=9)
    ax.set_ylabel("Hata (haber/gün)")
    ax.legend(fontsize=9)
    ax.set_title("Walk-forward hata (13 günlük holdout) — yeşil: en iyi", fontsize=10)
    fig.tight_layout()
    fig.savefig(FIG / "02_model_compare.png", bbox_inches="tight")
    plt.close(fig)


def fig_dow(series: list[DailySeriesRow]) -> None:
    an = analyze_daily_series(series)
    dow = an["seasonality"]["dow_averages"]
    order = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"]
    vals = [dow[k] for k in order]
    colors = [ACCENT if i < 5 else ACCENT2 for i in range(7)]
    fig, ax = plt.subplots(figsize=(5.8, 3.2))
    ax.bar(order, vals, color=colors)
    for i, v in enumerate(vals):
        ax.annotate(f"{v:.0f}", (i, v), ha="center", va="bottom", fontsize=9)
    ax.set_ylabel("Ortalama haber / gün")
    ax.set_title("Haftanın gününe göre ortalama (turuncu: hafta sonu)", fontsize=10)
    fig.tight_layout()
    fig.savefig(FIG / "03_dow.png", bbox_inches="tight")
    plt.close(fig)


def fig_acf(series: list[DailySeriesRow]) -> None:
    an = analyze_daily_series(series)
    acf = an["seasonality"]["acf"]
    lags = [d["lag"] for d in acf]
    vals = [d["value"] for d in acf]
    n = an["n_days"]
    ci = 1.96 / np.sqrt(n)
    fig, ax = plt.subplots(figsize=(5.8, 3.2))
    ax.bar(lags, vals, color=ACCENT, width=0.6)
    ax.axhline(0, color="black", lw=0.8)
    ax.axhline(ci, color=GREY, ls="--", lw=0.9)
    ax.axhline(-ci, color=GREY, ls="--", lw=0.9)
    if 7 in lags:
        ax.bar([7], [vals[lags.index(7)]], color=ACCENT2, width=0.6)
    ax.set_xlabel("Gecikme (lag, gün)")
    ax.set_ylabel("Otokorelasyon")
    ax.set_title("ACF — lag-7 (turuncu) haftalık örüntü testi", fontsize=10)
    fig.tight_layout()
    fig.savefig(FIG / "04_acf.png", bbox_inches="tight")
    plt.close(fig)


def fig_pipeline() -> None:
    """Basit kutu-ok akış diyagramı (matplotlib)."""
    steps = [
        ("Kaynaklar\nBundle API + 8 RSS", ACCENT),
        ("Anahtar kelime\n+ pre-LLM filtre", GREY),
        ("Çeviri (TR)\n+ web araştırma", GREY),
        ("LLM analizi\n(gpt-4o-mini, JSON)", ACCENT2),
        ("SQLite\nkayıt", GREY),
        ("Pano + Zaman serisi\ntahmini", ACCENT),
    ]
    fig, ax = plt.subplots(figsize=(9.4, 1.9))
    ax.axis("off")
    n = len(steps)
    bw, bh, gap = 1.0, 0.9, 0.45
    for i, (label, color) in enumerate(steps):
        x = i * (bw + gap)
        box = plt.Rectangle(
            (x, 0), bw, bh, facecolor=color, alpha=0.16, edgecolor=color, lw=1.6
        )
        ax.add_patch(box)
        ax.text(x + bw / 2, bh / 2, label, ha="center", va="center", fontsize=8.5)
        if i < n - 1:
            ax.annotate(
                "",
                (x + bw + gap, bh / 2),
                (x + bw, bh / 2),
                arrowprops=dict(arrowstyle="-|>", color=GREY, lw=1.6),
            )
    ax.set_xlim(-0.2, n * (bw + gap))
    ax.set_ylim(-0.2, bh + 0.2)
    fig.tight_layout()
    fig.savefig(FIG / "05_pipeline.png", bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    series = load_series()
    fig_series_forecast(series)
    fig_model_compare(series)
    fig_dow(series)
    fig_acf(series)
    fig_pipeline()
    print(f"Figürler yazıldı: {FIG}")
    for p in sorted(FIG.glob("*.png")):
        print(" -", p.name)


if __name__ == "__main__":
    main()
