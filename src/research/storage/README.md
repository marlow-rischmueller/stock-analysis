# M2.2 – Lokaler Speicher

Verträge bleiben unverändert auf M2.1 / 1.0.0. `Repository` ist das typisierte
Backend-Interface; `DuckDBRepository` implementiert es. UI und Provider benötigen
weder SQL noch eine DuckDB-Verbindung. `put(model)` und `write_batch(models)`
akzeptieren die neun persistierten Entitätstypen. `MissingValue` und `Provenance`
werden innerhalb ihrer übergeordneten Verträge gespeichert.

```python
from research.config import Settings
from research.storage import DuckDBRepository, RawArchive, WriterService

settings = Settings(_env_file=None)
with WriterService(settings=settings) as writer:
    repository = DuckDBRepository(writer)
    companies = repository.companies()
    archive = RawArchive(settings=settings)
```

`Settings.data_dir` bestimmt standardmäßig `db/research.duckdb` und die Archivwurzel
(Default `var/`). Alternativ `WriterService(path)` und `RawArchive(root)` verwenden.
Der Speicher lädt keine `.env` und führt keine Netzwerkzugriffe aus. Tests verwenden
ausschließlich temporäre Verzeichnisse. Konstruktion von `WriterService` öffnet
die Datenbank und führt nötige Migrationen aus; `RawArchive` legt erst beim
Speichern Dateien an. Anwendung muss den Writer durch Context-Manager oder `close`
beenden.

## Schema und Genauigkeit

Jedes Vertragsfeld hat eine Spalte; verschachtelte Provenienz bleibt als validiertes
JSON in einer VARCHAR-Spalte erhalten. Fehlende Fakten verwenden `missing_reason`
und `value IS NULL`; ein CHECK erzwingt genau eine der beiden Varianten. Es gibt
keine separate MissingValue-Identität. Alle Entitäten besitzen Primärschlüssel,
Firmen zusätzlich eindeutige CIK/LEI, Securities eindeutige ISIN (NULL erlaubt).
Referenz-IDs bleiben erhalten; Fremdschlüssel werden nicht erzwungen, damit
unabhängige Quellen und noch unvollständige Importreihenfolgen speicherbar bleiben.
Ticker-Überlappungen werden in der Schreibtransaktion gemäß M2.1 geprüft.

Decimal wird als `str(Decimal)` in VARCHAR gespeichert und vom unveränderten
Vertrag zurückgelesen. So bleiben Vorzeichen einschließlich negativem Nullwert,
Exponent, beliebige vertragsgültige Präzision und Nachkommastellen exakt erhalten.
Kein float, keine Quantisierung und kein begrenztes SQL-DECIMAL(38,s). SQL-Arithmetik
auf diesen Spalten benötigt künftig eine ausdrücklich gewählte, validierte
Konvertierung; Finanzberechnungen gehören in die Domain. Unbeschränkte
Vertrags-Integer (Volumen, Splitverhältnis, Geschäftsjahr, Bytezahl) verwenden
ebenfalls Text. Nicht darstellbare/ungültige Werte führen zum vollständigen
Batch-Rollback. Python-/DuckDB-Ressourcenlimits werden nicht durch Rundung umgangen.

Bekannte Vertragsgrenze: Die M2.1-Finite-Prüfung weist auch den mathematisch
endlichen `Decimal("1E+100000")` zurück. Das Paket korrigiert dies nicht still;
auch per `model_copy` eingeschleuste Werte werden erneut validiert und abgelehnt.
Round-trip-Tests prüfen unter anderem `1E+308`, `1E-100000` und mehr als 38 Ziffern.
Zeitpunkte sind TIMESTAMPTZ, Writer und Lesecursor verwenden UTC. Ausgaben externer
SQL-Verbindungen folgen deren eigener Zeitzone; TIMESTAMPTZ speichert den Zeitpunkt.

## Revisionen, Identität und As-of

