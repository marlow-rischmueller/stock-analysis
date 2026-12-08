"""M2.18b IR-Registry: Stichtag aus der Ereignishistorie, Zeitpunkte E76 (synthetisch).

Erwartungen von Hand aus den Szenarien abgeleitet:
- as_known_at: nur Ereignisse mit recorded_at bis Stichtagsende (UTC); Zustand = letztes
  bekanntes Ereignis des Zeitraums (Reihenfolge = Sequenz), Gültigkeit aus diesem Ereignis.
- as_valid_on: fachliche Gültigkeit aus dem neuesten Ereignis des Zeitraums; Status zum Stichtag
  aus dem bis dahin Erfassten, für Tage vor der ersten Erfassung aus dem aktuellsten Wissen,
  dann gekennzeichnet "nachträglich erfasst" (retroactive).
- E92: as_valid_on ohne Kennzeichen ist identisch mit as_known_at desselben Stichtags; jede
  Abweichung je URL (auch nur valid_to aus später erfasstem retire) setzt retroactive=True.
  Retroaktive Ergebnisse tragen die angewandte Gültigkeit (retire ohne valid_to: Erfassungstag).
"""

from datetime import UTC, date, datetime, timedelta, timezone

import pytest

from research.ir import (
    IrCoverageStatus,
    IrQueryMode,
    IrRegistry,
    IrRegistryError,
    IrSource,
)
from research.storage import WriterService

from .conftest import seed_companies

KNOWN = IrQueryMode.AS_KNOWN_AT
VALID = IrQueryMode.AS_VALID_ON
U = "https://investor.example.com/rss"
V = "https://investor.example.com/reports"
W = "https://investor.example.com/sitemap.xml"


def at(y, m, d, hh=10, mm=0, ss=0):
    return datetime(y, m, d, hh, mm, ss, tzinfo=UTC)


def src(url, kind, *, company="c-a", **changes):
    return IrSource.model_validate(
        dict(
            company_id=company,
            url=url,
            kind=kind,
            status="unverified",
            origin="manual",
            valid_from=date(2025, 1, 1),
            recorded_at=at(2025, 1, 2),
        )
        | changes
    )


def verified(url, kind, *, recorded, company="c-a", **changes):
    return src(
        url,
        kind,
        company=company,
        status="verified",
        verified_at=recorded,
        verified_by="manual",
        note="manuell geprüft",
        recorded_at=recorded,
        **changes,
    )


@pytest.fixture
def registry(tmp_path):
    with WriterService(tmp_path / "ir.duckdb") as writer:
        seed_companies(writer)
        yield IrRegistry(writer)


def urls(items):
    return [s.url for s in items]


def flags(items):
    return [(s.url, s.status, s.retroactive) for s in items]


def scenario_a(registry):
    """Verifiziert gültig ab 2025-01-01, erfasst 2025-01-02; retire gültig bis 2025-09-01."""
    registry.add(verified(U, "rss", recorded=at(2025, 1, 2)))
    registry.retire("c-a", U, at=at(2025, 9, 2, 8), note="eingestellt", valid_to=date(2025, 9, 1))


def test_scenario_a_both_modes(registry):
    scenario_a(registry)
    # 2025-06-01: in beiden Modi verifiziert. as_valid_on kennt das Ende 09-01 erst aus dem
    # am 09-02 erfassten retire → weicht von as_known_at ab → gekennzeichnet (E92).
    got = registry.active_sources("c-a", date(2025, 6, 1), mode=KNOWN)
    assert [(s.url, s.status, s.retroactive, s.valid_to) for s in got] == [
        (U, "verified", False, None)
    ]
    got = registry.active_sources("c-a", date(2025, 6, 1), mode=VALID)
    assert [(s.url, s.status, s.retroactive, s.valid_to) for s in got] == [
        (U, "verified", True, date(2025, 9, 1))
    ]
    # 2025-10-01: Stilllegung erfasst und Gültigkeit beendet → leer in beiden Modi.
    assert registry.active_sources("c-a", date(2025, 10, 1), mode=KNOWN) == ()
    assert registry.active_sources("c-a", date(2025, 10, 1), mode=VALID) == ()
    for mode in (KNOWN, VALID):
        cov = registry.coverage("c-a", date(2025, 6, 1), mode=mode)
        assert (cov.status, cov.source_count, cov.mode) == (IrCoverageStatus.VERIFIED, 1, mode)
        cov = registry.coverage("c-a", date(2025, 10, 1), mode=mode)
        assert (cov.status, cov.source_count) == (IrCoverageStatus.NONE, 0)


