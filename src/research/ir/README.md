# M2.9 – IR-Registry (IR_REGISTRY_VERSION 1.3)

Manuell gepflegte Registry offizieller IR-Quellen je Firma (`company_id` = `Company.id`).
**Kein Abruf, keine URL-Prüfung per Netz**: Die Registry liefert nur Daten; der Abrufer für
IR-Dokumente folgt später und nur nach Freigabe (E09/E23).

## Vertrag `IrSource` (frozen, `extra=forbid`)
`company_id`, `url`, `kind` (`ir_home | rss | sitemap | report_index | api`),
`status` (`unverified | verified | broken | retired`), `origin` (`sec_filing | manual`,
bei `sec_filing` Pflicht-`origin_reference`, z. B. Accession), `valid_from`/`valid_to`
(halboffen `[von, bis)`), `verified_at`/`verified_by` (`manual`), `note`, `recorded_at` (UTC).
`verified` verlangt Zeitpunkt, `manual` und nicht leere Notiz; andere Status tragen keine
Verifikationsangaben. Seit M2.18b gilt `verified_at <= recorded_at` (E76).

URL-Regeln (`normalize_ir_url`): nur `https`, Host Pflicht, keine Zugangsdaten (`user@`),
keine vertraulich wirkenden Parameternamen (siehe unten). Normalisierung: Schema/Host klein, **ein** abschließender
Host-Punkt und Port 443 entfernt, Fragment entfernt, Pfad kanonisch (siehe unten); die Query bleibt unverändert.