Fakten werden ausschließlich angefügt. Ihr SHA-256-Identitätsschlüssel umfasst
`fact_key`, Accession, Quelle (Provider und Originalfeld) und Wert/Fehlgrund.
Numerisch gleiche Decimal-Darstellungen gelten dabei als derselbe Wert; der zuerst
gespeicherte vollständige Vertrag einschließlich Scale und Provenienz bleibt
erhalten. Weitere Abrufe mit anderen Snapshot-/Abruf-/Begleitmetadaten ersetzen
diesen nicht. Andere Werte, Quellen oder Accessions bleiben eigene Revisionen.
Bei Stammdaten-/Snapshot-/Filing-Primärschlüsseln sind identische Wiederholungen
idempotent; abweichende Wiederverwendung desselben Schlüssels scheitert atomar.
Für Kurse und Actions gilt seit Migration 0002 eine Beobachtungsidentität:
Security/Handelstag/Preisbasis/Snapshot-ID bzw. Security/Ex-Tag/Art/Snapshot-ID.
Jeder neue Snapshot bleibt eine eigene Revision, auch bei gleichen Werten und
bei Rückkehr auf einen früheren Wert. Identische Wiederholung desselben Snapshots
ist idempotent; widersprüchliche Wiederverwendung desselben Beobachtungsschlüssels
führt zum atomaren Batch-Rollback. Provenienz einschließlich Snapshot und Abrufzeit
bleibt vollständig erhalten; Faktenidentität und Domain-Verträge ändern sich nicht.

`prices(security_id, basis=...)` und `corporate_actions(security_id)` wählen je
Handelstag/Basis bzw. Ex-Tag/Art die größte Abrufzeit `provenance.retrieved_at`.
Bei exakt gleicher Abrufzeit gewinnt die höchste `seq`; erneutes Einfügen einer
schon vorhandenen Beobachtung verschiebt diesen Gleichstand nicht.
Diese Abfragen liefern auch vorab erfasste Beobachtungen mit künftigem
Handelstag oder Ex-Tag.
`prices_as_of(security_id, as_of, basis=...)` und
`corporate_actions_as_of(security_id, as_of)` filtern zuerst inklusiv nach
Abrufzeit und Ereignisdatum. Die Abrufzeit muss spätestens dem Stichtag
entsprechen, der Handelstag bzw. Ex-Tag spätestens dessen UTC-Datum. Naive
Stichtage sind unzulässig. Die Auswahl ist unabhängig von der Commit-Reihenfolge.
Das Ergebnis folgt der ersten sichtbaren Einfügung je Schlüssel.
`price_revisions(security_id, trading_day, basis=...)` und
`corporate_action_revisions(security_id, ex_date, kind=...)` liefern alle
Beobachtungen aufsteigend nach Abrufzeit und `seq`. Preisabfragen verlangen eine
explizite `PriceBasis`.

Migration 0002 ergänzt Snapshot-ID/Abrufzeit als interne SQL-Spalten aus der
vorhandenen Provenienz und eindeutige Beobachtungsindizes. Legacy-IDs, Werte,
Provenienz und Reihenfolge bleiben erhalten; Wiederholung eines alten Snapshots
bleibt auch nach dem Upgrade idempotent. Der Repository-Schreibpfad befüllt die
Zusatzspalten ausschließlich aus dem validierten Vertrag. Die Indizes werden
vor dem Backfill angelegt, da DuckDB 2.0.1 keine Indexanlage nach Updates innerhalb
derselben Migrationstransaktion erlaubt. Migration 0001 bleibt unverändert.
Durch die frühere Wert-Deduplizierung bereits verlorene Beobachtungen lassen sich
aus den vorhandenen Datenbankzeilen nicht nachträglich rekonstruieren.

Die monotone `seq` hält die Reihenfolge erfolgreicher Einfügungen fest; Lücken
durch Rollbacks sind zulässig. `facts_as_of` prüft zuerst `filed_at <= as_of` und
`provenance.retrieved_at <= as_of` (E143). Die Abrufzeit stammt aus der Faktenprovenienz.
Altzeilen ohne verwertbare Abrufzeit gelten als unbekannt. Die Abfrage partitioniert
exakt nach `fact_key` (auch NULL-Periodenbeginn), wählt größtes
`filed_at`, größte Accession, höchste `seq` und sortiert nach erster sichtbarer
`seq` je Schlüssel. `include_revisions=True` liefert alle bekannten Revisionen in
Einfügereihenfolge für die anschließende Bildung von Historienreihen.
`facts(company_id)` liest den Bestand in Einfügereihenfolge. `revisions(key)` sortiert
aufsteigend nach Filing-Zeit, Accession und `seq`. Alle externen Werte werden gebunden,
einschließlich beliebiger Konzeptnamen.

