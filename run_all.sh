#!/usr/bin/env bash
# Rebuild everything from the regulator's files. Usage: ./run_all.sh [--offline]
set -euo pipefail
cd "$(dirname "$0")"
export PYTHONPATH=src
if [[ "${1:-}" != "--offline" ]]; then
  python -m lifedata.download
  python -m lifedata.fx
fi
python -m lifedata.extract
python -m lifedata.layout_check
python -m lifedata.panel
python -m lifedata.views
python -m lifedata.validate
python -m lifedata.dashboard
python -m lifedata.explorer
python tools/country_profile.py
python tools/register.py