### Pfad und Host (M2.18c, Version 1.3)
Rohtext zuerst (E95): außen werden nur Leerzeichen U+0020 entfernt (bisher dokumentiert und getestet); danach führen
jedes Nicht-ASCII-Zeichen (auch in Pfad, Query, Fragment) sowie Leerzeichen und Steuerzeichen (C0 0x00–0x1F, DEL,
C1 – auch Tab/Zeilenumbruch außen) an beliebiger Stelle zur Ablehnung, nie zu stillem Entfernen. Grund: `urlsplit`
verwirft führende C0-Zeichen und `str.lower()` faltet z. B. das Kelvin-Zeichen zu `k`, beides würde Prüfungen
umgehen; außerdem gibt es so je Adresse nur eine Identität (`/%C3%A4`, nicht `/ä`).
Pfad (RFC 3986): zuerst Prozentkodierung normalisieren – Oktette nicht reservierter Zeichen (`A–Z a–z 0–9 - . _ ~`,
§2.3) dekodieren (§6.2.2.2, z. B. `%7e` → `~`, `%2e` → `.`), alle übrigen Tripel mit großen Hex-Ziffern (§6.2.2.1,
`%2f` → `%2F`); ungültige Tripel (`%zz`, `%2`) werden abgelehnt. Begründung: beide Schritte sind laut §6.2.2 für jede
URI bedeutungsgleich, ändern also nie das Ziel, und vermeiden Duplikate je Schreibweise. Danach Punktsegmente nach
§5.2.4 auflösen (`/a/b/../c` → `/a/c`, `/a/%2E%2E/b` → `/b`); doppelt kodiert (`%252e`) ist kein Punktsegment.
Leerer Pfad → `/`; ein abschließender Slash bleibt signifikant (§6.2.3: `/a/` ≠ `/a`); leere Segmente (`//`) bleiben.
Ein `\` im Pfad wird abgelehnt (WHATWG wertet ihn bei `https` als `/` – mehrdeutig). Die Prüfung vertraulicher
Namen läuft unverändert auf dem Originalpfad.

Host: abgelehnt werden
- IP-Literale: IPv6 (`[...]`) und IPv4 in allen Schreibweisen des WHATWG-URL-Standards (IPv4-Parser): dezimal,
  oktal (`0177.0.0.1`), hex (`0x7f000001`, `0x`), verkürzt (`127.1`), Ganzzahl (`2130706433`), mit Punkt am Ende;
- ein numerisches letztes Label (WHATWG „ends in a number“: nur Ziffern oder `0x`-Hex, z. B. `example.123`,
  `256.256.256.256`, `example.0x1`) – Browser würden solche Hosts als IPv4 deuten oder verwerfen;
- Nicht-ASCII-Hosts (IDN): Entscheidung **ablehnen statt umwandeln**; internationalisierte Namen als Punycode (`xn--…`)
  eintragen. Begründung: Pythons eingebauter `idna`-Codec setzt IDNA 2003 um, Browser UTS #46/IDNA 2008 (z. B. `ß`
  verschieden); eine eigene Umwandlung wäre mehrdeutig, eine Bibliothek wäre eine neue Abhängigkeit; Homoglyphen
  (kyrillisches `а`) und Faltungen (Kelvin-Zeichen → `k`, Vollbreite Ziffern → `127.0.0.1`) würden sonst verdeckt.
  Geprüft wird der Rohtext der Autorität vor dem Kleinschreiben;
- Labels über 63 und Hosts über 253 Zeichen (ohne Punkt am Ende; RFC 1035 §2.3.4, RFC 1123 §2.1),
  leere Labels (`example.com..`);
- reservierte bzw. nicht öffentliche Namen (E95, `SPECIAL_USE_SUFFIXES`, ganzer Name oder Label-Endung, Groß/Klein und
  Punkt am Ende egal): `localhost`/`*.localhost` (RFC 6761 §6.3), `.local` (RFC 6762), `.home.arpa` (RFC 8375),
  `.internal` (ICANN-Beschluss 2024, privater TLD), `.localdomain` (verbreiteter Resolver-Standard); zulässig bleiben
  `example.*` (RFC 2606, Testfixtures) und Namen wie `localhost.example.com`;
- einlabelige Hosts (`intranet`, kein Punkt nach Entfernen des einen Punkts am Ende) – Suchdomänen würden sie intern
  auflösen.

**Pflicht für den späteren Abrufer (M2.10/M2.11, E95):** Der Namensfilter ersetzt keine Prüfung beim Abruf. Ein
öffentlicher Name kann auf interne Adressen zeigen (DNS-Rebinding, interne Auflösung, Weiterleitungen). Der Abrufer
muss die **aufgelöste IP** jeder Verbindung (auch nach Redirects) prüfen und private, Loopback-, Link-Local-, ULA-,
CGNAT- und Metadaten-Adressen (z. B. `169.254.169.254`) ablehnen.
Port: `0` und ungültige Ports (nicht numerisch, Vorzeichen, über 65535) werden abgelehnt; `443` entfällt.
Abgesichert durch Tabellentests und eine kombinatorische Prüfung mit festem Seed (`test_ir_url_host_path.py`):
Normalisierung idempotent, angenommene URLs ohne IP-Host, mit gültigem Port und ohne Punktsegmente, alle
generierten IP-Schreibweisen abgelehnt.

### Vertrauliche URL-Bestandteile (M2.18a, Version 1.1)
Geprüft werden nur **Namen**, nie Werte: Query-Parameter (getrennt an `&` und `;`), Matrix-Parameter je
Pfadsegment (RFC 3986 §3.3, `;jsessionid=…`, auch `%3B` nach Dekodierung) und Fragment-Parameter
(Teile mit `=`, getrennt an `& ; ?`, z. B. OAuth-Implicit `#access_token=…`). Ein Anker wie `#top` ist kein Parameter.

Normalisierung je Name: Prozent-Dekodierung (`+` als Leerzeichen, Formularkodierung) bis `MAX_DECODE_ROUNDS = 3`
Runden; ist der Name danach noch weiter dekodierbar, wird abgelehnt. Dann Unicode-NFKC (Vollbreite `ｔｏｋｅｎ` → `token`),
Namen mit Steuerzeichen (C0, DEL, C1) nach Dekodierung werden immer abgelehnt (`tok%00en`, `pa%00ge`). Namen, die
nach NFKC noch Nicht-ASCII-Zeichen enthalten, werden immer abgelehnt (Homoglyphen, die NFKC nicht faltet, z. B.
kyrillisches `о`, `İ`; Manager-Entscheidung, kein Restrisiko; Vollbreite `ｐａｇｅ` → `page` bleibt prozentkodiert gültig; seit E95 sind
Nicht-ASCII-Namen nur prozentkodiert möglich, roh lehnt bereits die Rohtextprüfung ab). Dann
Zerlegung in Token zeichenweise (ohne Regex-Ersetzungen) an jedem nicht alphanumerischen Zeichen, an camelCase-
und Akronymgrenzen (`AWSAccessKeyId` → aws, access, key, id; `XAmzSignature` → x, amz, signature) und an
Buchstabe/Ziffer-Grenzen (`sigV4` → sig, v, 4), danach `casefold`. Der **zusammengefügte Name** ist die
Verkettung aller Token ohne Trenner (`sess_id` → `sessid`, `Basic-Auth` → `basicauth`).

