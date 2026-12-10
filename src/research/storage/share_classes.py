"""M2.15b1: append-only persistence of share classes (migration 0008) and as-of reads.

Rows are never updated; every row carries ``recorded_at`` (capture time from the clock,
never backdated, E76/E91). As-of reads filter ``recorded_at <= as_of``; business validity
(``valid_from``/``valid_to``) is evaluated separately by the pure share functions."""

import hashlib
import json
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

import duckdb

from research.shares import (
    BLOCKING_CLASS_STATUSES,
    SHARES_VERSION,
    EconomicShareCount,
    ShareClassCount,
    ShareClassEquivalence,
    ShareClassMapping,
    ShareCountConflict,
    ShareCountExtraction,
    ShareEvidence,
    SkippedFact,
    economic_share_count,
)

from .errors import StorageError
from .writer import WriterService

type ShareStorageModel = ShareClassMapping | ShareClassEquivalence | ShareCountExtraction

_EVIDENCE = ("origin", "accession", "excerpt", "document_sha256", "note")
_MAPPING = ("cik", "class_member", "security_id", "valid_from", "valid_to")
_EQUIVALENCE = ("security_id", "base_security_id", "ratio", "valid_from", "valid_to")
_COUNT = (
    "concept",
    "class_member",
    "class_member_namespace",
    "instant",
    "value",
    "unit",
    "fact_id",
    "context_id",
    "hidden",
    "raw_text",
    "format",
    "scale",
    "decimals",
)
_SKIPPED = (
    "fact_id",
    "concept",
    "context_id",
    "reason_code",
    "reason",
    "class_status",
    "class_member",
    "instant",
)
_CONFLICT = ("concept", "class_member", "instant", "fact_ids", "values")


@dataclass(frozen=True)
class Recorded[T]:
    """A stored contract with its capture time (UTC)."""

    recorded_at: datetime
    item: T


def _decimal_key(value: Decimal) -> str:
    """Numeric identity (as in the repository): 1500 and 1500.0 are the same value."""
    sign, digits, exponent = value.as_tuple()
    assert isinstance(exponent, int)
    if not any(digits):
        return "0"
    trimmed = list(digits)
    while trimmed[-1] == 0:
        trimmed.pop()
        exponent += 1
    return f"{sign}:{''.join(map(str, trimmed))}:{exponent}"


def _canonical(value: Any) -> Any:
    if isinstance(value, Decimal):
        return _decimal_key(value)
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: _canonical(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_canonical(item) for item in value]
    return value


