"""E148 acceptance tests through the public API and the overview read service."""

from datetime import UTC, date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from re import escape

import pytest
from fastapi.testclient import TestClient

from research.api import Services, create_app
from research.config import Settings
from research.domain import CompanyLink, HistoryContinuity, IssuerCikLink
from research.providers.sec.client import SecClient
from research.providers.sec.service import TICKERS_URL, SecIngestService
from research.services import IdentityConflict, company_facts_as_of, company_overview
from research.storage import DuckDBRepository, RawArchive, WriterService

from .conftest import LOOPBACK, NOW, FakeIr, FakeJobs, make_company, make_fact

CIK = "0000000900"
OTHER = "0000000901"
START = datetime(2025, 1, 1, tzinfo=UTC)
REUSE = date(2026, 5, 1)
SUCCESSOR_END = date(2026, 8, 1)
CAPTURE = datetime(2026, 5, 10, 13, tzinfo=UTC)
BEFORE_CAPTURE = CAPTURE - timedelta(microseconds=1)
REASON = f"CIK {CIK} is assigned to multiple issuers."


@pytest.mark.parametrize("reader", [company_facts_as_of, company_overview])
@pytest.mark.parametrize(
    ("cutoff", "blocked"),
    [
        (datetime(2026, 4, 30, 23, 30, tzinfo=timezone(-timedelta(hours=8))), True),
        (datetime(2026, 5, 1, 0, 30, tzinfo=timezone(timedelta(hours=2))), False),
    ],
)
def test_reuse_boundary_uses_utc_day(database, reader, cutoff, blocked):
    repo, _ = database
    repo.write_batch(
        [
            make_company("former", lei=None),
            make_company("later", cik=OTHER, lei=None),
            section("former", CIK, START.date(), REUSE),
            section("later", CIK, REUSE),
            make_fact(company_id="former", value="-349"),
        ]
    )
    for instant in (cutoff, cutoff.astimezone(UTC)):
        if blocked:
            with pytest.raises(IdentityConflict, match=CIK):
                reader(repo, "former", instant)
        else:
            result = reader(repo, "former", instant)
            if reader is company_facts_as_of:
                assert [fact.value for fact in result] == [Decimal("-349")]
            else:
                assert result.series[0].fact_count == 1


@pytest.mark.parametrize("reader", [company_facts_as_of, company_overview])
def test_reuse_readers_reject_naive_cutoff(database, reader):
    repo, _ = database
    with pytest.raises(ValueError, match="timezone-aware"):
        reader(repo, "former", datetime(2026, 5, 1))


@pytest.fixture
def database(tmp_path):
    with WriterService(tmp_path / "reuse.duckdb") as writer:
        yield DuckDBRepository(writer, clock=lambda: START), writer


@pytest.fixture
def client(database):
    repo, _ = database
    with TestClient(
        create_app(Services(repository=repo, jobs=FakeJobs(), ir=FakeIr(), clock=lambda: NOW)),
        base_url=LOOPBACK,
    ) as client:
        yield client


def section(issuer, cik, start, end=None):
    return IssuerCikLink(
        issuer_id=issuer,
        cik=cik,
        valid_from=start,
        valid_to=end,
        origin="manual_confirmed",
        evidence="E148 fixture",
    )


def read(client, issuer, endpoint, cutoff=NOW):
    return client.get(
        f"/api/v1/companies/{issuer}/{endpoint}", params={"as_of": cutoff.isoformat()}
    )


def reused_cik_fixture(database, layout, *, captured=CAPTURE):
    repo, writer = database
    old_id = "former" if layout == "same-id" else f"sec:{CIK}"
    original = make_fact(company_id=old_id, value="100")
    revision = make_fact(
        company_id="former",
        value="-210",
        accession="0000000900-26-000002",
        filed_at=datetime(2026, 5, 2, 21, tzinfo=UTC),
        provenance=original.provenance.model_copy(
            update={"snapshot_id": "later-filing", "retrieved_at": CAPTURE}
        ),
    )
    repo.write_batch(
        [
            make_company("former", lei=None),
            make_company("later", cik=OTHER, lei=None),
            section("former", CIK, START.date(), REUSE),
            original,
            revision,
        ]
    )
    return DuckDBRepository(writer, clock=lambda: captured)


