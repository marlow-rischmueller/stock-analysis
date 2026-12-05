#!/usr/bin/env bash
# Paket-Worktree anlegen: wt-new.sh <paket> <branch> [<basis>] [--venv dir1,dir2]
# --venv: Windows-Junctions auf die venvs des Hauptverzeichnisses (<dir>/.venv). Vor dem Entfernen wt-done.sh nutzen!
set -eu
paket=$1; branch=$2; base=${3:-$(git branch --show-current)}; venvs=""
[ "${4:-}" = "--venv" ] && venvs=$5
[ "${3:-}" = "--venv" ] && { base=$(git branch --show-current); venvs=$4; }
wt=".local/worktrees/$paket"; B='\'; winwt=${wt//\//$B}
git worktree add -q -b "$branch" "$wt" "$base"
IFS=, ; for d in $venvs; do
  mkdir -p "$wt/$d"
  cmd //c "mklink /J ${winwt}${B}${d}${B}.venv ${d}${B}.venv" >/dev/null
done
echo "Worktree $wt auf $branch (Basis $base) angelegt."
