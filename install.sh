#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")"
PYTHON="${PYTHON:-python3}"
VENV="${AETHERSCHOLAR_VENV:-.venv}"
case "${1:-}" in
  "") SPEC="." ;;
  --pdf) SPEC=".[pdf]" ;;
  *) echo "Usage: sh install.sh [--pdf]" >&2; exit 2 ;;
esac
"$PYTHON" -c 'import sys; assert sys.version_info >= (3,11), "Python 3.11+ required"'
"$PYTHON" -m venv "$VENV"
"$VENV/bin/python" -m pip install "$SPEC"
"$VENV/bin/python" -m aetherscholar doctor
printf '\nStart: %s/bin/python -m aetherscholar studio\n' "$VENV"
