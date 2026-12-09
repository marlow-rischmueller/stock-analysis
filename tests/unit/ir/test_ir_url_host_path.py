"""M2.18c IR-URL-Härtung: Pfad (RFC 3986), Host/Port/IDN, Firmenprüfung, F17 (Handerwartungen)."""

import ipaddress
import random
import time
from datetime import UTC, date, datetime
from urllib.parse import quote, urlsplit

import duckdb
import pytest

from research.ir import (
    IR_REGISTRY_VERSION,
    IrCoverageStatus,
    IrQueryMode,
    IrRegistry,
    IrRegistryError,
    IrSource,
    normalize_ir_url,
)
from research.storage import WriterService

from .conftest import seed_companies

BASE = "https://investor.example.com"


def at(year, month, day):
    return datetime(year, month, day, 9, 0, tzinfo=UTC)


# --- 1. Pfad: Punktsegmente (RFC 3986 5.2.4) und Prozentkodierung (6.2.2) ---------------
# Erwartungen von Hand nach RFC 3986 5.2.4 (Beispiel "/a/b/c/./../../g" -> "/a/g") und 6.2.2.
PATH_CASES = [
    ("/a/b/c/./../../g", "/a/g"),  # RFC 3986 5.2.4, Beispiel
    ("/a/./b", "/a/b"),
    ("/a/b/..", "/a/"),  # abschließendes ".." -> Slash bleibt
    ("/a/b/.", "/a/b/"),
    ("/../a", "/a"),  # über die Wurzel hinaus
    ("/..", "/"),
    ("/.", "/"),
    ("/a/%2e%2E/b", "/b"),  # prozentkodierte Punkte (6.2.2.2)
    ("/a/%2E/b", "/a/b"),
    ("/a/.%2e/b", "/b"),
    ("/a/%2e./b", "/b"),
    ("/a/b/", "/a/b/"),  # abschließender Slash signifikant (6.2.3)
    ("/a/b", "/a/b"),
    ("/a//b", "/a//b"),  # leere Segmente sind keine Punktsegmente
    ("/a/..b/c", "/a/..b/c"),
    ("/a/.../b", "/a/.../b"),
    ("/a%7eb", "/a~b"),  # nicht reserviert -> dekodiert (6.2.2.2)
    ("/%7E", "/~"),
    ("/%41%5a%30%2D%5F", "/AZ0-_"),
    ("/a%2fb", "/a%2Fb"),  # reserviert -> bleibt kodiert, Hex groß (6.2.2.1)
    ("/%c3%a4", "/%C3%A4"),
    ("/%20x", "/%20x"),
    ("/%25", "/%25"),
    ("/%252e%252e/", "/%252e%252e/"),  # doppelt kodiert: kein Punktsegment
]


@pytest.mark.parametrize(("path", "expected"), PATH_CASES)
def test_path_normalization(path, expected):
    assert normalize_ir_url(BASE + path) == BASE + expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (BASE, BASE + "/"),
        (BASE + "?x=1", BASE + "/?x=1"),
        (BASE + "/a/../b?c=%7e", BASE + "/b?c=%7e"),  # Query bleibt unverändert
    ],
)
def test_empty_path_and_query_untouched(raw, expected):
    assert normalize_ir_url(raw) == expected


@pytest.mark.parametrize("path", ["/a%zz", "/a%2", "/a%", "/a%g1/b", "/a\\b", "/..\\..\\x"])
def test_malformed_percent_and_backslash_rejected(path):
    with pytest.raises(ValueError):
        normalize_ir_url(BASE + path)


def test_dot_segment_rule_alone_changes_identity():
    # Wirksamkeit: ohne Punktsegment-Auflösung blieben beide Schreibweisen verschieden.
    assert normalize_ir_url(BASE + "/ir/../news") == normalize_ir_url(BASE + "/news")
    assert normalize_ir_url(BASE + "/ir/%2E%2E/news") == BASE + "/news"


# --- 2. Host: IP-Literale, numerisches letztes Label, IDN, Längen; Port ----------------
IPV4_FORMS = [
    "127.0.0.1",
    "127.1",
    "127.0.1",
    "2130706433",  # Ganzzahl
    "0x7f000001",  # hex, letztes Label nicht rein numerisch
    "0X7F000001",
    "0x7f.1",
    "0177.0.0.1",  # oktal
    "0177.1",
    "127.0.0.1.",  # abschließender Punkt
    "0x7f.0.0.0x1",
    "0",
    "0x",  # WHATWG: leere Hex-Zahl = 0
    "00",
    "255.255.255.255",
    "1.2.3",
]


