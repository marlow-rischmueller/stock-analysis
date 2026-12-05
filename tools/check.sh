#!/usr/bin/env bash
# Offline-Prüfung; der gemeinsame Runner filtert stdout UND stderr aller Schritte.
set -euo pipefail
# Bootstrap-Fehler nur generisch melden, bevor der Filter einsatzbereit ist.
exec 2>/dev/null
trap 'rc=$?; printf "%s\n" "Fehler: Offline-Prüfung fehlgeschlagen."; exit "$rc"' ERR
script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
python -I -S -u "$script_dir/secret-output.py" check
