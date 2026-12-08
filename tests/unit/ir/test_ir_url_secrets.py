"""M2.18a: confidential-looking URL parts (query, matrix, fragment) are rejected.

Expectations are written by hand from the rules in src/research/ir/README.md
(OWASP information exposure through query strings, RFC 3986, AWS SigV4, Azure SAS);
they are never derived from the implementation. All values are synthetic.
"""

import re
from datetime import UTC, date, datetime

import pytest
from pydantic import ValidationError

from research.ir import IR_REGISTRY_VERSION, IrSource, normalize_ir_url

BASE = "https://investor.example.com/feed"
AT = datetime(2026, 1, 5, 9, 30, tzinfo=UTC)


def make(url):
    return IrSource.model_validate(
        dict(
            company_id="company-1",
            url=url,
            kind="rss",
            status="unverified",
            origin="manual",
            valid_from=date(2025, 1, 1),
            recorded_at=AT,
        )
    )


def q(name: str) -> str:
    return f"{BASE}?{name}=v1"


# Query parameter names that must be rejected (>= 30, mixed case and encodings).
REJECTED_QUERY_NAMES = [
    "token",
    "TOKEN",
    "access_token",
    "accessToken",
    "AccessToken",
    "id_token",
    "api_key",
    "apiKey",
    "APIKey",
    "api-key",
    "api.key",
    "apikey",
    "key",
    "Key",
    "secret",
    "client_secret",
    "clientSecret",
    "password",
    "Password",
    "passwd",
    "pwd",
    "credentials",
    "auth",
    "Authorization",
    "oauth_token",
    "sig",
    "signature",
    "Signature",
    "session",
    "sessionid",
    "SessionId",
    "sid",
    "jsessionid",
    "JSESSIONID",
    "PHPSESSID",
    "ASPSESSIONIDQABCDEFG",
    "otp",
    "code",
    "auth_code",
    "authCode",
    "verification_code",
    "bearer",
    "jwt",
    "private",
    "private_key",
    "privateKey",
    "cookie",
    "nonce",
    "X-Amz-Signature",
    "X-Amz-Date",
    "x-amz-credential",
    "XAmzSignature",
    "X-Goog-Signature",
    "X-Goog-Date",
    "AWSAccessKeyId",
    "GoogleAccessId",
    "filter[token]",
    "api+key",
    "sigV4",
    "SigV4",
    # compounds without separators
    "apitoken",
    "accesstoken",
    "clientsecret",
    "privatekey",
    "authkey",
    "sessiontoken",
    "authcode",
    "passcode",
    # review-1: compounds via the joined normalised name
    "userpwd",
    "dbpwd",
    "adminpwd",
    "basicauth",
    "proxyauth",
    "xauth",
    "authentication",
    "authid",
    "verificationcode",
    "resetcode",
    "otpcode",
    "smscode",
    "invitecode",
    "recoverycode",
    "twofacode",
    "2fa_code",
    "user_verification_code",
    "sessId",
    "sess_id",
    "accountkey",
    "AccountKey",
    "consumerkey",
    "passkey",
    "privkey",
    "sharedkey",
    "hashkey",
    "key1",
    "keyid",
    "accountkeys",
    "awscreds",
    "userpass",
    "pw",
    "PW",
    "idjwt",
    "samlresponse",
    "SAMLResponse",
    # control characters after decoding (C0, DEL, C1)
    "tok%00en",
    "tok%7Fen",
    "tok%0Aen",
    "tok%C2%85en",
    "tok%2500en",
    "pa%00ge",  # harmless after removal, rejected only for the control character
    "pa%1Fge",
    "pa%7Fge",
    # deliberate false rejections (security before convenience)
    "monkey",
    "turkey",
    "pincode",
    "tokenizer",
    "secretary",
    # encoded variants
    "api%5Fkey",
    "api%2Dkey",
    "%61pi_key",
    "%2561pi_key",
    "%74oken",
    "%2574%256Fken",
    "api%2Bkey",
    "%41uth",
    # Unicode lookalikes folded by NFKC
    "ｔｏｋｅｎ",
    # non-ASCII after NFKC (homoglyphs NFKC does not fold)
    "SİGNATURE",
    "tоken",
    "аuth",
    "pagé",
    "%D0%BEtp",
    "ａｐｉＫｅｙ",
]

