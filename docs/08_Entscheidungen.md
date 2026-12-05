# Entscheidungslog

| ID | Status | Entscheidung |
|---|---|---|
| D01 | bestätigt | Lokale Python-Lösung als Zielrichtung; Windows wahrscheinlich |
| D02 | bestätigt | Separater bestehender Ollama-PC im LAN, RTX 3090 Ti, 32 GB RAM |
| D03 | bestätigt | USA zuerst, Europa danach, Welt später |
| D04 | bestätigt | Anlagehorizont 5+ Jahre; kurzfristig später |
| D05 | bestätigt | Offizielle Berichte bevorzugt; Yahoo interessant; Analystenmodul erwünscht |
| D06 | bestätigt | Claude Code und Codex übernehmen primär Entwicklung |
| D07 | vorgeschlagen | Streamlit, DuckDB, Python-Provider, Plotly, Git, Markdown |
| D08 | vorgeschlagen | MarkItDown plus seitenbezogener Fallback; XBRL für Zahlen |
| D09 | vorgeschlagen | Quantitative Analyse getrennt von KI und externem Konsens |
| D10 | vorgeschlagen | Null Pflichtabos, lokale KI ohne Cloud-Fallback, keine öffentlichen Ports |
| D11 | vorgeschlagen | Ein koordinierter Writer, persistente Jobs, Browser-MVP |

## Offene Fragen
- App-PC CPU/RAM/Speicher, Windows-Version, Betriebszeiten, IP/Hostname; Ollama-IP, Version und verfügbare Modell-Tags, Kontextlänge.
- SEC-Kontaktadresse für User-Agent, Internetzugriff, Datenlizenzbedingungen, Auswahl der ersten Testfirmen.
- Exakte Kennzahlendefinitionen, Branchenprofile, Score-Grenzen, Mindestabdeckung, DCF-Defaults, Risikoskala.
- Datenanbieter für belastbare Einzelkursziele, zulässige IR-Automatisierung; kostenlose Abdeckung praktisch prüfen.
- Authentifizierung für LAN, Backup-Ort, UI-Sprache (Deutsch naheliegend; englische Originalbelege beibehalten), Benachrichtigungen und Exportformate.

Stand 05.12.2026: Detailfragen (Definitionen, Grenzen, Defaults) entscheiden die Agenten gemäß E25; Hostdaten werden in M1.1 gemessen; SEC-Kontakt ergänzt der Nutzer (E23); Ollama-Adresse in lokaler `.env` (E24). Keine dieser offenen Fragen verhindert die Konzeptplanung. Kein Zugriff auf tatsächliche PCs oder Datenfeeds getestet. Entscheidungen mit Datum und Begründung ergänzen, sobald Nutzer sie bestätigt oder Tests sie klären.

