"""M2.14b2d Positivregel E84 für ``history_segments`` (synthetisch).

Teil 1: Review-Gegenbeispiele M2.14b1/b2a/b2c mit Handerwartung.
Teil 2: unabhängiges Referenzorakel, direkt aus dem Regeltext geschrieben (kein Import
der Implementierung außer der geprüften Funktion), plus Invarianten; erschöpfend über
kleine Universen und als deterministische Stichprobe mit drei Emittenten.

Regel (E84, im Orakel umgesetzt):
- Abschnitte aus IssuerCikLinks des Emittenten und seiner transitiven Vorgänger.
- Kandidaten (A) aufeinanderfolgende Abschnitte desselben Emittenten, (B) je CompanyLink
  p→s mit Wirkort Y: mit Stichtag D der Abschnitt von s, der genau an D beginnt; ohne D
  der erste Abschnitt von s. X = letzter Abschnitt von p, der vor Y.von beginnt.
  Nicht eindeutig (s gesperrt): D trifft keinen Abschnittsbeginn, kein X (p ohne
  Abschnitte oder p beginnt erst ab Y.von), ohne D endet p nach Y.von (endlich), während
  s weitere Abschnitte hat (Wirkort zwischen Abschnitten von s nicht bestimmbar).
- Ausgehend von X: eigener nächster Abschnitt plus jeder Link mit diesem X außer
  kind=spin_off (auch nicht eindeutig platzierbare Links ohne Art zählen, E83).
- Verbinden nur, wenn alle Bedingungen gelten; sonst neue Reihe, Grund nachrangig.
"""

import random
from datetime import date, timedelta
from itertools import chain, combinations

import pytest

from research.domain import (
    CompanyLink,
    HistoryContinuity,
    IssuerCikLink,
    history_segments,
)

SEPARATING = ("merger", "spin_off", "split_up", "absorption")
CIKS = {"a": ("101", "102"), "b": ("201", "202"), "c": ("301", "302"), "x": ("901", "902")}


def sec(issuer, cik, start, end=None):
    return IssuerCikLink(
        issuer_id=issuer,
        cik=cik,
        valid_from=start,
        valid_to=end,
        origin="official_filing",
        evidence=f"Beleg {issuer}/{cik}",
    )


def link(p, s, kind=None, on=None):
    return CompanyLink(
        predecessor_id=p,
        successor_id=s,
        reason="Übergang",
        origin="official_filing",
        kind=kind,
        effective_on=on,
    )


def rec(x, y, comparable=True):
    return HistoryContinuity(
        from_issuer_id=x.issuer_id,
        from_cik=x.cik,
        to_issuer_id=y.issuer_id,
        to_cik=y.cik,
        comparable=comparable,
        same_reporting_entity=comparable,
        no_structural_break=comparable,
        reason="vergleichbar" if comparable else "Bruch laut Beleg",
        evidence=f"Beleg {x.cik}->{y.cik}",
    )


def view(segments):
    """(Emittent, CIK-Ende, Reihe, Grenze) je Abschnitt."""
    return [(s.issuer_id, s.cik[-3:], s.series, s.boundary) for s in segments]


D = date
EVENT = D(2026, 7, 1)

# --- Teil 1: Review-Gegenbeispiele mit Handerwartung --------------------------------

# b2c-Review-2 N1: Stichtag in der Lücke/am Vortag/nach Ende → b gesperrt.
B1 = sec("b", "201", D(2000, 1, 1), D(2010, 1, 1))
B2 = sec("b", "202", D(2010, 1, 2))
A_N1 = sec("a", "101", D(2005, 1, 1), D(2009, 12, 31))
N1_EXPECTED = [
    ("b", "201", 0, "inconsistent_event"),
    ("a", "101", 1, "start"),
    ("b", "202", 2, "inconsistent_event"),
]


@pytest.mark.parametrize("kind", [None, "merger", "absorption", "reorganization", "other"])
@pytest.mark.parametrize("on", [D(2010, 1, 1), D(2009, 12, 31), D(2030, 1, 1), D(1990, 1, 1)])
def test_n1_effective_on_not_at_section_start_blocks_successor(kind, on):
    segments = history_segments(
        "b", [B1, B2, A_N1], [link("a", "b", kind, on)], [rec(B1, B2), rec(A_N1, B2)]
    )
    assert view(segments) == N1_EXPECTED


