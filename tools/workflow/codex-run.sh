#!/usr/bin/env bash
# Codex-Lauf mit festen Dateinamen. Im Claude-Code-Hintergrundmodus starten (Prozessende meldet sich selbst),
# nie mit nohup/& und Warteschleife.
#   codex-run.sh impl   <name> <worktree>            Auftrag .local/prompts/<name>.md, schreibend
#   codex-run.sh review <name> <worktree>            nur prüfen, workspace-write für Testtemp (E41)
#   codex-run.sh resume <name> <worktree> <session-id> "<text>"
# Ergebnis: .local/reviews/<name>.out (Bericht) und .log (Protokoll).
# Modell/Effort (E127): CODEX_MODEL, CODEX_EFFORT; Standard für neue Läufe gpt-6.2-sol/medium. Resume übergibt immer
# ausdrücklich Modell und Effort: ohne Umgebungswert die Konfiguration der Ursprungssession (Lauftabelle, sonst Log-Kopf),
# damit kein Rückfall auf ~/.codex/config.toml entsteht. Jeder Lauf schreibt eine Zeile nach
# .local/metriken/codex-laeufe.tsv (nicht getrackt, E129): Zeit, Modus, Name, Modell, Effort, Session, Exit,
# gemeldetes Modell, gemeldeter Effort.
set -u
mode=${1:?impl|review|resume}; name=${2:?name}; wt=${3:?worktree}
git_common_dir=$(git -C "$wt" rev-parse --path-format=absolute --git-common-dir) || exit 1
root=${git_common_dir%/.git}
# TOML-Basisstring: Backslashes und Anführungszeichen im absoluten Pfad maskieren.
toml_git_dir=${git_common_dir//\\/\\\\}
toml_git_dir=${toml_git_dir//\"/\\\"}
writable_roots="sandbox_workspace_write.writable_roots=[\"$toml_git_dir\"]"
prompts="$root/.local/prompts"; out="$root/.local/reviews"; metrics="$root/.local/metriken"
runs="$metrics/codex-laeufe.tsv"; mkdir -p "$out" "$metrics"
model=${CODEX_MODEL:-}; effort=${CODEX_EFFORT:-}
if [[ "$mode" == resume ]]; then
  sid=${4:?session-id}; text=${5:?text}
  if [[ -z "$model" || -z "$effort" ]]; then
    orig_model=""; orig_effort=""
    if [[ -f "$runs" ]]; then
      line=$(awk -F'\t' -v s="$sid" '$6 == s && $2 != "resume"' "$runs" | tail -n 1)
      orig_model=$(printf '%s' "$line" | cut -f4); orig_effort=$(printf '%s' "$line" | cut -f5)
    fi
    if [[ -z "$orig_model" || -z "$orig_effort" ]]; then
      log=$(grep -l -s -F "session id: $sid" "$out"/*.log | head -n 1)
      if [[ -n "$log" ]]; then
        orig_model=${orig_model:-$(sed -n 's/^model: //p' "$log" | head -n 1)}
        orig_effort=${orig_effort:-$(sed -n 's/^reasoning effort: //p' "$log" | head -n 1)}
      fi
    fi
    if [[ -z "$orig_model" || -z "$orig_effort" ]]; then
      echo "WARNUNG: Ursprungskonfiguration der Session unbekannt, Standard wird verwendet." >&2
    fi
    model=${model:-${orig_model:-gpt-6.2-sol}}; effort=${effort:-${orig_effort:-medium}}
  fi
fi
model=${model:-gpt-6.2-sol}; effort=${effort:-medium}
echo "konfiguration: $mode $name model=$model effort=$effort"
cd "$wt" || exit 1
case "$mode" in
  impl)   codex exec -m "$model" -s workspace-write -c "$writable_roots" -c model_reasoning_effort="$effort" -c approval_policy="never" -o "$out/$name.out" - < "$prompts/$name.md" > "$out/$name.log" 2>&1 ;;
  review) codex exec -m "$model" -s workspace-write -c model_reasoning_effort="$effort" -c approval_policy="never" -o "$out/$name.out" - < "$prompts/$name.md" > "$out/$name.log" 2>&1 ;;
  resume) codex exec resume "$sid" -m "$model" -c "$writable_roots" -c model_reasoning_effort="$effort" -c approval_policy="never" -o "$out/$name.out" "$text" > "$out/$name.log" 2>&1 ;;
  *) echo "unbekannter Modus: $mode" >&2; exit 2 ;;
esac
rc=$?
echo "exit $rc"
grep -m1 -o "session id: [0-9a-zA-Z-]*" "$out/$name.log"
got_sid=$(sed -n 's/^.*session id: \([0-9a-zA-Z-]*\).*$/\1/p' "$out/$name.log" | head -n 1)
got_model=$(sed -n 's/^model: //p' "$out/$name.log" | head -n 1)
got_effort=$(sed -n 's/^reasoning effort: //p' "$out/$name.log" | head -n 1)
printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$mode" "$name" "$model" "$effort" \
  "$got_sid" "$rc" "$got_model" "$got_effort" >> "$runs"
if [[ -n "$got_model" && "$got_model" != "$model" ]] || [[ -n "$got_effort" && "$got_effort" != "$effort" ]]; then
  echo "HINWEIS: Codex meldet model=$got_model effort=$got_effort (angefordert $model/$effort)."
fi
if [[ "$rc" -ne 0 ]]; then
  tail -n 40 "$out/$name.log" | grep -i -m1 "usage limit" && echo "LIMIT: Resetzeit siehe oben, danach resume derselben Session."
fi
exit $rc