## Nutzerentscheidungen 2026-12-04 (E01–E08 angenommen)
| ID | Status | Entscheidung |
|---|---|---|
| E01 | bestätigt | Breite Kennzahlen- und Rohdatenhaltung unabhängig von UI/Score, möglichst 10 Jahre und TTM; versionierter Katalog |
| E02 | bestätigt | Separate Scores, optionaler Investment Score, veränderbare Gewichte, einfache verständliche Bewertungsmethoden zusätzlich, Buffett-inspirierte Methode |
| E03 | bestätigt | Sektorbasierte Profile, Unterkategorien bei Bedarf, Peer Groups, Nicht-Finanzunternehmen zuerst |
| E04 | bestätigt | 10-Jahres-DCF, Szenarien, Reverse DCF, Sensitivität, Renditeprojektion; Monte Carlo vorerst weglassen |
| E05 | bestätigt | Standardisierte KI-Module, Quellenpflicht, Gegenanalyse, Dokumentenvergleich; RAG konkret angefragt |
| E06 | bestätigt | Strikte Backend-/Frontend-Trennung, Streamlit zunächst, UI-Feedback nach klickbarer Version |
| E07 | bestätigt | Versionierte Datenhaltung, DuckDB bevorzugt, SQLite bei Bedarf, lokales Archiv |
| E08 | bestätigt | Qualitätssicherung und verbindliches Test Driven Development |
| D12 | bestätigt | Erklärbarkeit, Überprüfbarkeit, Belegbarkeit und möglichst reproduzierbare Historie |
| D13 | vorgeschlagen | FastAPI ab MVP, Streamlit nur API-Client |
| D14 | vorgeschlagen | Hybrid-RAG, konkrete Indextechnik und Embedding-Modell nach Benchmark |
| D15 | vorgeschlagen | Buffett-Owner-Earnings-Modell und einfache Bewertungsformeln gemäß 05 |
| D16 | vorgeschlagen | 11 übliche Sektoren als eigene offene Taxonomie; keine lizenzpflichtige GICS-Datenbasis voraussetzen |
Die konkreten Gewichte, Schwellen, Definitionen und Modellparameter sind weiterhin unvalidierte Startvorschläge; keine endgültige Kalibrierung behaupten. E02 ersetzt frühere Score-Gewichte; E06 ersetzt rein UI-gekoppelte Architektur. Offene Punkte aus früherem Log bleiben soweit nicht entschieden.

## Ergänzung 2026-12-04
- D17 (bestätigt): Interaktiver Unternehmenschat mit Quellen als ausdrückliche spätere Erweiterung, nicht MVP.
- D18 (vorgeschlagen): Kleines lokales Chatmodell ohne dedizierten Ollama-PC als Option; Laufzeit/Modell nach Hardware und Qualitätstest auswählen. Kein Cloud-Fallback.
- D13 war zu diesem Zeitpunkt Vorschlag; durch E20 nun als MVP-Backend bestätigt.

## E09–E20 (2026-12-04, angenommen mit Ergänzungen)
| ID | Status | Entscheidung |
|---|---|---|
| E09 | bestätigt | Kurze Testliste zuerst; S&P 500 erst nach Ressourcenmessung und Nutzerfreigabe; manuelles Hinzufügen; KI/zusätzliche Dokumente nur manuell außer Testliste |
| E10 | bestätigt | Konfigurierbare Intervalle und Catch-up; nur bei laufender App |
| E11 | bestätigt | Ereignisbasierte Analysen; kursgetriebene Berechnung höchstens täglich oder manuell; Detailansicht als möglicher Auslöser |
| E12 | bestätigt | Versioniertes Regelwerk, verständliche Kennzahlen, konfigurierbare Profile; exakte Definitionen offen |
| E13 | bestätigt | Historische, Management- und Analystenprognosen getrennt, je drei Szenarien |
| E14 | bestätigt | Individuelle/dynamische Watchlists, Notizen und Zielwerte |
| E15 | bestätigt mit offener Abgrenzung | Einfach abrufbare offizielle Nachrichten priorisieren; Nutzersatz unvollständig, weitere Medien optional |
| E16 | bestätigt | Individuelle In-App-Benachrichtigungen, weitere Kanäle später |
| E17 | bestätigt | yfinance vor Modulimplementierung auf tatsächliche Aktualität, Richtigkeit und Abdeckung testen |
| E18 | bestätigt | Installation, Betrieb, Backups, Restore und LAN-Schutz |
| E19 | bestätigt | Claude Opus Medium als Manager, sequenzielle Codex-Sessions, keine Subagenten, Resume zur Nachbesserung, zweite unabhängige Review, Eskalation an Manager |
| E20 | bestätigt | Stufenplan, quantitatives MVP v0.4, US v1.0, Europa v2.0; FastAPI/Streamlit |
Details in 13 und 14 sowie 07. Diese Entscheidungen ersetzen widersprüchliche frühere Vorschläge. Offen: exakte Formeln, Prognoseparameter, Ressourcenmessung, Live-Provider-Tests, genaue Nachrichtenabgrenzung und CLI-Orchestrierung.

