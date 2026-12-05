#!/usr/bin/env bash
# Gleiche lokale Python-Umgebung wie check.sh, auch im verknüpften Worktree.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
if [[ -z "${VPY:-}" ]]; then
    common_dir="$(git rev-parse --path-format=absolute --git-common-dir)"
    VPY="$(dirname "$common_dir")/.venv/Scripts/python.exe"
fi
export PYTHONPATH="$PWD/src"
env_args=()
if [[ -n "${SECRET_GUARD_ENV_FILE:-}" ]]; then
    env_args=(--env-file "$SECRET_GUARD_ENV_FILE")
fi
exec "$VPY" -m research.secret_guard "${env_args[@]}" "$@"
