"""M2.14b2a: SEC-Nachfolge belegt ableiten und nur auf Bestätigung verknüpfen.

Handgeschriebene, gekürzte Fixtures nach dem Muster einer Holding-Umstrukturierung
(8-K12B, Rule 12g-3(a)); Erwartungswerte sind von Hand festgelegt.
"""

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pytest

from research.domain import CompanyLink, HistoryContinuity, IssuerCikLink, cik_at, history_segments
from research.providers.sec.succession import (
    ContinuityCriteria,
    DocumentEvidence,
    FormerName,
    confirm_succession,
    derive_succession_candidates,
    parse_succession_submissions,
)
from research.storage import DuckDBRepository, WriterService

FIXTURES = Path(__file__).parents[3] / "fixtures" / "sec" / "succession"
SUCC = "0002115436"
PRED = "0000034088"
OTHER = "0000099999"
AGENT_PREFIX = "0001193125"
EVENT = date(2026, 7, 1)
EXCERPT = "became the successor registrant of EMC’s common stock pursuant to Rule 12g-3(a)"
DOCUMENT_MARKER = "each EMC share was exchanged one-for-one."
STRUCTURE_EVENT_KINDS = ("merger", "spin_off", "split_up", "absorption", "reorganization", "other")
CONTINUITY_REASON = "Gleiche Berichtseinheit nach Sitzverlegung"
CONTINUITY_EVIDENCE = "Überleitung der konsolidierten Berichtskreise"
EXPECTED_EVENT = "Nachfolge 8-K12B 0001193125-26-291990 vom 2026-07-01"
EXPECTED_DOCUMENT_DIGEST_AND_QUOTE = (
    "SHA-256 8b544925935b3d697b2835221b207a2d134933dc18168ba8c1e5c8626e93bfce: "
    "„became the successor registrant of EMC’s common stock pursuant to Rule 12g-3(a)“"
)
EXPECTED_MANUAL_EVIDENCE = f"{EXPECTED_EVENT}; Manuell bestätigt: Nutzer prüfte 10-Q Note 1 manuell"
EXPECTED_EVIDENCE = (
    f"{EXPECTED_EVENT}; Manuell bestätigt: Manuell geprüft; "
    "ungeprüftes Zitat (Sichtbarkeit ungeprüft), Accession 0002115436-26-000020, "
    f"{EXPECTED_DOCUMENT_DIGEST_AND_QUOTE}"
)
EXPECTED_PREDECESSOR_SUFFIX = (
    "; Beginn 2001-03-01 = frühester belegter Filing-Tag (8-K 0000034088-01-000002) "
    "in Vorgänger-submissions (belegte Untergrenze, kein tatsächlicher Beginn)"
)