Ablehnung, wenn
1. ein Token in `SECRET_TOKENS` steht (token, secret, password, passwd, pwd, pw, passw, pass, passphrase,
   credential(s), auth, authorization, oauth, apikey, key, sig, signature, session, sessionid, sid, jsessionid,
   phpsessid, aspsessionid, otp, totp, mfa, bearer, jwt, private, cookie, nonce, hmac, csrf/xsrf, saml, ticket, pin, `policy` (CloudFront), `verify` (Cloudflare-Token-Authentifizierung) u. a.);
2. der zusammengefügte Name einen Stamm aus `SECRET_SUBSTRINGS` enthält (token, secret, passw, pwd, pass, credential,
   creds, apikey, privatekey, privkey, passkey, signature, jwt, bearer, session, sessid, otp, saml, cookie, nonce, `hdnts`/`hdnea` (Akamai EdgeAuth),
   `assertion` (RFC 7521/7523 `client_assertion`), `verifier` (RFC 7636 PKCE `code_verifier`)) –
   ohne Ausnahmen; erfasst `userpwd`, `userpass`, `awscreds`, `idjwt`, `samlresponse`, `accesstoken`, `sessId`;
3. der zusammengefügte Name `auth` enthält, nachdem ganze Token aus `AUTH_RELEASED_WORDS` (author, authors, authority,
   authorities, authorship, authored) weggelassen wurden (`basicauth`, `xauth`, `authentication`, `authid`);
4. **key:** der zusammengefügte Name an beliebiger Stelle `key` enthält, nachdem ganze Token aus
   `KEY_RELEASED_WORDS` (keyword, keywords) weggelassen wurden (`accountkey`, `key1`, `keyid`, `Key-Pair-Id`);
   damit werden `key_figures`, `keyFigures` und `keyfigures` einheitlich abgelehnt;
5. **code:** der ganze Name `code` ist (OAuth-Autorisierungscode, RFC 6749) oder `code` mit einem Qualifizierer aus
   `CODE_QUALIFIERS` steht – als Token oder direkt davor im zusammengefügten Namen am Ende (verification, verify, reset,
   otp, sms, auth, access, confirm, activation, invite, promo, security, pin, pass, mfa, twofa, 2fa, recovery, login,
   oauth, authorization); `country_code`, `zipcode`, `postcode`, `currencycode`, `langcode`, `isocode` bleiben gültig;
6. der zusammengefügte Name mit `xamz` (AWS SigV4 `X-Amz-*`) oder `xgoog` (GCS V4 `X-Goog-*`) beginnt oder
   `awsaccesskeyid`/`googleaccessid` lautet (V2-signierte URLs);
7. die Query `sv` zusammen mit `se`/`sp`/`sr`/`st`/`srt`/`ss`/`spr` enthält (Azure SAS, auch ohne `sig`);
8. **Ablaufregel:** die Query oder die Fragment-Parameter einen Ablaufparameter (Token in `EXPIRY_TOKENS`: expires,
   expiry, expire, exp, e, ttl, deadline; oder `validuntil`/`valid_until`) und mindestens einen weiteren Parameter
   enthalten – typisch für CDN-signierte, befristete Links (nginx `secure_link` `md5`+`expires`, Limelight/Edgio
   `h`+`e`, CloudFront `Expires`). IR-Quellen sind dauerhafte Adressen, Ablaufzeiten sind dort nicht legitim;
   ein Ablaufparameter allein (`?e=1`) bleibt erlaubt;
9. ein Token `sign`, `signed`, `hash`, `digest`, `mac`, `hmac`, `urlsig`, `tkn` oder `gda` (Akamai `__gda__`) ist
   oder der zusammengefügte Name `md5`, `sha1`, `sha256` oder `urlsig` enthält.

