# Aktienklassen 1.2.0 (M2.15a, E82; M2.15b1; M2.15b2)

Reine Funktionen und frozen Verträge (`extra=forbid`) für Aktienzahlen je Aktienklasse aus
Inline XBRL und deren belegte wirtschaftliche Gleichwertigkeit. Kein Netz, keine
Konfiguration; Persistenz in `research.storage.ShareClassStore` (M2.15b1, Migration 0008,
siehe Storage-README), Anwendung in Normalisierung/Qualität seit M2.15b2 (siehe dortige READMEs). `SHARES_VERSION`
versioniert Parser, Verträge und Rechenregel gemeinsam (SemVer).

1.1.0 (M2.15b1): F22 – `scheme` (xs:anyURI) und `identifier` (xs:token) werden vor dem
Vergleich leerraum-normalisiert (XML Schema Teil 2, `whiteSpace=collapse`); ein Fakt einer
anderen Kennung **mit** Klassenachse (oder `class_like`/`unknown`) behält seinen
`class_status` mit Grund `entity_mismatch` und blockiert damit die Summe
(`skipped_class_fact`, EFM 6.5.1 verlangt eine Kennung je Instanz); seine Klasse zählt nicht
zu `class_members`. Ohne Klassenachse bleibt `other_entity` nicht blockierend. Produkte und
Summe rechnen in einem lokalen Decimal-Kontext mit `DECIMAL_PRECISION` = 50 signifikanten
Stellen (Parameter `precision`), `Inexact` wird abgefangen → `not_assessable` mit Grund
`inexact` statt stiller Rundung (Standardkontext hätte nur 28 Stellen). Gelesen werden
Versionen 1.0.0 und 1.1.0.

1.2.0 (M2.15b2): `EconomicShareCount` trägt strukturierte Provenienz – `accession` des
gezählten Dokuments (auch bei `not_assessable`), `concept` der Zahlen und `sources` = die
Belegobjekte (`ShareEvidence`, inkl. Accession/Auszug/Dokument-SHA-256) der verwendeten
Zuordnungen und Verhältnisse (dedupliziert, Eingabereihenfolge; die Basis hat implizit 1
ohne Beleg). `not_assessable` trägt keine Belege. Außerdem (auch bei `not_assessable`)
`class_members` (Klassen-Member des Dokuments, leer = ohne Klassendimension; bei
`mapping_mismatch` zusätzlich die Member der gültigen Zuordnungen, ohne Member als
„(ohne Klasse)“, M2.15b2c fix-1) und
`document_instant` (spätestes berichtetes Datum des Dokuments: Zahlen, Konflikte, blockierende
übersprungene Fakten – gleiche Definition wie die Datierung in `stored_economic_share_count`,
M2.15b2b) und `class_like_skipped` (Fakt-IDs übersprungener Fakten mit Status class/class_like/
unknown, jeder Stichtag; M2.15b2b fix-1) – Grundlage der Klassensperre in der Qualität. Die Extraktion hat keinen Dokument-Hash. Rechenregel unverändert; gelesen werden
1.0.0–1.2.0.

Grund: companyfacts verliert die Klassendimension (E59, Sperren BRK-B/V/F). Das iXBRL-Deckblatt
berichtet `dei:EntityCommonStockSharesOutstanding` je Member der Achse
`us-gaap:StatementClassOfStockAxis`.

## Parser `parse_share_class_counts(document, *, accession, cik, concepts, class_axis)`

- Eingabe: Dokumenttext (`str`) oder UTF-8/ASCII-Bytes; gzip entpackt der Aufrufer.
  Nur Standardbibliothek (`html.parser`). Konzepte (Standard `DEFAULT_CONCEPTS`) und
  Klassenachse (`CLASS_AXIS`) sind konfigurierbar, ihr Präfix benennt ein URI-Muster in
  `NAMESPACE_PATTERNS` (`dei`: `http://xbrl.sec.gov/dei/JJJJ`, `us-gaap`:
  `http://fasb.org/us-gaap/JJJJ`, optional `-MM-TT`).
- Namensräume (M2.15a2): `xmlns`-Deklarationen gelten mit Gültigkeitsbereich je Element wie
  in XML Namespaces 1.0 (Stack, Kindbindung überdeckt, endet mit dem Element; `xmlns=""`
  hebt den Standard-Namensraum auf). Elemente (`ix:header`, `ix:hidden`, `ix:exclude`,
  `ix:nonFraction`, `xbrli:*`, `xbrldi:*`) sowie Konzept, Achse, Member, Einheit und Format
  werden über Namensraum-URI + lokalen Namen erkannt, nie über das wörtliche Präfix; der
  Standard-Namensraum gilt auch für QName-Werte. Ein ungebundenes Präfix (Element, Name,
  Dimension, Member) → Fakt übersprungen `unresolved_prefix`, `class_status` `unknown`
  (blockierend). Text in `ix:exclude` zählt nicht zum Faktwert. Member werden wie
  geschrieben gespeichert, zusätzlich `class_member_namespace`.