@pytest.mark.parametrize(
    ("kind", "boundary"),
    [
        (None, "ambiguous_continuation"),
        ("merger", "merger"),
        ("reorganization", "ambiguous_continuation"),
    ],
)
def test_n1_effective_on_at_cik_change_never_continues_own_section(kind, boundary):
    # Stichtag = Beginn b/202: zwei eingehende Kandidaten (b/201 und a) → getrennt.
    segments = history_segments(
        "b", [B1, B2, A_N1], [link("a", "b", kind, D(2010, 1, 2))], [rec(B1, B2), rec(A_N1, B2)]
    )
    assert view(segments)[2] == ("b", "202", 2, boundary)


@pytest.mark.parametrize("kind", [None, "reorganization"])
def test_n2_successor_existed_before_predecessor_blocks(kind):
    # b2c-Review-2 N2: a beginnt erst nach b/21; Link ohne Stichtag nicht zuordenbar.
    b21 = sec("b", "201", D(2000, 1, 1), D(2010, 1, 1))
    b22 = sec("b", "202", D(2010, 1, 1))
    a = sec("a", "101", D(2005, 1, 1), D(2010, 1, 1))
    segments = history_segments(
        "b", [b21, b22, a], [link("a", "b", kind)], [rec(a, b22), rec(b21, b22)]
    )
    assert view(segments) == [
        ("b", "201", 0, "inconsistent_event"),
        ("a", "101", 1, "start"),
        ("b", "202", 2, "inconsistent_event"),
    ]


def test_absorption_without_date_into_successor_with_later_cik_change_blocks():
    # Vorgänger endet (endlich) nach Beginn von s, s hat mehrere Abschnitte → gesperrt.
    b1 = sec("b", "201", D(2000, 1, 1), EVENT)
    b2 = sec("b", "202", EVENT)
    a = sec("a", "101", D(1995, 1, 1), EVENT)
    segments = history_segments("b", [a, b1, b2], [link("a", "b", "absorption")], [rec(b1, b2)])
    assert view(segments) == [
        ("a", "101", 0, "start"),
        ("b", "201", 1, "inconsistent_event"),
        ("b", "202", 2, "inconsistent_event"),
    ]


def test_xom_same_issuer_cik_change_comparable_continues():
    old = sec("x", "901", D(2000, 1, 1), EVENT)
    new = sec("x", "902", EVENT)
    segments = history_segments("x", [new, old], [], [rec(old, new)])
    assert view(segments) == [("x", "901", 0, "start"), ("x", "902", 0, "continued")]
    assert segments[1].reason == "Beleg 0000000901->0000000902"
    assert segments[1].gap_days == 0


@pytest.mark.parametrize("on", [None, EVENT])
def test_redomicile_reorganization_new_issuer_comparable_continues(on):
    a = sec("a", "101", D(2000, 1, 1), EVENT)
    b = sec("b", "201", EVENT)
    links = [link("a", "b", "reorganization", on)]
    assert view(history_segments("b", [a, b], links, [rec(a, b)])) == [
        ("a", "101", 0, "start"),
        ("b", "201", 0, "continued"),
    ]
    assert view(history_segments("a", [a, b], links, [rec(a, b)])) == [("a", "101", 0, "start")]


def test_earlier_explicit_spin_off_does_not_block_later_reorganization():
    a = sec("a", "101", D(2000, 1, 1), EVENT)
    s = sec("c", "301", D(2010, 1, 1))
    b = sec("b", "201", EVENT)
    links = [link("a", "c", "spin_off"), link("a", "b")]
    assert view(history_segments("b", [a, s, b], links, [rec(a, b)])) == [
        ("a", "101", 0, "start"),
        ("b", "201", 0, "continued"),
    ]
    spun = history_segments("c", [a, s, b], links, [rec(a, s)])
    assert view(spun) == [("a", "101", 0, "start"), ("c", "301", 1, "spin_off")]
    assert spun[1].reason == "Abspaltung laut CompanyLink, nicht vergleichbar"