@pytest.mark.parametrize("host", IPV4_FORMS)
def test_ipv4_literals_rejected_as_ip(host):
    with pytest.raises(ValueError, match="IP-Literal"):
        normalize_ir_url(f"https://{host}/ir")


@pytest.mark.parametrize(
    "host", ["[::1]", "[2001:db8::1]", "[::ffff:127.0.0.1]", "[::ffff:7f00:1]"]
)
def test_ipv6_literals_rejected_as_ip(host):
    with pytest.raises(ValueError, match="IP-Literal"):
        normalize_ir_url(f"https://{host}/ir")


@pytest.mark.parametrize(
    "host",
    [
        "example.123",  # nur durch diese Regel (kein IP-Literal)
        "investor.example.0x1",  # WHATWG "ends in a number" (hex)
        "256.256.256.256",  # kein gültiges IPv4, letztes Label numerisch
        "1.2.3.4.5",
        "example.0",
    ],
)
def test_numeric_last_label_rejected(host):
    with pytest.raises(ValueError, match="letztes Label"):
        normalize_ir_url(f"https://{host}/ir")


@pytest.mark.parametrize(
    "host",
    [
        "1.example.com",  # numerische Labels vor dem letzten sind zulässig
        "127.0.0.1.example.com",
        "0x7f.example.com",
        "example.c0m",
        "example.x1",
        "a-1.example.com",
        "xn--bcher-kva.example",  # Punycode (A-Label) direkt eingegeben
    ],
)
def test_numeric_like_but_valid_hosts_accepted(host):
    assert normalize_ir_url(f"https://{host}/ir") == f"https://{host}/ir"


@pytest.mark.parametrize(
    "host",
    [
        "bücher.example",
        "exaKmple.com",  # Kelvin-Zeichen; klein geschrieben wäre es ASCII "k"
        "１２７.0.0.1",  # Vollbreite Ziffern (IDNA-Mapping ergäbe 127.0.0.1)
        "exаmple.com",  # kyrillisches a
        "example。com",  # ideografischer Punkt
    ],
)
def test_non_ascii_hosts_rejected(host):
    with pytest.raises(ValueError, match="ASCII"):
        normalize_ir_url(f"https://{host}/ir")


def test_label_and_host_length_limits():
    label63 = "a" * 63
    assert normalize_ir_url(f"https://{label63}.example.com/") == f"https://{label63}.example.com/"
    with pytest.raises(ValueError, match="Länge"):
        normalize_ir_url(f"https://{'a' * 64}.example.com/")
    host253 = ".".join([label63] * 3 + ["b" * 61])  # 3*63 + 61 + 3 Punkte = 253
    assert len(host253) == 253
    assert normalize_ir_url(f"https://{host253}/") == f"https://{host253}/"
    assert normalize_ir_url(f"https://{host253}./") == f"https://{host253}/"  # Punkt zählt nicht
    host254 = ".".join([label63] * 3 + ["b" * 62])
    assert len(host254) == 254
    with pytest.raises(ValueError, match="Länge"):
        normalize_ir_url(f"https://{host254}/")


def test_only_one_trailing_dot_removed():
    assert normalize_ir_url("https://investor.example.com./") == BASE + "/"
    with pytest.raises(ValueError):
        normalize_ir_url("https://investor.example.com../")


@pytest.mark.parametrize(
    ("port", "expected"),
    [
        ("443", BASE + "/"),
        ("0443", BASE + "/"),
        ("1", "https://investor.example.com:1/"),
        ("8443", "https://investor.example.com:8443/"),
        ("65535", "https://investor.example.com:65535/"),
    ],
)
def test_valid_ports(port, expected):
    assert normalize_ir_url(f"{BASE}:{port}/") == expected


@pytest.mark.parametrize("port", ["0", "00", "000"])
def test_port_zero_rejected(port):
    with pytest.raises(ValueError, match="Port"):
        normalize_ir_url(f"{BASE}:{port}/")


