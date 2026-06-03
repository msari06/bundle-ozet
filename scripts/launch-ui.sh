#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

VENV_PY="$ROOT/.venv/bin/python"
CONFIG="${BUNDLE_OZET_CONFIG:-$ROOT/config.yaml}"
ENV_FILE="$ROOT/.env"

if [[ ! -x "$VENV_PY" ]]; then
  echo "Sanal ortam yok: $ROOT/.venv" >&2
  echo "Kurulum: python3 -m venv .venv && .venv/bin/pip install -e .[dev]" >&2
  exit 1
fi

if [[ -f "$ENV_FILE" ]]; then
  set -a
  # shellcheck source=/dev/null
  source "$ENV_FILE"
  set +a
fi

exec "$VENV_PY" -m bundle_ozet.desktop_app -c "$CONFIG" "$@"
