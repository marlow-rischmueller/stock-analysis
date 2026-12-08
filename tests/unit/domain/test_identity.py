"""M2.14a Identitätsmodell: synthetische Fälle mit Handerwartungen.

Angelehnt an eine Holding-Umstrukturierung (neue CIK ohne Historie ab Stichtag);
keine echte Firma, keine firmenspezifische Regel.
"""

from datetime import date

import pytest
from pydantic import ValidationError

from research.domain import (
    CONTRACT_VERSION,
    CompanyLink,
    HistoryContinuity,
    HistorySegment,
    IssuerCikLink,
    TickerAssignment,
    cik_at,
    history_segments,
    issuer_for_cik,
    security_for_ticker,
    ticker_at,
    validate_issuer_cik_links,
)

CUTOVER = date(2025, 6, 1)


def cik_link(**changes):
    return IssuerCikLink.model_validate(
        dict(
            issuer_id="issuer-1",
            cik="34088",
            valid_from=date(2000, 1, 1),
            valid_to=CUTOVER,
            origin="official_filing",
            evidence="8-K12B 0000034088-25-000010",
        )
        | changes
    )


OLD = cik_link()
NEW = cik_link(cik="2115436", valid_from=CUTOVER, valid_to=None, evidence="8-K12B new registrant")


def continuity(**changes):
    return HistoryContinuity.model_validate(
        dict(
            from_issuer_id="issuer-1",
            from_cik="34088",
            to_issuer_id="issuer-1",
            to_cik="2115436",
            comparable=True,
            same_reporting_entity=True,
            no_structural_break=True,
            reason="Holding-Umstrukturierung ohne Änderung des Konsolidierungskreises",
            evidence="8-K12B Item 8.01: Nachfolgeemittent, identischer Konzernabschluss",
        )
        | changes
    )


def test_contract_version_is_minor_bump():
    assert CONTRACT_VERSION == "1.2.0"


def test_cik_link_normalizes_and_requires_positive_interval_and_evidence():
    assert OLD.cik == "0000034088"
    assert NEW.cik == "0002115436"
    with pytest.raises(ValidationError):
        cik_link(valid_to=date(2000, 1, 1))
    with pytest.raises(ValidationError):
        cik_link(valid_to=date(1999, 12, 31))
    with pytest.raises(ValidationError):
        cik_link(origin="manual_confirmed", evidence="")
    with pytest.raises(ValidationError):
        cik_link(origin="manual_confirmed", evidence="   ")
    with pytest.raises(ValidationError):
        IssuerCikLink(issuer_id="issuer-1", cik="1", valid_from=CUTOVER, origin="manual_confirmed")
    with pytest.raises(ValidationError):
        cik_link(origin="guessed")
    assert cik_link(origin="manual_confirmed", evidence="Nutzerbestätigung 07.12.2026")


def test_cik_at_before_on_and_after_cutover():
    links = [NEW, OLD]
    assert cik_at(links, "issuer-1", date(2025, 5, 31)) == "0000034088"
    assert cik_at(links, "issuer-1", CUTOVER) == "0002115436"
    assert cik_at(links, "issuer-1", date(2026, 1, 1)) == "0002115436"
    assert cik_at(links, "issuer-1", date(1999, 12, 31)) is None
    assert cik_at(links, "unknown", CUTOVER) is None


def test_issuer_for_cik_is_time_bounded():
    links = [OLD, NEW]
    assert issuer_for_cik(links, "34088", date(2025, 5, 31)) == "issuer-1"
    assert issuer_for_cik(links, "0000034088", CUTOVER) is None
    assert issuer_for_cik(links, 2115436, CUTOVER) == "issuer-1"
    assert issuer_for_cik(links, "2115436", date(2025, 5, 31)) is None


def test_overlap_per_issuer_rejected():
    with pytest.raises(ValueError, match="Überlapp"):
        validate_issuer_cik_links([OLD, NEW.model_copy(update={"valid_from": date(2025, 5, 31)})])
    with pytest.raises(ValueError, match="Überlapp"):
        validate_issuer_cik_links([OLD, OLD])
    with pytest.raises(ValueError, match="Überlapp"):
        cik_at([OLD, cik_link(cik="99", valid_to=None)], "issuer-1", CUTOVER)
    assert validate_issuer_cik_links([OLD, NEW]) is None


