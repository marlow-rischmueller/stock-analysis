# M1.5 – Ollama-Spike (Harness v1)

Status: **OFFLINE GETESTET** mit injiziertem HTTP-Client. Keine gemessene
Modellqualität; kein Produktivadapter, RAG, Embedding, UI oder Cloud-Fallback.
Keine neuen Abhängigkeiten: Standardbibliothek (`urllib`) und vorhandenes Pydantic.
Nur der Manager startet den Live-Lauf nach Nutzerfreigabe. Dieses Paket liest
keine `.env`; die Adresse kommt explizit oder aus `OLLAMA_BASE_URL`.

```bash
python -m spikes.ollama.run --base-url http://<OLLAMA-HOST>:11434 --models <installierter-tag-1> <installierter-tag-2> --tasks <echtes-aufgabenset.json> --repeat 3 --out var/spikes/ollama/lauf-1 --think both --num-ctx 8192 16384
python -m spikes.ollama.score var/spikes/ollama/lauf-1 --out var/spikes/ollama/lauf-1/bericht.md
```

Tags exakt aus dem vorhandenen Bestand verwenden. Kandidaten stehen im
Abschnitt „Ollama-Modellkandidaten“ von `docs/PLAN.md`; keine Modellwahl durch
den Harness. Ein neuer Ausgabeordner ist erforderlich. Ein Harness-Prozess
arbeitet strikt sequenziell, ohne Threads/Paralleljobs; Manager startet nur
einen Prozess. Chat-Inferenz aktiviert notwendigerweise das installierte Modell;
es gibt keine gesonderten Lade-, Entlade-, Pull- oder Delete-Aufrufe.
Thinking wird explizit als bool gesendet (Standard `off`, `both` testet beide
Werte). Modelle ohne Thinking-Unterstützung bleiben als Fehler sichtbar;
kein stilles Umschalten. Modellbestand und API-Kompatibilität sind live offen.

Optionen: `--temperature 0`, `--timeout 300` (Sekunden je HTTP-Versuch),
`--repeat 3`, `--num-ctx 8192` sind die vorläufigen Standards aus Auftrag M1.5.
Die Gesamtdauer eines Jobs kann durch Metadaten/Retry höher sein. Bei Netzfehlern,
Timeouts und 5xx gibt es höchstens einen weiteren Versuch je API-Anfrage; sonst
keinen Retry. Kein Backoff-Parameter, kein automatisches Wiederanlaufen.
Abgeschnittene Körper und Lesefehler zählen an allen Endpunkten als Netzfehler.
Bereits gelesene Blöcke und `IncompleteRead.partial` werden unverändert mit
Hash/Bytezahl und generischem Fehler archiviert, auch bei HTTP-Fehlerantworten.
Teilantworten werden niemals als erfolgreiche JSON-Antwort bewertet.
Redirects und Proxy-Umgebungsvariablen sind deaktiviert. Der Client folgt keinen
URLs/Anweisungen aus Eingabetexten oder Antworten. Modellfähigkeiten werden
nicht geraten. Auch nach fehlgeschlagenem Chat wird `/api/ps` abgefragt.

## Aufgabenvertrag v1

Eine Datei enthält `{"version": 1, "tasks": [...]}`. Bei einem Ordner werden
alle unmittelbaren `*.json` alphabetisch geladen. IDs müssen über alle Dateien
eindeutig sein. `tasks/beispiel.json` enthält vier ausschließlich synthetische
Aufgaben über die vollständig erfundene **Beispiel AG**, je eine pro Aufgabentyp.
Es ist eine Fixture zur Funktionsprüfung; das echte Benchmarkset schreibt der
Manager. Besonders die Zusammenfassung prüft hier bewusst einen kurzen,
eindeutig erwartbaren Ausdruck; sie ersetzt keine fachliche Qualitätsprüfung.

Je Aufgabe:

- `id`, `typ`: `extraktion`, `qualitativ`, `klassifikation`, `zusammenfassung`.
- `texte`: Liste aus `{"id": "Abschnitt-ID", "text": "Originaltext"}`;
  eindeutige Abschnitts-IDs innerhalb einer Aufgabe.