def test_scenario_a_modes_differ_at_boundaries(registry):
    scenario_a(registry)
    # 2025-09-01: retire (erfasst 09-02) am Stichtag unbekannt → as_known_at noch aktiv;
    # nach heutigem Wissen endet die Gültigkeit am 09-01 (halboffen) → as_valid_on leer.
    assert flags(registry.active_sources("c-a", date(2025, 9, 1), mode=KNOWN)) == [
        (U, "verified", False)
    ]
    assert registry.active_sources("c-a", date(2025, 9, 1), mode=VALID) == ()
    # 2025-01-01: gültig, aber erst am 01-02 erfasst → nur as_valid_on, gekennzeichnet.
    assert registry.active_sources("c-a", date(2025, 1, 1), mode=KNOWN) == ()
    assert flags(registry.active_sources("c-a", date(2025, 1, 1), mode=VALID)) == [
        (U, "verified", True)
    ]
    assert registry.coverage("c-a", date(2025, 1, 1), mode=KNOWN).status is IrCoverageStatus.NONE
    cov = registry.coverage("c-a", date(2025, 1, 1), mode=VALID)
    assert (cov.status, cov.source_count, cov.retroactive_count) == (
        IrCoverageStatus.VERIFIED,
        1,
        1,
    )


def test_readd_creates_new_period_old_days_unchanged(registry):
    scenario_a(registry)
    registry.add(verified(U, "rss", recorded=at(2026, 1, 20), valid_from=date(2026, 2, 1)))
    assert [h.status for h in registry.history("c-a", U)] == ["verified", "retired", "verified"]
    # Neuer Zeitraum ab 2026-02-01.
    for mode in (KNOWN, VALID):
        got = registry.active_sources("c-a", date(2026, 3, 1), mode=mode)
        assert [(s.url, s.valid_from, s.recorded_at, s.retroactive) for s in got] == [
            (U, date(2026, 2, 1), at(2026, 1, 20), False)
        ]
        assert registry.active_sources("c-a", date(2026, 1, 25), mode=mode) == ()
        # Alter Zeitraum und frühere Stichtage bleiben korrekt (as_valid_on: Ende aus
        # später erfasstem retire → gekennzeichnet, E92).
        got = registry.active_sources("c-a", date(2025, 6, 1), mode=mode)
        assert [(s.url, s.valid_from, s.recorded_at, s.retroactive) for s in got] == [
            (U, date(2025, 1, 1), at(2025, 1, 2), mode is VALID)
        ]
        assert registry.active_sources("c-a", date(2025, 10, 1), mode=mode) == ()
    assert flags(registry.active_sources("c-a", date(2025, 9, 1), mode=KNOWN)) == [
        (U, "verified", False)
    ]
    assert registry.active_sources("c-a", date(2025, 9, 1), mode=VALID) == ()


def test_retroactive_source_only_in_valid_on_with_flag(registry):
    # 2026 nachträglich erfasst, fachlich gültig ab 2024.
    registry.add(
        verified(
            V, "report_index", company="c-b", recorded=at(2026, 3, 1), valid_from=date(2024, 1, 1)
        )
    )
    day = date(2024, 6, 1)
    assert flags(registry.active_sources("c-b", day, mode=VALID)) == [(V, "verified", True)]
    assert registry.active_sources("c-b", day, mode=KNOWN) == ()
    cov = registry.coverage("c-b", day, mode=VALID)
    assert (cov.status, cov.source_count, cov.retroactive_count) == (
        IrCoverageStatus.VERIFIED,
        1,
        1,
    )
    cov = registry.coverage("c-b", day, mode=KNOWN)
    assert (cov.status, cov.source_count, cov.retroactive_count) == (IrCoverageStatus.NONE, 0, 0)
    # Nach der Erfassung in beiden Modi ohne Kennzeichen.
    for mode in (KNOWN, VALID):
        assert flags(registry.active_sources("c-b", date(2026, 6, 1), mode=mode)) == [
            (V, "verified", False)
        ]


