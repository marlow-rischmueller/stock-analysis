# M1.6 – RAG-Spike (E28)

Isolierter Harness unter `spikes/rag/`; keine Antwortgenerierung, keine UI und
keine Produktivpipeline. Implementierung und Tests ausschließlich offline geprüft.
Kein Modellvergleich mit echten Dokumenten durchgeführt. Keine neuen Abhängigkeiten:
Standardbibliothek, vorhandenes Pydantic und NumPy. Keine `.env`-Lektüre.

## Eingaben und Chunking

`chunk` liest ein einzelnes M1.4-Archiv `run-*/manifest.json`. Je Dateityp wird
explizit eine Engine gewählt (`--engine pdf=pypdf --engine html=html.parser`).
Der früheste erfolgreiche Versuch dieser Engine wird verwendet; fehlende Ergebnisse
führen zu einem Fehler. Originaldokumente werden nicht geöffnet. Markdown-Hashes
werden geprüft; doppelte Quelldokument-Hashes sind unzulässig (eindeutiges Korpus).

`--meta` enthält ein JSON-Objekt, dessen Schlüssel exakt den `document`-Werten im
M1.4-Manifest entsprechen. Werte sind beispielsweise:

```json
{
  "synthetisch.pdf": {
    "firma": "Beispiel AG",
    "dokumenttyp": "10-K",
    "datum": "2025-01-01"
  }
}
```

Ohne Metadaten bleiben Firma, Datum und Dokumenttyp `null`. Seiten und Abschnitte
stammen ausschließlich aus `<!-- page N -->` und `<!-- section … -->` wie in M1.4.
Ohne Marker bleiben die Anker `null`. Ein Abschnitt gilt bis zum nächsten
Abschnittsmarker, auch über Seitenwechsel. Chunks überschreiten weder Seiten-
noch Abschnittsgrenzen. Fehlende Seiten werden niemals ergänzt.

Startwerte: **600 Wörter, 80 Wörter Überlappung**, konfigurierbar über `--size`
und `--overlap`. Wörter sind eine grobe Token-Näherung zum Zielbereich 500–1000
Tokens aus `docs/04_KI_Dokumente.md`, keine gemessenen Modelltoken.
Absätze begrenzen Fenster bevorzugt; kurze Seiten/Absätze erzeugen kürzere Chunks.
Überlappung gilt innerhalb einer Seite/eines Abschnitts, nicht über Marker hinweg.
Große Tabellen werden ohne spezielle Tabellenheuristik wie Text behandelt.

`char_start`/`char_end` sind halb offene Unicode-Zeichenbereiche im unveränderten
Markdown; `word_start`/`word_end` zählen Leerraumwörter ohne Marker, dokumentweit.
Die Chunk-ID ist `Quelldokument-SHA256:char_start:char_end`. Das Ergebnis speichert
`rag-word-v1`, Fensterparameter und Quellenhashes (Original und Markdown).

## Index und Verfahren

BM25 wird aus dem gespeicherten Korpus rekonstruiert, ohne externen Suchindex.
Tokenisierung: Unicode-Kleinschreibung, Buchstaben und Zahlen; `1.234,56`, `12.5`
und `7,2` bleiben jeweils ein Token. Keine Stoppwörter/Stemming, Querybegriffe
werden einmal gezählt. Okapi mit `k1=1.2`, `b=0.75`, beide konfigurierbar:

`IDF(t) = ln(1 + (N - df(t) + 0.5)/(df(t) + 0.5))`

`score = Σ IDF(t) * tf(t)*(k1+1)/(tf(t)+k1*(1-b+b*dl/avgdl))`

Quelle: Stephen Robertson und Hugo Zaragoza (2009), *The Probabilistic Relevance
Framework: BM25 and Beyond*, Foundations and Trends in Information Retrieval 3(4),
333–389, DOI **10.1561/1500000019**. Positive IDF-Variante als vorläufige Wahl;
Parameter werden im Manifest erhalten.

Dense verwendet Kosinusähnlichkeit. Nullvektoren erhalten Score 0. Gleichstände
folgen der Korpusreihenfolge. RRF addiert `1/(k+Rang)`, Rang beginnt bei 1,
`k=60` ist über `--rrf-k` konfigurierbar. Für Hybrid werden ausschließlich positive
BM25-/Dense-Treffer fusioniert; reine Nulltreffer erzeugen keine künstliche Evidenz.
Quelle: Gordon V. Cormack, Charles L. A. Clarke und Stefan Buettcher (2009),
*Reciprocal Rank Fusion Outperforms Condorcet and Individual Rank Learning Methods*,
SIGIR, 758–759, DOI **10.1145/1571941.1572114**.