@pytest.mark.parametrize("port", ["65536", "99999", "+1", "-1", "1a", "٤٤٣", " 1"])
def test_invalid_ports_rejected(port):
    with pytest.raises(ValueError):
        normalize_ir_url(f"{BASE}:{port}/")


# --- 3. Firmenprüfung bei add --------------------------------------------------------
def _source(company):
    return IrSource(
        company_id=company,
        url=BASE + "/rss",
        kind="rss",
        status="unverified",
        origin="manual",
        valid_from=date(2025, 1, 1),
        recorded_at=at(2025, 1, 2),
    )


def test_add_rejects_unknown_company_without_writing(tmp_path):
    path = tmp_path / "ir.duckdb"
    with WriterService(path) as writer:
        seed_companies(writer, "known")
        registry = IrRegistry(writer)
        with pytest.raises(IrRegistryError, match="Firma"):
            registry.add(_source("unknown"))
        assert registry.history("unknown") == ()
        registry.add(_source("known"))
        assert len(registry.history("known")) == 1
    with duckdb.connect(str(path), read_only=True) as db:
        assert db.execute("SELECT company_id FROM ir_source_event").fetchall() == [("known",)]


def test_add_without_any_company_rejected(tmp_path):
    with WriterService(tmp_path / "ir.duckdb") as writer:
        with pytest.raises(IrRegistryError):
            IrRegistry(writer).add(_source("company-1"))


# --- 4. F17: Zähler „nachträglich entfallen“ in as_valid_on ---------------------------
def test_coverage_counts_sources_removed_by_later_knowledge(tmp_path):
    url = BASE + "/rss"
    with WriterService(tmp_path / "ir.duckdb") as writer:
        seed_companies(writer, "c-a")
        registry = IrRegistry(writer)
        registry.add(_source("c-a"))
        registry.update_status("c-a", url, "verified", at=at(2025, 1, 3), note="geprüft")
        # retire erst am 2025-09-02 erfasst, fachliches Ende 2025-06-01
        registry.retire("c-a", url, at=at(2025, 9, 2), note="weg", valid_to=date(2025, 6, 1))
        july = date(2025, 7, 1)
        known = registry.coverage("c-a", july, mode=IrQueryMode.AS_KNOWN_AT)
        valid = registry.coverage("c-a", july, mode=IrQueryMode.AS_VALID_ON)
        assert (known.status, known.source_count, known.retroactively_removed_count) == (
            IrCoverageStatus.VERIFIED,
            1,
            0,
        )
        assert (
            valid.status,
            valid.source_count,
            valid.retroactive_count,
            valid.retroactively_removed_count,
        ) == (IrCoverageStatus.NONE, 0, 0, 1)
        may = registry.coverage("c-a", date(2025, 5, 1), mode=IrQueryMode.AS_VALID_ON)
        assert (may.source_count, may.retroactive_count, may.retroactively_removed_count) == (
            1,
            1,
            0,
        )
        october = registry.coverage("c-a", date(2025, 10, 1), mode=IrQueryMode.AS_VALID_ON)
        assert (october.source_count, october.retroactively_removed_count) == (0, 0)


# --- 5. Version ----------------------------------------------------------------------
def test_version_1_3_and_1_2_payload_unreadable():
    item = _source("c-a")
    assert IR_REGISTRY_VERSION == "1.3" and item.version == "1.3"
    with pytest.raises(ValueError):
        IrSource.model_validate(item.model_dump() | {"version": "1.2"})


# --- Kombinatorische Prüfung (07), fester Seed ----------------------------------------
SEED = 20261208
SEGMENTS = [
    "a",
    "b",
    "ir",
    ".",
    "..",
    "%2e",
    "%2E",
    ".%2e",
    "%2e%2E",
    "",
    "%7e",
    "%41",
    "%2f",
    "x%20y",
]
HOSTS = ["investor.example.com", "Investor.Example.COM", "ir.example.org.", "a-1.example.net"]
PORTS = ["", ":443", ":8443", ":0", ":1", ":65535", ":65536"]


def _independent_is_ip(host: str) -> bool:
    """Oracle without the implementation: ipaddress or any label pattern WHATWG treats as number."""
    try:
        ipaddress.ip_address(host.strip("[]"))
        return True
    except ValueError:
        pass
    last = host.rstrip(".").split(".")[-1].lower()
    return last.isdigit() or last.startswith("0x")


