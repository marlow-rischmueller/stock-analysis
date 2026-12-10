# Modell- und Effort-Strategie (befristet E97, bis 10.12.2026 07:00)

> **BEENDET 10.12.2026 ca. 05:30 (E125).** Nur noch Dokumentation und Grundlage für eine mögliche spätere Übernahme (Nutzerfreigabe nötig). Agentendefinitionen in `.claude/agents/` sind als gesperrt markiert.

Gilt nur im Ausnahmefenster E97 (Claude-Subagenten statt Codex). Danach wieder E19 (Codex); Übernahme einzelner Punkte
nur nach Nutzerfreigabe. Entscheidungen: 08 E98, E106 ff. Messwerte: Abschnitt „Protokoll“ unten.

## Agentenarten (`.claude/agents/`)
| Agent | Standard | Zweck |
|---|---|---|
| `paket-helfer` | Haiku / low | Bestandsaufnahme, Datei-/Logsuche, Test- und Protokollauswertung, mechanische Doku nach genauer Vorgabe; nur lesen außer genannter Zieldatei |
| `paket-implementierer` | Sonnet / medium | ein Paket nach Auftragsdatei, TDD, eigener Worktree, kein Commit |
| `paket-reviewer` | Opus / medium | unabhängiges, nur lesendes Review nach Auftragsdatei |

Der Manager überschreibt Modell und Effort je Aufruf (`model`, `effort`) nach der Matrix. Neue Definitionsdateien werden erst
in einer neuen Session geladen (gemessen 09.12.: `paket-helfer` in laufender Session „not found“); bis dahin eingebauter
Typ `general-purpose` mit gleichem Regeltext im Auftrag und explizitem `model`/`effort`. Beobachtet 09.12. 13:5x: nach Wechsel des Arbeitsverzeichnisses der Shell wurde `paket-helfer` doch geladen (Nachladen ereignisgesteuert, nicht verlässlich vorhersagbar).

## Matrix (Ausgangsstrategie 09.12.2026)
| Aufgabe | Implementierung | Review |
|---|---|---|
| Hilfsarbeit (Inventur, Logs, Metriken, mechanische Doku) | Haiku / low | Manager prüft Stichprobe |
| N: UI (Streamlit als API-Client), Standard-Endpunkte, Testergänzungen, risikoarmes Refactoring | Sonnet / medium | Sonnet / high; Opus / medium, wenn Sicherheit/Datenpfad berührt |
| K: Finanzlogik, Datenintegrität, Historie/Stichtag, Migrationen | Opus / medium | Opus / medium |
| K sicherheitskritisch (Belegsichtbarkeit, Injection, Secrets) oder Neuschnitt nach 2 Reviews | Opus / high | Opus / high |
| Nachbesserung (fix-n) | Fortsetzen derselben Sitzung (Modell/Effort bleiben) | wie Review 1 |
| Letztes Review (E26 Review 2) | – | eine Stufe höher als Review 1 (Effort, sonst Modell) |

Begründung: Fehler in K-Paketen kosten mehr (zusätzliche Reviewrunden à ~100 Tsd. Token Opus) als der Mehrverbrauch von Opus
bei der Implementierung. Sonnet hat bei M2.8 Sicherheit gründlich, aber Standardsemantik/Testtrennschärfe schwächer umgesetzt
(E100) → für Gerüst-/UI-Pakete geeignet. Effort high nur dort, wo adversariale Suche oder Neuschnitt Tiefe braucht; medium
ist Standard, weil bisherige Opus-Reviews auf medium die entscheidenden Befunde fanden. Haiku nur ohne Entscheidungsspielraum.