@pytest.mark.parametrize("layout", ["same-id", "disjoint-ids"], ids=["GR1b-A", "GR1b-B"])
@pytest.mark.parametrize("issuer", ["former", "later"])
@pytest.mark.parametrize("reader", ["facts", "quality", "service"])
def test_reused_cik_blocks_both_issuers(database, client, monkeypatch, layout, issuer, reader):
    repo, _ = database
    recorded = reused_cik_fixture(database, layout)
    recorded.put(section("later", CIK, REUSE))
    fact_reads = []
    facts_as_of = repo.facts_as_of

    def observe_fact_read(*args, **kwargs):
        fact_reads.append(args)
        return facts_as_of(*args, **kwargs)

    monkeypatch.setattr(repo, "facts_as_of", observe_fact_read)
    if reader == "service":
        with pytest.raises(IdentityConflict, match=rf"^{escape(REASON)}$"):
            company_overview(repo, issuer, CAPTURE)
    else:
        response = read(client, issuer, reader, CAPTURE)
        assert (response.status_code, response.json()) == (
            409,
            {"error": {"code": "cik_reused", "message": REASON}},
        )
    assert fact_reads == []


@pytest.fixture
def succession(database):
    repo, writer = database
    filed = datetime(2026, 4, 15, 21, tzinfo=UTC)
    original = make_fact(company_id="former", value="100")
    revision = make_fact(
        company_id="former",
        value="-210",
        filed_at=filed,
        accession="0000000900-26-000002",
        provenance=original.provenance.model_copy(
            update={"snapshot_id": "predecessor-revision", "retrieved_at": filed}
        ),
    )
    repo.write_batch(
        [
            make_company("former", lei=None),
            make_company("successor", cik=OTHER, lei=None),
            make_company("later", cik="0000000902", lei=None),
            section("former", CIK, START.date(), REUSE),
            section("successor", OTHER, REUSE, SUCCESSOR_END),
            CompanyLink(
                predecessor_id="former",
                successor_id="successor",
                kind="reorganization",
                effective_on=REUSE,
                origin="manual_confirmed",
                reason="Confirmed succession",
            ),
            HistoryContinuity(
                from_issuer_id="former",
                from_cik=CIK,
                to_issuer_id="successor",
                to_cik=OTHER,
                comparable=True,
                same_reporting_entity=True,
                no_structural_break=True,
                reason="Same reporting entity",
                evidence="Fixture",
            ),
            original,
            revision,
        ]
    )
    return DuckDBRepository(writer, clock=lambda: CAPTURE)


@pytest.mark.parametrize("reader", ["quality", "service"])
def test_succession_blocks_reused_predecessor_cik(
    database, client, succession, monkeypatch, reader
):
    repo, _ = database
    before = read(client, "successor", "quality", BEFORE_CAPTURE)
    assert before.status_code == 200
    succession.put(section("later", CIK, REUSE))
    assert read(client, "successor", "quality", BEFORE_CAPTURE).content == before.content

    fact_reads = []
    facts_as_of = repo.facts_as_of

    def observe_fact_read(*args, **kwargs):
        fact_reads.append(args)
        return facts_as_of(*args, **kwargs)

    monkeypatch.setattr(repo, "facts_as_of", observe_fact_read)
    if reader == "quality":
        quality = read(client, "successor", "quality", CAPTURE)
        assert (quality.status_code, quality.json()) == (
            409,
            {"error": {"code": "cik_reused", "message": REASON}},
        )
    else:
        with pytest.raises(IdentityConflict, match=rf"^{escape(REASON)}$"):
            company_overview(repo, "successor", CAPTURE)
    assert fact_reads == []

    # This route reads the successor's own repository ID and does not load predecessors.
    facts = read(client, "successor", "facts", CAPTURE)
    assert facts.status_code == 200
    assert facts.json()["items"] == []