def _ip_spellings(rng: random.Random) -> list[str]:
    spellings = []
    for _ in range(400):
        value = rng.randrange(2**32)
        count = rng.randint(1, 4)
        parts = [(value >> (8 * (3 - i))) & 0xFF for i in range(count - 1)]
        parts.append(value & ((1 << (8 * (5 - count))) - 1))
        texts = []
        for number in parts:
            style = rng.choice(["dec", "oct", "hex", "HEX"])
            if style == "dec":
                texts.append(str(number))
            elif style == "oct":
                texts.append("0" + format(number, "o"))
            else:
                text = "0x" + format(number, "x")
                texts.append(text.upper() if style == "HEX" else text)
        host = ".".join(texts) + rng.choice(["", "."])
        spellings.append(host)
    for _ in range(50):
        address = ipaddress.IPv6Address(rng.randrange(2**128))
        spellings.append(f"[{rng.choice([address.compressed, address.exploded])}]")
    return spellings


def test_property_normalization_idempotent_and_safe():
    rng = random.Random(SEED)
    started = time.perf_counter()
    accepted = 0
    for _ in range(3000):
        path = "/" + "/".join(rng.choice(SEGMENTS) for _ in range(rng.randint(0, 6)))
        raw = f"https://{rng.choice(HOSTS)}{rng.choice(PORTS)}{path}"
        try:
            once = normalize_ir_url(raw)
        except ValueError:
            continue
        accepted += 1
        assert normalize_ir_url(once) == once
        parts = urlsplit(once)
        assert parts.hostname is not None and not _independent_is_ip(parts.hostname)
        assert parts.port is None or 1 <= parts.port <= 65535
        decoded = [
            segment.replace("%2e", ".").replace("%2E", ".") for segment in parts.path.split("/")
        ]
        assert "." not in decoded and ".." not in decoded
    assert accepted > 500
    for host in _ip_spellings(rng):
        assert _independent_is_ip(host)
        with pytest.raises(ValueError):
            normalize_ir_url(f"https://{host}/ir")
    assert time.perf_counter() - started <= 5


# --- fix-1 (E95): Roh-URL nur druckbares ASCII; Sonder- und einlabelige Hosts ----------
@pytest.mark.parametrize(
    "raw",
    [
        "\x01https://exa\u212ample.com/",  # Review B1: führendes C0 umging die Rohtextprüfung
        "\x00https://investor.example.com/",
        "\thttps://investor.example.com/",  # Tab außen: Steuerzeichen, nicht still entfernt
        "https://investor.example.com/\n",
        "https://investor.example.com/\r",
        "\x0bhttps://investor.example.com/",
        "\x1fhttps://investor.example.com/",
        BASE + "/\x00a",
        BASE + "/a\x7fb",  # DEL
        BASE + "/a\x85b",  # C1 (NEL)
        BASE + "/a\x9fb",
        "\x85https://investor.example.com/",
        "\xa0https://investor.example.com/",  # NBSP außen
        BASE + "/a?b=1\x1b",
    ],
)
def test_control_characters_anywhere_rejected(raw):
    with pytest.raises(ValueError):
        normalize_ir_url(raw)


@pytest.mark.parametrize(
    "raw",
    [
        BASE + "/ä",  # Review NIEDRIG: nur die prozentkodierte Form ist zulässig
        BASE + "/a?q=ä",
        BASE + "/a#ä",
        BASE + "/\u2028",
        BASE + "/\U0001f600",
        BASE + "?\uff50\uff41\uff47\uff45=1",  # Vollbreite roh
    ],
)
def test_raw_non_ascii_anywhere_rejected(raw):
    with pytest.raises(ValueError, match="ASCII"):
        normalize_ir_url(raw)


def test_percent_encoded_non_ascii_is_the_only_identity():
    assert normalize_ir_url(BASE + "/%c3%a4") == BASE + "/%C3%A4"
    with pytest.raises(ValueError):
        normalize_ir_url(BASE + "/ä")


@pytest.mark.parametrize(
    "raw", [BASE + "/a b", BASE + "/a?b=1 2", "https://investor .example.com/"]
)
def test_inner_space_rejected(raw):
    with pytest.raises(ValueError):
        normalize_ir_url(raw)


