"""M2.18a2: CDN/OAuth names, decoded fragments, key consistency, stored-row errors.

Hand-written expectations (Akamai EdgeAuth hdnts/hdnea, CloudFront signed URLs,
Cloudflare/Fastly token auth, RFC 7521/7523 client assertions, RFC 7636 PKCE);
all values synthetic.
"""

import json
import traceback
from datetime import UTC, date, datetime

import pytest

from research.ir import IrRegistry, IrRegistryError, IrSource, normalize_ir_url
from research.storage import WriterService

from .conftest import seed_companies

BASE = "https://investor.example.com/feed"
SECRET = "Sup3rS3cretValue"


def q(name: str) -> str:
    return f"{BASE}?{name}=v1"


REJECTED = [
    # 1. CDN signatures
    "hdnts",
    "HDNTS",
    "hdnea",
    "__hdnea__",
    "__HDNTS__",
    "Key-Pair-Id",
    "Policy",
    "verify",
    "token",
    # 2. OAuth assertions and PKCE verifier; regression for tokens
    "assertion",
    "client_assertion",
    "client-assertion",
    "clientAssertion",
    "code_verifier",
    "codeVerifier",
    "refresh_token",
    "id_token",
    # 4. key anywhere in the joined name (consistent: with and without separator)
    "key_figures",
    "keyFigures",
    "keyfigures",
    "key_dates",
    "hockey",
    "jockey",
    "whiskey",
    "donkey",
    # documented deliberate false rejections
    "passthrough",
    "bypass",
    "passport",
    "hotpot",
    "promocode",
]

ACCEPTED = ["code_challenge", "codeChallenge", "keyword", "keywords", "page", "author"]


@pytest.mark.parametrize("name", REJECTED)
def test_names_rejected(name):
    with pytest.raises(ValueError):
        normalize_ir_url(q(name))


@pytest.mark.parametrize("name", ACCEPTED)
def test_names_accepted(name):
    # code_challenge is public by design (RFC 7636 §4.2: derived from the verifier).
    assert normalize_ir_url(q(name)) == q(name)


@pytest.mark.parametrize(
    "url",
    [
        f"{BASE}#access_token%3Dabc",
        f"{BASE}#x=1&access_token%3Dabc",
        f"{BASE}#x=1%26token%3Dabc",
        f"{BASE}#x%3D1%26client%5Fsecret%3Dabc",
    ],
)
def test_fragment_split_after_decoding(url):
    with pytest.raises(ValueError):
        normalize_ir_url(url)


@pytest.mark.parametrize("url", [f"{BASE}#top", f"{BASE}#section-2", f"{BASE}#year%3D2025"])
def test_harmless_fragments_accepted(url):
    assert normalize_ir_url(url) == BASE


RULE_SPECIFIC = {
    "akamai": "hdnts",
    "cloudfront_policy": "Policy",
    "cloudflare_verify": "verify",
    "assertion": "clientassertion",
    "pkce_verifier": "codeverifier",
}


@pytest.mark.parametrize("rule", sorted(RULE_SPECIFIC))
def test_each_new_rule_is_effective(rule):
    with pytest.raises(ValueError):
        normalize_ir_url(q(RULE_SPECIFIC[rule]))


def assert_no_leak(error: BaseException) -> None:
    assert error.__cause__ is None
    assert error.__context__ is None
    for text in (
        str(error),
        repr(error),
        repr(error.args),
        "".join(traceback.format_exception(error)),
    ):
        assert SECRET not in text


def test_manipulated_stored_row_reported_without_content(tmp_path):
    valid = IrSource(
        company_id="company-1",
        url="https://investor.example.com/rss",
        kind="rss",
        status="unverified",
        origin="manual",
        valid_from=date(2025, 1, 1),
        recorded_at=datetime(2026, 1, 5, tzinfo=UTC),
    )
    payload = json.loads(valid.model_dump_json())
    payload["url"] = f"https://investor.example.com/rss?token={SECRET}"
    payload["note"] = SECRET
    with WriterService(tmp_path / "db.duckdb") as writer:
        seed_companies(writer)
        registry = IrRegistry(writer)
        registry.add(valid)
        with writer._cursor() as db:
            db.execute(
                "INSERT INTO ir_source_event (company_id, url, status, recorded_at, payload) "
                "VALUES (?, ?, ?, now(), ?)",
                ["company-1", valid.url, "unverified", json.dumps(payload)],
            )
        with pytest.raises(IrRegistryError) as caught:
            registry.history("company-1")
        assert_no_leak(caught.value)
        with pytest.raises(IrRegistryError) as in_transaction:
            registry.update_status(
                "company-1",
                "https://investor.example.com/rss",
                "broken",
                at=datetime(2026, 1, 6, tzinfo=UTC),
                note="x",
            )
        assert_no_leak(in_transaction.value)