## Eskalation
- Review 1 KEINE FREIGABE mit Befund „hoch“ in Kernlogik und Sonnet-Implementierung → fix-1 mit Opus (neue Sitzung, Auftrag + Befunde).
- Zweites Review ohne Freigabe → E26 (parken, neu schneiden), Neuschnitt mit nächsthöherer Stufe (Effort, dann Modell).
- Haiku-Ergebnis unvollständig/falsch in Stichprobe → Aufgabe an Sonnet / low; Kategorie neu bewerten.
- Reviewer auf Sonnet findet nichts bei K-naher Änderung → zusätzlich Opus-Review (zählt nicht gegen E26).

## Messung je Paket
Aufgabe/Klasse, Modell+Effort Impl./Review, gemeldete Token (Kontext-Token aus Agentenmeldung; **nicht** Kontingentverbrauch),
Dauer, Nachbesserungen, Hauptbefund, Modellwechsel. Kontingentverbrauch ist nicht maschinell abfragbar (kein /usage für Agenten);
nur Nutzerbeobachtung oder Limitereignisse. Effizienz = Summe aller Läufe bis zum Merge (inkl. Reviews, fix, Manager).

## Protokoll (Anpassungen und Messungen)
| Zeit | Vorher | Problem/Potenzial | Anpassung | Erwartung | Beobachtet | Entscheidung |
|---|---|---|---|---|---|---|
| 09.12. 13:50 | Implementierer Sonnet, Reviewer Opus, ohne Effort; kein Hilfsagent | Effort unberücksichtigt; Hilfsarbeiten liefen auf Opus | Effort in Definitionen, `paket-helfer` Haiku/low, Matrix oben | weniger Verbrauch bei Hilfsarbeit/Gerüst ohne Qualitätsverlust | neue Datei in laufender Session nicht geladen → Ersatzweg | beibehalten, nach M2.11 auswerten |
| 09.12. 14:0x | Hilfsauswertungen durch Manager (Opus) | Messung Haiku | Paketmetriken E79/E97 per Haiku/low (Ersatzweg) | billiger, ausreichend | Modell bestätigt `claude-haiku-5-5`; 111 Tsd. Kontext-Token (große Quelldateien), 1:46 min; Tabelle in Stichprobe korrekt, Unbelegtes als „?“ | beibehalten; Quellen enger angeben (Token treiben Dateigrößen) |
| 09.12. 14:1x | Agentenberichte nur im Agentenergebnis | Neustart verlor laufende Ergebnisse | Agenten schreiben Bericht zusätzlich nach `.local/reviews/<ID>-*.out` | Wiederaufnahme nach Abbruch | – | beobachten |
| 09.12. 13:5x | – | Messung Sonnet N-Implementierung | M2.11a Impl. Sonnet/medium | ausreichend für UI | 78 Tsd. Kontext-Token, 5:00 min, 84 UI-Tests, 4/4 Mutationen gefangen, Modell `claude-sonnet-5-5` bestätigt | Review Sonnet/high ausstehend |
| 09.12. 14:xx | N-Review bisher Opus | Messung Sonnet/high als N-Reviewer | M2.11a Review 1 Sonnet/high | ausreichend für UI | 81 Tsd. Kontext-Token, 4:17 min; 3 echte Muss-Befunde mit Gegenbeispiel (Mikrosekundengrenze, ungetestete Redirect/Env-Sperre, Denylist statt Allowlist), Loopback-Fuzz 35 Formen | Sonnet/high für N-Reviews beibehalten |
| 09.12. 14:xx | – | Effort-Vergleich Opus-Reviews | b2e2 R1 Opus/high vs. b2f R1 Opus/medium | high gründlicher bei adversarialen Paketen | high: 154 Tsd., 12 min, 4 HOCH-Befunde, Prüfer 1.600 Dok.; medium: 96 Tsd., 11,5 min, Prüfer 26.720 Zeitpunkte + Gegenprobe, FREIGABE | unterschiedliche Pakete, nicht direkt vergleichbar; Matrix beibehalten |
| 09.12. 14:xx | Nachbesserung per Resume | Implementierungssitzung M2.11a noch aktiv | fix-1 per SendMessage-Resume (Sonnet) | weniger Einlesen | 96 Tsd. kumuliert (Kontext wächst weiter), 2:40 min, alle Muss-Punkte mit Tests, 6/6 Mutationen gefangen | beibehalten |
| 09.12. 14:xx | Letztes Review eine Stufe höher | – | M2.11a R2 Opus/medium | findet Restlücken | 79 Tsd., 2 min; fand Lücke, die Sonnet-Implementierer und Sonnet/high-Reviewer übersahen (relative Importe) | Stufenregel bestätigt; Sonnet-Impl. im N-Bereich: 2 Reviewrunden + Neuschnitt nötig → Gesamtaufwand im Abschluss bewerten |
| 09.12. 14:xx | – | Messung Opus K-Impl. | M2.19 Impl. Opus/medium | – | 219 Tsd. Kontext-Token, 14:20 min, 63 Werkzeugaufrufe, 12/12 Mutationen; 7 begründete Abweichungen dokumentiert | Review ausstehend |
| 09.12. 14:4x | Drei Opus-Agenten parallel (b2e2 high, M2.19, M2.15b2) | 5-h-Limit nach ca. 60 min Paralleltätigkeit erreicht | – | – | Paralleler Opus-Betrieb verbraucht Kontingent schnell; Resume nach Reset ohne Verlust (Stand im Worktree, Sitzung erhalten) | Beobachten: Opus-Parallelität ≤ 2, Sonnet für N |
| 09.12. 18:5x | N-Paket: Sonnet-Impl. + Sonnet/high-Review | M2.11a brauchte 3 Reviews + Neuschnitt | M2.11b: Sonnet/medium + Fallstrickliste im Auftrag, Review 1 direkt Opus/medium, R2 Opus/high (E114) | weniger Runden | Impl. 100 Tsd./7,7 min; R1 96 Tsd. (2 Muss-Punkte); fix-1 Resume 122 Tsd. kum.; R2 97 Tsd. FREIGABE → 2 Reviews, kein Neuschnitt | **beibehalten**: Sonnet-Impl. + Opus-Review für N |
| 09.12. 20:3x | ≤ 2 Opus parallel | Limit 2 trotz 2 Opus (beide high) nach ~1 h | – | – | Opus/high-Neuschnitte (140–200 Tsd. je Lauf) verbrauchen schnell; kein Verlust (Resume) | Opus/high nur für Sicherheit/Neuschnitt beibehalten; vor Limit Teilstände sichern |
| 10.12. 00:3x | 2 Opus/high parallel (R2 b2e3, R2 b2b) | Limit 3 | – | – | R2 M2.15b2b abgebrochen, Resume 04:31 in 40 s fertig (Kontext erhalten) | Resume nach Limit bewährt |
| 10.12. 04:3x | Neuschnitte mit breitem Auftrag | b2e3/b2b je 2 Reviews ohne Freigabe; Befunde zunehmend eng (Varianten derselben Klasse) | Neuschnitte b2c/b2e4 mit **einem Grundsatz je Befundklasse** + Zeitbudget im Auftrag | schnellere Konvergenz | ausstehend | Abschlussbericht |
| 10.12. 05:0x | Neuschnitte mit Grundsatz je Befundklasse | – | – | schnellere Konvergenz | b2c: 1 Neuschnitt, R1 KEINE, fix-1, R2 FREIGABE (≈ 400 Tsd. Kontext-Token gesamt, ~25 min) → gemergt; b2e4: R1/R2 KEINE, aber nur noch Altfehler, Zufallsprüfer 162 → 1 falsch sichtbar | für K-Pakete bewährt; für offen adversariale Themen (Sichtbarkeit) konvergiert jeder Schnitt, endet aber nicht → Grundsatzentscheidung statt weiterer Schnitte |
| 10.12. 05:0x | weiterer Neuschnitt möglich | Kontingentreserve für Abschluss | keinen neuen Start | Abschluss gesichert | – | E124 |
