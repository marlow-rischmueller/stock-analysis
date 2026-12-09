"""M2.19 fix-1: read service vs. oracle database (fixed seed, synthetic worlds).

The oracle holds only the batches recorded up to as_of; facts, filed_at and as_of are the
same. A point-in-time run on the full database must give the identical result (or the same
error), i.e. identity recorded after as_of has no influence (F21).
"""

import random
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from research.domain import (
    Company,
    CompanyLink,
    FinancialFact,
    HistoryContinuity,
    IssuerCikLink,
    Provenance,
)
from research.services import ReadServiceError, company_overview
from research.storage import DuckDBRepository, WriterService

SEED = 20261210
WORLDS = 10
AS_OF_PER_WORLD = 6
CIK = {"pre": "0000000101", "q": "0000000102", "q2": "0000000103", "sib": "0000000201"}
SWITCH = date(2026, 3, 1)
LATER = date(2026, 6, 1)


class Clock:
    def __init__(self, now):
        self.now = now

    def __call__(self):
        return self.now


def _fact(company_id, cik, end, value, filed):
    accession = f"{cik}-26-{filed.timetuple().tm_yday:06d}"
    return FinancialFact(
        company_id=company_id,
        taxonomy="us-gaap",
        concept="Revenues",
        value=Decimal(value),
        unit="USD",
        currency="USD",
        period_start=end - timedelta(days=89),
        period_end=end,
        fiscal_year=end.year,
        fiscal_period="Q1",
        form="10-Q",
        accession=accession,
        filed_at=filed,
        provenance=Provenance(
            snapshot_id=f"s-{cik}",
            provider="sec",
            original_field="Revenues",
            retrieved_at=filed,
            accession=accession,
            filed_at=filed,
        ),
    )


def _section(issuer, cik, start, end=None):
    return IssuerCikLink(
        issuer_id=issuer,
        cik=cik,
        valid_from=start,
        valid_to=end,
        origin="manual_confirmed",
        evidence=f"Beleg {issuer}",
    )


def _bridge(x, y):
    return HistoryContinuity(
        from_issuer_id=x.issuer_id,
        from_cik=x.cik,
        to_issuer_id=y.issuer_id,
        to_cik=y.cik,
        comparable=True,
        same_reporting_entity=True,
        no_structural_break=True,
        reason="gleich",
        evidence="Beleg",
    )


def _instant(rng):
    return datetime(2026, 1, 1, tzinfo=UTC) + timedelta(seconds=rng.randrange(330 * 86400))


def _world(rng):
    """Batches (capture time, models); companies and facts in the first batch."""
    pre = _section("pre", CIK["pre"], date(2000, 1, 1), SWITCH)
    split = rng.random() < 0.5
    q1 = _section("q", CIK["q"], SWITCH, LATER if split else None)
    identity = [pre, q1]
    if split:
        q2 = _section("q", CIK["q2"], LATER)
        identity += [q2, _bridge(q1, q2)]
    kind = rng.choice([None, "reorganization", "merger"])
    identity.append(
        CompanyLink(
            predecessor_id="pre",
            successor_id="q",
            reason="Nachfolge",
            origin="manual_confirmed",
            kind=kind,
            effective_on=SWITCH if rng.random() < 0.8 else None,
        )
    )
    if rng.random() < 0.7:
        identity.append(_bridge(pre, q1))
    if rng.random() < 0.5:
        identity.append(_section("sib", CIK["sib"], SWITCH))
        identity.append(
            CompanyLink(
                predecessor_id="pre",
                successor_id="sib",
                reason="Abspaltung",
                origin="manual_confirmed",
                kind="spin_off",
                effective_on=SWITCH,
            )
        )
    companies = [
        Company(id="q", name="Q", cik=CIK["q"], reporting_currency="USD"),
        Company(id="sib", name="Sib", cik=CIK["sib"], reporting_currency="USD"),
    ]
    if rng.random() < 0.5:
        companies.append(Company(id="pre", name="Pre", cik=CIK["pre"], reporting_currency="USD"))
    facts = []
    for owner, cik in (("pre", CIK["pre"]), ("q", CIK["q"]), ("q", CIK["q2"]), ("sib", CIK["sib"])):
        ids = [c.id for c in companies if c.cik == cik] or [f"sec:{cik}"]
        if owner == "pre" and rng.random() < 0.15:
            ids = ["pre", f"sec:{cik}"]  # conflict once both are used
            if all(c.id != "pre" for c in companies):
                companies.append(
                    Company(id="pre", name="Pre", cik=CIK["pre"], reporting_currency="USD")
                )
        for n in range(rng.randrange(1, 4)):
            end = date(2025, 3 * rng.randrange(1, 5), 1) + timedelta(days=27)
            facts.append(_fact(rng.choice(ids), cik, end, 100 + n, _instant(rng)))
    times = sorted({_instant(rng) for _ in range(4)})
    batches = [(times[0] - timedelta(days=400), [*companies, *facts])]
    for item in identity:
        batches.append((rng.choice(times), [item]))
    batches.sort(key=lambda b: b[0])
    return batches, times


def _run(repo, as_of):
    try:
        return company_overview(repo, "q", as_of).model_dump_json()
    except ReadServiceError as error:
        return type(error).__name__


def _database(path, batches):
    clock = Clock(batches[0][0])
    writer = WriterService(path)
    repo = DuckDBRepository(writer, clock=clock)
    for when, models in batches:
        clock.now = when
        repo.write_batch(models)
    return writer, repo


def compare(tmp_path, seed=SEED, worlds=WORLDS):
    """Number of comparisons and of deviations full vs. oracle."""
    rng = random.Random(seed)
    checked = deviations = 0
    for world in range(worlds):
        batches, times = _world(rng)
        writer, full = _database(tmp_path / f"w{world}-full.duckdb", batches)
        oracles = {}
        try:
            moments = [*times, *(t - timedelta(microseconds=1) for t in times)]
            moments += [_instant(rng) for _ in range(AS_OF_PER_WORLD)]
            for as_of in moments:
                known = tuple(i for i, b in enumerate(batches) if b[0] <= as_of)
                if known not in oracles:
                    oracles[known] = _database(
                        tmp_path / f"w{world}-o{len(oracles)}.duckdb",
                        [batches[i] for i in known],
                    )
                checked += 1
                deviations += _run(full, as_of) != _run(oracles[known][1], as_of)
        finally:
            writer.close()
            for oracle_writer, _ in oracles.values():
                oracle_writer.close()
    return checked, deviations


def test_full_database_equals_oracle_at_every_as_of(tmp_path):
    checked, deviations = compare(tmp_path)
    assert checked >= WORLDS * AS_OF_PER_WORLD
    assert deviations == 0