def test_succession_without_reuse_includes_confirmed_predecessor(database, client, succession):
    repo, _ = database
    quality = read(client, "successor", "quality", CAPTURE)
    assert quality.status_code == 200
    data = quality.json()
    assert [(s["ciks"], s["current"], s["fact_count"]) for s in data["series"]] == [
        ([CIK, OTHER], True, 1)
    ]
    assert [f["measured"] for f in data["quality"]["findings"] if f["rule_id"] == "negative"] == [
        [{"key": "value", "value": "-210"}]
    ]
    overview = company_overview(repo, "successor", CAPTURE)
    assert [(s.ciks, s.current, s.fact_count) for s in overview.series] == [((CIK, OTHER), True, 1)]
    assert overview.quality is not None
    assert [dict(f.measured) for f in overview.quality.findings if f.rule_id == "negative"] == [
        {"value": Decimal("-210")}
    ]


def test_succession_ignores_reuse_of_context_only_cik(database, client, succession):
    repo, _ = database
    before = read(client, "former", "quality")
    overview = company_overview(repo, "former", NOW)
    assert before.status_code == 200
    assert [s["ciks"] for s in before.json()["series"]] == [[CIK]]

    succession.put(section("later", OTHER, SUCCESSOR_END))
    assert read(client, "successor", "quality").status_code == 409
    assert read(client, "former", "quality").content == before.content
    assert company_overview(repo, "former", NOW) == overview


def test_direct_fact_reads_check_master_cik_without_own_sections(database, client):
    repo, _ = database
    repo.write_batch(
        [
            make_company("master", lei=None),
            make_company("former", cik=OTHER, lei=None),
            make_company("later", cik="0000000902", lei=None),
            make_fact(company_id="master"),
            section("former", CIK, START.date(), REUSE),
            section("later", CIK, REUSE),
        ]
    )
    for endpoint in ("facts", "quality"):
        response = read(client, "master", endpoint)
        assert (response.status_code, response.json()) == (
            409,
            {"error": {"code": "cik_reused", "message": REASON}},
        )
    with pytest.raises(IdentityConflict, match=rf"^{escape(REASON)}$"):
        company_overview(repo, "master", NOW)


@pytest.mark.parametrize("visibility", ["recorded", "effective"])
def test_reused_cik_has_no_effect_until_both_boundaries(database, client, visibility):
    repo, _ = database
    if visibility == "recorded":
        recorded = reused_cik_fixture(database, "same-id")
        before, boundary = BEFORE_CAPTURE, CAPTURE
    else:
        recorded = reused_cik_fixture(database, "same-id", captured=START)
        boundary = datetime.combine(REUSE, datetime.min.time(), tzinfo=UTC)
        before = boundary - timedelta(microseconds=1)
        recorded.put(section("later", CIK, REUSE))

    baseline = {}
    for issuer, values in [("former", ["100"]), ("later", [])]:
        facts = read(client, issuer, "facts", before)
        quality = read(client, issuer, "quality", before)
        overview = company_overview(repo, issuer, before)
        assert facts.status_code == quality.status_code == 200
        assert [f["value"] for f in facts.json()["items"]] == values
        assert [s.fact_count for s in overview.series] == ([1] if values else [])
        if visibility == "effective" and issuer == "later":
            assert (
                overview.quality_note == quality.json()["quality_note"] == "no_cik_section_at_as_of"
            )
        baseline[issuer] = facts.content, quality.content, overview

    if visibility == "recorded":
        recorded.put(section("later", CIK, REUSE))
    for issuer, (facts_body, quality_body, overview) in baseline.items():
        assert read(client, issuer, "facts", before).content == facts_body
        assert read(client, issuer, "quality", before).content == quality_body
        assert company_overview(repo, issuer, before) == overview
        assert read(client, issuer, "facts", boundary).status_code == 409
        assert read(client, issuer, "quality", boundary).status_code == 409
        with pytest.raises(IdentityConflict, match=CIK):
            company_overview(repo, issuer, boundary)