def test_default_mode_is_as_known_at(registry):
    registry.add(
        verified(
            V, "report_index", company="c-b", recorded=at(2026, 3, 1), valid_from=date(2024, 1, 1)
        )
    )
    assert registry.active_sources("c-b", date(2024, 6, 1)) == ()
    cov = registry.coverage("c-b", date(2024, 6, 1))
    assert cov.mode is KNOWN and cov.status is IrCoverageStatus.NONE


def test_status_on_day_follows_recorded_events(registry):
    registry.add(src(W, "sitemap", recorded_at=at(2025, 1, 2)))
    registry.update_status("c-a", W, "verified", at=at(2025, 3, 1), note="geprüft")
    registry.update_status("c-a", W, "broken", at=at(2025, 5, 1), note="404")
    feb, apr, jun = date(2025, 2, 1), date(2025, 4, 1), date(2025, 6, 1)
    for mode in (KNOWN, VALID):
        assert registry.active_sources("c-a", feb, mode=mode) == ()
        got = registry.active_sources("c-a", feb, mode=mode, include_unverified=True)
        assert flags(got) == [(W, "unverified", False)]
        assert registry.coverage("c-a", feb, mode=mode).status is IrCoverageStatus.UNVERIFIED_ONLY
        # Stichtag im April: verifiziert, nicht der spätere Status broken.
        assert flags(registry.active_sources("c-a", apr, mode=mode)) == [(W, "verified", False)]
        assert registry.active_sources("c-a", jun, mode=mode) == ()
        cov = registry.coverage("c-a", jun, mode=mode)
        assert (cov.status, cov.source_count) == (IrCoverageStatus.BROKEN, 1)


def test_day_end_is_utc_boundary(registry):
    # 2025-03-02 00:30 +02:00 = 2025-03-01 22:30 UTC → am 2025-03-01 bekannt.
    local = datetime(2025, 3, 2, 0, 30, tzinfo=timezone(timedelta(hours=2)))
    registry.add(verified(U, "rss", recorded=local))
    assert urls(registry.active_sources("c-a", date(2025, 3, 1), mode=KNOWN)) == [U]
    # 2025-03-02 00:00:00 UTC liegt nach dem Ende des 2025-03-01.
    registry.add(verified(W, "sitemap", recorded=at(2025, 3, 2, 0, 0, 0)))
    assert urls(registry.active_sources("c-a", date(2025, 3, 1), mode=KNOWN)) == [U]
    assert urls(registry.active_sources("c-a", date(2025, 3, 2), mode=KNOWN)) == [U, W]
    # 23:59:59 UTC gehört noch zum Tag.
    registry.add(verified(V, "report_index", recorded=at(2025, 3, 1, 23, 59, 59)))
    assert urls(registry.active_sources("c-a", date(2025, 3, 1), mode=KNOWN)) == [U, V]


def test_same_timestamp_ordered_by_sequence(registry):
    t = at(2025, 2, 1)
    registry.add(src(U, "rss", recorded_at=t))
    registry.update_status("c-a", U, "verified", at=t, note="geprüft")
    for mode in (KNOWN, VALID):
        assert flags(registry.active_sources("c-a", date(2025, 2, 1), mode=mode)) == [
            (U, "verified", False)
        ]
    registry.update_status("c-a", U, "broken", at=t, note="404")
    for mode in (KNOWN, VALID):
        assert registry.active_sources("c-a", date(2025, 2, 1), mode=mode) == ()
        assert (
            registry.coverage("c-a", date(2025, 2, 1), mode=mode).status is IrCoverageStatus.BROKEN
        )
    registry.update_status("c-a", U, "verified", at=t, note="wieder da")
    for mode in (KNOWN, VALID):
        assert flags(registry.active_sources("c-a", date(2025, 2, 1), mode=mode)) == [
            (U, "verified", False)
        ]