- Ausgewertet werden `ix:nonFraction`-Fakten im sichtbaren Text und in `ix:hidden`
  (`hidden=True`). Ergebnis je Fakt: Member (None ohne Dimension), Stichtag, Wert als
  `Decimal`, Einheit `shares`, Fakt-ID als Anker (fehlt `id`, Positionsanker `@n`),
  Kontext-ID, Rohtext, `format`, `scale`, `decimals`.
- Wert = transformierter Text × 10^`scale`. `scale` muss eine ganze Zahl mit |scale| ≤ 12
  (`MAX_ABS_SCALE`) sein, nicht darstellbare Werte (Decimal-Fehler) → `invalid_scale`, nie
  Ausnahme. `sign="-"` → `negative_count` (eine Aktienzahl ist nie negativ). Formate (Inline XBRL
  Transformation Registry 4 und 5 – Namensräume `…/2020-02-12` und `…/2022-02-16`,
  `IXT_NAMESPACES`; BRK 2026 verwendet TR5): ohne `format` nur `xs:decimal` ohne
  Gruppierung; `ixt:num-dot-decimal` (Gruppen `,`/Leerzeichen/NBSP in Dreiergruppen, Dezimalpunkt);
  `ixt:num-comma-decimal` (Gruppen `.`/Leerzeichen/NBSP, Dezimalkomma); `ixt:fixed-zero`
  (0 unabhängig vom Text); `ixt:zerodash` (genau ein Strichzeichen → 0). Jedes andere Format
  (auch ältere Registries oder `ixt-sec:*`) wird mit Grund
  `unknown_format` übersprungen – nie geraten. Unpassender Text → `invalid_value`.
- Übersprungen mit Grundcode (`SkippedFact`): unbekannter Kontext/Einheit, andere CIK
  (Schema `http://www.sec.gov/CIK`, beides leerraum-normalisiert verglichen), kein `instant`, Einheit nicht `shares`, `xsi:nil`,
  ungültiges `scale`/`sign`, sowie **weitere Dimensionen** außer der Klassenachse
  (explizit oder typisiert) → `extra_dimension`, nicht verwendet.
- Duplikate: gleicher Konzept/Member/Stichtag (auch über verschiedene Kontext-IDs) mit
  gleichem Wert → erster Fakt bleibt; mit anderem Wert → `ShareCountConflict`, kein Wert
  gewählt (konservativ, ohne `decimals`-Rundungsvergleich).
- `class_members`: alle Klassen-Member der Klassenachse in Dokumentreihenfolge, erfasst
  **vor** jeder Verwendbarkeitsprüfung (auch bei Zusatzdimension, typedMember,
  Zeitraumkontext, ungültigem Wert oder Konflikt; nicht bei fremder CIK). Jeder
  `SkippedFact` trägt `class_status` (`class`; `class_like` = Achse mit lokalem Namen
  `StatementClassOfStockAxis` in anderem Namensraum; `no_class`; `unknown` bei fehlendem
  Kontext oder ungebundenem Präfix; `other_entity`), `class_member` und `instant`.

## Verträge und Belegregel (E80)

- `ShareEvidence`: `official_filing` nur über `ShareEvidence.from_filing(document, accession=,
  excerpt=)`: Accession-Format, Auszug ohne Markup, mindestens 20 sichtbare Zeichen
  (wie M2.14b2a), wörtlich im **sichtbaren** Dokumenttext (Whitespace-normalisiert, Entitäten
  aufgelöst; `ix:header`/`ix:hidden`, `head`/`title`, `script`/`style`, `hidden`,
  `display:none` zählen nicht). Gespeichert werden Accession, normalisierter Auszug und
  SHA-256 des geprüften Dokuments. Sonst `ShareEvidence.manual(note)` →
  `manual_confirmed` mit Pflichtnotiz. Direkte Konstruktion prüft nur die Form und ist für das
  Wiedereinlesen bereits geprüfter Belege gedacht (Persistenz M2.15b).
- `ShareClassMapping`: CIK + Klassen-Member (None = Angabe ohne Klassendimension) →
  `security_id`, Zeitraum halboffen `[valid_from, valid_to)`, Beleg.
- `ShareClassEquivalence`: `security_id` → `base_security_id`, `ratio` (endliches `Decimal`
  > 0, kein float/bool) = **wirtschaftliche Ansprüche je Aktie relativ zu einer Basisaktie**,
  Zeitraum halboffen, Beleg. Die Basis selbst hat implizit 1 (kein Eintrag mit sich selbst).

