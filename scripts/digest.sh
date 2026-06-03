#!/usr/bin/env bash
# Haftalık/günlük başlık özeti (LLM yok). Cron örneği:
#   0 9 * * MON cd /path/to/bundle_özet && ./scripts/digest.sh >> ~/bundle-ozet-digest.log
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
CFG="${BUNDLE_OZET_CONFIG:-config.yaml}"
if [[ -x .venv/bin/python ]]; then
  exec .venv/bin/python -m bundle_ozet -c "$CFG" --digest-text
fi
exec python3 -m bundle_ozet -c "$CFG" --digest-text
