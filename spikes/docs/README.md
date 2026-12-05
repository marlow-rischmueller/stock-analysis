# M1.4 – lokaler Dokumentkonverter (Spike, nicht produktiv)

Offline-Harness für SEC-HTML und PDFs. Keine Downloads, OCR, KI, Datenbank oder
Chunking/RAG. Originale bleiben unverändert. Kein Zugriff auf `.env` oder Settings.
Die im Extra `spikes` gepinnten Bibliotheken werden vom Manager bereitgestellt:
MarkItDown PDF 0.1.10, pypdf 7.2.0, PyMuPDF 2.2, pdfplumber 0.11.11.
**PyMuPDF: AGPL, ausschließlich für diesen Spike; keine Produktivübernahme.**

Aus dem Repository mit der vorhandenen Python-Umgebung (Manager-Lauf, lokale Dateien):

```bash
python -m spikes.docs.convert --in <SEC-Archivordner> <IR-PDF-Ordner> --out var/spikes/docs/
python -m spikes.docs.compare var/spikes/docs/ --out var/spikes/docs/vergleich-1.md --checks <checks.json>
```

`--in` akzeptiert mehrere Dateien und rekursiv durchsuchte Ordner. Erkannt werden
`.html`, `.htm`, `.pdf` und dieselben Endungen mit `.gz` (Großschreibung erlaubt).
Gzip wird anhand der Magic-Bytes entpackt, auch bei einer Datei namens `filing.htm`:
SEC-Rohdateien behalten oft die HTML-Endung trotz gzip-Inhalt. Kein temporäres PDF
auf der Platte: Seitentrennung und Dekompression erfolgen im RAM.
Der Ausgabeordner wird bei rekursiver Eingabesuche ausgeschlossen.

`--engines markitdown pypdf pymupdf pdfplumber` ist der Standard für PDFs;
Teilmenge wählbar. HTML verwendet MarkItDown, sofern ausgewählt, und immer den
stdlib-Fallback `html.parser`. Keine PDF-Engine wird auf HTML angewendet.
Je Aufruf entsteht ein neues `run-<uuid>` mit `manifest.json` und numerisch
benannten UTF-8-Markdown-Dateien je Dokument × Engine × Versuch (zwei Versuche).
Nummerierung verhindert Namenskollisionen verschiedener Quellordner. Das Manifest
enthält absolute Originalpfade, SHA-256 der unveränderten Originalbytes, Engine-
Versionen, UTC-Laufzeitpunkt, Ausgabepfade, Ausgabehashes und Messwerte.
Bestehende Läufe und Berichte werden nicht überschrieben; neue Berichtsnamen wählen.
Einzelne Konvertierungsfehler bleiben generisch im Manifest, andere Dateien laufen
weiter. CLI-Exitcode 0 heißt archivierter Lauf, auch bei Einzelfehlern; 1 bedeutet
Start-/Archivfehler. Fremde Parserdiagnostik wird während der Konvertierung unterdrückt.

MarkItDown benutzt ausschließlich `HtmlConverter`/`PdfConverter` aus der lokal
installierten Bibliothek. Kein `MarkItDown`-Dispatcher, keine URL-Konvertierung,
Plugins, Bildkonverter, LLM-Clients oder Cloud-Konfiguration. Der installierte
Konvertercode wurde lokal geprüft; HTML parst Bytes, PDF extrahiert lokal.
Zusätzlich sperrt der sequentielle Lauf Python-Socket-Verbindungen und DNS-Auflösung
und stellt sie danach wieder her. Nicht als parallele Bibliotheksfunktion verwenden.
HTML-Ressourcen/Links werden nicht abgerufen; Inhalte lösen keine Befehle aus.

