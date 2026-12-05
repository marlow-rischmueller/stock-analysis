#!/usr/bin/env bash
# Auswertung eines Codex-Laufs: Bericht, Session-ID, Limit, Commits und Sauberkeit des Worktrees.
#   codex-status.sh <name> [<integrationsbranch> <paketbranch> <worktree>]
set -u
name=${1:?name}; root=$(git rev-parse --show-toplevel); log="$root/.local/reviews/$name.log"; out="$root/.local/reviews/$name.out"
echo "== Bericht"; if [ -s "$out" ]; then cat "$out"; else echo "(kein Bericht) – Protokollende:"; tail -c 1500 "$log"; fi
echo; echo "== Session"; grep -m1 -o "session id: [0-9a-f-]*" "$log" || echo "(keine)"
if limit=$(grep -i "usage limit" "$log"); then
  printf '%s\n' "$limit" | tail -1
  echo "→ LIMIT erreicht"
fi
if [ $# -ge 4 ]; then
  echo "== Commits"; git log --oneline "$2..$3"
  echo "== Worktree"; s=$(git -C "$4" status --short); [ -z "$s" ] && echo "sauber" || echo "$s"
fi