def test_backdated_recorded_at_rejected_nothing_written(registry):
    registry.add(src(U, "rss", recorded_at=at(2025, 5, 1)))
    with pytest.raises(IrRegistryError):
        registry.update_status("c-a", U, "verified", at=at(2025, 4, 30), note="x")
    registry.retire("c-a", U, at=at(2025, 6, 1), note="weg")
    with pytest.raises(IrRegistryError):  # erneutes add vor dem retire erfasst
        registry.add(src(U, "rss", recorded_at=at(2025, 5, 31)))
    assert [h.status for h in registry.history("c-a", U)] == ["unverified", "retired"]
    registry.add(src(U, "rss", recorded_at=at(2025, 6, 1)))  # gleicher Zeitpunkt zulässig
    assert len(registry.history("c-a", U)) == 3


def test_verified_at_after_recorded_at_rejected(registry):
    with pytest.raises(ValueError):
        src(
            U,
            "rss",
            status="verified",
            verified_at=at(2025, 1, 2, 11),
            verified_by="manual",
            note="x",
            recorded_at=at(2025, 1, 2, 10),
        )
    registry.add(src(U, "rss", recorded_at=at(2025, 1, 2)))
    with pytest.raises(IrRegistryError):
        registry.update_status(
            "c-a", U, "verified", at=at(2025, 2, 1), verified_at=at(2025, 2, 2), note="x"
        )
    with pytest.raises(IrRegistryError):  # Prüfzeitpunkt nur bei verified
        registry.update_status(
            "c-a", U, "broken", at=at(2025, 2, 1), verified_at=at(2025, 2, 1), note="x"
        )
    assert len(registry.history("c-a", U)) == 1


def test_verified_at_may_precede_recorded_at_and_valid_from(registry):
    # Echter Prüfzeitpunkt vor der Erfassung; Gültigkeit beginnt erst später.
    item = verified(U, "rss", recorded=at(2026, 6, 2), valid_from=date(2027, 1, 1)).model_copy(
        update={"verified_at": at(2026, 6, 1)}
    )
    registry.add(IrSource.model_validate(item.model_dump()))
    assert registry.history("c-a", U)[0].verified_at == at(2026, 6, 1)
    registry.add(src(W, "sitemap", recorded_at=at(2025, 1, 2)))
    got = registry.update_status(
        "c-a", W, "verified", at=at(2025, 2, 10), verified_at=at(2025, 2, 3), note="geprüft"
    )
    assert (got.verified_at, got.recorded_at) == (at(2025, 2, 3), at(2025, 2, 10))
    default = registry.update_status("c-a", W, "broken", at=at(2025, 3, 1), note="404")
    again = registry.update_status("c-a", W, "verified", at=at(2025, 3, 5), note="ok")
    assert default.verified_at is None and again.verified_at == at(2025, 3, 5)


def test_asof_results_deterministic_and_prioritized(tmp_path):
    def run(path):
        with WriterService(path) as writer:
            seed_companies(writer)
            reg = IrRegistry(writer)
            t = at(2025, 1, 2)
            for url, kind in ((V, "report_index"), (W, "sitemap"), (U, "rss")):
                reg.add(src(url, kind, recorded_at=t))
                reg.update_status("c-a", url, "verified", at=t, note="geprüft")
            reg.retire("c-a", W, at=at(2025, 9, 2), note="weg", valid_to=date(2025, 9, 1))
            reg.add(verified(W, "sitemap", recorded=at(2026, 1, 1), valid_from=date(2024, 1, 1)))
            out = []
            for day in (date(2024, 6, 1), date(2025, 6, 1), date(2025, 9, 1), date(2026, 2, 1)):
                for mode in (KNOWN, VALID):
                    out.append(
                        (
                            reg.active_sources("c-a", day, mode=mode),
                            reg.coverage("c-a", day, mode=mode),
                        )
                    )
            return out

    first = run(tmp_path / "a.duckdb")
    assert first == run(tmp_path / "b.duckdb")
    by_case = {
        (d, m): flags(a)
        for (a, _), (d, m) in zip(
            first,
            [(d, m) for d in ("2024", "2025-06", "2025-09", "2026") for m in ("k", "v")],
            strict=True,
        )
    }
    # 2024: nur der nachträglich erfasste zweite Zeitraum von W (as_valid_on).
    assert by_case[("2024", "k")] == []
    assert by_case[("2024", "v")] == [(W, "verified", True)]
    # 2025-06: alle drei, Reihenfolge rss, sitemap, report_index; je URL höchstens ein Eintrag.
    assert by_case[("2025-06", "k")] == [
        (U, "verified", False),
        (W, "verified", False),
        (V, "verified", False),
    ]
    # W: Ende 09-01 erst am 09-02 erfasst → weicht von as_known_at ab (E92).
    assert by_case[("2025-06", "v")] == [
        (U, "verified", False),
        (W, "verified", True),
        (V, "verified", False),
    ]
    assert by_case[("2025-09", "k")] == [
        (U, "verified", False),
        (W, "verified", False),
        (V, "verified", False),
    ]
    assert by_case[("2025-09", "v")] == [
        (U, "verified", False),
        (W, "verified", True),
        (V, "verified", False),
    ]
    assert by_case[("2026", "k")] == [
        (U, "verified", False),
        (W, "verified", False),
        (V, "verified", False),
    ]
    assert by_case[("2026", "v")] == [
        (U, "verified", False),
        (W, "verified", False),
        (V, "verified", False),
    ]


