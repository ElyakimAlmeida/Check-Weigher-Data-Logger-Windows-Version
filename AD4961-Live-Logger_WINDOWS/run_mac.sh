#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  python3 -m venv .venv
  .venv/bin/python -m pip install --quiet pymodbus matplotlib pandas
fi
exec .venv/bin/python ad4961_logger.py