## E21–E31 (2026-12-05, Freigabe des Vorgehens)
Grundlage: Entwurf `.local/berichte/vorgehen-entwurf.html` (lokal) und Nutzerantwort vom 05.12.2026. Umsetzung in 14, 07, 13, PLAN.md.

| ID | Status | Auslöser | Entscheidung |
|---|---|---|---|
| E21 | bestätigt | Nutzer (Frage 1: A) | Erprobter Workflow (`docs/workflow/DEVELOPMENT_WORKFLOW.md`) übernommen inkl. Zwischenberichten, Handoff, Kontextmanagement, TDD, sequenziellen Codex-Sessions und Git-Strategie; Abweichungen in 14. Unabhängige Codex-Review (E19) für **alle Codepakete**; nur Doku und Spike-Berichte prüft der Manager. Verworfen: risikobasierte Review nur für kritische Pakete (widerspräche E19). |
| E22 | bestätigt | Nutzer (Frage 2: A) | Initialer Commit auf `main`, Integrationsbranch `develop`, Paketbranches in jeweils einem Worktree; Commits auf `develop`/Paketbranches ohne Einzelrückfrage; Merge nach `main` nur an Meilensteinen mit Nutzerfreigabe, Tag `v0.x`; kein Push. Verworfen: direkte Merges nach `main`. |
| E23 | bestätigt | Nutzer (Frage 3: A) | Live-Zugriffe in P0 durch den Manager im Rahmen: Testliste, SEC ≤ 2/s mit User-Agent, yfinance nach Prüfung der Nutzungsbedingungen, wenige IR-Beispieldokumente, Ollama-PC nur lesend/Testanfragen nach Bereitschaft. Codex bleibt offline. Nutzer: „Den SEC Kontakt bzw. die Email Adresse ergänze ich später, erstelle erstmal einen Platzhalter in der .env Datei und warte mit den ersten Zugriffen hier bis ich eine passende Adresse ergänzt habe und die Freigabe gebe.“ |
| E24 | bestätigt | Nutzer (Frage 4) | Der aktuelle Entwicklungs-PC ist zunächst auch App-Host. Ollama-PC-Adresse liegt nur lokal in `.env` (nicht in Git). |
| E25 | bestätigt | Nutzer | „Fachliche und technische Detailentscheidungen sollen möglichst eigenständig getroffen werden. Anerkannte Finanzformeln, geeignete Berechnungsmethoden, vorläufige Standardparameter und Schwellenwerte dürfen von den Agenten recherchiert, begründet, getestet und dokumentiert werden. Sie sollen konfigurierbar und später veränderbar sein. Eine vorherige Freigabe durch mich ist nur erforderlich, wenn grundlegende bestätigte Anforderungen, die Bewertungsphilosophie, der Funktionsumfang oder andere wesentliche Rahmenbedingungen verändert werden.“ Ersetzt in 13 (E12) „keine erfundenen Formeln durch Agenten“ im Sinne von: keine unbelegten Formeln; recherchierte, begründete Standards sind zulässig. Offene Detailfragen aus D-Log/08 (Kennzahldefinitionen, Score-Grenzen, Mindestabdeckung, DCF-Defaults, Risikoskala) entscheiden die Agenten so. |
| E26 | bestätigt | Nutzer | „Nach einer zweiten fehlgeschlagenen unabhängigen Review muss der Manager den Auftrag und die Fehlerursachen überprüfen und den Auftrag gegebenenfalls präziser formulieren oder neu zuschneiden. Anschließend erfolgt eine erneute Bearbeitung mit unabhängiger Review. Eine Ausnahme für ungeprüfte Restkorrekturen vor dem Merge soll es nicht geben.“ Ergänzung Manager: scheitert auch der neue Zyklus, Paket parken und im Zwischenbericht melden (keine endlose Schleife, 14). |
| E27 | bestätigt | Nutzer | „Die vollständige Testsuite soll spätestens bei Abschluss jedes Meilensteins und vor einem Merge nach main erfolgreich ausgeführt werden. Darüber hinaus entscheidest du eigenständig, wann vollständige oder gezielte Testläufe erforderlich sind.“ |
| E28 | bestätigt | Nutzer | „Die Machbarkeitstests für Ollama, MarkItDown und RAG sollen neben der technischen Funktionsfähigkeit auch die tatsächliche Ergebnisqualität, Quellenzuordnung, Geschwindigkeit, Stabilität und den Ressourcenverbrauch untersuchen. Vorhandene KI-Modelle sollen anhand vergleichbarer Aufgaben getestet werden.“ Umsetzung in 07 und PLAN (M1.4–M1.6). |
| E29 | bestätigt | Nutzer | `.env.example` mit allen benötigten Feldern im Repo; „Persönliche Angaben, Zugangsdaten und lokale Konfigurationen dürfen nicht in Git gelangen.“ Lokale `.env` mit Platzhaltern, per `.gitignore` ausgeschlossen. |
| E30 | Manager | Manager | Steuerdateien: `docs/PLAN.md` einziger Plan, `docs/HANDOFF.md`, `docs/STATUS.md`, `docs/BEREINIGUNG.md`, `docs/archiv/`; 08 bleibt einziges Entscheidungslog (kein separates DECISIONS.md, Fortsetzung E21 ff.). Workflow-Paket nach `docs/workflow/`, Skripte nach `tools/workflow/`. Paket-IDs `W0.x` (Vorbereitung) und `M<Meilenstein>.<n>` (z. B. M1.2 = v0.1). Grund: keine konkurrierenden Pläne/Logs. |
| E31 | Manager | Manager | Codex mit konfiguriertem Standardmodell, Effort je Lauf ausdrücklich `medium`; `high` nur begründet (XBRL/As-of, Zustandsmaschinen, Sicherheit, Ursachenanalyse). UI-Sprache Deutsch, englische Originalbelege bleiben erhalten (bis auf Widerspruch). Python-Version (installiert 3.13, Doku 3.12) entscheidet W0.2 nach Kompatibilitätsprüfung. |