def load(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def parsed(data, cik):
    return parse_succession_submissions(json.dumps(data).encode("utf-8"), cik)


def successor(data=None):
    return parsed(data or load("successor_submissions.json"), SUCC)


def predecessor():
    main = parsed(load("predecessor_submissions.json"), PRED)
    shard = parsed(load("predecessor_shard.json"), PRED)
    return [main, shard]


def add_row(data, accession, form, filing_date, report_date=""):
    recent = data["filings"]["recent"]
    recent["accessionNumber"].append(accession)
    recent["form"].append(form)
    recent["filingDate"].append(filing_date)
    recent["reportDate"].append(report_date)
    recent["acceptanceDateTime"].append("")
    recent["primaryDocument"].append("doc.htm")
    return data


def remove_form(data, form):
    recent = data["filings"]["recent"]
    keep = [i for i, value in enumerate(recent["form"]) if value != form]
    for key, values in recent.items():
        recent[key] = [values[i] for i in keep]
    return data


def document(**changes):
    values = dict(
        accession="0002115436-26-000020",
        excerpt=EXCERPT,
        document_text=(FIXTURES / "successor_10q_note1.htm").read_text(encoding="utf-8"),
    )
    return DocumentEvidence(**(values | changes))


@pytest.fixture
def writer(tmp_path):
    with WriterService(tmp_path / "research.duckdb") as writer:
        yield writer


@pytest.fixture
def repository(writer):
    return DuckDBRepository(writer)


# --- Ableitung ---------------------------------------------------------------


def test_xom_like_fixture_yields_exactly_one_candidate_with_both_signals():
    result = derive_succession_candidates(
        [successor()], known_ciks=[PRED, "320193", SUCC], predecessors=predecessor()
    )
    assert len(result.candidates) == 1
    candidate = result.candidates[0]
    assert candidate.successor_cik == SUCC
    assert candidate.form == "8-K12B"
    assert candidate.accession == "0001193125-26-291990"
    assert candidate.filing_date == EVENT
    assert candidate.filed_at == datetime(2026, 7, 1, 16, 36, 49, tzinfo=UTC)
    assert candidate.status == "proposed"
    assert candidate.predecessor_cik == PRED
    assert candidate.predecessor_options == (PRED,)
    assert {(s.kind, s.predecessor_cik) for s in candidate.signals} == {
        ("accession_prefix", PRED),
        ("periodic_reports_ended", PRED),
    }
    prefix = next(s for s in candidate.signals if s.kind == "accession_prefix")
    assert any("0000034088-26-000093" in item for item in prefix.evidence)
    ended = next(s for s in candidate.signals if s.kind == "periodic_reports_ended")
    assert any("0000034088-26-000093" in item for item in ended.evidence)
    # Filing-Agent (unbekannte CIK) erscheint nirgends als Vorgänger.
    assert AGENT_PREFIX not in candidate.predecessor_options
    assert all(s.predecessor_cik != AGENT_PREFIX for s in candidate.signals)
    assert result.name_history == ()


def test_signal_a_alone_from_known_cik_prefix():
    result = derive_succession_candidates([successor()], known_ciks=[PRED])
    (candidate,) = result.candidates
    assert candidate.predecessor_cik == PRED
    assert [s.kind for s in candidate.signals] == ["accession_prefix"]


def test_signal_b_alone_from_predecessor_submissions():
    result = derive_succession_candidates([successor()], predecessors=predecessor())
    (candidate,) = result.candidates
    assert candidate.predecessor_cik == PRED
    assert [s.kind for s in candidate.signals] == ["periodic_reports_ended"]


def test_agent_prefix_never_predecessor_even_if_unknown_ciks_dominate():
    result = derive_succession_candidates([successor()], known_ciks=["320193"])
    (candidate,) = result.candidates
    assert candidate.predecessor_cik is None
    assert candidate.predecessor_options == ()
    assert candidate.signals == ()


def test_without_known_cik_candidate_without_predecessor():
    (candidate,) = derive_succession_candidates([successor()]).candidates
    assert candidate.status == "proposed"
    assert candidate.predecessor_cik is None
    assert candidate.predecessor_options == ()
    assert candidate.signals == ()


def test_two_possible_predecessors_ambiguous_never_guess():
    data = add_row(
        load("successor_submissions.json"),
        "0000099999-26-000001",
        "8-K",
        "2026-07-02",
        "2026-07-02",
    )
    result = derive_succession_candidates([successor(data)], known_ciks=[PRED, OTHER])
    (candidate,) = result.candidates
    assert candidate.status == "ambiguous"
    assert candidate.predecessor_cik is None
    assert candidate.predecessor_options == (PRED, OTHER)


def test_known_prefix_before_event_is_no_signal():
    data = remove_form(load("successor_submissions.json"), "10-Q")
    data = add_row(data, "0000034088-26-000040", "10-Q", "2026-05-01", "2026-03-31")
    (candidate,) = derive_succession_candidates([successor(data)], known_ciks=[PRED]).candidates
    assert candidate.predecessor_cik is None


def test_no_8k12b_no_candidates():
    data = remove_form(load("successor_submissions.json"), "8-K12B")
    result = derive_succession_candidates(
        [successor(data)], known_ciks=[PRED], predecessors=predecessor()
    )
    assert result.candidates == ()


def test_8k12g3_recognized_and_amendment_attached_to_event():
    data = remove_form(load("successor_submissions.json"), "8-K12B")
    data = add_row(data, "0001193125-26-200001", "8-K12G3", "2026-07-01", "2026-07-01")
    data = add_row(data, "0001193125-26-200002", "8-K12G3/A", "2026-07-03", "2026-07-01")
    (candidate,) = derive_succession_candidates([successor(data)], known_ciks=[PRED]).candidates
    assert (candidate.form, candidate.accession) == ("8-K12G3", "0001193125-26-200001")
    assert candidate.amendments == ("0001193125-26-200002",)
    assert candidate.predecessor_cik == PRED


def test_former_names_are_name_history_only_never_link():
    data = remove_form(load("successor_submissions.json"), "8-K12B")
    data["formerNames"] = [
        {
            "name": "OLD NAME INC",
            "from": "2000-01-01T00:00:00.000Z",
            "to": "2020-05-01T00:00:00.000Z",
        }
    ]
    result = derive_succession_candidates([successor(data)], known_ciks=[PRED])
    assert result.candidates == ()
    assert result.name_history == (FormerName("OLD NAME INC", date(2000, 1, 1), date(2020, 5, 1)),)


def test_predecessor_with_report_period_after_event_has_no_signal_b():
    pred = load("predecessor_submissions.json")
    add_row(pred, "0000034088-26-000120", "10-Q", "2026-11-01", "2026-09-30")
    result = derive_succession_candidates([successor()], predecessors=[parsed(pred, PRED)])
    assert result.candidates[0].predecessor_cik is None


def test_period_tolerance_covers_52_53_week_period_end():
    pred = load("predecessor_submissions.json")
    add_row(pred, "0000034088-26-000100", "10-Q", "2026-08-10", "2026-07-05")
    within = derive_succession_candidates([successor()], predecessors=[parsed(pred, PRED)])
    assert within.candidates[0].predecessor_cik == PRED
    strict = derive_succession_candidates(
        [successor()], predecessors=[parsed(pred, PRED)], period_tolerance_days=0
    )
    assert strict.candidates[0].predecessor_cik is None


def test_two_ended_predecessors_via_signal_b_ambiguous():
    other = load("predecessor_submissions.json")
    other["cik"] = OTHER
    for key in ("accessionNumber",):
        other["filings"]["recent"][key] = [
            value.replace("0000034088", OTHER) for value in other["filings"]["recent"][key]
        ]
    other["filings"]["files"] = []
    result = derive_succession_candidates(
        [successor()], predecessors=[*predecessor(), parsed(other, OTHER)]
    )
    (candidate,) = result.candidates
    assert candidate.status == "ambiguous"
    assert candidate.predecessor_options == (PRED, OTHER)


# --- Bestätigung -------------------------------------------------------------


def candidate(**kwargs):
    return derive_succession_candidates(
        [successor()], known_ciks=[PRED], predecessors=predecessor(), **kwargs
    ).candidates[0]


def confirm(repository, *, succession_candidate=None, **changes):
    values = dict(
        kind="cik_change",
        issuer_id="xom",
        successor=[successor()],
        predecessors=predecessor(),
        document=document(),
        note="Manuell geprüft",
    )
    if succession_candidate is None:
        succession_candidate = candidate()
    return confirm_succession(succession_candidate, repository, **(values | changes))


def confirm_company(repository, **changes):
    values = dict(
        kind="successor_company",
        issuer_id="holdings",
        predecessor_issuer_id="emc",
        link_kind="reorganization",
    )
    return confirm(repository, **(values | changes))


@pytest.fixture(
    params=[
        pytest.param((confirm, "xom", "xom", None), id="cik_change"),
        *(
            pytest.param((confirm_company, "emc", "holdings", kind), id=f"successor_company_{kind}")
            for kind in STRUCTURE_EVENT_KINDS
        ),
    ]
)
def succession_path(request):
    return request.param


@pytest.fixture(params=[pytest.param(True, id="document"), pytest.param(False, id="no_document")])
def with_document(request):
    return request.param


@dataclass(frozen=True)
class FilingCase:
    inputs: dict[str, Any]
    filing_date: date
    predecessor_start: date
    evidence: str
    predecessor_suffix: str


@pytest.fixture(params=["original_filings", "alternate_filings"])
def filing_case(request, with_document):
    if request.param == "original_filings":
        return FilingCase(
            inputs={"document": document(), "note": "Manuell geprüft"}
            if with_document
            else {"document": None, "note": "Nutzer prüfte 10-Q Note 1 manuell"},
            filing_date=EVENT,
            predecessor_start=date(2001, 3, 1),
            evidence=EXPECTED_EVIDENCE if with_document else EXPECTED_MANUAL_EVIDENCE,
            predecessor_suffix=EXPECTED_PREDECESSOR_SUFFIX,
        )

    data = remove_form(remove_form(load("successor_submissions.json"), "8-K12B"), "10-Q")
    add_row(data, "0001193125-26-200001", "8-K12G3", "2026-06-30")
    add_row(data, "0002115436-26-000021", "10-Q", "2026-11-03", "2026-09-30")
    filings = [successor(data)]
    (alternate_candidate,) = derive_succession_candidates(filings).candidates
    evidence = (
        "Nachfolge 8-K12G3 0001193125-26-200001 vom 2026-06-30; "
        "Manuell bestätigt: Zweite Prüfung durch den Nutzer"
    )
    if with_document:
        evidence += (
            "; ungeprüftes Zitat (Sichtbarkeit ungeprüft), Accession 0002115436-26-000021, "
            f"{EXPECTED_DOCUMENT_DIGEST_AND_QUOTE}"
        )
    return FilingCase(
        inputs={
            "succession_candidate": alternate_candidate,
            "successor": filings,
            "predecessor_cik": PRED,
            "predecessors": [
                pred_submissions([("0000034088-02-000001", "10-K", "2002-03-15", "")])
            ],
            "document": document(accession="0002115436-26-000021") if with_document else None,
            "note": "Zweite Prüfung durch den Nutzer",
        },
        filing_date=date(2026, 6, 30),
        predecessor_start=date(2002, 3, 15),
        evidence=evidence,
        predecessor_suffix=(
            "; Beginn 2002-03-15 = frühester belegter Filing-Tag (10-K 0000034088-02-000001) "
            "in Vorgänger-submissions (belegte Untergrenze, kein tatsächlicher Beginn)"
        ),
    )


@pytest.fixture(params=["standard_cutover", "overridden_cutover"])
def confirmation_cutover(request, filing_case):
    if request.param == "standard_cutover":
        return filing_case.filing_date, {}, ""
    return (
        date(2026, 7, 2),
        {
            "effective_date": date(2026, 7, 2),
            "effective_date_reason": "Laut Umstrukturierungsbeschluss wirksam am 2. Juli",
        },
        "; Stichtag 2026-07-02: Laut Umstrukturierungsbeschluss wirksam am 2. Juli",
    )


@pytest.fixture(
    params=[pytest.param(False, id="no_continuity"), pytest.param(True, id="with_continuity")]
)
def with_continuity(request):
    return request.param


@pytest.fixture
def confirmation_inputs(filing_case, confirmation_cutover, succession_path, with_continuity):
    _, cutover_inputs, _ = confirmation_cutover
    _, _, _, link_kind = succession_path
    continuity = None
    if with_continuity:
        continuity = ContinuityCriteria(
            same_reporting_entity=True,
            no_structural_break=True,
            reason=CONTINUITY_REASON,
            evidence=CONTINUITY_EVIDENCE,
        )
    return filing_case.inputs | cutover_inputs | {"link_kind": link_kind, "continuity": continuity}


@pytest.fixture(params=["empty", "official_filing", "manual_confirmed", "repeat"])
def existing_predecessor(
    request, repository, succession_path, confirmation_inputs, confirmation_cutover
):
    confirm_path, predecessor_id, _, _ = succession_path
    cutover, _, _ = confirmation_cutover
    if request.param == "empty":
        return None
    if request.param == "repeat":
        confirm_path(repository, **confirmation_inputs)
        return None
    existing = IssuerCikLink(
        issuer_id=predecessor_id,
        cik=PRED,
        valid_from=date(1990, 1, 1),
        valid_to=cutover,
        origin=request.param,
        evidence=f"Bestandsbeleg vor der Nachfolgebestätigung ({request.param})",
    )
    repository.put(existing)
    return existing


def succession_rows(writer):
    with writer._cursor() as db:
        return (
            db.execute("SELECT * FROM issuer_cik_link ORDER BY seq").fetchall(),
            db.execute("SELECT * FROM company_link ORDER BY seq").fetchall(),
            db.execute("SELECT * FROM history_continuity ORDER BY seq").fetchall(),
        )


def test_confirmation_links_have_complete_manual_evidence(
    writer,
    repository,
    succession_path,
    confirmation_inputs,
    existing_predecessor,
    filing_case,
    confirmation_cutover,
    with_continuity,
):
    confirm_path, predecessor_id, successor_id, link_kind = succession_path
    doc = confirmation_inputs["document"]
    cutover, _, cutover_suffix = confirmation_cutover
    evidence = filing_case.evidence + cutover_suffix
    expected_predecessor = existing_predecessor or IssuerCikLink(
        issuer_id=predecessor_id,
        cik=PRED,
        valid_from=filing_case.predecessor_start,
        valid_to=cutover,
        origin="manual_confirmed",
        evidence=evidence + filing_case.predecessor_suffix,
    )
    expected_successor = IssuerCikLink(
        issuer_id=successor_id,
        cik=SUCC,
        valid_from=cutover,
        valid_to=None,
        origin="manual_confirmed",
        evidence=evidence,
    )
    expected_company_links = ()
    if link_kind is not None:
        expected_company_links = (
            CompanyLink(
                predecessor_id=predecessor_id,
                successor_id=successor_id,
                reason=evidence,
                origin="manual_confirmed",
                kind=link_kind,
                effective_on=cutover,
            ),
        )
    expected_continuity = ()
    if with_continuity:
        expected_continuity = (
            HistoryContinuity(
                from_issuer_id=predecessor_id,
                from_cik=PRED,
                to_issuer_id=successor_id,
                to_cik=SUCC,
                comparable=True,
                same_reporting_entity=True,
                no_structural_break=True,
                reason=CONTINUITY_REASON,
                evidence=CONTINUITY_EVIDENCE,
            ),
        )
    expected = (
        expected_predecessor,
        expected_successor,
        *expected_company_links,
        *expected_continuity,
    )
    if doc is not None:
        assert DOCUMENT_MARKER in doc.document_text
        assert DOCUMENT_MARKER not in doc.excerpt
    before = succession_rows(writer)
    confirmed = confirm_path(repository, **confirmation_inputs)
    if doc is not None:
        for link in confirmed:
            if isinstance(link, (CompanyLink, IssuerCikLink)):
                proof = link.reason if isinstance(link, CompanyLink) else link.evidence
                assert DOCUMENT_MARKER not in proof
    assert confirmed == expected
    assert repository.issuer_cik_links_for_cik(PRED) == (expected_predecessor,)
    assert repository.issuer_cik_links_for_cik(SUCC) == (expected_successor,)
    assert repository.company_links(successor_id) == expected_company_links
    assert repository.company_links(predecessor_id) == expected_company_links
    assert repository.history_continuity(successor_id) == expected_continuity
    after = succession_rows(writer)
    for existing_rows, current_rows in zip(before, after, strict=True):
        assert current_rows[: len(existing_rows)] == existing_rows
    assert confirm_path(repository, **confirmation_inputs) == expected
    assert succession_rows(writer) == after


@pytest.mark.parametrize(
    "note",
    [
        pytest.param(None, id="none"),
        pytest.param("", id="empty"),
        pytest.param("  \t ", id="spaces_and_tab"),
        pytest.param("\n", id="newline"),
    ],
)
def test_confirmation_requires_nonempty_note(
    writer, repository, succession_path, confirmation_inputs, existing_predecessor, note
):
    confirm_path, _, _, _ = succession_path
    before = succession_rows(writer)
    with pytest.raises(ValueError, match="Notiz"):
        confirm_path(repository, **(confirmation_inputs | {"note": note}))
    assert succession_rows(writer) == before


@pytest.mark.parametrize("note", [pytest.param(None, id="missing"), pytest.param("", id="empty")])
@pytest.mark.parametrize(
    ("confirm_path", "inputs"),
    [
        pytest.param(confirm, {"predecessor_issuer_id": "xom", "document": None}, id="same_issuer"),
        pytest.param(
            confirm_company,
            {
                "continuity": ContinuityCriteria(
                    same_reporting_entity=True,
                    no_structural_break=False,
                    reason="Strukturbruch durch Wechsel des Konsolidierungskreises",
                    evidence="Überleitung vor und nach der Umstrukturierung",
                )
            },
            id="structural_break",
        ),
    ],
)
def test_explicit_same_issuer_or_structural_break_still_requires_note(
    repository, writer, confirm_path, inputs, note
):
    before = succession_rows(writer)
    with pytest.raises(ValueError, match="Notiz"):
        confirm_path(repository, note=note, **inputs)
    assert succession_rows(writer) == before


def test_confirm_cik_change_with_valid_excerpt_is_manual_confirmed(repository):
    confirm(repository)
    links = repository.issuer_cik_links("xom")
    assert [(link.cik, link.valid_from, link.valid_to, link.origin) for link in links] == [
        (PRED, date(2001, 3, 1), EVENT, "manual_confirmed"),
        (SUCC, EVENT, None, "manual_confirmed"),
    ]
    old, new = links
    assert new.evidence == EXPECTED_EVIDENCE
    assert "0001193125-26-291990" in new.evidence
    assert "0002115436-26-000020" in new.evidence
    assert "12g-3(a)" in new.evidence
    assert EXCERPT in new.evidence
    assert "ungeprüftes Zitat (Sichtbarkeit ungeprüft)" in new.evidence
    assert "Manuell geprüft" in new.evidence
    assert "8b544925935b3d697b2835221b207a2d134933dc18168ba8c1e5c8626e93bfce" in new.evidence
    assert "2001-03-01" in old.evidence and "Untergrenze" in old.evidence
    assert cik_at(links, "xom", date(2026, 6, 30)) == PRED
    assert cik_at(links, "xom", EVENT) == SUCC
    assert cik_at(links, "xom", date(2001, 2, 28)) is None
    assert repository.history_continuity("xom") == ()
    assert repository.company_links("xom") == ()
    segments = history_segments("xom", links, [], repository.history_continuity("xom"))
    assert [(s.series, s.cik, s.boundary) for s in segments] == [
        (0, PRED, "start"),
        (1, SUCC, "no_continuity"),
    ]


def test_confirm_with_continuity_criteria_one_series(repository):
    criteria = ContinuityCriteria(
        same_reporting_entity=True,
        no_structural_break=True,
        reason="Redomizilierung 1:1, gleicher Konzern",
        evidence="10-Q Q3/2026 Note 1",
    )
    confirm(repository, continuity=criteria)
    (record,) = repository.history_continuity("xom")
    assert (record.from_cik, record.to_cik, record.comparable) == (PRED, SUCC, True)
    assert record.evidence == "10-Q Q3/2026 Note 1"
    segments = history_segments(
        "xom", repository.issuer_cik_links("xom"), [], repository.history_continuity("xom")
    )
    assert [(s.series, s.boundary) for s in segments] == [(0, "start"), (0, "continued")]


def test_excerpt_not_in_document_is_error_and_writes_nothing(repository):
    with pytest.raises(ValueError, match="^Auszug kommt im Dokumenttext nicht vor$"):
        confirm(
            repository, document=document(excerpt="became the successor registrant of Acme Corp")
        )
    assert repository.issuer_cik_links("xom") == ()


@pytest.mark.parametrize(
    "excerpt",
    [
        pytest.param(EXCERPT.replace("registrant", "regis trant"), id="changed_word"),
        pytest.param(EXCERPT.replace("EMC", "emc"), id="changed_case"),
    ],
)
@pytest.mark.parametrize("confirm_path", [confirm, confirm_company])
def test_excerpt_wording_must_match_exactly_apart_from_whitespace(
    repository, writer, confirm_path, excerpt
):
    before = succession_rows(writer)
    with pytest.raises(ValueError, match="^Auszug kommt im Dokumenttext nicht vor$"):
        confirm_path(repository, document=document(excerpt=excerpt))
    assert succession_rows(writer) == before


def test_document_digest_preserves_raw_utf8_and_line_endings(tmp_path):
    raw_lf = (
        " \t<html>\n  <p>became the  successor registrant of EMC’s\n"
        "    common stock pursuant to Rule 12g-3(a)</p>\t\n"
        "  <p>Annexe: données non citées.</p>\n</html> \t\n"
    )
    raw_crlf = raw_lf.replace("\n", "\r\n")
    excerpt = (
        "\tbecame\u00a0the successor\tregistrant of EMC’s common stock\n pursuant to Rule 12g-3(a) "
    )
    digests = []
    for label, raw in (("lf", raw_lf), ("crlf", raw_crlf)):
        digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
        digests.append(digest)
        proof = (
            "Nachfolge 8-K12B 0001193125-26-291990 vom 2026-07-01; "
            "Manuell bestätigt: Manuell geprüft; ungeprüftes Zitat (Sichtbarkeit ungeprüft), "
            f"Accession 0002115436-26-000020, SHA-256 {digest}: "
            "„became the successor registrant of EMC’s common stock pursuant to Rule 12g-3(a)“"
        )
        with WriterService(tmp_path / f"{label}.duckdb") as writer:
            repository = DuckDBRepository(writer)
            confirm_company(repository, document=document(document_text=raw, excerpt=excerpt))
            (old,) = repository.issuer_cik_links("emc")
            (new,) = repository.issuer_cik_links("holdings")
            (company,) = repository.company_links("holdings")
            assert (old.evidence, new.evidence, company.reason) == (
                proof + EXPECTED_PREDECESSOR_SUFFIX,
                proof,
                proof,
            )
    assert digests[0] != digests[1]


def test_overridden_cutover_rejects_nonmatching_quote(repository, writer):
    before = succession_rows(writer)
    with pytest.raises(ValueError, match="^Auszug kommt im Dokumenttext nicht vor$"):
        confirm(
            repository,
            effective_date=date(2026, 7, 2),
            effective_date_reason="Wirksamkeit laut Umstrukturierungsbeschluss",
            document=document(excerpt="became the successor registrant of Acme Corp"),
        )
    assert succession_rows(writer) == before


def test_overridden_cutover_hashes_original_crlf(repository):
    raw_lf = f"<p>Annexe: données non citées.</p>\n<p>{EXCERPT}</p>\n"
    raw_crlf = raw_lf.replace("\n", "\r\n")
    expected_hash = hashlib.sha256(raw_crlf.encode("utf-8")).hexdigest()
    normalized_hash = hashlib.sha256(raw_lf.encode("utf-8")).hexdigest()
    assert expected_hash != normalized_hash

    confirm(
        repository,
        effective_date=date(2026, 7, 2),
        effective_date_reason="Wirksamkeit laut Umstrukturierungsbeschluss",
        document=document(document_text=raw_crlf),
    )
    old, new = repository.issuer_cik_links("xom")
    for link in (old, new):
        assert f"SHA-256 {expected_hash}:" in link.evidence
        assert normalized_hash not in link.evidence


@pytest.mark.parametrize("accession", ["0000034088-26-000050", "0002115436-26-999999"])
def test_foreign_accession_is_error(repository, writer, accession):
    before = succession_rows(writer)
    with pytest.raises(ValueError, match="Accession"):
        confirm(repository, document=document(accession=accession))
    assert succession_rows(writer) == before


def test_merger_rejects_predecessor_accession(repository, writer):
    before = succession_rows(writer)
    with pytest.raises(ValueError, match="Accession"):
        confirm_company(
            repository, link_kind="merger", document=document(accession="0000034088-26-000050")
        )
    assert succession_rows(writer) == before


def test_wrong_successor_submissions_are_rejected_without_document(repository, writer):
    unrelated = parsed({"cik": OTHER}, OTHER)
    before = succession_rows(writer)
    with pytest.raises(ValueError, match="submissions gehören nicht zum Nachfolger"):
        confirm(repository, successor=[unrelated], document=None)
    assert succession_rows(writer) == before


def test_too_short_excerpt_is_error(repository):
    with pytest.raises(ValueError, match="Auszug"):
        confirm(repository, document=document(excerpt="Rule 12g-3(a)"))


def test_overlap_with_existing_link_is_error_without_writing(repository):
    foreign = IssuerCikLink(
        issuer_id="other",
        cik=SUCC,
        valid_from=date(2026, 1, 1),
        origin="manual_confirmed",
        evidence="Bestand",
    )
    repository.put(foreign)
    with pytest.raises(ValueError, match="Überlapp|mehreren Emittenten"):
        confirm(repository)
    assert repository.issuer_cik_links("xom") == ()


def test_existing_open_predecessor_link_cannot_be_ended_append_only(repository):
    existing = IssuerCikLink(
        issuer_id="xom",
        cik=PRED,
        valid_from=date(1990, 1, 1),
        origin="manual_confirmed",
        evidence="Bestand",
    )
    repository.put(existing)
    with pytest.raises(ValueError):
        confirm(repository)
    assert repository.issuer_cik_links("xom") == (existing,)


def test_existing_ended_predecessor_link_is_reused(repository):
    existing = IssuerCikLink(
        issuer_id="xom",
        cik=PRED,
        valid_from=date(1990, 1, 1),
        valid_to=EVENT,
        origin="manual_confirmed",
        evidence="Bestand",
    )
    repository.put(existing)
    confirm(repository)
    links = repository.issuer_cik_links("xom")
    assert links[0] == existing
    assert [(link.cik, link.valid_from) for link in links] == [
        (PRED, date(1990, 1, 1)),
        (SUCC, EVENT),
    ]


def test_repeat_is_idempotent(repository):
    first = confirm(repository)
    second = confirm(repository)
    assert first == second
    assert len(repository.issuer_cik_links("xom")) == 2


def test_repeat_with_conflicting_content_is_error_without_partial_write(repository):
    confirm(repository)
    before = repository.issuer_cik_links("xom")
    with pytest.raises(ValueError):
        confirm(repository, document=None, note="andere Notiz")
    assert repository.issuer_cik_links("xom") == before


def test_effective_date_override_requires_reason(repository):
    with pytest.raises(ValueError, match="Begründung"):
        confirm(repository, effective_date=date(2026, 7, 2))
    confirm(
        repository,
        effective_date=date(2026, 7, 2),
        effective_date_reason="Wirksamkeit laut Note 1 am Folgetag",
    )
    links = repository.issuer_cik_links("xom")
    assert [(link.valid_from, link.valid_to) for link in links] == [
        (date(2001, 3, 1), date(2026, 7, 2)),
        (date(2026, 7, 2), None),
    ]
    assert "Wirksamkeit laut Note 1 am Folgetag" in links[1].evidence


@pytest.mark.parametrize("confirm_path", [confirm, confirm_company])
def test_explicit_standard_cutover_needs_no_reason(repository, writer, confirm_path):
    explicit = confirm_path(repository, effective_date=EVENT)
    before = succession_rows(writer)
    assert confirm_path(repository) == explicit
    assert succession_rows(writer) == before


def test_without_predecessor_submissions_and_existing_link_no_invented_start(repository):
    with pytest.raises(ValueError, match="Vorgänger"):
        confirm(repository, predecessors=[])
    assert repository.issuer_cik_links("xom") == ()


def test_confirm_successor_company_creates_company_link(repository):
    confirm(
        repository,
        kind="successor_company",
        issuer_id="holdings",
        predecessor_issuer_id="emc",
        link_kind="reorganization",
    )
    assert repository.company_links("holdings") == (
        CompanyLink(
            predecessor_id="emc",
            successor_id="holdings",
            reason=EXPECTED_EVIDENCE,
            origin="manual_confirmed",
            kind="reorganization",
            effective_on=EVENT,
        ),
    )
    assert "0001193125-26-291990" in repository.company_links("holdings")[0].reason
    assert [
        (link.cik, link.valid_from, link.valid_to, link.origin)
        for link in repository.issuer_cik_links("emc")
    ] == [(PRED, date(2001, 3, 1), EVENT, "manual_confirmed")]
    assert [
        (link.cik, link.valid_from, link.valid_to, link.origin)
        for link in repository.issuer_cik_links("holdings")
    ] == [(SUCC, EVENT, None, "manual_confirmed")]
    links = repository.issuer_cik_links("emc") + repository.issuer_cik_links("holdings")
    segments = history_segments("holdings", links, repository.company_links("holdings"), [])
    assert [(s.series, s.issuer_id, s.boundary) for s in segments] == [
        (0, "emc", "start"),
        (1, "holdings", "no_continuity"),
    ]


def test_successor_company_requires_distinct_predecessor_issuer(repository):
    with pytest.raises(ValueError, match="Vorgänger-Emittent"):
        confirm(repository, kind="successor_company", issuer_id="holdings", link_kind="merger")
    with pytest.raises(ValueError, match="Vorgänger-Emittent"):
        confirm(
            repository,
            kind="successor_company",
            issuer_id="x",
            predecessor_issuer_id="x",
            link_kind="merger",
        )


def test_ambiguous_candidate_needs_explicit_choice_from_options(repository):
    data = add_row(
        load("successor_submissions.json"),
        "0000099999-26-000001",
        "8-K",
        "2026-07-02",
        "2026-07-02",
    )
    ambiguous = derive_succession_candidates(
        [successor(data)], known_ciks=[PRED, OTHER]
    ).candidates[0]
    common = dict(
        kind="cik_change",
        issuer_id="xom",
        successor=[successor(data)],
        predecessors=predecessor(),
        document=document(),
        note="Manuell geprüft",
    )
    with pytest.raises(ValueError, match="Vorgänger"):
        confirm_succession(ambiguous, repository, **common)
    with pytest.raises(ValueError, match="Vorgänger"):
        confirm_succession(ambiguous, repository, predecessor_cik="320193", **common)
    assert repository.issuer_cik_links("xom") == ()
    confirm_succession(ambiguous, repository, predecessor_cik=PRED, **common)
    assert [link.cik for link in repository.issuer_cik_links("xom")] == [PRED, SUCC]


def test_second_valid_predecessor_choice_is_honored(repository):
    data = add_row(
        load("successor_submissions.json"),
        "0000099999-26-000001",
        "8-K",
        "2026-07-02",
        "2026-07-02",
    )
    filings = [successor(data)]
    (ambiguous,) = derive_succession_candidates(filings, known_ciks=[PRED, OTHER]).candidates
    assert ambiguous.status == "ambiguous"
    assert ambiguous.predecessor_options == (PRED, OTHER)

    other_history = pred_submissions(
        [("0000099999-03-000001", "10-K", "2003-03-14", "")], cik=OTHER
    )
    confirm(
        repository,
        succession_candidate=ambiguous,
        successor=filings,
        predecessor_cik=OTHER,
        predecessors=[*predecessor(), other_history],
    )
    old, new = repository.issuer_cik_links("xom")
    assert (old.cik, old.valid_from, old.valid_to, new.cik) == (
        OTHER,
        date(2003, 3, 14),
        EVENT,
        SUCC,
    )
    assert old.evidence == EXPECTED_EVIDENCE + (
        "; Beginn 2003-03-14 = frühester belegter Filing-Tag (10-K 0000099999-03-000001) "
        "in Vorgänger-submissions (belegte Untergrenze, kein tatsächlicher Beginn)"
    )
    assert repository.issuer_cik_links_for_cik(PRED) == ()


def test_candidate_without_predecessor_needs_explicit_cik(repository):
    bare = derive_succession_candidates([successor()]).candidates[0]
    common = dict(
        kind="cik_change",
        issuer_id="xom",
        successor=[successor()],
        predecessors=predecessor(),
        document=document(),
        note="Manuell geprüft",
    )
    with pytest.raises(ValueError, match="Vorgänger"):
        confirm_succession(bare, repository, **common)
    confirm_succession(bare, repository, predecessor_cik=PRED, **common)
    assert [link.cik for link in repository.issuer_cik_links("xom")] == [PRED, SUCC]


def test_parse_keeps_filing_date_and_acceptance_convention():
    records = {r.accession: r for r in predecessor()[1].records}
    assert records["0000034088-01-000002"].filing_date == date(2001, 3, 1)
    assert records["0000034088-01-000002"].filed_at == datetime(2001, 3, 1, tzinfo=UTC)
    assert records["0000034088-01-000005"].filed_at == datetime(2001, 3, 28, 12, tzinfo=UTC)
    assert predecessor()[0].former_names == (
        FormerName("EXXON CORP", date(1994, 1, 1), date(1999, 11, 30)),
    )


def test_parse_rejects_mismatching_cik():
    with pytest.raises(ValueError):
        parsed(load("successor_submissions.json"), PRED)


# --- fix-1 (Review 1, B2–B5) -------------------------------------------------


def test_period_tolerance_boundary_event_plus_seven_days():
    on_limit = load("predecessor_submissions.json")
    add_row(on_limit, "0000034088-26-000101", "10-Q", "2026-08-10", "2026-07-08")
    result = derive_succession_candidates([successor()], predecessors=[parsed(on_limit, PRED)])
    assert result.candidates[0].predecessor_cik == PRED
    beyond = load("predecessor_submissions.json")
    add_row(beyond, "0000034088-26-000102", "10-Q", "2026-08-10", "2026-07-09")
    result = derive_succession_candidates([successor()], predecessors=[parsed(beyond, PRED)])
    assert result.candidates[0].predecessor_cik is None


def test_long_ended_predecessor_gives_no_signal_b():
    shard_only = parsed(load("predecessor_shard.json"), PRED)
    result = derive_succession_candidates([successor()], predecessors=[shard_only])
    assert result.candidates[0].predecessor_cik is None
    assert result.candidates[0].signals == ()


def test_max_predecessor_gap_days_is_configurable():
    # Letztes Periodenende 2026-06-30, Ereignis 2026-07-01: 1 Tag Abstand.
    strict = derive_succession_candidates(
        [successor()], predecessors=predecessor(), max_predecessor_gap_days=0
    )
    assert strict.candidates[0].predecessor_cik is None
    loose = derive_succession_candidates(
        [successor()], predecessors=predecessor(), max_predecessor_gap_days=1
    )
    assert loose.candidates[0].predecessor_cik == PRED


def test_second_succession_event_does_not_repropose_already_ended_predecessor():
    data = add_row(
        load("successor_submissions.json"),
        "0001193125-26-500001",
        "8-K12B",
        "2026-10-01",
        "2026-10-01",
    )
    result = derive_succession_candidates([successor(data)], predecessors=predecessor())
    first, second = result.candidates
    assert (first.filing_date, first.predecessor_cik) == (EVENT, PRED)
    assert (second.filing_date, second.predecessor_cik) == (date(2026, 10, 1), None)
    assert second.signals == ()


def test_markup_excerpt_is_no_evidence(repository):
    markup = '<span style="font-weight:bold">1. Basis of Financial Statement'
    with pytest.raises(ValueError, match="^Auszug muss reinen Text ohne Markup enthalten$"):
        confirm(repository, document=document(excerpt=markup))
    assert repository.issuer_cik_links("xom") == ()


def test_min_excerpt_length_counts_visible_text_only(repository):
    with pytest.raises(
        ValueError, match=r"^Auszug zu kurz \(mindestens 20 Zeichen ohne Leerraum\)$"
    ):
        confirm(repository, document=document(excerpt="Rule&#160;12g-3(a)&#160;under"))


def test_existing_ended_predecessor_link_with_other_end_is_error(repository):
    existing = IssuerCikLink(
        issuer_id="xom",
        cik=PRED,
        valid_from=date(1990, 1, 1),
        valid_to=date(2026, 6, 1),
        origin="manual_confirmed",
        evidence="Bestand",
    )
    repository.put(existing)
    with pytest.raises(ValueError, match="Stichtag"):
        confirm(repository)
    assert repository.issuer_cik_links("xom") == (existing,)


def test_attribute_fragment_only_in_raw_html_is_no_evidence(repository):
    fragment = 'div><span style="font-weight:bold"'
    with pytest.raises(ValueError, match="Auszug"):
        confirm(repository, document=document(excerpt=fragment))
    assert repository.issuer_cik_links("xom") == ()


# --- M2.14b2a2: N3 sichtbarer Text, N4 periodische Formulare, CompanyLink-Art ---

VISIBLE_NOTE = (
    "<div>1. Basis of Financial Statement Preparation. The Corporation completed a "
    "redomiciliation merger effective July 1, 2026.</div>"
)


def html_doc(body, head="<head><title>Holdings 10-Q</title></head>"):
    return f"<html>{head}<body>{body}</body></html>"


@pytest.mark.parametrize(
    "hidden",
    [
        f"<ix:header><ix:hidden><ix:nonNumeric name='x'>{EXCERPT}</ix:nonNumeric>"
        "</ix:hidden></ix:header>",
        f"<ix:hidden>{EXCERPT}</ix:hidden>",
        f'<div style="display:none"><p>{EXCERPT}</p></div>',
        f'<div style="color: red; DISPLAY : None ;"><span>{EXCERPT}</span></div>',
        f'<div style="display:none"><div><br/>x</div><span>{EXCERPT}</span></div>',
        f"<!-- draft: a > b; {EXCERPT} -->",
        f"<!-- {EXCERPT} > -->",
        f"<script>var s = '{EXCERPT}'; if (a > b) {{}}</script>",
        f"<style>/* {EXCERPT} */ p > span {{}}</style>",
    ],
    ids=[
        "ix_header_hidden",
        "ix_hidden",
        "display_none",
        "display_none_spacing_case",
        "display_none_nested",
        "comment_with_gt",
        "comment_gt_at_end",
        "script",
        "style",
    ],
)
def test_excerpt_only_in_invisible_content_is_no_evidence(repository, hidden):
    text = html_doc(VISIBLE_NOTE + hidden + "<div>Further notes follow.</div>")
    with pytest.raises(ValueError, match="Auszug"):
        confirm(repository, document=document(document_text=text))
    assert repository.issuer_cik_links("xom") == ()


@pytest.mark.parametrize(
    "head",
    [f"<head><title>{EXCERPT}</title></head>", f"<title>{EXCERPT}</title>"],
    ids=["head_title", "title_without_head"],
)
def test_excerpt_only_in_head_title_is_no_evidence(repository, head):
    text = html_doc(VISIBLE_NOTE, head=head)
    with pytest.raises(ValueError, match="Auszug"):
        confirm(repository, document=document(document_text=text))
    assert repository.issuer_cik_links("xom") == ()


def test_visible_excerpt_in_inline_xbrl_document_is_manual_confirmed(repository):
    text = html_doc(
        '<div style="display:none"><ix:header><ix:hidden>secret</ix:hidden></ix:header></div>'
        "<!-- a > b -->"
        + VISIBLE_NOTE
        + "<div><ix:nonNumeric name='us-gaap:Basis'>Holdings became the successor "
        "registrant of EMC&#8217;s common stock\n pursuant to "
        "<b>Rule</b>&#160;12g-3(a)</ix:nonNumeric> under the Exchange Act.</div>"
    )
    confirm(repository, document=document(document_text=text))
    links = repository.issuer_cik_links("xom")
    assert {link.origin for link in links} == {"manual_confirmed"}
    assert "12g-3(a)" in links[1].evidence


def test_visible_text_after_closed_hidden_block_still_counts(repository):
    text = html_doc(
        '<div style="display:none"><div><p>hidden</p></div></div>'
        f"<script>x = 1 > 0;</script><p>{EXCERPT}</p>"
    )
    confirm(repository, document=document(document_text=text))
    assert {link.origin for link in repository.issuer_cik_links("xom")} == {"manual_confirmed"}


def pred_submissions(rows, *, cik=PRED):
    """Vorgänger-submissions aus (Accession, Form, Filing-Tag, Periodenende)."""
    return parsed(
        {
            "cik": cik,
            "name": "Predecessor",
            "filings": {
                "recent": {
                    "accessionNumber": [row[0] for row in rows],
                    "form": [row[1] for row in rows],
                    "filingDate": [row[2] for row in rows],
                    "reportDate": [row[3] for row in rows],
                    "acceptanceDateTime": ["" for _ in rows],
                    "primaryDocument": ["doc.htm" for _ in rows],
                },
                "files": [],
            },
        },
        cik,
    )


@pytest.mark.parametrize(
    ("form", "filed", "period"),
    [
        ("10-KT", "2026-09-15", "2026-08-31"),
        ("10-QT", "2026-09-15", "2026-08-31"),
        ("10-KT/A", "2026-10-15", "2026-08-31"),
        ("10-QT/A", "2026-10-15", "2026-08-31"),
        ("10-Q/A", "2026-11-20", "2026-09-30"),
        ("10-K/A", "2027-03-20", "2026-12-31"),
    ],
)
def test_transition_and_amended_report_after_event_prevents_signal_b(form, filed, period):
    pred = add_row(
        load("predecessor_submissions.json"), "0000034088-26-000150", form, filed, period
    )
    result = derive_succession_candidates([successor()], predecessors=[parsed(pred, PRED)])
    assert result.candidates[0].predecessor_cik is None
    assert result.candidates[0].signals == ()


def test_amendment_after_event_for_earlier_period_keeps_signal_b():
    pred = add_row(
        load("predecessor_submissions.json"),
        "0000034088-26-000151",
        "10-K/A",
        "2026-08-20",
        "2025-12-31",
    )
    result = derive_succession_candidates([successor()], predecessors=[parsed(pred, PRED)])
    assert result.candidates[0].predecessor_cik == PRED


def test_transition_report_before_event_counts_as_periodic():
    # Nur ein 10-KT (Umstellung des Geschäftsjahres) vor dem Ereignis: Signal (b).
    pred = pred_submissions([("0000034088-26-000060", "10-KT", "2026-05-15", "2026-03-31")])
    (candidate,) = derive_succession_candidates([successor()], predecessors=[pred]).candidates
    assert candidate.predecessor_cik == PRED
    assert [s.kind for s in candidate.signals] == ["periodic_reports_ended"]


ANNUAL_ONLY = [
    ("0000034088-24-000010", "10-K", "2024-11-20", "2024-09-04"),
    # Geschäftsjahresende 2025-09-04 = 300 Tage vor dem Ereignis 2026-07-01.
    ("0000034088-25-000010", "10-K", "2025-11-20", "2025-09-04"),
]


def test_annual_only_filer_with_fiscal_year_end_300_days_before_event_has_signal_b():
    pred = pred_submissions(ANNUAL_ONLY)
    (candidate,) = derive_succession_candidates([successor()], predecessors=[pred]).candidates
    assert candidate.predecessor_cik == PRED
    (signal,) = candidate.signals
    assert signal.kind == "periodic_reports_ended"
    assert any("0000034088-25-000010" in item for item in signal.evidence)


def test_quarterly_filer_with_last_period_300_days_before_event_has_no_signal_b():
    rows = [
        ("0000034088-25-000005", "10-K", "2025-02-20", "2024-12-31"),
        ("0000034088-25-000010", "10-Q", "2025-10-20", "2025-09-04"),
    ]
    result = derive_succession_candidates([successor()], predecessors=[pred_submissions(rows)])
    assert result.candidates[0].predecessor_cik is None


def test_annual_only_gap_boundary_465_days_and_configurable():
    # 2025-03-23 liegt 465 Tage, 2025-03-22 466 Tage vor dem Ereignis 2026-07-01.
    inside = pred_submissions([("0000034088-25-000001", "10-K", "2025-05-01", "2025-03-23")])
    outside = pred_submissions([("0000034088-25-000001", "10-K", "2025-05-01", "2025-03-22")])
    assert (
        derive_succession_candidates([successor()], predecessors=[inside])
        .candidates[0]
        .predecessor_cik
        == PRED
    )
    assert (
        derive_succession_candidates([successor()], predecessors=[outside])
        .candidates[0]
        .predecessor_cik
        is None
    )
    strict = derive_succession_candidates(
        [successor()], predecessors=[pred_submissions(ANNUAL_ONLY)], max_annual_gap_days=299
    )
    assert strict.candidates[0].predecessor_cik is None
    with pytest.raises(ValueError):
        derive_succession_candidates([successor()], max_annual_gap_days=-1)


def test_old_quarterly_report_outside_annual_window_does_not_make_series_quarterly():
    rows = [("0000034088-23-000001", "10-Q", "2023-11-01", "2023-09-30"), *ANNUAL_ONLY]
    result = derive_succession_candidates([successor()], predecessors=[pred_submissions(rows)])
    assert result.candidates[0].predecessor_cik == PRED


def test_successor_company_link_carries_kind_and_effective_on_roundtrip(repository):
    models = confirm_company(repository)
    (link,) = repository.company_links("holdings")
    assert (link.predecessor_id, link.successor_id) == ("emc", "holdings")
    assert (link.kind, link.effective_on, link.origin) == (
        "reorganization",
        EVENT,
        "manual_confirmed",
    )
    assert link in models
    assert repository.company_links("emc") == (link,)


def test_successor_company_effective_on_follows_overridden_cutover(repository):
    confirm_company(
        repository,
        link_kind="merger",
        effective_date=date(2026, 7, 2),
        effective_date_reason="Wirksamkeit laut Note 1 am Folgetag",
    )
    (link,) = repository.company_links("holdings")
    assert (link.kind, link.effective_on) == ("merger", date(2026, 7, 2))
    links = repository.issuer_cik_links("emc") + repository.issuer_cik_links("holdings")
    segments = history_segments("holdings", links, repository.company_links("holdings"), [])
    assert [(s.series, s.issuer_id, s.boundary) for s in segments] == [
        (0, "emc", "start"),
        (1, "holdings", "merger"),
    ]


@pytest.mark.parametrize("kind", STRUCTURE_EVENT_KINDS)
def test_successor_company_accepts_each_structure_kind(repository, kind):
    confirm_company(repository, link_kind=kind)
    assert repository.company_links("holdings")[0].kind == kind


def test_successor_company_requires_explicit_link_kind_without_default(repository):
    with pytest.raises(ValueError, match="Art"):
        confirm(
            repository,
            kind="successor_company",
            issuer_id="holdings",
            predecessor_issuer_id="emc",
        )
    with pytest.raises(ValueError, match="Art"):
        confirm_company(repository, link_kind=None)
    with pytest.raises(ValueError, match="Art"):
        confirm_company(repository, link_kind="fusion")
    assert repository.company_links("holdings") == ()
    assert repository.issuer_cik_links("emc") == ()


def test_cik_change_rejects_link_kind_and_writes_no_company_link(repository):
    with pytest.raises(ValueError, match="Art"):
        confirm(repository, link_kind="merger")
    assert repository.issuer_cik_links("xom") == ()
    confirm(repository)
    assert repository.company_links("xom") == ()


def test_successor_company_repeat_idempotent_other_kind_is_error(repository):
    first = confirm_company(repository)
    assert confirm_company(repository) == first
    with pytest.raises(ValueError):
        confirm_company(repository, link_kind="merger")
    (link,) = repository.company_links("holdings")
    assert link.kind == "reorganization"
