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

Windows-Logs werden auch als UTF-8 mit BOM und UTF-16 LE/BE mit oder ohne BOM
geprüft. Ausgewählte `.env`-Schlüssel sind wie bei `Settings` unabhängig von
Groß-/Kleinschreibung; bei mehrfacher Zuweisung gilt die letzte.
Beide Shell-Werkzeuge verwenden `tools/secret-output.py`: stdout und stderr
jedes Prüfschritts werden zusammengeführt, zeilenweise maskiert und sofort
ausgegeben. Der Filter liest denselben Laufzeitkontakt aus der ausgewählten
Temp-/Hauptrepo-Konfiguration und maskiert auch Groß-/Kleinschreibung und
URL-Kodierung. UTF-8 und Windows-UTF-16 werden als lesbares UTF-8 ausgegeben.
Der erste fehlgeschlagene Schritt beendet den Lauf mit seinem Exitcode.
Der Standardbibliotheks-Filter startet mit `python -I -S` aus dem PATH;
`VPY` wählt weiterhin den Interpreter der Prüfwerkzeuge. Bootstrap-Fehler
und nicht lesbare Filter-Konfigurationen werden ausschließlich generisch
gemeldet; bei defekter Konfiguration starten keine ungefilterten Werkzeuge.
Im pre-commit-Lauf steht `secret-guard` zuerst und beendet bei einem Fund
mit `fail_fast` den Lauf vor `research-check`.

Nur `check.sh` aktiviert beim Historien-Scan `--ignore-test-contact`: Der
reservierte synthetische SEC-Testkontakt wird dort ignoriert, weil ältere
Git-Blobs bereits Testfixtures mit diesem Wert enthalten. Ein Umbau aktueller
Fixtures würde diese Historie nicht bereinigen. Andere Werte und Schlüssel
bleiben geschützt. Ohne diese explizite Option sowie bei Staging- und
Dateiscans wird auch der Testkontakt weiterhin erkannt; für Dateiscans ist
die Option unzulässig.