Ollama-Anfragen sind sequenziell, Index-Batches standardmäßig 16 Texte,
`truncate=false` (kein stiller Textverlust), maximal ein Retry bei Netzwerk-/
Lesefehlern oder HTTP 5xx. HTTP-Client, Redirectsperre, Teilantwortbehandlung und
JSON-Prüfer werden aus M1.5 importiert. Erlaubt sind ausschließlich `/api/version`,
`/api/tags`, `/api/embed`; keine Modellinstallation. `:latest` kann beim Modellnamen
entfallen. Version/Tags und sämtliche Embed-Antworten, einschließlich Fehlerbytes,
werden unverändert mit SHA-256 archiviert. Fehlende Digests verhindern den Lauf
dieses Modells; Fehler eines Modells lassen BM25 und andere Modelle weiterlaufen.
Query und Index müssen denselben Tags-Digest besitzen; sonst keine Dense-Auswertung.
Vektoren liegen als `.npy` ohne Pickle vor; Manifest und Korpus halten Modell,
Digest, Dimension, Chunk-IDs, Chunking-Version, Parameter und Datei-Hashes fest.

## Evaluation

Schema für das echte, vom Manager zu erstellende Fragenset (hier nur synthetisch):

```json
{
  "version": 1,
  "questions": [
    {
      "id": "beleg",
      "frage": "Wie lautet das synthetische Risiko?",
      "filter": {"firma": "Beispiel AG", "document": "synthetisch.pdf"},
      "relevante_anker": [{"document": "synthetisch.pdf", "page": 3, "section": "Risiko"}],
      "fehlt": false
    },
    {
      "id": "fehlend",
      "frage": "Welches unbekannte Produkt wird 2040 verkauft?",
      "relevante_anker": [],
      "fehlt": true
    }
  ]
}
```

Alternativer Goldanker: `{"phrase": "Pflichtphrase"}` oder mit zusätzlichem
`document`. Innerhalb eines Ankers müssen alle angegebenen Kriterien stimmen.
Filter wirken vor Ranking/Fusion; BM25-IDF bleibt auf dem gesamten Korpus berechnet.
Recall@3/5/10 misst den Anteil getroffener Goldanker (ein Treffer je Anker genügt);
MRR ist der Kehrwert des Rangs des ersten passenden Chunks. Nicht im Korpus
gefundene Goldanker bleiben im Recall-Nenner. Recall/MRR werden vor Enthaltung
gemessen; bei `fehlt` sind sie `null`, diese Fragen zählen separat zur Enthaltung.

Schwellen müssen explizit in einer JSON-Datei angegeben werden, beispielsweise
`{"bm25": 0.1, "dense": 0.1, "hybrid": 0.01}`. Dies sind **synthetische
Fixturewerte**, keine Empfehlung für echte Daten. Optional überschreibt z. B.
`"dense:bge-m3": 0.4` die Verfahrensschwelle. Enthaltung gilt bei leerer
Treffermenge oder Top-Score **unter** der Schwelle, nicht bei Gleichheit.
Es gibt keine automatische Kalibrierung. Schwellenwahl bleibt offen.

`report.md` und `report.csv` enthalten Retrievalmetriken und Messwerte;
`manifest.json` enthält zusätzlich Rankings, Fragen, Fehler, Schwellen und Hashes.
Query-Latenzen umfassen lokale Bewertung bzw. Embed-Anfrage samt Roharchivierung,
bei Hybrid zusätzlich BM25 und Fusion. Embedding-Dauer betrifft die Indexierung
des jeweiligen Modells inklusive Archivierung, bei BM25 0. Indexgröße zählt
`chunks.json` und Vektordateien ohne Rohantworten/Messmanifest; BM25 nutzt den
gespeicherten Korpus. Fehlerhafte Modell-/Queryläufe sind im Manifest sichtbar und
gehen nicht als erfolgreiche Dense-Messungen ein. Nur erfolgreiche Fragen werden
je Verfahren gemittelt (Anzahl im Bericht beachten).

## CLI-Beispiele (Live nur durch den Manager)

Jedes `--out` bezeichnet einen **neuen** Laufordner. Vorhandene Ordner werden
abgelehnt; Schreibpfade liegen ausschließlich darunter. Symlinks/Junctions und
Manifest-Pfadausbrüche sind gesperrt. M1.4-Archive bleiben unverändert.
Die folgenden Pfade sind Platzhalter; hier wurde kein Live-Aufruf ausgeführt.

```bash
python -m spikes.rag.chunk --archive /pfad/run-ID --engine pdf=pypdf --engine html=html.parser --meta /pfad/meta.json --out /pfad/rag-chunks-01
# Ohne --models vollständig offline: nur BM25.
python -m spikes.rag.index --chunks /pfad/rag-chunks-01/chunks.json --out /pfad/rag-index-01 --base-url http://OLLAMA-IP:11434 --models bge-m3 qwen3-embedding:0.6b embeddinggemma --batch 16
python -m spikes.rag.eval --index /pfad/rag-index-01 --questions /pfad/fragen.json --thresholds /pfad/schwellen.json --out /pfad/rag-eval-01 --base-url http://OLLAMA-IP:11434 --rrf-k 60
```

Offline-Tests: `tests/spikes/test_rag.py` enthält das synthetische Drei-Seiten-
Markdown, handberechnete BM25-/RRF-Ergebnisse und feste Fake-Embedding-Vektoren.
Keine echte Query beantwortet; Zitattreue ist hier nur über Marker/Pflichtphrasen
geprüft, fachliche Stützung und Widersprüche brauchen das echte Fragenset.