@pytest.mark.parametrize("scenario", ["single", "switch", "repeated"])
def test_unambiguous_history_keeps_facts_and_series(database, client, scenario):
    repo, _ = database
    issuer = "single-issuer"
    parts = {
        "single": (CIK,),
        "switch": (CIK, OTHER),
        "repeated": (CIK, OTHER, CIK, OTHER),
    }[scenario]
    starts = [START.date(), date(2026, 1, 1), date(2026, 2, 1), date(2026, 3, 1)]
    repo.put(make_company(issuer, cik=parts[-1]))
    for index, cik in enumerate(parts):
        start = starts[index]
        end = starts[index + 1] if index + 1 < len(parts) else None
        filed = (
            datetime(2025, 11, 8, 21, tzinfo=UTC)
            if index == 0
            else datetime(start.year, start.month, 8, 21, tzinfo=UTC)
        )
        item = make_fact(
            company_id=issuer if cik == parts[-1] else f"sec:{cik}",
            value=str(100 + index),
            filed_at=filed,
            accession=f"{cik}-{filed.year % 100:02d}-{index + 1:06d}",
        )
        repo.write_batch([section(issuer, cik, start, end), item])
    if scenario != "single":
        repo.put(
            HistoryContinuity(
                from_issuer_id=issuer,
                from_cik=CIK,
                to_issuer_id=issuer,
                to_cik=OTHER,
                comparable=True,
                same_reporting_entity=True,
                no_structural_break=True,
                reason="Redomiciliation",
                evidence="Fixture",
            )
        )

    facts = read(client, issuer, "facts")
    quality = read(client, issuer, "quality")
    overview = company_overview(repo, issuer, NOW)
    assert facts.status_code == quality.status_code == 200
    assert [f["value"] for f in facts.json()["items"]] == [
        {"single": "100", "switch": "101", "repeated": "103"}[scenario]
    ]
    expected = {
        "single": [([CIK], 1, ["start"])],
        "switch": [([CIK, OTHER], 2, ["start", "continued"])],
        "repeated": [
            ([CIK], 1, ["start"]),
            ([OTHER], 1, ["ambiguous_continuation"]),
            ([CIK], 1, ["no_continuity"]),
            ([OTHER], 1, ["ambiguous_continuation"]),
        ],
    }[scenario]
    assert [
        (s["ciks"], s["fact_count"], [g["boundary"] for g in s["segments"]])
        for s in quality.json()["series"]
    ] == expected
    assert [
        (list(s.ciks), s.fact_count, [g.boundary for g in s.segments]) for s in overview.series
    ] == expected


def test_two_offline_sec_imports_keep_master_data_read_behavior(tmp_path, database, client):
    repo, _ = database
    archive = RawArchive(tmp_path / "archive")
    fixtures = Path(__file__).parents[2] / "fixtures" / "sec"
    cik = "0000000001"
    inputs = {
        TICKERS_URL: "tickers.json",
        f"https://data.sec.gov/submissions/CIK{cik}.json": "submissions.json",
        f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json": "companyfacts.json",
    }

    class NoTransport:
        def request(self, url, headers):
            pytest.fail("Offline import attempted to use the transport")

    for url, filename in inputs.items():
        repo.put(
            archive.store(
                (fixtures / filename).read_bytes(),
                id=filename,
                provider="sec",
                endpoint=url,
                fetched_at=START,
            )
        )
    service = SecIngestService(
        SecClient(
            Settings(_env_file=None, sec_contact_email="<kontakt-email>"),
            repo,
            archive,
            transport=NoTransport(),
        )
    )
    company = make_company("master", cik=cik)
    service.ingest("MSFT", offline=True)
    service.ingest("MSFT", offline=True, company=company)
    assert len(repo.facts(f"sec:{cik}")) == len(repo.facts(company.id)) == 5

    facts = read(client, company.id, "facts")
    quality = read(client, company.id, "quality")
    overview = company_overview(repo, company.id, NOW)
    assert facts.status_code == quality.status_code == 200
    assert [f["value"] for f in facts.json()["items"] if f["concept"] == "Revenues"] == [
        "9007199254740994"
    ]
    assert quality.json()["identity_basis"] == overview.identity_basis == "company_master"
    assert quality.json()["series"] == []
    assert overview.series == ()
    assert overview.quality is not None