# Harmless names that must be accepted (>= 30).
ACCEPTED_QUERY_NAMES = [
    "author",
    "authority",
    "authors",
    "country_code",
    "countryCode",
    "CountryCode",
    "currency_code",
    "lang_code",
    "zipcode",
    "keyword",
    "keywords",
    "page",
    "pageSize",
    "page_size",
    "lang",
    "language",
    "locale",
    "year",
    "fiscalYear",
    "quarter",
    "format",
    "type",
    "reportType",
    "id",
    "document_id",
    "q",
    "search",
    "sort",
    "utm_source",
    "utm_medium",
    "ticker",
    "symbol",
    "category",
    "offset",
    "limit",
    "view",
    "tab",
    "section",
    "period",
    "date_from",
    "access",
    "filter[year]",
    "sv",
    "se",
    "promo",
    "postcode",
    "currencycode",
    "isocode",
    "langcode",
    "authorities",
    "authorship",
    "authored",
    "author_name",
    # full-width "page" percent-encoded (E95: raw non-ASCII URLs are rejected); NFKC folds it
    "%EF%BD%90%EF%BD%81%EF%BD%87%EF%BD%85",
]


@pytest.mark.parametrize("name", REJECTED_QUERY_NAMES)
def test_confidential_query_names_rejected(name):
    with pytest.raises(ValueError):
        normalize_ir_url(q(name))
    with pytest.raises(ValidationError):
        make(q(name))


@pytest.mark.parametrize("name", ACCEPTED_QUERY_NAMES)
def test_harmless_query_names_accepted(name):
    url = q(name)
    assert normalize_ir_url(url) == url
    assert make(url).url == url


def test_tables_are_large_enough():
    assert len(REJECTED_QUERY_NAMES) >= 30
    assert len(ACCEPTED_QUERY_NAMES) >= 30


REJECTED_URLS = [
    # matrix parameters (RFC 3986 path parameters)
    f"{BASE};jsessionid=ABC123",
    f"{BASE};JSESSIONID=ABC123?page=1",
    "https://investor.example.com/a;token=x/feed",
    f"{BASE};v=1;sid=abc",
    f"{BASE}%3Bjsessionid=ABC123",
    # fragment parameters (OAuth implicit flow)
    f"{BASE}#access_token=abc&state=1",
    f"{BASE}#state=1&id_token=abc",
    f"{BASE}#/callback?code=abc",
    f"{BASE}#ACCESS%5FTOKEN=abc",
    f"{BASE};sіd=abc",
    f"{BASE}#аccess=abc",
    # query separated by semicolon
    f"{BASE}?a=1;token=x",
    f"{BASE}?a=1&Password=x",
    # name without value still confidential
    f"{BASE}?token",
    # Azure SAS (sv together with se/sp/sr/st), with or without sig
    f"{BASE}?sv=2022-11-02&se=2026-01-01&sp=r&sig=abc",
    f"{BASE}?sv=2022-11-02&se=2026-01-01",
    f"{BASE}?SV=2022-11-02&sr=b",
    # encoded more deeply than the decoding limit
    f"{BASE}?%25252561uth=x",
]

ACCEPTED_URLS = [
    f"{BASE}#top",
    f"{BASE}#section-2",
    f"{BASE}#year=2025&quarter=4",
    f"{BASE};v=2",
    "https://investor.example.com/reports;lang=en/annual",
    f"{BASE}?sv=1",
    f"{BASE}?a=1;b=2",
    f"{BASE}?q=token",  # values are not inspected, only names
    "https://investor.example.com/token/feed",  # path hardening not part of M2.18a
]


@pytest.mark.parametrize("url", REJECTED_URLS)
def test_confidential_matrix_fragment_and_cloud_urls_rejected(url):
    with pytest.raises(ValueError):
        normalize_ir_url(url)


@pytest.mark.parametrize("url", ACCEPTED_URLS)
def test_harmless_matrix_fragment_urls_accepted(url):
    normalize_ir_url(url)