## E32–E33 (2026-12-05)
| ID | Status | Auslöser | Entscheidung |
|---|---|---|---|
| E32 | bestätigt | Nutzer | SEC-Kontakt: separate Adresse (iCloud+ „E-Mail-Adresse verbergen“), vom Nutzer selbst in lokaler `.env` hinterlegt. „Die tatsächliche Adresse darf weder in Git noch in Berichten oder Logdateien erscheinen. Die noch fehlende Adresse soll die übrige Entwicklung nicht blockieren. Lediglich echte SEC-Abfragen müssen bis zur Hinterlegung der Adresse zurückgestellt werden.“ Umsetzung: Felder `SEC_APP_NAME`, `SEC_CONTACT_EMAIL`; Konfiguration maskiert die Adresse; SEC-Live-Client verweigert bei Platzhalter; Tests mit Platzhalter; Hinweis an Nutzer, die Adresse nicht im Chat zu nennen (Transkripte werden lokal gesichert). |
| E33 | vorgeschlagen | Manager | Ollama-Bestand (13 Modelle, kein Embedding-Modell; Ollama 0.40.13) gesichtet. Vorläufige Kandidaten je Aufgabe siehe PLAN (M1.5); Auswahl erst nach Messung in M1.5/M1.6. Code-Modelle (qwen3-coder, devstral-small-2, north-mini-code) nicht für App-Aufgaben. Embedding-Modell muss für RAG nachinstalliert werden (Nutzerfreigabe). |
| E34 | bestätigt | Nutzer | „deine 3 Vorgeschlagenen Embedding modelle darfst du über ollama herunterladen.“ Geladen am 05.12.2026: `bge-m3`, `qwen3-embedding:0.6b`, `embeddinggemma`. Auswahl in M1.6. |