def test_retire_without_valid_to_ends_at_recording(registry):
    # Stilllegung ohne fachliches Ende wirkt ab Erfassung (2025-07-01), in beiden Modi.
    registry.add(verified(U, "rss", recorded=at(2025, 1, 2)))
    registry.retire("c-a", U, at=at(2025, 7, 1), note="eingestellt")
    for mode in (KNOWN, VALID):
        cov = registry.coverage("c-a", date(2025, 6, 30), mode=mode)
        assert (cov.status, cov.source_count) == (IrCoverageStatus.VERIFIED, 1)
        cov = registry.coverage("c-a", date(2025, 7, 1), mode=mode)
        assert (cov.status, cov.source_count) == (IrCoverageStatus.NONE, 0)
        got = registry.active_sources("c-a", date(2025, 7, 1), mode=mode, include_unverified=True)
        assert got == ()


def test_version_1_2_for_changed_query_semantics(registry):
    # Manager-Entscheidung: Standardabfrage as_known_at liefert andere Ergebnisse als 1.1;
    # M2.18c hebt auf 1.3 (URL-Identität), 1.1 bleibt unlesbar.
    item = verified(U, "rss", recorded=at(2025, 1, 2))
    assert item.version == "1.3"
    registry.add(item)
    (got,) = registry.active_sources("c-a", date(2025, 6, 1))
    assert got.version == "1.3"
    assert registry.coverage("c-a", date(2025, 6, 1)).version == "1.3"
    with pytest.raises(ValueError):
        IrSource.model_validate(item.model_dump() | {"version": "1.1"})


def test_retire_with_future_valid_to_stays_active_until_valid_to(registry):
    # retire erfasst am 2025-06-01 (R), fachliches Ende 2025-12-01 (valid_to > R).
    registry.add(verified(U, "rss", recorded=at(2025, 1, 2)))
    registry.retire("c-a", U, at=at(2025, 6, 1), note="endet", valid_to=date(2025, 12, 1))
    for mode in (KNOWN, VALID):
        for day in (date(2025, 5, 31), date(2025, 6, 1), date(2025, 11, 30)):
            # 05-31 as_valid_on: Ende 12-01 erst am 06-01 erfasst → gekennzeichnet (E92).
            retro = mode is VALID and day == date(2025, 5, 31)
            assert flags(registry.active_sources("c-a", day, mode=mode)) == [(U, "verified", retro)]
            cov = registry.coverage("c-a", day, mode=mode)
            assert (cov.status, cov.source_count) == (IrCoverageStatus.VERIFIED, 1)
        # Ab R ist das Ende bekannt und wird mitgeliefert.
        (got,) = registry.active_sources("c-a", date(2025, 6, 1), mode=mode)
        assert got.valid_to == date(2025, 12, 1)
        assert registry.active_sources("c-a", date(2025, 12, 1), mode=mode) == ()
        cov = registry.coverage("c-a", date(2025, 12, 1), mode=mode)
        assert (cov.status, cov.source_count) == (IrCoverageStatus.NONE, 0)