## Eigentum und Migrationen

Ein Writer besitzt genau eine Schreibverbindung. Ein Lock serialisiert vollständige
Batches; jeder Batch ist eine Transaktion. Eigene DuckDB-Cursor je Leseoperation
sehen nur committete Transaktionen. DuckDB erlaubt neben der schreibenden Instanz
keine weitere Verbindung mit abweichender `read_only`-Konfiguration; daher werden
eigene Cursor derselben Instanz verwendet und ausschließlich SELECT ausgeführt.

Ein Prozessregister über den normalisierten absoluten Realpfad und eine
nichtblockierende Betriebssystemsperre auf `<db>.writer.lock` verhindern zweite
Writer. Windows: `msvcrt.locking`, andere Systeme: `fcntl.flock`. Eine belegte Datei
führt sofort zu `WriterBusyError`. Die Sidecar-Datei bleibt absichtlich bestehen,
damit Freigabe und erneutes Öffnen keine konkurrierenden Lock-Dateien erzeugen.
Die Sperre selbst endet durch Schließen/Prozessende. DuckDBs native Dateisperre
bleibt zusätzlich aktiv. Datenbank und Sidecar gehören auf das lokale Dateisystem,
nicht auf SMB/NAS (02/11).

`migrations/NNNN_name.sql` sind vertrauenswürdige Paketressourcen und werden auch
in Distributionen mitgeliefert. Vor SHA-256 und Ausführung werden CRLF- und
CR-Zeilenenden zu LF kanonisiert; alle übrigen SQL-Bytes bleiben unverändert.
So bleiben bereits mit LF gebildete Prüfsummen bei einem anderen Checkout gültig.
Zusätzlich schreibt `.gitattributes` für SQL-Dateien LF vor.
Lücken, Namens-/Prüfsummenänderungen und eine neuere Datenbankhistorie
führen vor Änderungen zum Fehler. Neue DDL und `schema_migrations`-Einträge werden
gemeinsam in einer Transaktion angewandt. SQL-Text kommt ausschließlich aus diesen
Migrationen oder privaten Abfragen im Paket; dynamische Nutzereingaben sind Werte.

## Rohdatenarchiv

`store(data, id=..., provider=..., endpoint=..., fetched_at=...)` akzeptiert reine
Bytes und ausschließlich SourceSnapshot-Metadaten. Keine Header-/User-Agent-Felder
und kein Zugriff auf den SEC-Kontakt (E32). Auch Fehlerantworten können mit
explizitem Status/HTTP-Status archiviert werden.

Der Pfad lautet `raw/<erste 2 Hashzeichen>/<nächste 2>/<sha256>` relativ zur
Archivwurzel. Metadaten werden vor Dateizugriffen validiert. Temporärdatei im selben
Verzeichnis, Flush, fsync und atomarer Rename veröffentlichen vollständige Inhalte.
Vorhandene identische Inhalte werden geprüft und unverändert wiederverwendet;
beschädigte Inhalte werden nicht still überschrieben. Lesen prüft Hash und Größe.
Jede bestehende Pfadkomponente einschließlich Wurzel/Eltern wird per lstat auf
Symlinks und Windows-Reparse-Points/Junctions geprüft. Elternsegmente und vom
Hashpfad abweichende Snapshot-Pfade werden abgelehnt. Die Verzeichnisse müssen wie
die Datenbank vom lokalen Backend kontrolliert werden; dies ist keine Sandbox
gegen einen gleichzeitig Verzeichnisse austauschenden Betriebssystembenutzer.