## E35–E37 (2026-12-05, Startfreigabe)
| ID | Status | Auslöser | Entscheidung |
|---|---|---|---|
| E35 | bestätigt | Nutzer | „Hiermit erteile ich ausdrücklich die Startfreigabe für die Implementierung, die sequenziellen Codex-Sessions und die bereits vereinbarten Machbarkeitstests.“ Arbeitsplan, Workflow und Pakete freigegeben. Ergänzungen: bei Blockaden an unabhängigen Paketen weiterarbeiten; frühe Streamlit-Ansicht prüfen; „Wähle die KI- und Embedding-Modelle anhand der tatsächlichen Qualität, Zuverlässigkeit und Ressourcenmessungen aus, nicht allein anhand ihrer Größe oder Geschwindigkeit.“; vereinbarte spätere Erweiterungen (Chat mit RAG, alternative Laufzeiten) im Backlog erhalten; „Präzisiere die Arbeitspakete und Abnahmekriterien jeweils vor Beginn des betreffenden Meilensteins.“ Nur SEC-abhängige Live-Abfragen warten auf die Adresse. Ziel laut Nutzer: eigenständige Koordination bis zur getesteten US-Version v1.0. |
| E36 | Manager | Manager | Frühe Streamlit-Ansicht ist sinnvoll: M2.11 (Daten, nach API-Grundgerüst) und M3.7 (Kennzahlen/Scores). Grund: frühes Nutzerfeedback, frühe Prüfung der UI/API-Trennung (E06), geringer Aufwand, da M4.7 darauf aufbaut. Reiner API-Client, keine Logik. Feedback optional, blockiert nicht. Verworfen: UI erst in v0.4 (spätes Feedback). |
| E37 | Manager | Manager | Codex-Läufe immer mit `-c approval_policy="never"`: Die globale Codex-Konfiguration (`on-request` mit automatischem Approval-Reviewer) könnte sonst Sandbox-Ausnahmen (z. B. Netzwerk) automatisch genehmigen. W0.3-Befund: read-only-Session läuft (15 s), Netzwerk in der Sandbox gesperrt (WinError 10013), Session-ID im Protokoll, `codex exec resume` behält Kontext. `resume` kennt kein `-s`; Nachbesserungen laufen mit dem Standard `workspace-write`. |
| E38 | Manager | Manager | yfinance-Nutzung geprüft (05.12.2026, Websuche: yfinance-README/PyPI): yfinance ist nicht mit Yahoo verbunden, Apache-Lizenz; README nennt „personal use only“ bzw. „research and educational purposes“ und verweist für Datenrechte auf Yahoos Nutzungsbedingungen (deren aktueller Wortlaut nicht im Detail geprüft). Bewertung: Dieses Projekt ist privat, lokal, nicht kommerziell, ohne Weitergabe der Daten und mit geringer Abrufmenge (Testliste, Cache, Ratenbegrenzung) – vereinbar mit dieser Einordnung. Auflagen: keine Weitergabe/Veröffentlichung von Yahoo-Rohdaten, konservative Abrufrate, Quelle „Yahoo via yfinance, inoffiziell“ in UI kennzeichnen, offizielle Quellen bleiben primär (03). Keine Rechtsberatung; Nutzer informiert. Quellen: https://pypi.org/project/yfinance , https://raw.githubusercontent.com/ranaroussi/yfinance/main/README.md |
| E39 | bestätigt | Nutzer | SEC-Kontaktadresse vom Nutzer genannt und vom Manager in lokale `.env` eingetragen (Wert hier bewusst nicht wiederholt). Nutzer: „Stelle sicher, dass diese nie veröffentlicht wird, weder in Git oder in irgendwelchen logs oder sowas.“ Damit ist die Bedingung aus E23 erfüllt; SEC-Live-Abrufe im Rahmen E23 erfolgen nach W0.2/W0.4 (Maskierung und Commit-Sperre zuerst). Zusatzschutz W0.4. Bekannte lokale Kopien außerhalb Git: Claude-Code-Gesprächsprotokoll (Nutzerprofil) und dessen Sicherung unter `.local/claude-handoffs/` (ignoriert, nicht synchronisiert). |
| E40 | Manager | Manager | Codex kann in der Windows-Sandbox (`workspace-write`, elevated) nicht committen: `.git` bleibt per Deny-ACL gesperrt, auch mit zusätzlicher `writable_roots`-Freigabe (W0.1, zwei Versuche). Daher: Codex liefert uncommittete Änderungen plus Commit-Aufteilung im Bericht; der Manager committet in dieser Aufteilung (Tests vor Implementierung) mit Vermerk „Codex <Session-Kurz-ID>“. Red/Green-Nachweis über Codex-Bericht und Commit-Reihenfolge. Keine Sandbox-Abschwächung (`danger-full-access` verworfen: würde Netzwerk/Dateisystem öffnen). |
| E41 | Manager | Manager | Codex-Reviews laufen mit `workspace-write` statt `read-only`, weil die Hook-/pytest-Tests Temp-Dateien im Worktree schreiben müssen (read-only verhindert jede Schreiboperation). Unabhängigkeit bleibt: frische Session, Auftrag „nichts ändern“, Commits technisch ohnehin unmöglich (E40); der Manager prüft nach jeder Review per `git status`, dass der Worktree unverändert ist, sonst wird die Review verworfen. |
| E42 | Manager | Manager | Secret-Schutz abgeschlossen (W0.2/W0.4/W0.5): `.gitignore`, pre-commit- und commit-msg-Sperre (installiert 05.12.2026, Secret-Hook zuerst, fail_fast), Leak-Scan von Historie/Ordnern in jedem `tools/check.sh`, Maskierung aller Ausgaben von check.sh/secret-guard.sh, SecretStr mit bereinigten Fehlern, Log-Filter. Akzeptiertes Restrisiko (Review `01a2471b`, selten): Ausgabefilter erkennt den Wert nicht in gemischt/fragmentiert kodierter Werkzeugausgabe (z. B. UTF-16-Bruchstücke); Gegenmaßnahme: Commit-Sperre greift vor anderen Werkzeugen, Historien-Scan in jedem Prüflauf. Reservierter Testkontakt `kontakt.test@example.invalid` ist vom Historien-Scan ausgenommen. |
| E43 | Manager | Manager | pre-commit führt nur noch die Secret-Sperre aus (Index + Commit-Nachricht); die volle Prüfung `tools/check.sh` läuft nicht als Hook, weil TDD-Testcommits (Tests vor Implementierung) absichtlich rot sind und der Hook sie blockierte; außerdem lief der Hook mit gesperrtem System-Temp. Volle Prüfung startet der Manager vor jedem Merge außerhalb der Sandbox (mit und ohne gesetztes TEMP). Eingeführt mit M1.3, dort reviewt. |
| E44 | Manager | Manager | Aus SEC-Spike M1.2 (Lauf 1) für die Normalisierung in v0.2 (E25, vorläufig): (1) Konzepte über eine konfigurierbare, versionierte Tag-Kette je Kennzahl abbilden und **je Periode** das passende Tag wählen (nicht ein Tag für die ganze Historie), Herkunft (Tag, accn, filed) je Wert speichern; (2) Ticker→CIK zeitabhängig mit Vorgänger/Nachfolger-Verknüpfung (Beispiel XOM 2026: neue Holding CIK 2115436, Historie beim Vorgänger), Verknüpfung nur aus offiziellen Angaben (SEC submissions `formerNames`/8-K) oder manuell bestätigt, sonst Lücke anzeigen; (3) fehlende Konzepte bei Banken/REIT/Versicherer (JPM, O, BRK-B) als Nicht-Anwendbarkeit kennzeichnen, nicht schätzen; (4) Restatements sind häufig (645 Fälle in 16 Firmen) → As-of-Speicherung je `filed` zwingend (D-Regel bestätigt). Restrisiko Spike-CLI: Exit 0 nach 3×403 (nur Spike). |
| E45 | Manager | Manager | M1.4-Spike vergleicht MarkItDown 0.1.10 (MIT), pypdf 7.2.0 (BSD), pdfplumber 0.11.11/pdfminer.six (MIT) und PyMuPDF 2.2 (**AGPL-3.0**). PyMuPDF nur im Spike; für die Produktivpipeline nur wählbar, wenn die App privat/lokal bleibt (keine Weitergabe, kein Netzdienst für Dritte) – sonst MIT/BSD-Alternative. Pakete gepinnt im Extra `spikes`. IR-Beispiel-PDFs (E23): KO 10-Q Q3 2026 als PDF (Vergleich zum HTML desselben Filings) und CAT-Earnings-Call-Transkript 4Q2025; CAT-Ergebnis-PDF auf caterpillar.com lieferte 403 und wurde nicht umgangen. Quellen und SHA-256 in `var/spikes/ir/quellen.md`. |
| E46 | Manager | Manager | M1.4-Ergebnis (`var/spikes/docs/vergleich-1.md`, 05.12.2026; KO-10-Q als HTML+PDF, MSFT 10-K/10-Q, CAT-Transkript): alle Engines 2/2 erfolgreich, Pflichtphrasen 100 % (CAT-Phrasen aus pypdf-Ausgabe gewählt → schwache Aussage). **HTML: MarkItDown** (KO 4 s, MSFT-10-K 14 s; stdlib-Fallback bis 193 s, Item-Anker identisch). **PDF: pypdf (BSD) als Standard** mit echten Seitenankern, stabil (KO-PDF 53 s, 29 MB). PyMuPDF 40× schneller (1,2 s) und stabil, aber AGPL → nur optional konfigurierbar bei rein privater lokaler Nutzung (E45). pdfplumber nur für Tabellenextraktion bei Bedarf (96 s, 590 MB Python-RAM). MarkItDown-PDF verworfen: Ausgabe zwischen zwei Läufen nicht identisch (nicht reproduzierbar), 147 s. Tabellenzahlen bleiben primär XBRL (04). Folge für v0.6: Chunker braucht Tabellenbehandlung (M1.6: Chunks bis 35k Zeichen). |
| E47 | Manager | Manager | M2.1 (Datenverträge) startet vor M1.7: die für Datenverträge maßgeblichen Spikes M1.2 (SEC, E44), M1.3 (yfinance Tag 1) und M1.4 (E46) liegen vor; offene Ollama-/RAG-Ergebnisse betreffen erst v0.5/v0.6. M1.7 bleibt Gate für den Merge nach `main`; Erkenntnisse aus yfinance Tag 2/3 fließen bei Bedarf als Vertragsänderung (neue Version) nach. Weitere v0.2-Pakete folgen der Abhängigkeitskette des Plans. |
| E48 | Manager | Manager | M2.1 freigegeben (Vertrag 1.0.0, Review `01a2478e`); bekannte Grenze: extrem große endliche Decimals (z. B. `1E+1000`) werden abgelehnt – für Finanzwerte irrelevant, nicht behoben. M2.2: `duckdb==2.0.1` (MIT) als erste Laufzeitabhängigkeit gemäß E07; Codex-Effort `high` begründet (Versionierung/As-of, E31). |
| E49 | Manager | Manager | M2.2 (Review `01a24800` Befund Zeilenenden → Fix, Review `01a24806` FREIGABE): Decimal in DuckDB als kanonischer VARCHAR-Text (DuckDB-DECIMAL max. 38 Stellen, Exponenten nicht verlustfrei; Rechnen erfolgt in Python, nicht in SQL); Writer-Sperre zweistufig (Prozess-Lock + OS-Dateisperre, nach Prozessabbruch freigegeben); Migrationsprüfsumme über LF-kanonisierten Text, `*.sql text eol=lf`. Backup/Restore folgt im Betriebspaket. M2.3 SEC-Adapter ohne neue Abhängigkeit (stdlib `urllib`, wie M1.2), Effort `medium`. |