def test_retire_without_valid_to_ignores_inherited_future_end(registry):
    # Früheres valid_to 2030 wird nicht als Stilllegungsende übernommen: Wirkung ab Erfassung.
    registry.add(verified(U, "rss", recorded=at(2025, 1, 2), valid_to=date(2030, 1, 1)))
    registry.retire("c-a", U, at=at(2025, 6, 1), note="weg")
    got = registry.active_sources("c-a", date(2025, 5, 31), mode=KNOWN)
    assert [(s.url, s.status, s.retroactive, s.valid_to) for s in got] == [
        (U, "verified", False, date(2030, 1, 1))
    ]
    # as_valid_on: angewandtes Ende = Erfassungstag des retire (06-01), später erfasst (E92).
    got = registry.active_sources("c-a", date(2025, 5, 31), mode=VALID)
    assert [(s.url, s.status, s.retroactive, s.valid_to) for s in got] == [
        (U, "verified", True, date(2025, 6, 1))
    ]
    for mode in (KNOWN, VALID):
        assert registry.active_sources("c-a", date(2025, 6, 1), mode=mode) == ()
        assert registry.coverage("c-a", date(2026, 1, 1), mode=mode).source_count == 0


def test_retire_without_valid_to_keeps_inherited_past_end(registry):
    # Früheres valid_to 2025-03-01 liegt vor der Stilllegung und bleibt das fachliche Ende.
    registry.add(verified(U, "rss", recorded=at(2025, 1, 2), valid_to=date(2025, 3, 1)))
    registry.retire("c-a", U, at=at(2025, 6, 1), note="weg")
    for mode in (KNOWN, VALID):
        assert urls(registry.active_sources("c-a", date(2025, 2, 1), mode=mode)) == [U]
        assert registry.active_sources("c-a", date(2025, 4, 1), mode=mode) == ()


S = "https://investor.example.com/s.xml"


def test_b1_valid_on_falls_back_to_other_period_flagged(registry):
    # Review 1 B1 (Seed 20261208+3, Fall c2748), Stichtag 2025-03-08.
    registry.add(verified(S, "sitemap", recorded=at(2025, 3, 4), valid_from=date(2025, 3, 5)))  # Z1
    registry.retire("c-a", S, at=at(2025, 3, 4, 11), note="z1", valid_to=date(2025, 3, 14))
    registry.add(
        src(
            S,
            "sitemap",
            recorded_at=at(2025, 3, 8, 0, 1),
            valid_from=date(2025, 3, 4),
            valid_to=date(2025, 3, 16),
        )
    )  # Z2
    registry.retire("c-a", S, at=at(2025, 3, 12), note="z2", valid_to=date(2025, 3, 7))
    day = date(2025, 3, 8)
    # as_known_at: späterer Zeitraum Z2 (unverified) gewinnt.
    got = registry.active_sources("c-a", day, mode=KNOWN, include_unverified=True)
    assert flags(got) == [(S, "unverified", False)]
    assert registry.active_sources("c-a", day, mode=KNOWN) == ()
    # as_valid_on: Z2 nach heutigem Wissen bis 03-07 → Z1 verified, weicht ab → gekennzeichnet.
    for include in (False, True):
        got = registry.active_sources("c-a", day, mode=VALID, include_unverified=include)
        assert [(s.url, s.status, s.retroactive, s.valid_to) for s in got] == [
            (S, "verified", True, date(2025, 3, 14))
        ]
    cov = registry.coverage("c-a", day, mode=VALID)
    assert (cov.status, cov.source_count, cov.retroactive_count) == (
        IrCoverageStatus.VERIFIED,
        1,
        1,
    )
    cov = registry.coverage("c-a", day, mode=KNOWN)
    assert (cov.status, cov.retroactive_count) == (IrCoverageStatus.UNVERIFIED_ONLY, 0)


def test_b2_retroactive_result_carries_applied_validity(registry):
    # Review 1 B2: add erfasst 06-01, retire valid_to 05-01 erfasst 06-02, Abfrage 03-01.
    registry.add(verified(U, "rss", recorded=at(2025, 6, 1)))
    registry.retire("c-a", U, at=at(2025, 6, 2), note="alt", valid_to=date(2025, 5, 1))
    got = registry.active_sources("c-a", date(2025, 3, 1), mode=VALID)
    assert [(s.valid_from, s.valid_to, s.retroactive) for s in got] == [
        (date(2025, 1, 1), date(2025, 5, 1), True)
    ]
    # retire ohne valid_to: angewandtes Ende = Erfassungstag (UTC) des retire.
    registry.add(verified(W, "sitemap", recorded=at(2025, 6, 1)))
    registry.retire(
        "c-a", W, at=datetime(2025, 7, 1, 0, 30, tzinfo=timezone(timedelta(hours=2))), note="weg"
    )
    for day in (date(2025, 3, 1), date(2025, 6, 15), date(2025, 6, 29)):
        got = registry.active_sources("c-a", day, mode=VALID)
        assert [(s.url, s.valid_to, s.retroactive) for s in got if s.url == W] == [
            (W, date(2025, 6, 30), True)
        ]
    assert [s.url for s in registry.active_sources("c-a", date(2025, 6, 30), mode=VALID)] == []


