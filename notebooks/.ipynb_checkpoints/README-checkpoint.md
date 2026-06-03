# Veri bilimi not defterleri (Seçenek A: günlük haber sayısı)

Kurulum:

```bash
cd /path/to/bundle_özet
uv sync --extra ds
uv run python scripts/export_timeseries_csv.py -o data/daily_timeseries.csv
```

Sıra: `01_eda` → `03_classical` → `05_evaluation`