def test_earlier_spin_off_without_kind_conservative_split_up():
    a = sec("a", "101", D(2000, 1, 1), EVENT)
    s = sec("c", "301", D(2010, 1, 1))
    b = sec("b", "201", EVENT)
    links = [link("a", "c"), link("a", "b")]
    assert view(history_segments("b", [a, s, b], links, [rec(a, b)])) == [
        ("a", "101", 0, "start"),
        ("b", "201", 1, "split_up"),
    ]


def test_form_10_heir_before_end_without_kind_split_up():
    # b2a-Review-2 N1: Erbe s beginnt vor Vorgängerende (Form 10), c folgt am Stichtag.
    a = sec("a", "101", D(2000, 1, 1), EVENT)
    s = sec("b", "201", EVENT - timedelta(days=1))
    c = sec("c", "301", EVENT)
    links = [link("a", "b"), link("a", "c")]
    assert view(history_segments("c", [a, s, c], links, [rec(a, c)])) == [
        ("a", "101", 0, "start"),
        ("c", "301", 1, "split_up"),
    ]


def test_form_10_heir_with_cik_change_still_counts_for_split_up():
    # Wie oben, s hat zwei Abschnitte (nicht eindeutig) – der Link zählt trotzdem.
    a = sec("a", "101", D(2000, 1, 1), EVENT)
    s1 = sec("b", "201", EVENT - timedelta(days=1), D(2027, 1, 1))
    s2 = sec("b", "202", D(2027, 1, 1))
    c = sec("c", "301", EVENT)
    links = [link("a", "b"), link("a", "c")]
    assert view(history_segments("c", [a, s1, s2, c], links, [rec(a, c)])) == [
        ("a", "101", 0, "start"),
        ("c", "301", 1, "split_up"),
    ]


@pytest.mark.parametrize("on", [None, EVENT])
def test_no_branching_cik_change_and_company_link(on):
    # b2a-Review-2 N2 / b2c-Review-1 B1: a besteht unter 112 fort, c nie Fortsetzung.
    a1 = sec("a", "101", D(2000, 1, 1), EVENT)
    a2 = sec("a", "102", EVENT)
    c = sec("c", "301", EVENT)
    records = [rec(a1, a2), rec(a1, c)]
    assert view(history_segments("c", [a1, a2, c], [link("a", "c", None, on)], records)) == [
        ("a", "101", 0, "start"),
        ("a", "102", 1, "ambiguous_continuation"),
        ("c", "301", 2, "spin_off"),
    ]


def test_predecessor_reappears_later_under_new_cik_is_spin_off():
    a1 = sec("a", "101", D(2000, 1, 1), EVENT)
    a3 = sec("a", "102", D(2027, 1, 1))
    c = sec("c", "301", EVENT)
    assert view(history_segments("c", [a1, a3, c], [link("a", "c")], [rec(a1, c)])) == [
        ("a", "101", 0, "start"),
        ("c", "301", 1, "spin_off"),
        ("a", "102", 2, "ambiguous_continuation"),
    ]


def test_predecessor_without_sections_blocks_successor():
    # b2c-Review-1 B2: x ohne Abschnitte → Wirkort unbestimmbar.
    a = sec("a", "101", D(2000, 1, 1), D(2010, 1, 1))
    b = sec("b", "201", D(2010, 1, 1))
    segments = history_segments("b", [a, b], [link("a", "b"), link("x", "b")], [rec(a, b)])
    assert view(segments) == [("a", "101", 0, "start"), ("b", "201", 1, "inconsistent_event")]


@pytest.mark.parametrize("kind", ["merger", "absorption"])
def test_explicit_kind_at_own_cik_change_blocks_continuation(kind):
    # b2c-Review-1 B3: Fusion/Aufnahme am CIK-Wechsel von b.
    b1 = sec("b", "201", D(2000, 1, 1), EVENT)
    b2 = sec("b", "202", EVENT)
    a = sec("a", "101", D(2005, 1, 1), EVENT)
    segments = history_segments("b", [a, b1, b2], [link("a", "b", kind, EVENT)], [rec(b1, b2)])
    assert view(segments) == [
        ("b", "201", 0, "start"),
        ("a", "101", 1, "start"),
        ("b", "202", 2, kind),
    ]


@pytest.mark.parametrize("kind", SEPARATING)
def test_separating_kind_never_joins_even_if_comparable(kind):
    a = sec("a", "101", D(2000, 1, 1), EVENT)
    b = sec("b", "201", EVENT)
    segments = history_segments("b", [a, b], [link("a", "b", kind)], [rec(a, b)])
    assert view(segments) == [("a", "101", 0, "start"), ("b", "201", 1, kind)]


