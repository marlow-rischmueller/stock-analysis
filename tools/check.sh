#!/usr/bin/env bash
# Offline-Prüfung; der gemeinsame Runner filtert stdout UND stderr aller Schritte.
set -euo pipefail
# Bootstrap-Fehler nur generisch melden, bevor der Filter einsatzbereit ist.
exec 2>/dev/null
trap 'rc=$?; printf "%s\n" "Fehler: Offline-Prüfung fehlgeschlagen."; exit "$rc"' ERR
cleanup() {
    rc=$?
    trap - EXIT ERR
    trap '' PIPE
    set +e
    size="$(du -sh -- "${TEMP:-}" | cut -f1)" || size=unbekannt
    printf '\nTesttemp: %s\n' "${size:-unbekannt}" || :
    exit "$rc"
}
trap cleanup EXIT
script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# git-common-dir verweist auch im Worktree auf das Hauptrepo.
common_dir="$(git -C "$script_dir/.." rev-parse --path-format=absolute --git-common-dir)"
main_repo="$(cd -- "$common_dir/.." && pwd -P)"
# MSYS kann pwd als /tmp darstellen; dessen Mount ändert sich mit TEMP.
if command -v cygpath >/dev/null 2>&1; then
    main_repo="$(cygpath -am "$main_repo")"
    script_dir="$(cygpath -am "$script_dir")"
fi
repo_temp() {
    local candidate
    [[ -n "$1" && -d "$1" ]] || return 1
    candidate="$(cd -- "$1" && pwd -P)"
    if command -v cygpath >/dev/null 2>&1; then
        candidate="$(cygpath -am "$candidate")"
    fi
    [[ "${candidate,,}/" == "${main_repo,,}/"* ]]
}
for test_temp_name in TEMP TMP; do
    if ! repo_temp "${!test_temp_name:-}"; then
        (cd -- "$main_repo" && mkdir -p -- .local/tmp/check)
        printf -v "$test_temp_name" '%s' "$main_repo/.local/tmp/check"
        export "$test_temp_name"
    fi
done
python -I -S -u "$script_dir/secret-output.py" check
