#!/usr/bin/env bash
# Offline-Prüfung mit der vorhandenen Hauptrepo-venv; VPY überschreibt den Pfad.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
if [[ -z "${VPY:-}" ]]; then
    common_dir="$(git rev-parse --path-format=absolute --git-common-dir)"
    VPY="$(dirname "$common_dir")/.venv/Scripts/python.exe"
fi
"$VPY" -m ruff check src tests
"$VPY" -m ruff format --check src tests
"$VPY" -m mypy src
"$VPY" -m pytest --cov=research --cov-report=term-missing
VPY="$VPY" bash tools/secret-guard.sh scan --git-history