def test_two_link_predecessors_merger_with_gap():
    a = sec("a", "101", D(2000, 1, 1), D(2020, 1, 1))
    c = sec("c", "301", D(2005, 1, 1), D(2019, 12, 1))
    b = sec("b", "201", D(2020, 1, 11))
    segments = history_segments("b", [a, b, c], [link("a", "b"), link("c", "b")], [rec(a, b)])
    assert view(segments) == [
        ("a", "101", 0, "start"),
        ("c", "301", 1, "start"),
        ("b", "201", 2, "merger"),
    ]
    assert segments[2].gap_days == 10


def test_two_reorganization_successors_ambiguous_or_split():
    a = sec("a", "101", D(2000, 1, 1), EVENT)
    b = sec("b", "201", EVENT)
    c = sec("c", "301", EVENT)
    links = [link("a", "b", "reorganization"), link("a", "c", "reorganization")]
    assert view(history_segments("b", [a, b, c], links, [rec(a, b), rec(a, c)]))[1] == (
        "b",
        "201",
        1,
        "split_up",
    )


def test_not_comparable_and_no_entry_reasons():
    a = sec("a", "101", D(2000, 1, 1), EVENT)
    b = sec("b", "201", EVENT)
    links = [link("a", "b")]
    missing = history_segments("b", [a, b], links, [])
    assert view(missing)[1] == ("b", "201", 1, "no_continuity")
    broken = history_segments("b", [a, b], links, [rec(a, b, comparable=False)])
    assert view(broken)[1] == ("b", "201", 1, "not_comparable")
    assert broken[1].reason == "Bruch laut Beleg"


def test_duplicate_identical_links_counted_once_conflicting_rejected():
    a = sec("a", "101", D(2000, 1, 1), EVENT)
    b = sec("b", "201", EVENT)
    twice = [link("a", "b"), link("a", "b")]
    assert view(history_segments("b", [a, b], twice, [rec(a, b)]))[1][3] == "continued"
    with pytest.raises(ValueError, match="widersprüchlich"):
        history_segments("b", [a, b], [link("a", "b"), link("a", "b", "merger")], [rec(a, b)])


# --- Teil 2: Referenzorakel (unabhängig aus dem Regeltext) ---------------------------


def _key(section):
    return (section.issuer_id, section.cik, section.valid_from)


def _ends_by(section, day):
    """Abschnitt beendet und endet spätestens an ``day``."""
    return section.valid_to is not None and section.valid_to <= day