def test_same_cik_never_two_issuers_at_once():
    other = cik_link(issuer_id="issuer-2", valid_from=date(2024, 1, 1), valid_to=None)
    with pytest.raises(ValueError, match="CIK"):
        validate_issuer_cik_links([OLD, other])
    with pytest.raises(ValueError, match="CIK"):
        issuer_for_cik([OLD, other], "34088", date(2024, 6, 1))
    # Nacheinander (nach Ende) ist eine Weitergabe zulässig.
    later = cik_link(issuer_id="issuer-2", valid_from=CUTOVER, valid_to=None)
    assert validate_issuer_cik_links([OLD, later]) is None
    assert issuer_for_cik([OLD, later], "34088", CUTOVER) == "issuer-2"


def test_continuity_requires_evidence_and_criteria_for_comparable():
    assert continuity().from_cik == "0000034088"
    with pytest.raises(ValidationError):
        continuity(evidence=" ")
    with pytest.raises(ValidationError):
        continuity(reason="")
    with pytest.raises(ValidationError):
        continuity(same_reporting_entity=False)
    with pytest.raises(ValidationError):
        continuity(no_structural_break=False)
    with pytest.raises(ValidationError):
        continuity(comparable="yes")
    with pytest.raises(ValidationError):
        continuity(to_cik="34088")
    assert continuity(comparable=False, no_structural_break=False).comparable is False


def test_without_continuity_two_segments_with_visible_break():
    segments = history_segments("issuer-1", [NEW, OLD], [], [])
    assert segments == (
        HistorySegment(0, "issuer-1", "0000034088", date(2000, 1, 1), CUTOVER, "start", None, 0),
        HistorySegment(
            1,
            "issuer-1",
            "0002115436",
            CUTOVER,
            None,
            "no_continuity",
            "Keine Vergleichbarkeitsfeststellung",
            0,
        ),
    )


def test_comparable_continuity_joins_one_series():
    segments = history_segments("issuer-1", [OLD, NEW], [], [continuity()])
    assert [(s.series, s.cik, s.boundary) for s in segments] == [
        (0, "0000034088", "start"),
        (0, "0002115436", "continued"),
    ]
    assert segments[1].reason == continuity().evidence


def test_not_comparable_stays_separate_with_reason():
    record = continuity(comparable=False, no_structural_break=False, reason="Abspaltung Segment X")
    segments = history_segments("issuer-1", [OLD, NEW], [], [record])
    assert [(s.series, s.boundary, s.reason) for s in segments] == [
        (0, "start", None),
        (1, "not_comparable", "Abspaltung Segment X"),
    ]


def test_time_gap_stays_visible_even_when_comparable():
    later = NEW.model_copy(update={"valid_from": date(2025, 6, 11)})
    segments = history_segments("issuer-1", [OLD, later], [], [continuity()])
    assert [(s.series, s.gap_days) for s in segments] == [(0, 0), (0, 10)]


def test_predecessor_issuer_joined_only_via_company_link():
    pred = cik_link(issuer_id="pred", cik="111", valid_to=date(2010, 1, 1))
    succ = cik_link(issuer_id="succ", cik="222", valid_from=date(2010, 1, 1), valid_to=None)
    record = continuity(from_issuer_id="pred", from_cik="111", to_issuer_id="succ", to_cik="222")
    link = CompanyLink(
        predecessor_id="pred", successor_id="succ", reason="Umfirmierung", origin="official_filing"
    )
    joined = history_segments("succ", [pred, succ], [link], [record])
    assert [(s.series, s.issuer_id, s.boundary) for s in joined] == [
        (0, "pred", "start"),
        (0, "succ", "continued"),
    ]
    # Ohne CompanyLink gehört der Vorgänger nicht zur Historie.
    assert [s.issuer_id for s in history_segments("succ", [pred, succ], [], [record])] == ["succ"]


def test_ambiguous_continuity_rejected():
    with pytest.raises(ValueError, match="mehrdeutig"):
        history_segments("issuer-1", [OLD, NEW], [], [continuity(), continuity(comparable=False)])


def ticker(**changes):
    return TickerAssignment.model_validate(
        dict(
            security_id="sec-1",
            ticker="OLDT",
            exchange="XNYS",
            valid_from=date(2010, 1, 1),
            valid_to=date(2022, 6, 9),
        )
        | changes
    )


