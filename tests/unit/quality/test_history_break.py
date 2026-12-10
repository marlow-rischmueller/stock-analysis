"""M2.14b2b: Qualität meldet Reihenbruch und Lücke sichtbar (Handerwartungen)."""

from datetime import date
from decimal import Decimal

import pytest

from research.domain import HistorySegment
from research.normalization.models import Period
from research.quality import QUALITY_VERSION, evaluate

from .conftest import result, value


def segment(series, cik, start, boundary, reason=None, gap=0, end=None):
    return HistorySegment(series, "issuer", cik, start, end, boundary, reason, gap)


def test_version_bumped_for_history_findings():
    assert QUALITY_VERSION == "1.5.0"


def test_break_into_series_is_a_visible_warning_without_score_change():
    normalized = result(value("revenue", Decimal(100)))
    history = (segment(1, "0000000301", date(2024, 7, 1), "merger", "Fusion laut CompanyLink"),)
    plain = evaluate(normalized)
    marked = evaluate(normalized, history=history)
    (finding,) = [f for f in marked.findings if f.rule_id == "history_break"]
    assert finding.severity == "warning"
    assert finding.status == "not_comparable"
    assert finding.metric == "history"
    assert finding.period == Period(kind="instant", end=date(2024, 7, 1))
    measured = dict(finding.measured)
    assert measured["boundary"] == "merger"
    assert measured["reason"] == "Fusion laut CompanyLink"
    assert measured["cik"] == "0000000301"
    assert measured["series"] == Decimal(1)
    assert measured["gap_days"] == Decimal(0)
    assert marked.score == plain.score
    assert marked.components == plain.components
    assert marked.valuation_blocked == plain.valuation_blocked


def test_gap_inside_continued_series_is_info():
    normalized = result(value("revenue", Decimal(100)))
    history = (
        segment(0, "0000000101", date(2020, 1, 1), "start", end=date(2024, 6, 1)),
        segment(0, "0000000102", date(2024, 7, 1), "continued", "Beleg", gap=30),
    )
    findings = evaluate(normalized, history=history).findings
    assert not [f for f in findings if f.rule_id == "history_break"]
    (gap,) = [f for f in findings if f.rule_id == "history_gap"]
    assert gap.severity == "info"
    assert dict(gap.measured)["gap_days"] == Decimal(30)
    assert gap.period.end == date(2024, 7, 1)


def test_start_without_predecessor_adds_nothing():
    normalized = result(value("revenue", Decimal(100)))
    history = (segment(0, "0000000101", date(2020, 1, 1), "start"),)
    assert evaluate(normalized, history=history) == evaluate(normalized)


def test_segments_of_several_series_are_rejected():
    normalized = result(value("revenue", Decimal(100)))
    history = (
        segment(0, "0000000101", date(2020, 1, 1), "start", end=date(2024, 7, 1)),
        segment(1, "0000000102", date(2024, 7, 1), "no_continuity", "x"),
    )
    with pytest.raises(ValueError):
        evaluate(normalized, history=history)