def oracle(issuer_id, cik_links, company_links, continuity):
    """Erwartung je Abschnitt: (Schlüssel, Grenze, Schlüssel des verbundenen Vorgängers)."""
    links = list({(lk.predecessor_id, lk.successor_id): lk for lk in company_links}.values())
    family = {issuer_id}
    while True:
        more = {lk.predecessor_id for lk in links if lk.successor_id in family} - family
        if not more:
            break
        family |= more

    def parts(issuer):
        return sorted((s for s in cik_links if s.issuer_id == issuer), key=lambda s: s.valid_from)

    table = {
        (r.from_issuer_id, r.from_cik, r.to_issuer_id, r.to_cik): r.comparable for r in continuity
    }
    candidates = []  # (X, Y, link | None)
    outgoing_links = []  # (X, link) – ausgehende Link-Kandidaten ohne spin_off
    locked = set()
    for issuer in family:
        own = parts(issuer)
        candidates += [(own[i], own[i + 1], None) for i in range(len(own) - 1)]
    for lk in links:
        if lk.predecessor_id not in family:
            continue
        p_parts, s_parts = parts(lk.predecessor_id), parts(lk.successor_id)
        if lk.effective_on is not None:
            y_list = [s for s in s_parts if s.valid_from == lk.effective_on]
            target = y_list[0] if y_list else None
            reference = lk.effective_on
        else:
            target = s_parts[0] if s_parts else None
            reference = target.valid_from if target else None
        before = [s for s in p_parts if reference is not None and s.valid_from < reference]
        source = before[-1] if before else None
        clear = target is not None and source is not None
        if clear and lk.effective_on is None:
            last = p_parts[-1]
            ends_after = last.valid_to is not None and last.valid_to > target.valid_from
            if ends_after and len(s_parts) > 1:
                clear = False
        if not clear:
            locked.add(lk.successor_id)
        if source is not None and lk.kind != "spin_off":
            outgoing_links.append((source, lk))
        if clear:
            candidates.append((source, target, lk))

    def outgoing(x):
        """Ausgehende Kandidaten von X als Liste der Links (None = eigener Wechsel)."""
        own = [None for c in candidates if c[2] is None and c[0] == x]
        return own + [o[1] for o in outgoing_links if o[0] == x]

    def persists(issuer, day):
        return any(s.valid_to is None or s.valid_to > day for s in parts(issuer))

    sections = sorted(
        (s for s in cik_links if s.issuer_id in family),
        key=lambda s: (s.valid_from, s.issuer_id, s.cik),
    )
    expected = []
    for y in sections:
        incoming = [c for c in candidates if c[1] == y]
        via_links = sorted(
            (c for c in incoming if c[2] is not None), key=lambda c: c[2].predecessor_id
        )
        explicit = [c[2].kind for c in via_links if c[2].kind in SEPARATING]
        if not incoming:
            boundary = "inconsistent_event" if y.issuer_id in locked else "start"
        elif explicit:
            boundary = explicit[0]
        elif len(via_links) > 1:
            boundary = "merger"
        elif any(sum(o is not None for o in outgoing(c[0])) > 1 for c in incoming):
            boundary = "split_up"
        elif any(persists(c[2].predecessor_id, y.valid_from) for c in via_links):
            boundary = "spin_off"
        elif len(incoming) > 1 or len(outgoing(incoming[0][0])) > 1:
            boundary = "ambiguous_continuation"
        elif y.issuer_id in locked:
            boundary = "inconsistent_event"
        else:
            x = incoming[0][0]
            assert _ends_by(x, y.valid_from)
            verdict = table.get((x.issuer_id, x.cik, y.issuer_id, y.cik))
            boundary = {None: "no_continuity", False: "not_comparable", True: "continued"}[verdict]
        joined = _key(incoming[0][0]) if boundary == "continued" else None
        expected.append((_key(y), boundary, joined))
    return expected


def actual(segments):
    last_in_series = {}
    result = []
    for s in segments:
        key = (s.issuer_id, s.cik, s.valid_from)
        joined = last_in_series.get(s.series) if s.boundary == "continued" else None
        result.append((key, s.boundary, joined))
        last_in_series[s.series] = key
    return result


def check_invariants(issuer_id, cik_links, company_links, continuity, segments):
    by_key = {_key(s): s for s in cik_links}
    table = {
        (r.from_issuer_id, r.from_cik, r.to_issuer_id, r.to_cik): r.comparable for r in continuity
    }
    pairs = {(lk.predecessor_id, lk.successor_id) for lk in company_links}
    seen_series = set()
    members = {}
    for seg in segments:
        members.setdefault(seg.series, []).append(seg)
        if seg.boundary == "continued":
            assert seg.series in seen_series
        else:
            assert seg.series not in seen_series  # jede Trennung beginnt eine neue Reihe
        seen_series.add(seg.series)
    joined = []
    for group in members.values():
        for x, y in zip(group, group[1:], strict=False):
            # Keine Verzweigung: Reihe ist eine zeitlich disjunkte Kette.
            assert x.valid_to is not None and x.valid_to <= y.valid_from
            assert y.boundary == "continued"
            assert table.get((x.issuer_id, x.cik, y.issuer_id, y.cik)) is True
            if x.issuer_id != y.issuer_id:
                assert (x.issuer_id, y.issuer_id) in pairs
                # Vorgänger besteht nicht fort.
                assert not any(
                    s.issuer_id == x.issuer_id and (s.valid_to is None or s.valid_to > y.valid_from)
                    for s in cik_links
                )
            joined.append((by_key[_key(x)], by_key[_key(y)]))
    continued_issuers = {y.issuer_id for _, y in joined}
    for lk in company_links:
        p_parts = [s for s in cik_links if s.issuer_id == lk.predecessor_id]
        s_parts = sorted(
            (s for s in cik_links if s.issuer_id == lk.successor_id), key=lambda s: s.valid_from
        )
        if lk.kind in SEPARATING:
            assert not any(
                x.issuer_id == lk.predecessor_id and y.issuer_id == lk.successor_id
                for x, y in joined
            )
            if lk.effective_on is not None:
                assert not any(
                    y.issuer_id == lk.successor_id and y.valid_from == lk.effective_on
                    for _, y in joined
                )
        undeterminable = (
            not p_parts
            or (
                lk.effective_on is not None
                and all(s.valid_from != lk.effective_on for s in s_parts)
            )
            or (
                lk.effective_on is None
                and s_parts
                and all(s.valid_from >= s_parts[0].valid_from for s in p_parts)
            )
        )
        if undeterminable and lk.predecessor_id != lk.successor_id:
            relevant = lk.successor_id in {s.issuer_id for s in segments}
            assert not (relevant and lk.successor_id in continued_issuers)