def test_outer_ascii_spaces_still_trimmed():
    # Bisher dokumentiert und getestet (test_ir_models): nur Leerzeichen U+0020 außen.
    assert normalize_ir_url("  https://investor.example.com/a  ") == BASE + "/a"


@pytest.mark.parametrize(
    "host",
    [
        "localhost",
        "LOCALHOST.",
        "foo.localhost",  # nur durch die Endungsliste (mehrlabelig)
        "Foo.LocalHost.",
        "router.local",
        "nas.Home.Arpa",
        "metadata.google.internal",
        "srv.localdomain.",
    ],
)
def test_special_use_hosts_rejected(host):
    with pytest.raises(ValueError, match="reserviert"):
        normalize_ir_url(f"https://{host}/ir")


@pytest.mark.parametrize("host", ["intranet", "intranet.", "Server", "xn--bcher-kva"])
def test_single_label_hosts_rejected(host):
    with pytest.raises(ValueError, match="Punkt"):
        normalize_ir_url(f"https://{host}/ir")


@pytest.mark.parametrize(
    "host",
    [
        "localhost.example.com",
        "local.example.com",
        "internal.example.com",
        "home.arpa.example.com",
        "mylocal.com",
        "notlocalhost.com",
        "ir.glocal",  # Endung nur an Label-Grenze ("local" ohne Punkt davor)
        "ir.myinternal",
        "ir.nothome.arpa.example.com",
        "x.example",  # RFC 2606 bleibt zulässig
        "investor.example.org",
    ],
)
def test_similar_but_public_hosts_accepted(host):
    assert normalize_ir_url(f"https://{host}/ir") == f"https://{host}/ir"


# Nicht-ASCII-Namen aus den Secret-Tabellen bleiben prozentkodiert abgelehnt (Regel M2.18a).
ENCODED_SECRET_NAMES = ["ｔｏｋｅｎ", "SİGNATURE", "tоken", "аuth", "ａｐｉＫｅｙ"]


@pytest.mark.parametrize("name", ENCODED_SECRET_NAMES)
def test_percent_encoded_non_ascii_secret_names_rejected(name):
    with pytest.raises(ValueError, match="vertraulich"):
        normalize_ir_url(f"{BASE}/feed?{quote(name)}=1")


CONTROL_AND_NON_ASCII = (
    [chr(code) for code in range(0x00, 0x20)]
    + ["\x7f"]
    + [chr(code) for code in range(0x80, 0xA0)]
    + ["\xa0", "ä", "\u212a", "\u3002", "\uff0e", "\u2028", "\ufeff", "\U0001f600"]
)
SPECIAL_SUFFIXES = ["localhost", "local", "home.arpa", "internal", "localdomain"]


def test_property_insertions_and_special_hosts_rejected():
    rng = random.Random(SEED + 1)
    started = time.perf_counter()
    valid = [
        BASE + "/ir/news?lang=en#top",
        "https://ir.example.org:8443/a/b/",
        "https://a-1.example.net",
    ]
    for url in valid:
        normalize_ir_url(url)
        for position in range(len(url) + 1):
            char = rng.choice(CONTROL_AND_NON_ASCII)
            with pytest.raises(ValueError):
                normalize_ir_url(url[:position] + char + url[position:])
        for position in range(1, len(url)):  # Leerzeichen innen
            with pytest.raises(ValueError):
                normalize_ir_url(url[:position] + " " + url[position:])
    for char in CONTROL_AND_NON_ASCII:  # jedes Zeichen mindestens einmal an jeder Randposition
        for url in (char + valid[0], valid[0] + char, BASE + "/a" + char + "b"):
            with pytest.raises(ValueError):
                normalize_ir_url(url)
    labels = ["a", "ir", "foo-1", "x9", "metadata", "google"]
    for _ in range(500):
        suffix = rng.choice(SPECIAL_SUFFIXES)
        prefix = [rng.choice(labels) for _ in range(rng.randint(0, 3))]
        host = ".".join([*prefix, suffix])
        host = "".join(c.upper() if rng.random() < 0.5 else c for c in host)
        host += rng.choice(["", "."])
        with pytest.raises(ValueError):
            normalize_ir_url(f"https://{host}{rng.choice(['', ':8443'])}/x")
        single = rng.choice(labels) + rng.choice(["", "."])
        with pytest.raises(ValueError):
            normalize_ir_url(f"https://{single}/x")
    assert time.perf_counter() - started <= 5