- `anweisung`: Aufgabenanweisung; Texte werden als nicht vertrauenswürdige Daten
  im Prompt abgegrenzt. Nur Anweisung und Texte gehen in die Nutzernachricht.
- `schema`: JSON-Schema für ein Antwortobjekt. Der Harness sendet es unverändert
  in `format`. Die Antwortfelder `belege` (Liste von `{id,zitat}`) und
  `widerspruch` (bool) sind die feste Bewertungsvereinbarung.
- `gold.felder`: Feldname → `{"wert": ..., "vergleich": "exakt|zahl|text"}`.
  Felder sind direkte Objektschlüssel; verschachtelte Werte sind mit `exakt`
  vergleichbar. Keine automatische Ableitung des Goldstandards aus Antworten.
- `gold.erlaubte_beleg_ids`: erlaubte Teilmenge der Abschnitts-IDs.
- `gold.erforderliche_beleg_ids`: optionale Pflichtbelege (Standard leer), etwa
  Beleg **und** Gegenbeleg; in der qualitativen Fixture beide Abschnitte.
- `gold.fehlende_fakten`: Feldnamen, für die explizit JSON `null` erwartet wird.
  Nichtleere Antworten einschließlich „unbekannt“ als String zählen als
  Halluzination; ein ausgelassenes Feld erfüllt die Enthaltung ebenfalls nicht.
- `gold.widerspruch`: erwarteter boolescher Wert.

Goldstandard, Typ und interne Aufgaben-ID werden nicht in die Modellnachricht
aufgenommen. Der Benchmark ist vom Manager auf Informationslecks zu prüfen
(etwa Goldwerte in Anweisungen); die kleine Fixture benutzt absichtlich einfache
Anweisungen und dient nicht als echte Leistungsbewertung.

Unterstütztes Schema-Profil v1 (kein vollständiger JSON-Schema-Draft): `type`
(auch Union-Liste), `properties`, `required`, boolesches `additionalProperties`,
`items`, `enum`, `const`, `minimum`, `maximum`, `minItems`, `maxItems`,
`minLength`, `maxLength`; als Annotationen `title`, `description`, `$schema`.
Jedes Teilschema braucht `type`, Arrays außerdem `items`.
Unbekannte Schlüssel wie `$ref`, `oneOf`, `pattern` und Formate werden vor HTTP
abgewiesen; keine externen Schemaabrufe. Neues Profil erfordert eine neue
Prüfer-/Vertragsversion. Ungültiges JSON, doppelte Schlüssel, NaN/Infinity sowie
falsche Typen scheitern; bool wird nicht als Zahl behandelt.

## Archiv

Vor Chats: `/api/version`, `/api/tags`, einmal `/api/show` je Modell.
Nach jedem Job: `/api/ps`. Nur diese Endpunkte und `/api/chat` sind implementiert.
`raw/000000.bin` usw. enthalten unveränderte HTTP-Antwortkörper, auch HTTP-Fehler.
`manifest.json` enthält alle Versuche mit UTC-Zeit, Status, Bytezahl, SHA-256,
generischem Fehler und gemessener HTTP-Dauer, außerdem den Aufgaben-Snapshot,
versionierte Prompts, vollständige Requests/Optionen, Thinking, Digest aus Tags,
Metadatenreferenzen und die Zuordnung der Jobs zu Chat- und PS-Antworten.
Thinking-Text und alle Ollama-Messwerte bleiben in den Originalbytes erhalten.
Fehlende Metadaten bleiben unbekannt. Fremde Exception-Texte werden nie archiviert.

Nach jeder Anfrage wird ein Zwischenstand geschrieben; abgebrochene Läufe
bleiben `laufend`, fertige `beendet` (auch wenn einzelne Jobs fehlschlugen).
Kein Resume, keine transaktionale Crashgarantie. Das Archiv ist kein kryptografisch
signierter Nachweis; Hashprüfung schützt vor versehentlich veränderten Rohbytes.
Alle Lauf-Ausgaben liegen unter `--out`; Symlinks/Junctions und Pfadausbrüche
sind gesperrt. Der Scorer schreibt nur die übergebene Markdown-Datei und ihre
CSV-Schwesterdatei im selben Verzeichnis; Archivbelege sind als Ziele gesperrt.

