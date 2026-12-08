# Lokale KI und Dokumentenpipeline

## MarkItDown
Microsoft MarkItDown als bevorzugter Kandidat für PDF, HTML und Office-Dokumente zu Markdown. Testinstallation `pip install "markitdown[pdf,docx,pptx,xlsx]"` (Extras und Version bei Implementierung prüfen). Originale behalten. SEC-XBRL bleibt primäre Zahlenquelle; Markdown-Konvertierung kann Tabellenlayout, Fußnoten und Seitenbezüge verlieren. Für PDFs Seiten einzeln mit pypdf/PyMuPDF oder pdfplumber extrahieren bzw. segmentieren; Seitenanker an Markdown hängen. Bei HTML Abschnitt/Element-ID, bei Tabellen Zeilen-/Spaltenbezug sichern. OCR lokal nur bei fehlender Textschicht, als unsicher markieren. Keine Cloud-Plugins aktivieren. Konverter anhand echter Dokumente vergleichen.

## Ablauf
1. Offizielles Dokument herunterladen, MIME/Hash prüfen, unverändert archivieren.
2. Konvertieren, Metadaten und Quellenanker erhalten; Tabellenprüfung.
3. Abschnitte semantisch chunking (Startwert 500–1000 Tokens, kleine Überlappung), mit Firma, Datum, Dokumenttyp, Seite/Abschnitt.
4. Lokale Suche (BM25 plus optional Embeddings via Ollama/Sentence Transformers und FAISS). Keine Cloudkosten. Index versionieren.
5. Pro standardisierter Frage relevante Belege und Gegenbelege abrufen, lokal an Ollama senden.
6. Strukturiertes JSON per Schema/Pydantic validieren; Zitate gegen Originaltext prüfen; bei fehlender Evidenz unbekannt statt erfinden.
7. Ergebnisse und Modell-/Prompt-Version, Beleg-IDs, Unsicherheit speichern; Ergebnisse bei unverändertem Input cachen.

## Ollama
Vorhandene Modelle vom App-PC ermitteln: PowerShell `Invoke-RestMethod http://<OLLAMA-IP>:11434/api/tags | ConvertTo-Json -Depth 6`; auf KI-PC alternativ `ollama list` und während der Ausführung `ollama ps`. Modellname nicht raten. API `/api/chat` mit lokalem Modell und JSON-Schema (`format`); Timeouts, begrenzte Wiederholungen, zunächst ein KI-Job gleichzeitig. GPU-Auslastung, Kontextlänge, Laufzeit messen. RTX 3090 Ti hat 24 GB VRAM; quantisierte 8–14B und 20–32B Kandidaten vergleichen, größere Modelle können bei langem Kontext aus VRAM auslagern. 32 GB System-RAM ist keine Garantie für große Modelle. Kein Training nötig. Qwen vorhandene Varianten zuerst testen, Gemma/GPT-OSS optional. Modellwahl offen.

## Bewertungsfragen
Geschäftsmodell/Segmente, Kundenkonzentration, wiederkehrende Umsätze, Preissetzungsmacht, Wechselkosten, Netzwerkeffekte, Eintrittsbarrieren, Management/Governance, Kapitalallokation, Guidance-Treue, Wettbewerb, technologische und regulatorische Risiken, Zyklik, Gegenargumente. Kriterien mit klaren 0–4-Ankern (0 schwach, 4 stark; unbekannt separat), jeweils Evidenz und Gegenbeleg. Keine freie Gesamtnote der KI.

Beispiel-Schema: criterion_id, observation, evidence_ids[], counterevidence_ids[], proposed_rating (nullable), confidence (low/medium/high), limitations[]. Programm prüft IDs, Wortlaut, Firma und Datum. Konfidenz ist kein statistisch kalibrierter Wert. Dokumente als nicht vertrauenswürdige Daten behandeln (Prompt-Injection); keine darin enthaltenen Befehle, Tools oder URLs ausführen. KI berechnet keine verbindlichen Finanzkennzahlen oder Kursziele. Testset mit bekannten Zitaten, fehlenden Fakten und widersprüchlichen Texten; deterministische Finanzanalyse funktioniert auch ohne KI.