def run_case(issuer_id, cik_links, company_links, continuity):
    segments = history_segments(issuer_id, cik_links, company_links, continuity)
    assert actual(segments) == oracle(issuer_id, cik_links, company_links, continuity)
    check_invariants(issuer_id, cik_links, company_links, continuity, segments)
    return segments


GRID = (D(2000, 1, 1), D(2010, 1, 1), D(2010, 7, 1))
EFFECTIVE = (None, *GRID, D(2010, 4, 1), D(2009, 12, 31), D(2010, 6, 30))


def layouts(issuer):
    """0–2 Abschnitte aus dem Raster, mit Lücken und offenem Ende."""
    first, second = CIKS[issuer]
    ends = (*GRID, None)
    result = [[]]
    for start in GRID:
        for end in ends:
            if end is not None and end <= start:
                continue
            result.append([sec(issuer, first, start, end)])
            if end is None:
                continue
            for start2 in GRID:
                if start2 < end:
                    continue
                for end2 in ends:
                    if end2 is None or end2 > start2:
                        result.append(
                            [sec(issuer, first, start, end), sec(issuer, second, start2, end2)]
                        )
    return result


def record_subsets(sections):
    pairs = [(x, y) for x in sections for y in sections if x.valid_from < y.valid_from]
    for size in range(len(pairs) + 1):
        for chosen in combinations(pairs, size):
            yield [rec(x, y) for x, y in chosen]


def test_layouts_cover_gaps_open_ends_and_two_sections():
    a = layouts("a")
    assert [] in a
    assert any(len(x) == 2 and x[0].valid_to < x[1].valid_from for x in a)
    assert any(len(x) == 2 and x[1].valid_to is None for x in a)
    assert any(len(x) == 1 and x[0].valid_to is None for x in a)


def test_exhaustive_two_issuers_against_oracle_and_invariants():
    link_options = [[]] + [
        [link("a", "b", kind, on)]
        for kind in (None, "reorganization", "merger")
        for on in EFFECTIVE
    ]
    count = 0
    for a_parts in layouts("a"):
        for b_parts in layouts("b"):
            sections = a_parts + b_parts
            for records in record_subsets(sections):
                for links in link_options:
                    for issuer in ("a", "b"):
                        run_case(issuer, sections, links, records)
                        count += 1
    assert count > 10_000


def test_random_three_issuers_against_oracle_and_invariants():
    rng = random.Random(20261208)
    kinds = (None, None, "reorganization", "other", "merger", "spin_off", "split_up", "absorption")
    issuers = ("a", "b", "c")
    for _ in range(4000):
        sections = list(chain.from_iterable(rng.choice(layouts(i)) for i in issuers))
        links = []
        for p in issuers:
            for s in issuers:
                if p != s and rng.random() < 0.45:
                    on = rng.choice(EFFECTIVE) if rng.random() < 0.5 else None
                    links.append(link(p, s, rng.choice(kinds), on))
        records = [
            rec(x, y, rng.random() < 0.7)
            for x in sections
            for y in sections
            if _key(x) != _key(y) and rng.random() < 0.5
        ]
        shuffled = sections[:]
        rng.shuffle(shuffled)
        for issuer in issuers:
            segments = run_case(issuer, sections, links, records)
            # Determinismus: Eingabereihenfolge ändert nichts.
            assert history_segments(issuer, shuffled, links[::-1], records[::-1]) == segments