Bewusste Fehlablehnungen (Sicherheit vor Bequemlichkeit; IR-URLs werden manuell gepflegt und sind selten
parametrisiert) – bekannte bewusste Fehlablehnungen (Beispiele, keine abschließende Liste):
- `key`: `key_figures`, `keyFigures`, `keyfigures`, `key_dates`, `key_metrics`, `keynote`, `keys`, `hotkey`,
  `keywordsearch`, `monkey`, `turkey`, `hockey`, `jockey`, `whiskey`, `donkey` (frei nur die Token `keyword`, `keywords`);
- `pass`: `passthrough`, `bypass`, `passport`, `passage`, `compass`, `passive`;
- `otp`: `hotpot`, `footprint`, `spotprice`, `notPublished`, `notpaid`;
- Signatur/Hash: `sign`, `signed`, `hash`, `digest`, `mac`, `md5`/`sha1`/`sha256` in jedem Namen, `tkn`;
- Ablauf: `expires`, `exp`, `e`, `ttl`, `deadline`, `valid_until` neben einem weiteren Parameter;
- `token`/`secret`/`session`: `tokenizer`, `secretary`, alle Namen mit `session`;
- `auth`: `authorname` ohne Trenner (mit Trenner oder camelCase wie `author_name`/`authorName` erlaubt);
- `code`: `pincode` (Qualifizierer `pin`), `promocode`/`promo_code` (Qualifizierer `promo`);
- `policy` (z. B. `privacy_policy`), `verify`;
- harmlose Nicht-ASCII-Namen (`pagé`) und Namen mit Steuerzeichen.
Bewusst erlaubt: `code_challenge` (RFC 7636 §4.2: öffentlich, aus dem Verifier abgeleitet), `country_code`, `zipcode`.

Fragmente werden vor der Zerlegung mit derselben Logik wie Namen dekodiert, damit `%3D`/`%26` keinen Parameter
verbergen (`#access_token%3Dabc`, `#x=1%26token%3Dabc` → abgelehnt; `#top`, `#section-2` bleiben erlaubt).

### Fehler ohne Eingabewerte
Alle Meldungen von `normalize_ir_url` sind generisch und nennen weder Namen noch Wert; Parserfehler aus `urllib`
(z. B. nicht numerischer Port `host:Wert`, ungültiges IPv6) werden abgefangen und außerhalb des `except`-Blocks durch
eine generische Meldung ersetzt (`__cause__`/`__context__` sind `None`). Die Modelle setzen `hide_input_in_errors=True`;
**Pydantic liefert die Eingabe trotzdem in `ValidationError.errors()`/`.json()`**. Externe Eingaben (UI, später die API
aus M2.8) müssen daher den sicheren Pfad `IrSource.from_input(data)` nutzen: Er wirft `IrInputError` (ein `ValueError`)
nur mit Feldnamen (unbekannte Felder als „unbekanntes Feld“), ohne Ursache/Kontext. `IrRegistry.update_status` wandelt
ungültige Statuswechsel ebenso ohne Verkettung in `IrRegistryError` um; gespeicherte Zeilen, die beim Laden nicht
validieren (z. B. manipuliert), melden `IrRegistryError` ohne Inhalt und ohne Ursache/Kontext. Für M2.8 gilt: `ValidationError` aus direkter
Modellkonstruktion nie ausgeben, loggen oder an Clients zurückgeben.

Quellen: OWASP „Information exposure through query strings in URL“ und OWASP ASVS V8/V3 (keine sensiblen Daten
und Session-Kennungen in URLs), RFC 3986 (Query, Fragment, Pfadparameter, Prozentkodierung), AWS Signature
Version 4 (Query-Parameter `X-Amz-*`), Google Cloud Storage Signed URLs (`X-Goog-*`, `GoogleAccessId`), Azure Storage
SAS (`sv`, `se`, `sp`, `sr`, `st`, `sig`), RFC 6749 (OAuth `code`, `access_token` im Fragment).

Version 1.1: Validierung strenger als 1.0 – zusätzlich Matrix, Fragment, kodierte, zusammengesetzte und Nicht-ASCII-
Namen. Einzige Lockerung: die Wörter aus `AUTH_RELEASED_WORDS` (author …), die 1.0 nur über den nackten Teilstring
`auth` ablehnte. Ein Test belegt, dass alle übrigen 1.0-Beispielnamen weiter abgelehnt werden. 1.0-Payloads sind
nicht mehr lesbar; bisher gibt es keine Produktivdaten.

