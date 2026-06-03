#!/usr/bin/env python3
"""SQLite alerts → günlük zaman serisi CSV (Seçenek A)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bundle_ozet.config import load_config, resolve_data_dir
from bundle_ozet.store import SeenStore
from bundle_ozet.timeseries import build_daily_series, export_daily_csv


def main() -> None:
    p = argparse.ArgumentParser(description="Günlük haber sayısı CSV dışa aktar")
    p.add_argument(
        "-c",
        "--config",
        type=Path,
        default=ROOT / "config.yaml",
        help="config.yaml",
    )
    p.add_argument(
        "-o",
        "--output",
        type=Path,
        default=ROOT / "data" / "daily_timeseries.csv",
        help="Çıktı CSV yolu",
    )
    p.add_argument("--max-rows", type=int, default=5000)
    p.add_argument(
        "--no-fill-gaps",
        action="store_true",
        help="Eksik günleri 0 ile doldurma",
    )
    args = p.parse_args()
    cfg = load_config(args.config if args.config.is_file() else None)
    store = SeenStore(resolve_data_dir(cfg) / "state.sqlite3")
    try:
        series = build_daily_series(
            store,
            max_rows=args.max_rows,
            fill_gaps=not args.no_fill_gaps,
        )
        export_daily_csv(series, args.output)
        print(f"Yazıldı: {args.output} ({len(series)} gün)")
    finally:
        store.close()


if __name__ == "__main__":
    main()