## Bewertung v1 (vorläufige Benchmarkregeln)

Quelle und Begründung: Auftrag M1.5, `docs/04_KI_Dokumente.md` (Schema, wörtliche
Belege, Gegenbelege, Enthaltung) und `docs/PLAN.md` M1.5 (vergleichbare Aufgaben,
Thinking, Kontext, Laufzeit). Keine Finanzformel und keine kalibrierte Modellnote.
API-Referenz zur späteren Manager-Prüfung: https://docs.ollama.com/api/chat und
https://docs.ollama.com/api/ps (in diesem Offline-Auftrag nicht abgerufen).

- `exakt`: JSON-Struktur/Wert, Objektschlüsselreihenfolge ignoriert.
- `zahl`: Dezimalvergleich ohne Toleranz; `120`, `120.0`, `"120,00"` gleich.
  Ein Dezimalkomma ist erlaubt, keine Einheiten oder Tausendertrennzeichen;
  das Aufgabenschema muss Strings zulassen, wenn diese normalisiert werden sollen.
- `text`: Unicode NFKC, Casefold, zusammengefasste Leerzeichen. Keine Synonyme,
  semantische Ähnlichkeit oder automatische Fakteninterpretation.
- Jede zitierte ID muss erlaubt und jedes nichtleere Zitat exakt im zugehörigen
  Abschnitt enthalten sein (keine Normalisierung von Zitaten). Fehlende Pflicht-IDs
  sind Belegfehler. Bei erlaubten Belegen scheitert eine leere Belegliste.
  Die tatsächliche logische Stützung der Aussage erfordert zusätzlich Fachreview.
- Fehlende Fakten müssen explizit `null` sein. Widerspruch wird exakt als bool
  verglichen. Keine Bewertung unbekannter Fakten durch eine zweite KI.
- Schema-/Netzfehler erhalten 0 Gesamtpunkte. Sonst gleichgewichtetes Mittel
  der anwendbaren Komponenten: Feldtrefferquote, Belege fehlerfrei (0/1),
  Enthaltungsquote, Widerspruch richtig (0/1). Keine Schwellen oder versteckten
  Strafgewichte. Regeln pro Aufgabe über Goldstandard/Vergleich konfigurierbar.
- Stabilität = häufigste schema-konforme JSON-Antwort / alle Wiederholungen,
  Schlüsselreihenfolge ignoriert; Inhalt/Listenreihenfolge bleiben exakt.
  Fehler stimmen nie miteinander überein. Modell, Aufgabe, Thinking, Kontext
  und Temperatur werden getrennt gruppiert; eine Wiederholung ist nur 1/1.
- Tokens/s = `eval_count * 1e9 / eval_duration`; Dauer 0/fehlend → unbekannt.
  Latenz = `total_duration / 1e9`, zusätzlich HTTP-Dauer des letzten Versuchs.
  Prompt-/Eval-Zähler und Dauern sowie Ladezeit stehen unverändert in CSV.
- Auslagerung = `size_vram < size` des passenden Modells aus dem anschließenden
  PS-Snapshot. Fehlendes Modell/Messfeld → unbekannt, nie automatisch „nein“.
  Größen in Bytes, Kontext aus `context_length`; dies ersetzt kein CPU-Profiling.

Markdown zeigt Qualität je Modell/Aufgabe/Variante sowie Messwerte je Lauf;
CSV enthält alle Läufe und Einzelmetriken. Rangliste je Aufgabentyp:
arithmetischer Mittelwert über Aufgabenmittel, Fehler eingeschlossen;
Thinking/Kontext separat, Gleichstand gleicher Rang. Fehlende Messwerte
bleiben leer in CSV. Metadatenfehler sind im Archiv und PS-Fehler in CSV sichtbar.

Offen: echtes Aufgabenset, Modell-/Thinking-Unterstützung, repräsentative
Kontextlängen, fachliche Ergebnisprüfung, Live-Messungen und Modellentscheidung.
