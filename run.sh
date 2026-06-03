#!/usr/bin/env bash
# Bundle özet — tek komutla worker + yerel pano (config.yaml).
# LLM için: .env içinde OPENAI_API_KEY=... (cp .env.example .env) veya export.
# Anahtarsız: ./run.sh --dry-run veya config.yaml → dry_run_llm: true
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

VENV_PY="$ROOT/.venv/bin/python"
CONFIG="${BUNDLE_OZET_CONFIG:-$ROOT/config.yaml}"
ENV_FILE="$ROOT/.env"

if [[ ! -x "$VENV_PY" ]]; then
  echo "Sanal ortam yok: $ROOT/.venv" >&2
  echo "Kurulum:" >&2
  echo "  cd \"$ROOT\" && python3 -m venv .venv && .venv/bin/pip install -e ." >&2
  exit 1
fi

if [[ -f "$ENV_FILE" ]]; then
  set -a
  # shellcheck source=/dev/null
  source "$ENV_FILE"
  set +a
fi

if [[ ! -f "$CONFIG" ]]; then
  echo "Yapılandırma bulunamadı: $CONFIG" >&2
  exit 1
fi

exec "$VENV_PY" -m bundle_ozet -c "$CONFIG" "$@"
