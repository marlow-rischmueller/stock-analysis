# M2.9 – IR-Registry (IR_REGISTRY_VERSION 1.0)

Manuell gepflegte Registry offizieller IR-Quellen je Firma (`company_id` = `Company.id`).
**Kein Abruf, keine URL-Prüfung per Netz**: Die Registry liefert nur Daten; der Abrufer für
IR-Dokumente folgt später und nur nach Freigabe (E09/E23).

## Vertrag `IrSource` (frozen, `extra=forbid`)
`company_id`, `url`, `kind` (`ir_home | rss | sitemap | report_index | api`),
`status` (`unverified | verified | broken | retired`), `origin` (`sec_filing | manual`,
bei `sec_filing` Pflicht-`origin_reference`, z. B. Accession), `valid_from`/`valid_to`
(halboffen `[von, bis)`), `verified_at`/`verified_by` (`manual`), `note`, `recorded_at` (UTC).
`verified` verlangt Zeitpunkt, `manual` und nicht leere Notiz; andere Status tragen keine
Verifikationsangaben.

URL-Regeln (`normalize_ir_url`): nur `https`, Host Pflicht, keine Zugangsdaten (`user@`),
keine geheimen Query-Parameter (token, key, secret, password, signature, auth, session,
credential, X-Amz-…). Normalisierung: Schema/Host klein, abschließender Host-Punkt und
Port 443 entfernt, Fragment entfernt, leerer Pfad → `/`; Pfad und Query bleiben unverändert.

## Persistenz
Migration `0006_ir_registry.sql` (additiv): Tabelle `ir_source_event`, nur Einfügungen.
Jeder Statuswechsel ist eine neue Zeile mit vollständigem Vertrag als JSON (Historie, E61).
Je `(company_id, url)` höchstens ein aktiver (nicht `retired`) Eintrag; nach `retire` darf die
URL neu angelegt werden. Regeln werden unter dem Batch-Lock des `WriterService` geprüft;
bei Verstoß `IrRegistryError`, nichts wird geschrieben.

## Funktionen (`IrRegistry(writer)`)
- `add(source)` – Start mit `unverified` oder `verified`.
- `update_status(company_id, url, status, at=, note=, valid_to=)` – kein Wechsel aus `retired`,
  kein unveränderter Status, Zeitpunkt nicht vor dem letzten Eintrag.
- `retire(company_id, url, at=, note=, valid_to=)`.
- `history(company_id, url=None)`, `current(company_id)` (letzter Stand je URL).
- `active_sources(company_id, day, include_unverified=False)` – am Stichtag gültige, nicht
  `broken`/`retired` Quellen; standardmäßig nur `verified`. Reihenfolge (03 IR-Adapter):
  rss, sitemap, report_index, api, ir_home; danach URL.
- `coverage(company_id, day)` → `IrCoverage` mit `none | unverified_only | verified | broken`
  (Vorrang verified > unverified > broken) und Anzahl gültiger Quellen; eine Firma ohne Eintrag
  liefert sichtbar `none`.