def test_ticker_change_and_reuse_by_other_security():
    first = ticker()
    renamed = ticker(ticker="NEWT", valid_from=date(2022, 6, 9), valid_to=None)
    reused = ticker(security_id="sec-9", valid_from=date(2023, 1, 1), valid_to=None)
    items = [reused, renamed, first]
    assert [a.ticker for a in ticker_at(items, "sec-1", date(2022, 6, 8))] == ["OLDT"]
    assert [a.ticker for a in ticker_at(items, "sec-1", date(2022, 6, 9))] == ["NEWT"]
    assert ticker_at(items, "sec-1", date(2009, 12, 31)) == ()
    assert security_for_ticker(items, "OLDT", "XNYS", date(2020, 1, 1)) == "sec-1"
    assert security_for_ticker(items, "OLDT", "XNYS", date(2022, 12, 31)) is None
    assert security_for_ticker(items, "OLDT", "XNYS", date(2023, 1, 1)) == "sec-9"
    assert security_for_ticker(items, "OLDT", "XNAS", date(2020, 1, 1)) is None
    with pytest.raises(ValueError, match="Überlapp"):
        security_for_ticker(
            [first, ticker(security_id="sec-9", valid_from=date(2022, 1, 1))],
            "OLDT",
            "XNYS",
            date(2022, 3, 1),
        )


def test_two_share_classes_remain_separate_securities():
    class_a = ticker(security_id="cls-a", ticker="ABC.A", valid_to=None)
    class_b = ticker(security_id="cls-b", ticker="ABC.B", valid_to=None)
    items = [class_a, class_b]
    day = date(2024, 1, 1)
    assert ticker_at(items, "cls-a", day) == (class_a,)
    assert ticker_at(items, "cls-b", day) == (class_b,)
    assert security_for_ticker(items, "ABC.A", "XNYS", day) == "cls-a"
    assert security_for_ticker(items, "ABC.B", "XNYS", day) == "cls-b"


def test_ticker_at_multiple_listings_sorted():
    primary = ticker(valid_to=None)
    second = ticker(exchange="XETR", valid_to=None)
    assert ticker_at([primary, second], "sec-1", date(2024, 1, 1)) == (second, primary)


def company_link(predecessor_id, successor_id, reason="Übergang"):
    return CompanyLink(
        predecessor_id=predecessor_id,
        successor_id=successor_id,
        reason=reason,
        origin="official_filing",
    )


def test_continuing_predecessor_is_separate_series_not_error():
    # M2.14b1: ersetzt den M2.14a-Test, der hier den Abbruch erwartete (E63: getrennte Reihen).
    pred = cik_link(issuer_id="pred", cik="111", valid_to=None)
    succ = cik_link(issuer_id="succ", cik="222", valid_from=date(2010, 1, 1), valid_to=None)
    segments = history_segments("succ", [pred, succ], [company_link("pred", "succ")], [])
    assert [(s.series, s.issuer_id, s.boundary, s.gap_days) for s in segments] == [
        (0, "pred", "start", 0),
        (1, "succ", "spin_off", 0),
    ]


MERGER_DAY = date(2020, 1, 1)
A = cik_link(issuer_id="a", cik="111", valid_to=MERGER_DAY)
B = cik_link(issuer_id="b", cik="222", valid_from=date(2005, 1, 1), valid_to=MERGER_DAY)
C = cik_link(issuer_id="c", cik="333", valid_from=MERGER_DAY, valid_to=None)
MERGER_LINKS = [company_link("a", "c", "Fusion"), company_link("b", "c", "Fusion")]


def test_merger_two_predecessors_three_separate_series():
    segments = history_segments("c", [C, B, A], MERGER_LINKS, [])
    assert segments == (
        HistorySegment(0, "a", "0000000111", date(2000, 1, 1), MERGER_DAY, "start", None, 0),
        HistorySegment(1, "b", "0000000222", date(2005, 1, 1), MERGER_DAY, "start", None, 0),
        HistorySegment(
            2,
            "c",
            "0000000333",
            MERGER_DAY,
            None,
            "merger",
            "Fusion: mehrere Vorgängerabschnitte, nicht vergleichbar",
            0,
        ),
    )