def test_known_period_status_unchanged_later_events_not_flagged(registry):
    # Später erfasstes broken ändert weder Status zum Stichtag noch Gültigkeit → ungekennzeichnet.
    registry.add(verified(U, "rss", recorded=at(2025, 1, 2)))
    registry.update_status("c-a", U, "broken", at=at(2025, 5, 1), note="404")
    got = registry.active_sources("c-a", date(2025, 3, 1), mode=VALID)
    assert [(s.status, s.retroactive, s.valid_to) for s in got] == [("verified", False, None)]
    # Stichtag vor der ersten Erfassung: neuester Status außer retired (E91) = broken,
    # gekennzeichnet; damit keine aktive Quelle.
    assert registry.active_sources("c-a", date(2025, 1, 1), mode=VALID) == ()
    cov = registry.coverage("c-a", date(2025, 1, 1), mode=VALID)
    assert (cov.status, cov.source_count, cov.retroactive_count) == (IrCoverageStatus.BROKEN, 1, 1)


def test_overlapping_known_periods_later_period_wins(registry):
    # Z1 verified, retire mit Ende 12-01 (erfasst 03-01); Z2 unverified ab 02-01 (erfasst 03-02).
    registry.add(verified(U, "rss", recorded=at(2025, 1, 2)))
    registry.retire("c-a", U, at=at(2025, 3, 1), note="z1", valid_to=date(2025, 12, 1))
    registry.add(src(U, "rss", recorded_at=at(2025, 3, 2), valid_from=date(2025, 2, 1)))
    for mode in (KNOWN, VALID):
        got = registry.active_sources("c-a", date(2025, 4, 1), mode=mode, include_unverified=True)
        assert [(s.status, s.retroactive, s.valid_from) for s in got] == [
            ("unverified", False, date(2025, 2, 1))
        ]
        # Vor Erfassung von Z2 gilt Z1.
        got = registry.active_sources("c-a", date(2025, 3, 1), mode=KNOWN, include_unverified=True)
        assert [(s.status, s.valid_to) for s in got] == [("verified", date(2025, 12, 1))]


def test_flagged_choice_prefers_known_period_then_later(registry):
    # Zwei erst nachträglich erfasste Zeiträume, Stichtag 06-01: der spätere (Z2) gewinnt.
    registry.add(src(U, "rss", recorded_at=at(2025, 7, 1)))  # Z1 unverified ab 01-01
    registry.retire("c-a", U, at=at(2025, 7, 2), note="z1", valid_to=date(2025, 12, 1))
    registry.add(verified(U, "rss", recorded=at(2025, 7, 3), valid_from=date(2025, 3, 1)))  # Z2
    got = registry.active_sources("c-a", date(2025, 6, 1), mode=VALID, include_unverified=True)
    assert [(s.status, s.valid_from, s.retroactive) for s in got] == [
        ("verified", date(2025, 3, 1), True)
    ]
    # Am Stichtag bekannter Zeitraum (Z1, Ende erst später erfasst) vor nachträglich erfasstem Z2.
    registry.add(verified(W, "sitemap", recorded=at(2025, 1, 2)))  # Z1
    registry.retire("c-a", W, at=at(2025, 6, 10), note="z1", valid_to=date(2025, 12, 1))
    registry.add(src(W, "sitemap", recorded_at=at(2025, 6, 20), valid_from=date(2025, 5, 1)))
    got = registry.active_sources("c-a", date(2025, 6, 1), mode=VALID, include_unverified=True)
    assert [(s.status, s.valid_to, s.retroactive) for s in got if s.url == W] == [
        ("verified", date(2025, 12, 1), True)
    ]