PDF: `<!-- page N -->` bezeichnet ausschließlich physische Seiten ab 1, inklusive
leerer Seiten. MarkItDown bekommt per pypdf jede Seite einzeln als In-Memory-PDF;
die anderen Engines liefern native Seiten. HTML erhält keine Seitenzahlen.
Item-Überschriften am Zeilen-/Blockanfang werden als `<!-- section Item 1A -->`
verankert (Nummern 1–99, optionale Buchstaben A–C, Punkt nach Nummer). Inline-
Fettdruck wird in erkannten Item-Zeilen entfernt, damit der Wortlaut zusammenhängt.
Das ist eine Heuristik: Inhaltsverzeichnisse können zusätzliche Treffer liefern;
verschachtelte oder ungewöhnlich formatierte Überschriften können fehlen.
Kein Anspruch auf vollständiges SEC-HTML-Rendering. Der stdlib-Fallback nimmt UTF-8
an und ersetzt defekte Bytes; MarkItDown verwendet seine lokale HTML-Erkennung.

Messung: Sekunden pro Versuch inklusive Lesen, Entpacken, Extraktion und Schreiben;
`tracemalloc`-Spitze in Bytes (Python-Allokationen, **kein vollständiger Prozess-RAM**,
native Bibliotheken können mehr belegen). Erste Verwendung enthält Importkosten,
Folgeläufe profitieren vom Import-/Dateicache. Keine isolierten Kaltstart-Benchmarks.
Vergleich je Archiv, Dokument und Engine: Erfolge/Versuche, Fehleranzahl,
Zeitmittel, RAM-Maximum, minimale Zeichen-/Wortzahl, echte Seitenanker,
gemeinsame Abschnittsanker, minimale Zahl Markdown-Tabellen und Stabilität.
Stabil nur bei zwei Erfolgen mit identischen Original-/Ausgabehashes und passender
Dateiintegrität. Der Vergleich öffnet nur Archive, keine Originale.

Prüfliste als UTF-8-JSON, Dokumentname oder absoluter Originalpfad → Pflichtphrasen:

```json
{"filing.htm": ["Item 1A.", "13,380"], "report.pdf": ["Revenue", "13,380"]}
```

Bei gleichen Dateinamen absolute Pfade verwenden; der volle Pfad hat Vorrang.
Phrasen werden wörtlich und unter Beachtung der Großschreibung gesucht, nur
Whitespace wird normalisiert. Ein Treffer muss in beiden Versuchen vorhanden sein.
Markdown-Auszeichnungen bleiben Teil des Vergleichstexts (außer Item-Zeilen);
Phrasen über Formatgrenzen können deshalb fehlen. Fehlende Phrasen erscheinen
als offene Checkboxen. Ohne Prüfliste: Anteil `nicht geprüft`, keine Qualitätsaussage.
Tabellenzahl zählt Markdown-Trennzeilen. Rein numerische Pflichtphrasen werden
zusätzlich in Tabellenzeilen gesucht (`table_checks_found/total`). Der Fund einer
Zahl in Fließtext bedeutet keinen Tabellenerhalt. pypdf/PyMuPDF liefern hier nur
Text; pdfplumber hängt erkannte Rastertabellen als Markdown an den Seitentext an
(dadurch sind Tabelleninhalte dort doppelt vorhanden). Kein Layout-/Zellenbeweis.

Offline-Fixtures unter `tests/spikes/test_docs.py`: selbst erzeugtes dreiseitiges
PDF mit festen Seitensätzen und Rastertabelle, SEC-artiges HTML, gzip mit/ohne
`.gz`-Endung, defektes PDF; zusätzliche Prüfungen für Hashänderung, Pfadgrenzen,
Originalerhalt, Netzsperre, Diagnoseunterdrückung und CLI. Keine realen Finanzdaten.
Offen für den Manager: echte lokale 10-K/10-Q und IR-PDFs samt manuell bestimmten
Pflichtphrasen vergleichen; Ressourcen und Qualität erst danach bewerten.
Vorläufiger Vorschlag: MarkItDown für HTML, seitenweise PDF-Extraktion beibehalten;
PDF-Engine erst nach realer Tabellen-/Belegprüfung wählen.