# Effectiveness: each case is caught by exactly one rule; the mutation check in the
# package report disables each rule in turn and shows the matching case turning red.
RULE_SPECIFIC = {
    "decoding": f"{BASE}?%61uth=x",
    "double_decoding": f"{BASE}?%2561uth=x",
    "camel_case": f"{BASE}?userAuth=x",
    "camel_case_acronym": f"{BASE}?myAPISig=x",
    "compound": f"{BASE}?accesstoken=x",
    "joined_name": f"{BASE}?sess_id=x",
    "key_ending": f"{BASE}?accountkey=x",
    "key_digit_or_id": f"{BASE}?key_1=x",
    "code_qualifier_joined": f"{BASE}?smscode=x",
    "control_character": f"{BASE}?pa%00ge=x",
    "matrix": f"{BASE};jsessionid=x",
    "fragment": f"{BASE}#access_token=x",
    # E95: raw non-ASCII URLs are rejected outright, so these use the percent-encoded form
    "nfkc": f"{BASE}?%EF%BD%81%EF%BD%95%EF%BD%94%EF%BD%88=x",  # ａｕｔｈ
    "non_ascii": f"{BASE}?t%D0%BEken=x",  # Cyrillic о
    "code_whole_name": f"{BASE}?code=x",
    "code_qualified": f"{BASE}?reset_code=x",
    "aws_prefix": f"{BASE}?X-Amz-Date=x",
    "gcp_prefix": f"{BASE}?X-Goog-Expires=x",
    "azure_sas": f"{BASE}?sv=2022-11-02&st=2026-01-01",
}


@pytest.mark.parametrize("rule", sorted(RULE_SPECIFIC))
def test_each_rule_is_effective(rule):
    with pytest.raises(ValueError):
        normalize_ir_url(RULE_SPECIFIC[rule])


def test_error_message_never_contains_name_or_value():
    value = "Sup3rS3cretValue"
    for url in (
        f"{BASE}?client_secret={value}",
        f"{BASE};jsessionid={value}",
        f"{BASE}#access_token={value}",
    ):
        with pytest.raises(ValueError) as caught:
            normalize_ir_url(url)
        message = str(caught.value)
        assert value not in message
        for part in ("client_secret", "jsessionid", "access_token", "secret", "token"):
            assert part not in message.lower()
        with pytest.raises(ValidationError) as invalid:
            make(url)
        assert value not in str(invalid.value)
        assert value not in repr(invalid.value.errors(include_input=False))


def test_registry_version_raised_for_stricter_validation():
    # 1.1 (M2.18a) strengthened validation; 1.2 (M2.18b) changed point-in-time queries;
    # 1.3 (M2.18c) normalises paths and rejects IP/numeric hosts.
    assert IR_REGISTRY_VERSION == "1.3"
    assert make(q("page")).version == "1.3"


# Example names that the 1.0 rule (regex of e76fbc1, applied case-insensitively to the
# decoded name) rejected. Version 1.1 rejects all of them except the explicitly
# released "author" words, which 1.0 rejected only through the bare "auth" substring.
V10_PATTERN = re.compile(
    r"(token|secret|passw|pwd|api[_-]?key|apikey|^key$|signature|^sig$|auth|session|"
    r"credential|x-amz-)",
    re.IGNORECASE,
)
V10_REJECTED_EXAMPLES = [
    "token", "mytoken", "tokenizer", "secret", "secretary", "password", "passwort",
    "userpwd", "dbpwd", "pwdhash", "api-key", "api_key", "apikey", "APIKEY", "key", "sig",
    "signature", "auth", "basicauth", "proxyauth", "xauth", "authentication", "authid",
    "oauth", "authorization", "AUTHKEY", "session", "sessionid", "credential",
    "credentials", "x-amz-date", "X-Amz-Anything",
]  # fmt: skip
V10_RELEASED = ["author", "authors", "authority", "authorities", "authorship", "authored"]


@pytest.mark.parametrize("name", V10_REJECTED_EXAMPLES)
def test_names_rejected_in_1_0_stay_rejected(name):
    assert V10_PATTERN.search(name)
    with pytest.raises(ValueError):
        normalize_ir_url(q(name))


@pytest.mark.parametrize("name", V10_RELEASED)
def test_author_words_are_the_only_released_1_0_names(name):
    assert V10_PATTERN.search(name)
    assert normalize_ir_url(q(name)) == q(name)
