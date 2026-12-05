#!/usr/bin/env bash
# Codex-Lauf mit festen Dateinamen. Im Claude-Code-Hintergrundmodus starten (Prozessende meldet sich selbst),
# nie mit nohup/& und Warteschleife.
#   codex-run.sh impl   <name> <worktree>            Auftrag .local/prompts/<name>.md, schreibend
#   codex-run.sh review <name> <worktree>            nur prüfen, workspace-write für Testtemp (E41)
#   codex-run.sh resume <name> <worktree> <session-id> "<text>"
# Ergebnis: .local/reviews/<name>.out (Bericht) und .log (Protokoll). Umgebung: CODEX_MODEL, CODEX_EFFORT (Standard medium).
set -u
mode=${1:?impl|review|resume}; name=${2:?name}; wt=${3:?worktree}
git_common_dir=$(git -C "$wt" rev-parse --path-format=absolute --git-common-dir) || exit 1
root=${git_common_dir%/.git}
# TOML-Basisstring: Backslashes und Anführungszeichen im absoluten Pfad maskieren.
toml_git_dir=${git_common_dir//\\/\\\\}
toml_git_dir=${toml_git_dir//\"/\\\"}
writable_roots="sandbox_workspace_write.writable_roots=[\"$toml_git_dir\"]"
model=${CODEX_MODEL:-gpt-6.1-sol}; effort=${CODEX_EFFORT:-medium}
prompts="$root/.local/prompts"; out="$root/.local/reviews"; mkdir -p "$out"
cd "$wt" || exit 1
case "$mode" in
  impl)   codex exec -m "$model" -s workspace-write -c "$writable_roots" -c model_reasoning_effort="$effort" -c approval_policy="never" -o "$out/$name.out" - < "$prompts/$name.md" > "$out/$name.log" 2>&1 ;;
  review) codex exec -m "$model" -s workspace-write -c model_reasoning_effort="$effort" -c approval_policy="never" -o "$out/$name.out" - < "$prompts/$name.md" > "$out/$name.log" 2>&1 ;;
  resume) sid=${4:?session-id}; text=${5:?text}
          codex exec resume "$sid" -c "$writable_roots" -c model_reasoning_effort="$effort" -c approval_policy="never" -o "$out/$name.out" "$text" > "$out/$name.log" 2>&1 ;;
  *) echo "unbekannter Modus: $mode" >&2; exit 2 ;;
esac
rc=$?
echo "exit $rc"
grep -m1 -o "session id: [0-9a-f-]*" "$out/$name.log"
if [[ "$rc" -ne 0 ]]; then
  tail -n 40 "$out/$name.log" | grep -i -m1 "usage limit" && echo "LIMIT: Resetzeit siehe oben, danach resume derselben Session."
fi
exit $rc
