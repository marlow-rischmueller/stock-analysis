"""M2.18a2 fix-1: CDN-signed and expiring URLs (nginx secure_link, Tencent, Akamai,
Limelight/Edgio, generic). IR sources are permanent addresses; an expiry parameter
next to any other parameter marks a signed, time-limited link. Synthetic values only.
"""

import pytest

from research.ir import normalize_ir_url

BASE = "https://investor.example.com/feed"

REJECTED = [
    # review counterexamples
    f"{BASE}?md5=x&expires=1",
    f"{BASE}?sign=1-2-3-abc",
    f"{BASE}?__gda__=x",
    f"{BASE}?h=abc&e=1",
    f"{BASE}?urlsig=x",
    f"{BASE}?tkn=x",
    f"{BASE}?hash=x&expires=1",
    f"{BASE}?digest=x",
    f"{BASE}?hash=x",
    # expiry parameter plus any other parameter
    f"{BASE}?a=1&expires=1700000000",
    f"{BASE}?Expires=1&id=7",
    f"{BASE}?expiry=1&x=2",
    f"{BASE}?expire=1&x=2",
    f"{BASE}?exp=1&x=2",
    f"{BASE}?ttl=60&x=2",
    f"{BASE}?validuntil=2026&x=2",
    f"{BASE}?valid_until=2026&x=2",
    f"{BASE}?ValidUntil=2026&x=2",
    f"{BASE}?deadline=1&x=2",
    f"{BASE}?X-Expires=1&x=2",
    f"{BASE}#x=1&expires=2",
    # new tokens
    f"{BASE}?signed=1",
    f"{BASE}?sha1=x",
    f"{BASE}?sha256=x",
    f"{BASE}?content_md5=x",
    f"{BASE}?mac=x",
    f"{BASE}?hmac=x",
    f"{BASE}?GDA=x",
]

ACCEPTED = [
    f"{BASE}?year=2025&lang=en",
    f"{BASE}?c=1&p=irol-reports",
    f"{BASE}?docType=10-K&symbol=XOM",
    f"{BASE}?e=1",  # expiry alone: no second parameter it could sign
    f"{BASE}?expires=2026",
    f"{BASE}?x=1#expires=2",  # query and fragment are separate parameter groups
]


@pytest.mark.parametrize("url", REJECTED)
def test_signed_or_expiring_urls_rejected(url):
    with pytest.raises(ValueError):
        normalize_ir_url(url)


@pytest.mark.parametrize("url", ACCEPTED)
def test_permanent_urls_accepted(url):
    normalize_ir_url(url)


RULE_SPECIFIC = {
    "expiry_with_other": f"{BASE}?h=abc&e=1",
    "new_token": f"{BASE}?digest=x",
    "new_hash_stem": f"{BASE}?sha256=x",
}


@pytest.mark.parametrize("rule", sorted(RULE_SPECIFIC))
def test_each_new_rule_is_effective(rule):
    with pytest.raises(ValueError):
        normalize_ir_url(RULE_SPECIFIC[rule])