def _content_id(model: ShareStorageModel) -> str:
    payload = {"type": type(model).__name__, "content": _canonical(model.model_dump())}
    text = json.dumps(payload, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _aware(as_of: datetime) -> datetime:
    if as_of.tzinfo is None or as_of.utcoffset() is None:
        raise ValueError("as_of must be timezone-aware")
    return as_of.astimezone(UTC)


def _text(value: Any) -> Any:
    return str(value) if isinstance(value, Decimal) else value


def _evidence(row: dict[str, Any]) -> ShareEvidence:
    return ShareEvidence.model_validate({name: row.pop(name) for name in _EVIDENCE})


class ShareClassStore:
    """Share-class persistence on the owning WriterService (one transaction per batch)."""

    def __init__(
        self, writer: WriterService, *, clock: Callable[[], datetime] | None = None
    ) -> None:
        self._writer = writer
        self._clock = clock if clock is not None else (lambda: datetime.now(UTC))

    def put(self, model: ShareStorageModel) -> None:
        self.write_batch([model])

    def write_batch(self, models: Iterable[ShareStorageModel]) -> None:
        """All models in one transaction with one capture time; any error rolls back."""

        def persist(connection: duckdb.DuckDBPyConnection) -> None:
            recorded_at = _aware(self._clock())
            for model in models:
                self._put(connection, model, recorded_at)

        self._writer._write(persist)

    @staticmethod
    def _put(
        connection: duckdb.DuckDBPyConnection, model: ShareStorageModel, recorded_at: datetime
    ) -> None:
        model_type = type(model)
        if model_type not in (ShareClassMapping, ShareClassEquivalence, ShareCountExtraction):
            raise StorageError("unsupported share storage model")
        # Revalidate even model_construct (evidence rule E80) before anything is written.
        model = model_type.model_validate(model.model_dump(warnings="error"))
        record_id = _content_id(model)
        stamp = {"shares_version": SHARES_VERSION, "recorded_at": recorded_at}
        if isinstance(model, ShareCountExtraction):
            table = "share_count_extraction"
            stamp["shares_version"] = model.version
        else:
            table = (
                "share_class_mapping"
                if isinstance(model, ShareClassMapping)
                else "share_class_equivalence"
            )
        existing = connection.execute(
            f"SELECT 1 FROM {table} WHERE record_id = ?", [record_id]
        ).fetchone()
        if existing is not None:
            return  # identical content: idempotent, first capture time stays
        if isinstance(model, ShareCountExtraction):
            _insert(
                connection,
                table,
                {
                    "record_id": record_id,
                    "accession": model.accession,
                    "cik": model.cik,
                    "class_members": json.dumps(list(model.class_members)),
                }
                | stamp,
            )
            child = {"extraction_id": record_id} | stamp
            for position, count in enumerate(model.counts):
                values = {name: _text(getattr(count, name)) for name in _COUNT}
                values["scale"] = str(count.scale)
                _insert(connection, "share_class_count", child | {"position": position} | values)
            for position, skip in enumerate(model.skipped):
                values = {name: getattr(skip, name) for name in _SKIPPED}
                _insert(connection, "share_count_skipped", child | {"position": position} | values)
            for position, conflict in enumerate(model.conflicts):
                values = {name: getattr(conflict, name) for name in _CONFLICT[:3]}
                values["fact_ids"] = json.dumps(list(conflict.fact_ids))
                values["values"] = json.dumps([str(value) for value in conflict.values])
                _insert(connection, "share_count_conflict", child | {"position": position} | values)
            return
        fields = _MAPPING if isinstance(model, ShareClassMapping) else _EQUIVALENCE
        values = {name: _text(getattr(model, name)) for name in fields}
        evidence = {name: getattr(model.evidence, name) for name in _EVIDENCE}
        _insert(connection, table, {"record_id": record_id} | values | evidence | stamp)

    # --- reads -------------------------------------------------------------------------------

    def _rows(self, sql: str, parameters: Sequence[Any]) -> list[dict[str, Any]]:
        try:
            with self._writer._cursor() as cursor:
                result = cursor.execute(sql, list(parameters))
                names = [column[0] for column in result.description or ()]
                return [dict(zip(names, row, strict=True)) for row in result.fetchall()]
        except StorageError:
            raise
        except Exception:
            pass
        raise StorageError("storage read failed")

    @staticmethod
    def _decode[T](build: Callable[[], T]) -> T:
        """Stored rows are revalidated; validation details (stored text) are not echoed."""
        item: T | None = None
        try:
            item = build()
        except ValueError:
            pass
        if item is None:
            raise StorageError("stored share record is invalid")
        return item

    def mappings(
        self, cik: str, *, as_of: datetime | None = None
    ) -> tuple[Recorded[ShareClassMapping], ...]:
        """Mappings of the CIK (zero padded) captured up to ``as_of``, in insertion order."""
        where = "cik = ?"
        parameters: list[Any] = [str(cik).zfill(10)]
        if as_of is not None:
            where += " AND recorded_at <= ?"
            parameters.append(_aware(as_of))
        columns = ", ".join((*_MAPPING, *_EVIDENCE, "recorded_at"))
        rows = self._rows(
            f"SELECT {columns} FROM share_class_mapping WHERE {where} ORDER BY seq", parameters
        )
        return tuple(self._recorded(ShareClassMapping, row) for row in rows)

    def equivalences(
        self, *, as_of: datetime | None = None, base_security_id: str | None = None
    ) -> tuple[Recorded[ShareClassEquivalence], ...]:
        """Equivalences captured up to ``as_of`` (optionally for one base), insertion order."""
        clauses: list[str] = ["TRUE"]
        parameters: list[Any] = []
        if as_of is not None:
            clauses.append("recorded_at <= ?")
            parameters.append(_aware(as_of))
        if base_security_id is not None:
            clauses.append("base_security_id = ?")
            parameters.append(base_security_id)
        columns = ", ".join((*_EQUIVALENCE, *_EVIDENCE, "recorded_at"))
        rows = self._rows(
            f"SELECT {columns} FROM share_class_equivalence WHERE {' AND '.join(clauses)} "
            "ORDER BY seq",
            parameters,
        )
        return tuple(self._recorded(ShareClassEquivalence, row) for row in rows)

    def _recorded[M: (ShareClassMapping, ShareClassEquivalence)](
        self, model: type[M], row: dict[str, Any]
    ) -> Recorded[M]:
        recorded_at = row.pop("recorded_at").astimezone(UTC)

        def build() -> M:
            values = dict(row)
            evidence = _evidence(values)
            if "ratio" in values:
                values["ratio"] = Decimal(values["ratio"])
            return model.model_validate(values | {"evidence": evidence})

        return Recorded(recorded_at=recorded_at, item=self._decode(build))

    def extractions(
        self, cik: str, *, as_of: datetime | None = None
    ) -> tuple[Recorded[ShareCountExtraction], ...]:
        """Latest revision per accession captured up to ``as_of`` (ties: later insertion)."""
        where = "cik = ?"
        parameters: list[Any] = [str(cik).zfill(10)]
        if as_of is not None:
            where += " AND recorded_at <= ?"
            parameters.append(_aware(as_of))
        heads = self._rows(
            f"""
            WITH visible AS (
                SELECT *, ROW_NUMBER() OVER (
                    PARTITION BY accession ORDER BY recorded_at DESC, seq DESC) AS winner
                FROM share_count_extraction WHERE {where}
            )
            SELECT record_id, accession, cik, class_members, shares_version, recorded_at
            FROM visible WHERE winner = 1 ORDER BY recorded_at, seq
            """,
            parameters,
        )
        return tuple(self._extraction(head) for head in heads)

    def _extraction(self, head: dict[str, Any]) -> Recorded[ShareCountExtraction]:
        record_id = [head["record_id"]]
        order = "WHERE extraction_id = ? ORDER BY position"
        counts = self._rows(f"SELECT {', '.join(_COUNT)} FROM share_class_count {order}", record_id)
        skipped = self._rows(
            f"SELECT {', '.join(_SKIPPED)} FROM share_count_skipped {order}", record_id
        )
        conflicts = self._rows(
            'SELECT concept, class_member, instant, fact_ids, "values" '
            f"FROM share_count_conflict {order}",
            record_id,
        )

        def build() -> ShareCountExtraction:
            return ShareCountExtraction(
                version=head["shares_version"],
                accession=head["accession"],
                cik=head["cik"],
                counts=tuple(
                    ShareClassCount.model_validate(
                        row | {"value": Decimal(row["value"]), "scale": int(row["scale"])}
                    )
                    for row in counts
                ),
                skipped=tuple(SkippedFact.model_validate(row) for row in skipped),
                conflicts=tuple(
                    ShareCountConflict.model_validate(
                        row
                        | {
                            "fact_ids": tuple(json.loads(row["fact_ids"])),
                            "values": tuple(Decimal(v) for v in json.loads(row["values"])),
                        }
                    )
                    for row in conflicts
                ),
                class_members=tuple(json.loads(head["class_members"])),
            )

        return Recorded(recorded_at=head["recorded_at"].astimezone(UTC), item=self._decode(build))


def _insert(connection: duckdb.DuckDBPyConnection, table: str, values: dict[str, Any]) -> None:
    names = ", ".join(f'"{name}"' for name in values)
    placeholders = ", ".join("?" for _ in values)
    connection.execute(
        f"INSERT INTO {table} ({names}) VALUES ({placeholders})", list(values.values())
    )


def _latest_instant(extraction: ShareCountExtraction) -> date | None:
    dates = [count.instant for count in extraction.counts]
    dates += [conflict.instant for conflict in extraction.conflicts]
    # Only blocking skipped facts date a filing (same definition as economic_share_count);
    # a later non-blocking one (no class axis, other entity) must not discard the filing.
    dates += [
        skip.instant
        for skip in extraction.skipped
        if skip.instant is not None and skip.class_status in BLOCKING_CLASS_STATUSES
    ]
    return max(dates, default=None)


def stored_economic_share_count(
    store: ShareClassStore,
    *,
    cik: str,
    day: date,
    as_of: datetime,
    base_security_id: str,
) -> EconomicShareCount:
    """``economic_share_count`` from data captured up to ``as_of`` (composition only).

    Filing: the stored extraction (latest revision per accession) with the latest reported
    date (usable counts, conflicts, blocking skipped facts) not after ``day``; a newer filing
    with a conflict therefore blocks instead of falling back. Several filings on that date
    must give the same result, otherwise ``ambiguous``. Mappings and ratios: all captured up
    to ``as_of``."""
    as_of = _aware(as_of)
    dated = [
        (instant, recorded.item)
        for recorded in store.extractions(cik, as_of=as_of)
        if (instant := _latest_instant(recorded.item)) is not None and instant <= day
    ]
    if not dated:
        return EconomicShareCount(
            status="not_assessable",
            value=None,
            base_security_id=base_security_id,
            day=day,
            instant=None,
            formula="",
            inputs=(),
            evidence=(),
            reason_code="no_count",
            reason=f"Keine bis {as_of.isoformat()} erfasste Aktienzahl bis {day.isoformat()}",
        )
    latest = max(instant for instant, _ in dated)
    chosen = sorted(
        (item for instant, item in dated if instant == latest), key=lambda item: item.accession
    )
    mappings = [recorded.item for recorded in store.mappings(cik, as_of=as_of)]
    equivalences = [
        recorded.item
        for recorded in store.equivalences(as_of=as_of, base_security_id=base_security_id)
    ]
    results = [
        economic_share_count(
            item, mappings, equivalences, day=day, base_security_id=base_security_id
        )
        for item in chosen
    ]
    outcomes = {(result.status, result.reason_code, result.value) for result in results}
    if len(outcomes) > 1:
        return EconomicShareCount(
            status="not_assessable",
            value=None,
            base_security_id=base_security_id,
            day=day,
            instant=None,
            formula="",
            inputs=(),
            evidence=(),
            reason_code="ambiguous",
            reason="Mehrere Filings zum Stichtag "
            + latest.isoformat()
            + " mit abweichendem Ergebnis: "
            + ", ".join(item.accession for item in chosen),
            # M2.15b2b (E116): keep the class dimension visible for the quality lock.
            class_members=tuple(
                dict.fromkeys(member for result in results for member in result.class_members)
            ),
            document_instant=latest,
        )
    # M2.15b2c (B1): same result in several filings - unite their class information so that
    # no filing's class members or skipped class-like facts are lost (accession order).
    return results[-1].model_copy(
        update={
            "class_members": tuple(
                dict.fromkeys(member for result in results for member in result.class_members)
            ),
            "class_like_skipped": tuple(
                dict.fromkeys(fact for result in results for fact in result.class_like_skipped)
            ),
        }
    )