### Umwandlungsrecht ≠ wirtschaftliche Gleichwertigkeit

Ein Umwandlungsrecht sagt nur, in wie viele Aktien einer anderen Klasse getauscht werden
*kann*; es belegt nicht, welchen Anteil an Dividenden, Ausschüttungen und Liquidationserlös
eine Aktie heute hat. Maßgeblich ist allein der belegte wirtschaftliche Anspruch:

- Berkshire Hathaway: Class B hat Dividenden- und Ausschüttungsrechte von 1/1500 einer
  Class A. In B-Äquivalenten: A mit Verhältnis 1500, B = Basis. Dass A in 1500 B umgewandelt
  werden kann, ist allein kein Beleg. Basis so wählen, dass Verhältnisse exakt als Decimal
  darstellbar sind (1/1500 ist es nicht → Basis B).
- Visa: Class B-1/B-2/B-3/C werden zu as-converted-Raten in Class A gerechnet; diese Raten
  ändern sich (Litigation-Anpassungen, Umtauschprogramme). Nur mit datiertem Beleg und
  passendem Gültigkeitszeitraum verwenden.
- Alphabet A/B/C: gleiche wirtschaftliche Rechte, unterschiedliche Stimmrechte → Verhältnis 1,
  aber ebenfalls nur mit Beleg.

## `economic_share_count(counts, mappings, equivalences, *, day, base_security_id)`

Wert = Σ Anzahl × Verhältnis in Basisaktien, mit Formel, Eingaben (Member, Security,
Fakt-ID, Anzahl, Verhältnis, Produkt) und Belegtexten.

**Grundregel (M2.15a2):** `ok` nur, wenn die Klassen des Dokuments am Stichtag **genau** den
Klassen der für CIK, Stichtag und `day` gültigen Zuordnungen entsprechen und jede Klasse
genau einen verwendbaren Wert hat. Zuordnung und Verhältnis müssen je **ein** Eintrag sein,
der Stichtag und `day` abdeckt (ändert sich das Verhältnis dazwischen → nicht bewertbar).
`not_assessable` mit `reason_code` und Grund bei: `conflict`; `missing_class` (Klasse des
Dokuments ohne verwendbare Zahl); `skipped_class_fact` (übersprungener Fakt mit Status
`class`, `class_like` oder `unknown` am selben oder unbekanntem Stichtag – konservativ
auch bei beliebiger URI der Klassenachse); `no_count`; `mixed_instants`;
`instant_after_day`; `unknown_member` (Klasse ohne gültige Zuordnung); `mapping_mismatch`
(gültig zugeordnete Klasse fehlt im Dokument; ohne Klassendimension nicht genau eine
gültige Zuordnung, z. B. nur Gesamtangabe bei A/B/C-Zuordnung); `missing_ratio`
(fehlend/abgelaufen/andere Basis); `ambiguous` (widersprüchliche Zuordnungen/Verhältnisse,
mehrere Konzepte, gleiches Member in verschiedenen Namensräumen).

Ohne Klassendimension (einklassig): genau eine gültige Zuordnung; ist deren Security die
Basis, bleibt der Wert unverändert (Verhältnis 1 implizit dokumentiert), sonst gilt das
belegte Verhältnis. Gibt es Klassen, wird ein zusätzlicher Fakt ohne Dimension als
Gesamtangabe betrachtet und nicht addiert; weicht er am selben Stichtag von der Summe der
Klassen-Stückzahlen ab, enthält das Ergebnis die Warnung `total_mismatch`. Ergebnis
unabhängig von der Reihenfolge der Zuordnungen und Verhältnisse.

## Prüfung an den echten Spike-Dateien (Manager-Hilfe, nur lesen)

```python
import gzip, pathlib
from research.shares import parse_share_class_counts

path = pathlib.Path("var/spikes/sec/lauf-1/BRK-B/filings/0001193125-26-452412/brka-20260930.htm")
result = parse_share_class_counts(
    gzip.decompress(path.read_bytes()), accession="0001193125-26-452412", cik="1067983"
)
print([(c.class_member, c.value) for c in result.counts])
# erwartet: CommonClassAMember 480476, CommonClassBMember 1403805594
```

Beobachtet (lauf-1, Q2 und Q3/2026, 32 Dokumente ohne übersprungene Fakten): GOOGL A/B/C mit `scale=6` (B ohne `format`), V fünf Member
(A, B-1, B-2, B-3, C), F `CommonStockMember` + `CommonClassBMember`; Einklassige liefern
einen Fakt ohne Dimension. Die CIK ist die des Emittenten (nicht das Accession-Präfix eines
Filing-Agenten).