## Persistenz
Migration `0006_ir_registry.sql` (additiv): Tabelle `ir_source_event`, nur Einfügungen.
Jeder Statuswechsel ist eine neue Zeile mit vollständigem Vertrag als JSON (Historie, E61).
Je `(company_id, url)` höchstens ein aktiver (nicht `retired`) Eintrag; nach `retire` darf die
URL neu angelegt werden. Regeln werden unter dem Batch-Lock des `WriterService` geprüft;
bei Verstoß `IrRegistryError`, nichts wird geschrieben.

## Funktionen (`IrRegistry(writer)`)
- `add(source)` – Start mit `unverified` oder `verified`; nach `retire` beginnt ein neuer Zeitraum,
  `recorded_at` nicht vor dem letzten Ereignis derselben Quelle. Seit 1.3 muss `company_id` in der Tabelle
  `company` existieren, sonst `IrRegistryError` ohne Schreiben.
- `update_status(company_id, url, status, at=, note=, valid_to=, verified_at=None)` – kein Wechsel aus
  `retired`, kein unveränderter Status, `at` (= `recorded_at`) nicht vor dem letzten Eintrag;
  `verified_at` nur bei `verified`, Standard `at`, muss `<= at` sein.
- `retire(company_id, url, at=, note=, valid_to=)`.
- `history(company_id, url=None)`, `current(company_id)` (letzter Stand je URL).
- `active_sources(company_id, day, include_unverified=False, mode=as_known_at)` – am Stichtag
  gültige, nicht `broken`/`retired` Quellen (`IrSourceOnDay` = `IrSource` + `mode`, `retroactive`);
  standardmäßig nur `verified`. Reihenfolge (03 IR-Adapter):
  rss, sitemap, report_index, api, ir_home; danach URL.
- `coverage(company_id, day, mode=as_known_at)` → `IrCoverage` mit `none | unverified_only | verified | broken`
  (Vorrang verified > unverified > broken), Anzahl gültiger Quellen, `mode`, `retroactive_count` und
  `retroactively_removed_count`; eine Firma ohne Eintrag liefert sichtbar `none`.

## Stichtagsabfragen (M2.18b, E76)
Stichtagsabfragen werten die append-only Ereignishistorie aus, nie den aktuellen Stand (`current`).
Zeitpunkte: `recorded_at` = Erfassung (vom System bzw. aufrufenden Code gesetzt, nie zurückdatiert),
`valid_from`/`valid_to` = fachliche Gültigkeit `[von, bis)` (darf in der Vergangenheit liegen),
`verified_at` = echter Prüfzeitpunkt (`<= recorded_at`, darf vor `valid_from` liegen).
Je URL bildet die Historie (Reihenfolge = Sequenz `seq`, auch bei gleichem Zeitpunkt) Zeiträume:
ein Zeitraum beginnt mit `add` und endet mit `retire`; erneutes `add` legt einen neuen Zeitraum an.
Stichtagsende = Beginn des Folgetags 00:00 UTC (exklusiv); ein Ereignis ist am Stichtag bekannt,
wenn `recorded_at` davor liegt.

- `as_known_at` (**Standard**): nur am Stichtag bekannte Ereignisse; Zustand und Gültigkeit aus dem
  letzten bekannten Ereignis des Zeitraums; ein bekanntes `retire` schließt aus. Begründung: automatische
  Läufe und frühere Analysen bleiben reproduzierbar – spätere Nachpflege verändert keine alten Ergebnisse.
- `as_valid_on`: fachliche Gültigkeit aus dem **neuesten** Ereignis des Zeitraums (z. B. nachträglich
  gesetztes `valid_to` einer Stilllegung; `retire` ohne `valid_to` endet am Erfassungstag (UTC) des
  `retire`). Status zum Stichtag aus dem bis dahin Erfassten (ein späteres `broken` wirkt nicht
  rückwirkend; bekanntes `retire` schließt aus); für Tage vor der ersten Erfassung gilt der neueste Status
  außer `retired`. Das Ergebnis trägt **die angewandte Gültigkeit** (`valid_from`/`valid_to` wie oben).
  Für nachträglich gepflegte historische Quellen; Ergebnis muss die Kennzeichnung sichtbar weitergeben.
