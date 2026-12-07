# M2.9 – IR-Registry (IR_REGISTRY_VERSION 1.1)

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
keine vertraulich wirkenden Parameternamen (siehe unten). Normalisierung: Schema/Host klein, abschließender
Host-Punkt und Port 443 entfernt, Fragment entfernt, leerer Pfad → `/`; Pfad und Query bleiben unverändert.

### Vertrauliche URL-Bestandteile (M2.18a, Version 1.1)
Geprüft werden nur **Namen**, nie Werte: Query-Parameter (getrennt an `&` und `;`), Matrix-Parameter je
Pfadsegment (RFC 3986 §3.3, `;jsessionid=…`, auch `%3B` nach Dekodierung) und Fragment-Parameter
(Teile mit `=`, getrennt an `& ; ?`, z. B. OAuth-Implicit `#access_token=…`). Ein Anker wie `#top` ist kein Parameter.

Normalisierung je Name: Prozent-Dekodierung (`+` als Leerzeichen, Formularkodierung) bis `MAX_DECODE_ROUNDS = 3`
Runden; ist der Name danach noch weiter dekodierbar, wird abgelehnt. Dann Unicode-NFKC (Vollbreite `ｔｏｋｅｎ` → `token`),
Namen, die nach NFKC noch Nicht-ASCII-Zeichen enthalten, werden immer abgelehnt (Homoglyphen, die NFKC nicht faltet,
z. B. kyrillisches `о`, `İ`; Manager-Entscheidung, kein Restrisiko; Vollbreite `ｐａｇｅ` → `page` bleibt gültig). Dann
Zerlegung in Token zeichenweise (ohne Regex-Ersetzungen) an jedem nicht alphanumerischen Zeichen, an camelCase-
und Akronymgrenzen (`AWSAccessKeyId` → aws, access, key, id; `XAmzSignature` → x, amz, signature) und an
Buchstabe/Ziffer-Grenzen (`sigV4` → sig, v, 4), danach `casefold`.

Ablehnung, wenn
1. ein Token in `SECRET_TOKENS` steht (token, secret, password, passwd, pwd, passw, pass, passphrase, credential(s),
   auth, authorization, oauth, apikey, key, sig, signature, session, sessionid, sid, jsessionid, phpsessid,
   aspsessionid, otp, totp, mfa, bearer, jwt, private, cookie, nonce, hmac, csrf/xsrf, saml, ticket, pin u. a.);
2. ein Token einen eindeutig vertraulichen Stamm/ein Kompositum enthält (`SECRET_SUBSTRINGS`: token, secret, passw,
   credential, signature, session, sessid, apikey, authkey, accesskey, privatekey, authcode, passcode, …) –
   erfasst `apitoken`, `accesstoken`, `clientsecret`, `sessiontoken`, `ASPSESSIONIDxyz`;
3. der zusammengesetzte Name mit `xamz` (AWS SigV4 `X-Amz-*`) oder `xgoog` (GCS V4 `X-Goog-*`) beginnt oder
   `awsaccesskeyid`/`googleaccessid` lautet (V2-signierte URLs);
4. `code` der ganze Name ist (OAuth-Autorisierungscode) oder neben einem Qualifizierer aus `CODE_QUALIFIERS`
   steht (auth, access, verification, reset, login, security, otp, …);
5. die Query `sv` zusammen mit `se`/`sp`/`sr`/`st`/`srt`/`ss`/`spr` enthält (Azure SAS, auch ohne `sig`).

Begründete Entscheidungen: `key` und `sid` gelten als Token immer (harmlose Wörter wie `keyword`, `monkey`
werden nicht zerlegt und bleiben gültig); `code` nur ganz oder qualifiziert, damit `country_code`, `countryCode`,
`zipcode`, `currency_code` gültig bleiben; `auth` nur als ganzes Token, damit `author`, `authority` gültig bleiben.
Bewusste Fehlablehnungen (Sicherheit vor Bequemlichkeit, IR-URLs werden manuell gepflegt und sind selten
parametrisiert): `tokenizer`, `secretary`, Namen mit `session`. Die Fehlermeldung ist generisch und nennt weder
Namen noch Wert; die Modelle setzen `hide_input_in_errors=True`, damit die URL nicht in `ValidationError`-Texten
erscheint. Auch harmlose Nicht-ASCII-Namen (z. B. `pagé`) werden dadurch abgelehnt (bewusst).

Quellen: OWASP „Information exposure through query strings in URL“ und OWASP ASVS V8/V3 (keine sensiblen Daten
und Session-Kennungen in URLs), RFC 3986 (Query, Fragment, Pfadparameter, Prozentkodierung), AWS Signature
Version 4 (Query-Parameter `X-Amz-*`), Google Cloud Storage Signed URLs (`X-Goog-*`, `GoogleAccessId`), Azure Storage
SAS (`sv`, `se`, `sp`, `sr`, `st`, `sig`), RFC 6749 (OAuth `code`, `access_token` im Fragment).

Version 1.1: Validierung strenger als 1.0 (Matrix, Fragment, kodierte Namen); 1.0-Payloads sind nicht mehr lesbar,
bisher gibt es keine Produktivdaten.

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