Grundlagen: Paketauftrag M2.2, `docs/11_Datenmodell.md`, `docs/13_Betrieb_Automatisierung.md`,
E07/E32/E44/E47 sowie M2.1-README und `domain/queries.py`. Technische Grundlage sind
Python-Standardbibliothek (Decimal-Stringdarstellung, hashlib, os.replace,
msvcrt/fcntl) und die installierte DuckDB-Version 2.0.1; offline geprüft, keine
Online-Recherche. Keine fachlichen Parameter oder Schwellenwerte eingeführt.
Konsistentes Backup/Restore von DB und Archiv samt praktischer Restore-Prüfung
bleibt beim späteren Betriebspaket; vor produktiven Migrationen dort einbinden.

## Identität (M2.14a, Migration 0005)

Additive Migration `0005_issuer_identity.sql` legt `issuer_cik_link` und
`history_continuity` an; 0001–0004 bleiben unverändert (Prüfsummen im Test fixiert).
`put`/`write_batch` akzeptieren zusätzlich `IssuerCikLink` und `HistoryContinuity`.
Vor dem Einfügen einer CIK-Verknüpfung wird gegen die gespeicherten Zeilen desselben
Emittenten bzw. derselben CIK `validate_issuer_cik_links` geprüft; ein Verstoß rollt
den gesamten Batch zurück. Lesen: `issuer_cik_links(issuer_id)` (nach `valid_from`),
`issuer_cik_links_for_cik(cik)` (CIK wird auf zehn Stellen aufgefüllt) und
`history_continuity(issuer_id)` (Einträge mit dem Emittenten als Quelle oder Ziel).
Bestehende `company`-Zeilen erhalten keine implizite Verknüpfung (keine Rückfüllung).

## Erfassungszeitpunkt der Identität (M2.14b2f, Migration 0009, F21)

Additive Migration `0009_identity_recorded_at.sql` (0001–0008 unverändert, Prüfsummen im
Test fixiert) ergänzt `recorded_at TIMESTAMPTZ` in `issuer_cik_link`, `company_link`,
`history_continuity` und `ticker_assignment`. Bestehende Zeilen behalten NULL (= unbekannt,
nicht erfunden). `DuckDBRepository(writer, clock=...)` setzt bei neuen Identitätszeilen die
Erfassungszeit des Batches (Uhr injiziert, zeitzonenbewusst, gespeichert/gelesen in UTC, nie
zurückdatiert, E76/E91); identische Wiederholung behält die erste Erfassungszeit.
`ticker_assignments`, `company_links`, `issuer_cik_links`, `issuer_cik_links_for_cik` und
`history_continuity` akzeptieren `as_of=` (inklusiv `recorded_at <= as_of`, naiver Stichtag
unzulässig); ohne `as_of` unverändert. Im Stichtagsmodus sind NULL-Zeilen unsichtbar:
ein Stichtagslauf darf nur Wissen verwenden, dessen Erfassung vor dem Stichtag belegt ist
(konservativ, kein Rückschaurisiko). `identity_recorded_at(models)` liefert je
gespeichertem Eintrag die Erfassungszeit bzw. `None` (Altbestand); nicht gespeicherte
Einträge fehlen. Diese Abbildung ist für `research.history.build_series(recorded_at=...)`
gedacht, das Altbestand mit der dokumentierten Näherung nutzt und kennzeichnet.

## Erfassungszeitpunkt der Stammdaten (M2.14b3, Migration 0010, F28b)

`0010_company_security_recorded_at.sql` ergänzt `company` und `security` um
`recorded_at TIMESTAMPTZ`. Altzeilen behalten NULL (Erfassungszeit unbekannt).
`put(model)` und `write_batch(models)` übernehmen bei neuen Stammdatenzeilen
den Zeitpunkt der injizierten Uhr. Alle neuen Stammdaten- und Identitätszeilen
eines Batches teilen sich eine Transaktion und eine Erfassungszeit (E76).

Identische Wiederholungen lassen die erste Erfassungszeit einschließlich NULL
bestehen. Abweichende Daten zum gleichen Primärschlüssel, etwa ein neuer
Firmenname, lösen `StorageError` und einen Rollback der Transaktion aus. Damit
bleibt die zum früheren Stichtag gelesene Fassung erhalten.

`companies(as_of=...)` und `securities(company_id, as_of=...)` verwenden
einen zonenbehafteten Stichtag und zeigen nur Zeilen mit `recorded_at <= as_of`.
Ohne Stichtag bleiben auch Altzeilen sichtbar.

