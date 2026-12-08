# Aktienklassen 1.0.0 (M2.15a, E82)

Reine Funktionen und frozen Verträge (`extra=forbid`) für Aktienzahlen je Aktienklasse aus
Inline XBRL und deren belegte wirtschaftliche Gleichwertigkeit. Keine Persistenz, kein Netz,
keine Konfiguration; Anwendung in Normalisierung/Qualität folgt in M2.15b. `SHARES_VERSION`
versioniert Parser, Verträge und Rechenregel gemeinsam (SemVer).

Grund: companyfacts verliert die Klassendimension (E59, Sperren BRK-B/V/F). Das iXBRL-Deckblatt
berichtet `dei:EntityCommonStockSharesOutstanding` je Member der Achse
`us-gaap:StatementClassOfStockAxis`.

## Parser `parse_share_class_counts(document, *, accession, cik, concepts, class_axis)`

- Eingabe: Dokumenttext (`str`) oder UTF-8/ASCII-Bytes; gzip entpackt der Aufrufer.
  Nur Standardbibliothek (`html.parser`). Konzepte (Standard `DEFAULT_CONCEPTS`) und
  Klassenachse (`CLASS_AXIS`) sind konfigurierbar. QNames von Konzept und Dimension werden
  über die `xmlns:`-Deklarationen des Dokuments aufgelöst und als (Namensraum-URI, lokaler
  Name) verglichen; das konfigurierte Präfix gilt mit der URI, die das Dokument ihm gibt.
  Ein anderes Präfix derselben URI zählt also als dieselbe Achse; gleicher lokaler Name in
  anderem Namensraum nicht. Erste Deklaration eines Präfixes gilt dokumentweit; nicht
  deklarierte Präfixe werden wörtlich verglichen. Member bleiben wie geschrieben.
- Ausgewertet werden `ix:nonFraction`-Fakten im sichtbaren Text und in `ix:hidden`
  (`hidden=True`). Ergebnis je Fakt: Member (None ohne Dimension), Stichtag, Wert als
  `Decimal`, Einheit `shares`, Fakt-ID als Anker (fehlt `id`, Positionsanker `@n`),
  Kontext-ID, Rohtext, `format`, `scale`, `decimals`.
- Wert = transformierter Text × 10^`scale`. `scale` muss eine ganze Zahl mit |scale| ≤ 12
  (`MAX_ABS_SCALE`) sein, nicht darstellbare Werte (Decimal-Fehler) → `invalid_scale`, nie
  Ausnahme. `sign="-"` → `negative_count` (eine Aktienzahl ist nie negativ). Formate (Inline XBRL
  Transformation Registry 4, Teilmenge): ohne `format` nur `xs:decimal` ohne Gruppierung;
  `ixt:num-dot-decimal` (Gruppen `,`/Leerzeichen/NBSP in Dreiergruppen, Dezimalpunkt);
  `ixt:num-comma-decimal` (Gruppen `.`/Leerzeichen/NBSP, Dezimalkomma); `ixt:fixed-zero`
  (0 unabhängig vom Text); `ixt:zerodash` (genau ein Strichzeichen → 0). Jedes andere Format
  (auch ältere TR-Namen wie `ixt:numdotdecimal` oder `ixt-sec:*`) wird mit Grund
  `unknown_format` übersprungen – nie geraten. Unpassender Text → `invalid_value`.
- Übersprungen mit Grundcode (`SkippedFact`): unbekannter Kontext/Einheit, andere CIK
  (Schema `http://www.sec.gov/CIK`), kein `instant`, Einheit nicht `shares`, `xsi:nil`,
  ungültiges `scale`/`sign`, sowie **weitere Dimensionen** außer der Klassenachse
  (explizit oder typisiert) → `extra_dimension`, nicht verwendet.
- Duplikate: gleicher Konzept/Member/Stichtag (auch über verschiedene Kontext-IDs) mit
  gleichem Wert → erster Fakt bleibt; mit anderem Wert → `ShareCountConflict`, kein Wert
  gewählt (konservativ, ohne `decimals`-Rundungsvergleich).
- `class_members`: alle Klassen-Member der Klassenachse in Dokumentreihenfolge, erfasst
  **vor** jeder Verwendbarkeitsprüfung (auch bei Zusatzdimension, typedMember,
  Zeitraumkontext, ungültigem Wert oder Konflikt; nicht bei fremder CIK). Jeder
  `SkippedFact` trägt `class_status` (`class`, `no_class`, `unknown` bei fehlendem Kontext,
  `other_entity`), `class_member` und `instant` (None ohne Stichtag).

## Verträge und Belegregel (E80)

- `ShareEvidence`: `official_filing` nur über `ShareEvidence.from_filing(document, accession=,
  excerpt=)`: Accession-Format, Auszug ohne Markup, mindestens 20 sichtbare Zeichen
  (wie M2.14b2a), wörtlich im **sichtbaren** Dokumenttext (Whitespace-normalisiert, Entitäten
  aufgelöst; `ix:header`/`ix:hidden`, `head`/`title`, `script`/`style`, `hidden`,
  `display:none` zählen nicht). Gespeichert werden Accession, normalisierter Auszug und
  SHA-256 des geprüften Dokuments. Sonst `ShareEvidence.manual(note)` →
  `manual_confirmed` mit Pflichtnotiz. Direkte Konstruktion prüft nur die Form und ist für das
  Wiedereinlesen bereits geprüfter Belege gedacht (Persistenz M2.15b).
- `ShareClassMapping`: CIK + Klassen-Member → `security_id`, Zeitraum halboffen
  `[valid_from, valid_to)`, Beleg.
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
Fakt-ID, Anzahl, Verhältnis, Produkt) und Belegtexten. Zuordnung und Verhältnis müssen je
**ein** Eintrag sein, der den Stichtag der Zahl und `day` abdeckt (ändert sich das Verhältnis
dazwischen → nicht bewertbar). `not_assessable` mit `reason_code` und Grund bei:
`conflict`, `missing_class` (eine Klasse des Dokuments ohne verwendbare Zahl – keine
Teilsummen), `skipped_class_fact` (übersprungener Fakt mit Klassenachse oder unbekanntem
Kontext am selben oder unbekanntem Stichtag, auch wenn die Klasse sonst gezählt ist),
`no_count`, `mixed_instants`, `instant_after_day`, `unknown_member`
(keine gültige Zuordnung), `missing_ratio` (fehlend/abgelaufen/andere Basis), `ambiguous`
(widersprüchliche Zuordnungen/Verhältnisse, mehrere Konzepte). Einklassige Emittenten (nur
Fakt ohne Dimension): Wert unverändert, Verhältnis 1 implizit dokumentiert. Gibt es Klassen,
wird ein zusätzlicher Fakt ohne Dimension als Gesamtangabe betrachtet und nicht addiert;
weicht er am selben Stichtag von der Summe der Klassen-Stückzahlen (nicht Äquivalente) ab,
enthält das Ergebnis die Warnung `total_mismatch` (kein Fehler).
Ergebnis unabhängig von der Reihenfolge der Zuordnungen und Verhältnisse.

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

Beobachtet (lauf-1, Q3/2026): GOOGL A/B/C mit `scale=6` (B ohne `format`), V fünf Member
(A, B-1, B-2, B-3, C), F `CommonStockMember` + `CommonClassBMember`; Einklassige liefern
einen Fakt ohne Dimension. Die CIK ist die des Emittenten (nicht das Accession-Präfix eines
Filing-Agenten).