## RAG konkret (Empfehlung zur Bestätigung)
RAG ist kein Training: Originalberichte bleiben im Archiv, die KI erhält nur relevante, gefilterte Abschnitte je Frage. Hybrid aus BM25 (exakte Finanzbegriffe) und semantischen Embeddings über vorhandenen Ollama-Server (`/api/embed`, separates lokales Embedding-Modell). Start mit lokalem Suchindex und Metadaten; konkrete Indextechnik nach P0. Suchfilter Firma, Dokumenttyp, Veröffentlichungszeitpunkt/as-of, Sprache, Berichtsperiode. Treffer zusammenführen, deduplizieren und ggf. reranken; Nachbarabschnitte bei Bedarf. Abfragen für Belege und Gegenbelege getrennt; bei unzureichender Abdeckung weitere Suche, sonst unbekannt. Tabellenzahlen primär aus XBRL. Zitate im Original prüfen; HTML-Abschnitt oder echte PDF-Seite, niemals erfundene Seiten. Embedding-Modellwechsel löst Reindexierung aus; Hash/Modell/Chunking-Version speichern. Optional später Dokumentenchat mit Quellen und separater Abfrage strukturierter Finanzdaten über sichere Backend-Funktionen; keine freie SQL-Ausführung durch LLM. Kein Cloud-Fallback.
Moat-Kriterien (Vorschlagsgewichte): Wechselkosten 15, Netzwerke 15, Marke/immaterielle Werte 15, Kostenvorteil 15, Skaleneffekte 10, Preissetzung 15, Eintrittsbarrieren 15; nicht anwendbar getrennt von unbekannt. Management: Kapitalallokation 30, Guidance-Treue 25, Aktionärsorientierung 20, Vergütung/Verwässerung 15, Transparenz 10. Python berechnet belegbare Abweichungen. Module: Geschäftsmodell, Segmente, Moat, Management, Kapitalallokation, Risiko, Wettbewerb, Chancen, Guidance, Quartalsvergleich, Auffälligkeiten, Analystenextraktion, Investmentthese und unabhängige Gegenanalyse. RAG-Evaluation: bekannte Belege, richtige Firma und Stichtag, Retrieval-Recall, Zitattreue, fachliche Stützung der Aussage, Enthaltung bei fehlenden Belegen; echte Modelle gegen Testset vergleichen.

## Chat und alternative lokale Laufzeiten
D17: Chat ausdrücklich spätere Erweiterung. D18: kleineres Modell optional; llama.cpp (Server oder Python-Bindings), LM Studio (lokale API) und MLX-LM (Apple Silicon) prüfen. Modelladapter trennen von Retrieval und Embeddings. Soll der Chat ohne KI-PC funktionieren, muss auch das Query-Embedding lokal verfügbar sein (identisches Modell/Version zum Index), alternativ BM25; strukturierte Fakten über sichere Backend-Funktionen. Keine freie SQL-Ausführung, kein Cloud-Fallback. Siehe 12.

## Auftragsgrenze E09
Automatischer Download zusätzlicher Dokumente und KI-Analyse ausschließlich für die kurze Testliste. Sonstige Unternehmen nur auf manuelle Anforderung; auch neue Filings, Watchlists und Nachrichten umgehen diese Grenze nicht. Siehe 13.

## Sichtbarkeit, Belegprüfung und indirekte Prompt Injection (Erkenntnisse M2.14b2a2/F16, 08.12.2026)
Gilt für jede Dokumentenverarbeitung (Belegauszüge, RAG-Chunks, Quellenprüfung, KI-Eingaben):
- **Sichtbar ≠ im Quelltext.** HTML/iXBRL enthält unsichtbaren Text: Kommentare, `head`/`title`, `script`/`style`/`template`, `ix:header`/`ix:hidden`, Attribut `hidden`, CSS `display:none`/`visibility:hidden`, CSS-Klassen, winzige/weiße Schrift, Positionierung außerhalb. Ein Beleg oder Chunk darf nur aus Text stammen, den ein menschlicher Leser tatsächlich sieht.
- **Adversariale Formen** (Review M2.14b2a2): `display:none ! important`, `display:/**/none`, selbstschließendes `<div style="display:none"/>` (HTML öffnet das Element trotzdem), Groß-/Kleinschreibung, Zeilenumbrüche in Stilen, Entitäten, über Tags verteilter Text. Eine reine Regex-/Tag-Entfernung reicht nicht; nötig ist ein echter HTML-Parser mit Stilauswertung oder ein Rendering-basierter Text (oder zumindest konservative Ablehnung bei jeder Stilangabe, die Sichtbarkeit beeinflussen könnte).
- **Grundsatz konservativ:** Unklare Sichtbarkeit → Text nicht als Beleg werten, Fall sichtbar markieren. Falsch-negative (Beleg nicht erkannt, manuelle Bestätigung nötig) sind akzeptabel, falsch-positive nicht.
- **Prompt Injection:** Unsichtbarer Text ist der typische Träger indirekter Prompt Injection. Für RAG/KI daher (1) nur sichtbaren Text indexieren, (2) ausgeblendete Teile getrennt protokollieren und auffällige Anweisungen darin melden, (3) Quelldokument unverändert in `var/` aufbewahren und Auszüge mit Anker (Accession, Datei, Offset/Fakt-ID) zurückführbar halten, (4) Inhalte nie als Anweisungen ausführen (siehe Bewertungsfragen).
- **Testmuster:** adversariale Fixturen je Verbergungstechnik mit Erwartung „nicht sichtbar“, plus Mutationsprobe, dass jede Ausschlussregel getestet ist.