- **Kennzeichen `retroactive` (E92):** Ein `as_valid_on`-Ergebnis ohne Kennzeichen ist identisch mit dem
  `as_known_at`-Ergebnis derselben URL am selben Stichtag (alle Felder außer `mode`/`retroactive`).
  Weicht ein **geliefertes** Ergebnis ab (Zeitraum, Status, `valid_from`/`valid_to`, `verified_at`, oder es fehlt
  in `as_known_at`) oder beruht es auf einem nach Stichtagsende erfassten Ereignis, gilt `retroactive=True`
  („nachträglich erfasst“); `coverage.retroactive_count` zählt diese Ergebnisse. Eine Quelle, die `as_known_at`
  liefert, `as_valid_on` aber **nicht** (nur durch später erfasstes Wissen entfallen, z. B. später erfasstes
  `retire` mit früherem `valid_to`), kann kein Kennzeichen tragen; sie zählt
  `coverage.retroactively_removed_count` (F17, nur in `as_valid_on`, sonst 0). Beispiel: retire mit `valid_to` 09-01, erfasst 09-02 –
  am 06-01 liefert `as_valid_on` die Quelle mit `valid_to` 09-01 gekennzeichnet, `as_known_at` ohne Ende.
  Abgesichert durch eine Invariantenprüfung über Zufallshistorien (`test_ir_asof_invariants.py`).
- **Überlappende Zeiträume** derselben URL (erneutes `add` mit `valid_from` vor dem Ende eines früheren
  Zeitraums) sind zulässig. Regel „ein Ergebnis je URL“: `as_known_at` nimmt unter den am Stichtag
  gültigen Zeiträumen den späteren (höhere Sequenz). `as_valid_on` liefert das `as_known_at`-Ergebnis
  ungekennzeichnet, wenn ein Zeitraum genau dieses ergibt; sonst gekennzeichnet einen am Stichtag bekannten
  Zeitraum vor einem nachträglich erfassten, unter gleichrangigen den späteren. `coverage` zählt die URL einmal.
- `retire` mit `valid_to`: die Stilllegung ist ab Erfassung bekannt, wirkt aber erst ab `valid_to`; bis
  dahin bleibt der vorherige Status aktiv (in beiden Modi), das Ergebnis trägt `valid_to` der Stilllegung
  (in `as_valid_on` vor Erfassung des `retire` gekennzeichnet, da das Ende erst später bekannt wurde).
  Liegt `valid_to` vor der Erfassung, ist die Quelle ab `valid_to` inaktiv (in `as_known_at` erst ab Erfassung bekannt).
- `retire` ohne `valid_to` wirkt ab seiner Erfassung. Ein früheres `valid_to` wird nur übernommen, wenn es
  nicht nach dem Erfassungstag liegt (sonst wäre die Stilllegung bis dahin aufgeschoben).

### Versionsänderung 1.2 → 1.3
1.3 ändert die gespeicherte URL-Identität (kanonischer Pfad, ein Host-Punkt) und lehnt zusätzlich IP-/numerische/
Nicht-ASCII-Hosts, überlange Namen, Port 0, ungültige Prozentkodierung und `\` ab, außerdem (E95) Steuer-/Leerzeichen
und rohes Nicht-ASCII an beliebiger Stelle, reservierte und einlabelige Hosts; `add` prüft die Firma;
`IrCoverage` erhält `retroactively_removed_count`. Gespeicherte 1.2-Payloads sind nicht mehr lesbar
(`IrRegistryError`); bisher gibt es keine Produktivdaten, eine Migration entfällt.

### Versionsänderung 1.1 → 1.2
1.2 ändert die Abfragesemantik: `active_sources`/`coverage` lesen den Zustand am Stichtag aus der
Historie (Standard `as_known_at`) statt aus dem aktuellen Stand; dieselben Aufrufe liefern daher für
vergangene Stichtage andere Ergebnisse als 1.1 (z. B. vor der Erfassung keine Quelle, nach späterem
`retire` weiterhin die damals aktive). Zusätzlich gilt `verified_at <= recorded_at`; `retire` ohne
`valid_to` übernimmt kein späteres `valid_to` mehr. Gespeicherte 1.1-Payloads sind nicht mehr lesbar
(`IrRegistryError`); bisher gibt es keine Produktivdaten.