def test_merger_stays_separate_even_with_comparable_record():
    record = continuity(from_issuer_id="a", from_cik="111", to_issuer_id="c", to_cik="333")
    segments = history_segments("c", [A, B, C], MERGER_LINKS, [record])
    assert [(s.series, s.issuer_id, s.boundary) for s in segments] == [
        (0, "a", "start"),
        (1, "b", "start"),
        (2, "c", "merger"),
    ]


def test_spin_off_separate_and_parent_history_unchanged():
    parent = cik_link(issuer_id="p", cik="111", valid_to=None)
    child = cik_link(issuer_id="s", cik="222", valid_from=MERGER_DAY, valid_to=None)
    links = [company_link("p", "s", "Abspaltung")]
    record = continuity(from_issuer_id="p", from_cik="111", to_issuer_id="s", to_cik="222")
    segments = history_segments("s", [parent, child], links, [record])
    assert segments == (
        HistorySegment(0, "p", "0000000111", date(2000, 1, 1), None, "start", None, 0),
        HistorySegment(
            1,
            "s",
            "0000000222",
            MERGER_DAY,
            None,
            "spin_off",
            "Abspaltung: Vorgänger besteht fort, nicht vergleichbar",
            0,
        ),
    )
    assert history_segments("p", [parent, child], links, [record]) == (
        HistorySegment(0, "p", "0000000111", date(2000, 1, 1), None, "start", None, 0),
    )


def test_single_ended_predecessor_with_comparable_still_one_series_with_gap():
    pred = cik_link(issuer_id="pred", cik="111", valid_to=date(2010, 1, 1))
    succ = cik_link(issuer_id="succ", cik="222", valid_from=date(2010, 1, 31), valid_to=None)
    record = continuity(from_issuer_id="pred", from_cik="111", to_issuer_id="succ", to_cik="222")
    segments = history_segments("succ", [succ, pred], [company_link("pred", "succ")], [record])
    assert [(s.series, s.issuer_id, s.boundary, s.gap_days) for s in segments] == [
        (0, "pred", "start", 0),
        (0, "succ", "continued", 30),
    ]


def test_company_link_cycle_terminates():
    first = cik_link(issuer_id="x", cik="111", valid_to=date(2010, 1, 1))
    second = cik_link(issuer_id="y", cik="222", valid_from=date(2010, 1, 1), valid_to=None)
    links = [company_link("x", "y"), company_link("y", "x")]
    segments = history_segments("y", [first, second], links, [])
    # M2.14b2d (E84): y→x hat keinen Wirkort (kein y-Abschnitt vor Beginn von x) → x gesperrt.
    assert [(s.series, s.issuer_id, s.boundary) for s in segments] == [
        (0, "x", "inconsistent_event"),
        (1, "y", "no_continuity"),
    ]


def test_same_issuer_overlap_still_rejected_with_company_links():
    overlapping = cik_link(cik="999", valid_from=date(2010, 1, 1), valid_to=None)
    with pytest.raises(ValueError, match="Überlapp"):
        history_segments("issuer-1", [OLD, overlapping], [company_link("p", "issuer-1")], [])


def test_cross_issuer_continuity_needs_direct_company_link():
    first = cik_link(issuer_id="a", cik="111", valid_to=date(2010, 1, 1))
    last = cik_link(issuer_id="c", cik="333", valid_from=date(2010, 1, 1), valid_to=None)
    chain = [
        CompanyLink(predecessor_id="a", successor_id="b", reason="x", origin="official_filing"),
        CompanyLink(predecessor_id="b", successor_id="c", reason="y", origin="official_filing"),
    ]
    record = continuity(from_issuer_id="a", from_cik="111", to_issuer_id="c", to_cik="333")
    segments = history_segments("c", [first, last], chain, [record])
    # M2.14b2d (E84): Vorgänger b ohne Abschnitte → Wirkort von b→c unbestimmbar, c gesperrt;
    # weiterhin keine Verbindung über den indirekten Vorgänger a.
    assert [(s.series, s.issuer_id, s.boundary, s.reason) for s in segments] == [
        (0, "a", "start", None),
        (
            1,
            "c",
            "inconsistent_event",
            "Strukturereignis widerspricht den Abschnittsdaten, nicht verbunden",
        ),
    ]
