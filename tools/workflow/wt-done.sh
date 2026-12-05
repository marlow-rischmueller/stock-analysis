#!/usr/bin/env bash
# Paket mergen und aufräumen: wt-done.sh <paket> <branch> "<merge-nachricht>" [--venv dir1,dir2] [--no-merge]
# Löst zuerst venv-Junctions (sonst würde das Entfernen die echte venv leeren), dann worktree remove, prune, branch -d.
# Nie erzwungen: ein nicht gemergter Branch bleibt bestehen (branch -d verweigert).
set -u
paket=$1; branch=$2; msg=$3; shift 3; venvs=""; merge=1
while [ $# -gt 0 ]; do case $1 in --venv) venvs=$2; shift 2;; --no-merge) merge=0; shift;; *) shift;; esac; done
wt=".local/worktrees/$paket"; B='\'; winwt=${wt//\//$B}
[ -n "$(git -C "$wt" status --short)" ] && { echo "Worktree nicht sauber – abgebrochen."; exit 1; }
if [ $merge = 1 ]; then git merge --no-ff -q "$branch" -m "$msg" || { echo "Merge fehlgeschlagen."; exit 1; }; git log --oneline -1; fi
IFS=, ; for d in $venvs; do cmd //c "rmdir ${winwt}${B}${d}${B}.venv" >/dev/null 2>&1; done; unset IFS
git worktree remove "$wt" 2>&1 | tail -1
git worktree prune
git branch -d "$branch" || echo "Branch $branch bleibt (nicht gemergt) – im Handoff begründen."
[ -d "$wt" ] && echo "Hinweis: Restordner $wt (z. B. gesperrte Sandbox-Dateien) – in BEREINIGUNG.md notieren, nicht mit Gewalt löschen."
exit 0
