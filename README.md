# Aktienresearch

Lokales Aktienresearch; Fachkonzept und Workflow stehen unter [docs/](docs/README.md).
Offline-Prüfung mit der vorhandenen venv: `bash tools/check.sh`.

## Vertrauliche Werte

Die lokale `.env` bleibt außerhalb von Git. Secret-Guard liest standardmäßig nur
`SEC_CONTACT_EMAIL` aus der `.env` im Hauptrepo (auch bei verknüpften Worktrees).
Leere Werte und Platzhalter wie `<kontakt-email>` werden ignoriert. Keine
Variableninterpolation; einzeilige Werte, optional mit einfachen/doppelten
Anführungszeichen und `export`, werden unterstützt.

Hooks lokal aktivieren (keine automatische Installation):

```bash
pre-commit install --hook-type pre-commit --hook-type commit-msg
```

Die Hooks prüfen Index und Commit-Nachricht, einschließlich Binärinhalten,
unabhängig von Groß-/Kleinschreibung und zusätzlich URL-kodiert. Sie verwenden
dieselbe lokale venv wie `tools/check.sh`; `VPY` kann den Interpreter überschreiben.
`check.sh` scannt zusätzlich alle über Git-Refs erreichbaren Blobs.

Direktaufruf in einer Umgebung mit installiertem Paket bzw. `PYTHONPATH=src`:

```bash
python -m research.secret_guard staged
python -m research.secret_guard staged --commit-msg-file pfad/zur/nachricht
python -m research.secret_guard scan .local/berichte .local/logs
python -m research.secret_guard scan --git-history
python -m research.secret_guard --env-file pfad/zur/test.env --key SEC_CONTACT_EMAIL scan ordner
```

`--key` ist wiederholbar und ersetzt die Standard-Schlüsselauswahl. Ausgabe:
nur Fundort und Schlüssel, keine Inhalte; auch Werte in Fundortnamen werden
maskiert. Exitcodes: `0` sauber/kein Wert, `1` Fund, `2` unvollständige Prüfung.
Der Scan verändert keine Dateien und bereinigt keine Historie. Verzeichnisscans
folgen keinen enthaltenen symbolischen Links. Nur referenzierte Git-Objekte
werden historisch geprüft. Lokale Hooks können umgangen werden.

Für isolierte Prüfungen der Shell-Werkzeuge lässt sich mit
`SECRET_GUARD_ENV_FILE` explizit eine eigene Temp-Konfiguration auswählen;
ohne diese Variable gilt der Hauptrepo-Standard. Tests verwenden ausschließlich
synthetische Temp-Dateien und benötigen kein Netzwerk.