## IR-Registry (M2.9, Migration 0006)

Additive Migration `0006_ir_registry.sql` legt `ir_source_event` (nur Einfügungen,
Statushistorie) an; Zugriff ausschließlich über `research.ir.IrRegistry`, siehe
`src/research/ir/README.md`. 0001–0005 bleiben unverändert.

## Aktienklassen (M2.15b1, Migration 0008)

Additive Migration `0008_share_classes.sql` (0001–0007 unverändert, Prüfsummen im Test
fixiert) legt nur Einfügetabellen an: `share_class_mapping`, `share_class_equivalence`
(Beleg E80 als Spalten Herkunft, Accession, Auszug, Dokument-SHA-256, Notiz; CHECK erzwingt
die Belegform), `share_count_extraction` je Filing mit `share_class_count` (inkl. `hidden`,
Fakt-ID, Kontext-ID, Rohtext, format/scale/decimals), `share_count_skipped` und
`share_count_conflict`. Jede Zeile trägt `recorded_at` (Erfassungszeit aus der Uhr des
Stores, nie zurückdatiert, E76/E91) und `shares_version`; Decimal als Text (exakt, auch
Exponent), Zeitpunkte TIMESTAMPTZ (Rückgabe UTC).

`ShareClassStore(writer, clock=...)`: `put`/`write_batch` (eine Transaktion, eine
Erfassungszeit, jeder Fehler rollt alles zurück) validieren jedes Modell erneut (auch
`model_construct`; `official_filing` ohne vollständigen Beleg wird abgelehnt). Identität ist
ein SHA-256-Inhaltsschlüssel (numerisch gleiche Decimals gleich); identische Wiederholung ist
idempotent und behält die erste Erfassungszeit. Ein abweichendes Parserergebnis zur selben
Accession ist eine neue Revision. Rückfall A→B→A: das erneute A ist eine identische
Wiederholung (Inhaltsschlüssel vorhanden) und wird nicht eingefügt; B bleibt die gültige
Revision. Gewollt: eine Extraktion ist durch Dokument und Parserversion bestimmt (Version
ist Teil des Inhalts), ein Rückfall auf exakt A ohne neue Version deutet auf eine erneute
Lieferung des alten Stands, nicht auf neues Wissen; append-only verbietet zudem, die erste
Erfassung von A zurückzudatieren oder zu duplizieren. Korrektur nur über einen neuen Inhalt. Lesen: `mappings(cik, as_of=)`, `equivalences(as_of=,
base_security_id=)`, `extractions(cik, as_of=)` (neueste Revision je Accession) – jeweils
`Recorded(recorded_at, item)`, Filter `recorded_at <= as_of` (inklusiv, `as_of` mit
Zeitzone Pflicht); die fachliche Gültigkeit `valid_from`/`valid_to` prüft
`economic_share_count` getrennt.

`stored_economic_share_count(store, cik=, day=, as_of=, base_security_id=)` setzt nur
vorhandene Funktionen zusammen: Filing mit dem spätesten berichteten Datum (verwendbare
Zahlen, Konflikte und blockierende übersprungene Fakten – `BLOCKING_CLASS_STATUSES`, dieselbe
Definition wie `economic_share_count`; nicht blockierende wie `no_class`/`other_entity`
werden ignoriert) nicht nach `day` – ein neueres Filing mit Konflikt blockiert
also statt auf ein älteres zurückzufallen; mehrere Filings an diesem Datum müssen dasselbe
Ergebnis liefern, sonst `ambiguous` (M2.15b2b: mit vereinigten `class_members` der
Filings und `document_instant` = Datum, ohne `accession`); bei gleichem Ergebnis trägt das
zurückgegebene (größte `accession`) die vereinigten `class_members` und `class_like_skipped`
aller Filings (M2.15b2c); ohne Filing `no_count` (ohne
Klassenangaben = kein Klassenergebnis). Bekannte Grenze (wie F14):
Einträge sind nicht beendbar; eine spätere Zuordnung/Rate mit Ende überlappt die offene
ältere (abweichende Werte → `ambiguous`, konservativ).
