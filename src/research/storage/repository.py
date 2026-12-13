"""Typed model boundary; SQL identifiers are private constants, values are bound."""

import hashlib
import json
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any, Protocol

import duckdb
from pydantic import BaseModel

from research.domain import (
    Company,
    CompanyLink,
    CorporateAction,
    FactKey,
    Filing,
    FinancialFact,
    HistoryContinuity,
    IssuerCikLink,
    MissingValue,
    PriceBar,
    PriceBasis,
    Security,
    SourceSnapshot,
    TickerAssignment,
    validate_issuer_cik_links,
    validate_ticker_assignments,
)

from .errors import StorageError
from .writer import WriterService

type StorageModel = (
    Company
    | Security
    | TickerAssignment
    | CompanyLink
    | SourceSnapshot
    | Filing
    | FinancialFact
    | PriceBar
    | CorporateAction
    | IssuerCikLink
    | HistoryContinuity
)
# Identity entries carry recorded_at (migration 0009); NULL = legacy row, unknown.
type IdentityModel = TickerAssignment | CompanyLink | IssuerCikLink | HistoryContinuity
_IDENTITY = (TickerAssignment, CompanyLink, IssuerCikLink, HistoryContinuity)


class Repository(Protocol):
    """Storage-independent interface; order is committed insertion order unless stated."""

    def put(self, model: StorageModel) -> None: ...
    def write_batch(self, models: Iterable[StorageModel]) -> None: ...
    def companies(self, *, as_of: datetime | None = None) -> tuple[Company, ...]: ...
    def securities(
        self, company_id: str, *, as_of: datetime | None = None
    ) -> tuple[Security, ...]: ...
    def ticker_assignments(
        self, ticker: str, exchange: str, *, as_of: datetime | None = None
    ) -> tuple[TickerAssignment, ...]: ...
    def company_links(
        self, company_id: str, *, as_of: datetime | None = None
    ) -> tuple[CompanyLink, ...]: ...
    def issuer_cik_links(
        self, issuer_id: str, *, as_of: datetime | None = None
    ) -> tuple[IssuerCikLink, ...]: ...
    def issuer_cik_links_for_cik(
        self, cik: str, *, as_of: datetime | None = None
    ) -> tuple[IssuerCikLink, ...]: ...
    def history_continuity(
        self, issuer_id: str, *, as_of: datetime | None = None
    ) -> tuple[HistoryContinuity, ...]: ...
    def identity_recorded_at(
        self, models: Iterable[IdentityModel]
    ) -> dict[IdentityModel, datetime | None]: ...
    def snapshots(self) -> tuple[SourceSnapshot, ...]: ...
    def filings(self, cik: str) -> tuple[Filing, ...]: ...
    def facts(self, company_id: str) -> tuple[FinancialFact, ...]: ...
    def facts_as_of(
        self,
        company_id: str,
        as_of: datetime,
        concepts: Sequence[str] | None = None,
        *,
        include_revisions: bool = False,
    ) -> tuple[FinancialFact, ...]: ...
    def revisions(self, key: FactKey) -> tuple[FinancialFact, ...]: ...
    def prices(self, security_id: str, *, basis: PriceBasis) -> tuple[PriceBar, ...]: ...
    def prices_as_of(
        self, security_id: str, as_of: datetime, *, basis: PriceBasis
    ) -> tuple[PriceBar, ...]: ...
    def price_revisions(
        self, security_id: str, trading_day: date, *, basis: PriceBasis
    ) -> tuple[PriceBar, ...]: ...
    def corporate_actions(self, security_id: str) -> tuple[CorporateAction, ...]: ...
    def corporate_actions_as_of(
        self, security_id: str, as_of: datetime
    ) -> tuple[CorporateAction, ...]: ...
    def corporate_action_revisions(
        self, security_id: str, ex_date: date, *, kind: str
    ) -> tuple[CorporateAction, ...]: ...


@dataclass(frozen=True)
class _Spec:
    table: str
    primary: tuple[str, ...]
    content_key: bool = False


_SPECS: dict[type[BaseModel], _Spec] = {
    Company: _Spec("company", ("id",)),
    Security: _Spec("security", ("id",)),
    TickerAssignment: _Spec("ticker_assignment", ("ticker", "exchange", "valid_from")),
    CompanyLink: _Spec("company_link", ("predecessor_id", "successor_id")),
    IssuerCikLink: _Spec("issuer_cik_link", ("issuer_id", "valid_from")),
    HistoryContinuity: _Spec(
        "history_continuity", ("from_issuer_id", "from_cik", "to_issuer_id", "to_cik")
    ),
    SourceSnapshot: _Spec("source_snapshot", ("id",)),
    Filing: _Spec("filing", ("accession",)),
    FinancialFact: _Spec("financial_fact", ("record_id",), True),
    PriceBar: _Spec(
        "price_bar", ("security_id", "trading_day", "price_basis", "snapshot_id"), True
    ),
    CorporateAction: _Spec(
        "corporate_action", ("security_id", "kind", "ex_date", "snapshot_id"), True
    ),
}
_TEXT_INTEGERS = {"fiscal_year", "volume", "byte_count", "split_numerator", "split_denominator"}


def _columns(model: type[BaseModel]) -> list[str]:
    columns = list(model.model_fields)
    if model is FinancialFact:
        columns.append("missing_reason")
    return columns


def _projection(model: type[BaseModel]) -> str:
    return ", ".join(f'"{column}"' for column in _columns(model))


def _encode(model: StorageModel) -> dict[str, Any]:
    values: dict[str, Any] = {}
    for column in type(model).model_fields:
        value = getattr(model, column)
        if isinstance(value, MissingValue):
            values[column] = None
            values["missing_reason"] = value.reason
        elif isinstance(value, BaseModel):
            values[column] = value.model_dump_json()
        elif isinstance(value, Decimal) or (column in _TEXT_INTEGERS and value is not None):
            values[column] = str(value)
        else:
            values[column] = value
    if isinstance(model, FinancialFact):
        values.setdefault("missing_reason", None)
    if isinstance(model, (PriceBar, CorporateAction)):
        values["snapshot_id"] = model.provenance.snapshot_id
        values["retrieved_at"] = model.provenance.retrieved_at
    return values


def _decode[T: BaseModel](model: type[T], row: tuple[Any, ...]) -> T:
    values = dict(zip(_columns(model), row, strict=True))
    if "provenance" in values:
        values["provenance"] = json.loads(values["provenance"])
    if model is FinancialFact:
        reason = values.pop("missing_reason")
        if reason is not None:
            values["value"] = {"reason": reason}
    # M2.1 requires strict integers, whereas their SQL representation is text.
    for column in _TEXT_INTEGERS & values.keys():
        if values[column] is not None:
            values[column] = int(values[column])
    return model.model_validate(values)


def _aware(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("as_of must be timezone-aware")
    return value.astimezone(UTC)


def _decimal_key(value: Decimal) -> str:
    """Numeric identity without Decimal.normalize(), which uses context precision."""
    sign, digits, exponent = value.as_tuple()
    assert isinstance(exponent, int)
    if not any(digits):
        return "0"
    trimmed = list(digits)
    while trimmed[-1] == 0:
        trimmed.pop()
        exponent += 1
    return f"{sign}:{''.join(map(str, trimmed))}:{exponent}"


def _content_id(model: StorageModel) -> str:
    payload = model.model_dump(mode="json")
    if isinstance(model, FinancialFact):
        # M2.2 identity: series key + source + accession + numeric/missing value.
        # Keep the first published/retrieved metadata of repeated observations.
        payload = {
            name: payload[name]
            for name in (
                "company_id",
                "taxonomy",
                "concept",
                "unit",
                "period_start",
                "period_end",
                "accession",
                "value",
            )
        }
        payload["source"] = {
            "provider": model.provenance.provider.value,
            "original_field": model.provenance.original_field,
        }
    provenance = payload.get("provenance")
    if isinstance(provenance, dict) and not isinstance(model, (PriceBar, CorporateAction)):
        # A new download is evidence for the same fact, not a financial revision.
        provenance.pop("snapshot_id", None)
        provenance.pop("retrieved_at", None)
    for name in type(model).model_fields:
        value = getattr(model, name)
        if isinstance(value, Decimal):
            payload[name] = _decimal_key(value)
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, ensure_ascii=True, separators=(",", ":")).encode(
            "utf-8"
        )
    ).hexdigest()


class DuckDBRepository:
    """Append-only model persistence; no connection or raw query API is exposed."""

    def __init__(
        self, writer: WriterService, *, clock: Callable[[], datetime] | None = None
    ) -> None:
        self._writer = writer
        self._clock = clock if clock is not None else (lambda: datetime.now(UTC))

    def put(self, model: StorageModel) -> None:
        self.write_batch([model])

    def write_batch(self, models: Iterable[StorageModel]) -> None:
        """One transaction and one capture time for new master data and identity entries."""

        def persist(connection: duckdb.DuckDBPyConnection) -> None:
            recorded_at = _aware(self._clock())
            for model in models:
                self._put(connection, model, recorded_at)

        self._writer._write(persist)

    @staticmethod
    def _put(
        connection: duckdb.DuckDBPyConnection, model: StorageModel, recorded_at: datetime
    ) -> None:
        model_type = type(model)
        if model_type not in _SPECS:
            raise StorageError("unsupported storage model")
        # Revalidate even model_copy/model_construct and nested provenance.
        model = model_type.model_validate(model.model_dump(warnings="error"))
        spec = _SPECS[model_type]
        values = _encode(model)
        if spec.content_key:
            values["record_id"] = _content_id(model)
        where = " AND ".join(f'"{column}" = ?' for column in spec.primary)
        existing = connection.execute(
            f"SELECT {_projection(model_type)} FROM {spec.table} WHERE {where}",
            [values[column] for column in spec.primary],
        ).fetchone()
        if existing is not None:
            if isinstance(model, FinancialFact) or _decode(model_type, existing) == model:
                return
            raise StorageError("conflicting primary key; existing record is immutable")
        if isinstance(model, TickerAssignment):
            rows = connection.execute(
                f"SELECT {_projection(TickerAssignment)} FROM ticker_assignment "
                "WHERE ticker = ? AND exchange = ?",
                [model.ticker, model.exchange],
            ).fetchall()
            validate_ticker_assignments([*(_decode(TickerAssignment, row) for row in rows), model])
        if isinstance(model, IssuerCikLink):
            rows = connection.execute(
                f"SELECT {_projection(IssuerCikLink)} FROM issuer_cik_link "
                "WHERE issuer_id = ? OR cik = ?",
                [model.issuer_id, model.cik],
            ).fetchall()
            validate_issuer_cik_links([*(_decode(IssuerCikLink, row) for row in rows), model])
        if isinstance(model, (Company, Security, *_IDENTITY)):
            values["recorded_at"] = recorded_at
        names = ", ".join(f'"{column}"' for column in values)
        placeholders = ", ".join("?" for _ in values)
        connection.execute(
            f"INSERT INTO {spec.table} ({names}) VALUES ({placeholders})", list(values.values())
        )

    def _read[T: BaseModel](
        self,
        model: type[T],
        where: str = "TRUE",
        parameters: Sequence[Any] = (),
        order: str = "seq",
    ) -> tuple[T, ...]:
        return self._query(
            model,
            f"SELECT {_projection(model)} FROM {_SPECS[model].table} "
            f"WHERE {where} ORDER BY {order}",
            parameters,
        )

    def _query[T: BaseModel](
        self,
        model: type[T],
        sql: str,
        parameters: Sequence[Any],
    ) -> tuple[T, ...]:
        try:
            with self._writer._cursor() as cursor:
                rows = cursor.execute(sql, list(parameters)).fetchall()
                return tuple(_decode(model, row) for row in rows)
        except StorageError:
            raise
        except Exception:
            pass
        raise StorageError("storage read failed")

    def companies(self, *, as_of: datetime | None = None) -> tuple[Company, ...]:
        return self._read_recorded(Company, "TRUE", (), as_of)

    def securities(self, company_id: str, *, as_of: datetime | None = None) -> tuple[Security, ...]:
        return self._read_recorded(Security, "company_id = ?", [company_id], as_of)

    def _read_recorded[T: BaseModel](
        self,
        model: type[T],
        where: str,
        parameters: Sequence[Any],
        as_of: datetime | None,
        order: str = "seq",
    ) -> tuple[T, ...]:
        """As-of: only rows recorded up to ``as_of`` (inclusive); NULL (legacy) is unknown."""
        if as_of is None:
            return self._read(model, where, parameters, order)
        return self._read(
            model, f"({where}) AND recorded_at <= ?", [*parameters, _aware(as_of)], order
        )

    def ticker_assignments(
        self, ticker: str, exchange: str, *, as_of: datetime | None = None
    ) -> tuple[TickerAssignment, ...]:
        return self._read_recorded(
            TickerAssignment, "ticker = ? AND exchange = ?", [ticker, exchange], as_of
        )

    def company_links(
        self, company_id: str, *, as_of: datetime | None = None
    ) -> tuple[CompanyLink, ...]:
        return self._read_recorded(
            CompanyLink, "predecessor_id = ? OR successor_id = ?", [company_id, company_id], as_of
        )

    def issuer_cik_links(
        self, issuer_id: str, *, as_of: datetime | None = None
    ) -> tuple[IssuerCikLink, ...]:
        return self._read_recorded(
            IssuerCikLink, "issuer_id = ?", [issuer_id], as_of, "valid_from, seq"
        )

    def issuer_cik_links_for_cik(
        self, cik: str, *, as_of: datetime | None = None
    ) -> tuple[IssuerCikLink, ...]:
        # Same zero padding as the Cik contract type; no other normalization.
        return self._read_recorded(
            IssuerCikLink, "cik = ?", [str(cik).zfill(10)], as_of, "valid_from, issuer_id, seq"
        )

    def history_continuity(
        self, issuer_id: str, *, as_of: datetime | None = None
    ) -> tuple[HistoryContinuity, ...]:
        return self._read_recorded(
            HistoryContinuity,
            "from_issuer_id = ? OR to_issuer_id = ?",
            [issuer_id, issuer_id],
            as_of,
        )

    def identity_recorded_at(
        self, models: Iterable[IdentityModel]
    ) -> dict[IdentityModel, datetime | None]:
        """Capture time (UTC) per stored entry; None = legacy row (unknown).

        Entries not stored with exactly this content are omitted (unknown to the store).
        """
        result: dict[IdentityModel, datetime | None] = {}
        try:
            with self._writer._cursor() as cursor:
                for model in models:
                    if not isinstance(model, _IDENTITY):
                        raise StorageError("unsupported identity model")
                    spec = _SPECS[type(model)]
                    values = _encode(model)
                    where = " AND ".join(f'"{column}" = ?' for column in spec.primary)
                    row = cursor.execute(
                        f"SELECT recorded_at, {_projection(type(model))} FROM {spec.table} "
                        f"WHERE {where}",
                        [values[column] for column in spec.primary],
                    ).fetchone()
                    if row is not None and _decode(type(model), row[1:]) == model:
                        result[model] = None if row[0] is None else row[0].astimezone(UTC)
        except StorageError:
            raise
        except Exception:
            pass
        else:
            return result
        raise StorageError("storage read failed")

    def snapshots(self) -> tuple[SourceSnapshot, ...]:
        return self._read(SourceSnapshot)

    def filings(self, cik: str) -> tuple[Filing, ...]:
        return self._read(Filing, "cik = ?", [cik])

    def facts(self, company_id: str) -> tuple[FinancialFact, ...]:
        return self._read(FinancialFact, "company_id = ?", [company_id])

    def facts_as_of(
        self,
        company_id: str,
        as_of: datetime,
        concepts: Sequence[str] | None = None,
        *,
        include_revisions: bool = False,
    ) -> tuple[FinancialFact, ...]:
        """Return known facts; keep all known revisions for callers forming history series."""
        cutoff = _aware(as_of)
        parameters: list[Any] = [company_id, cutoff, cutoff]
        # A missing retrieval timestamp gives NULL and cannot establish visibility.
        retrieved = "json_extract_string(provenance, '$.retrieved_at')"
        where = (
            "company_id = ? AND filed_at <= ?"
            f" AND regexp_matches({retrieved}, '(Z|[+-][0-9]{{2}}:[0-9]{{2}})$')"
            f" AND TRY_CAST({retrieved} AS TIMESTAMPTZ) <= ?"
        )
        if concepts is not None:
            if not concepts:
                return ()
            where += " AND concept IN (" + ", ".join("?" for _ in concepts) + ")"
            parameters.extend(concepts)
        if include_revisions:
            return self._read(FinancialFact, where, parameters)
        partition = "company_id, taxonomy, concept, unit, period_start, period_end"
        return self._query(
            FinancialFact,
            f"""
            WITH visible AS (
                SELECT *,
                    MIN(seq) OVER (PARTITION BY {partition}) AS first_visible,
                    ROW_NUMBER() OVER (PARTITION BY {partition}
                        ORDER BY filed_at DESC, accession DESC, seq DESC) AS winner
                FROM financial_fact
                WHERE {where}
            )
            SELECT {_projection(FinancialFact)} FROM visible
            WHERE winner = 1 ORDER BY first_visible
        """,
            parameters,
        )

    def revisions(self, key: FactKey) -> tuple[FinancialFact, ...]:
        return self._read(
            FinancialFact,
            "company_id = ? AND taxonomy = ? AND concept = ? AND unit = ? "
            "AND period_start IS NOT DISTINCT FROM ? AND period_end = ?",
            key,
            "filed_at, accession, seq",
        )

    def prices(self, security_id: str, *, basis: PriceBasis) -> tuple[PriceBar, ...]:
        return self._latest_observations(PriceBar, security_id, basis=PriceBasis(basis))

    def prices_as_of(
        self, security_id: str, as_of: datetime, *, basis: PriceBasis
    ) -> tuple[PriceBar, ...]:
        return self._latest_observations(
            PriceBar, security_id, basis=PriceBasis(basis), as_of=as_of
        )

    def price_revisions(
        self, security_id: str, trading_day: date, *, basis: PriceBasis
    ) -> tuple[PriceBar, ...]:
        return self._read(
            PriceBar,
            "security_id = ? AND trading_day = ? AND price_basis = ?",
            [security_id, trading_day, PriceBasis(basis)],
            "retrieved_at, seq",
        )

    def corporate_actions(self, security_id: str) -> tuple[CorporateAction, ...]:
        return self._latest_observations(CorporateAction, security_id)

    def corporate_actions_as_of(
        self, security_id: str, as_of: datetime
    ) -> tuple[CorporateAction, ...]:
        return self._latest_observations(CorporateAction, security_id, as_of=as_of)

    def corporate_action_revisions(
        self, security_id: str, ex_date: date, *, kind: str
    ) -> tuple[CorporateAction, ...]:
        return self._read(
            CorporateAction,
            "security_id = ? AND ex_date = ? AND kind = ?",
            [security_id, ex_date, kind],
            "retrieved_at, seq",
        )

    def _latest_observations[T: (PriceBar, CorporateAction)](
        self,
        model: type[T],
        security_id: str,
        *,
        basis: PriceBasis | None = None,
        as_of: datetime | None = None,
    ) -> tuple[T, ...]:
        parameters: list[Any] = [security_id]
        where = "security_id = ?"
        event_day = "ex_date"
        partition = "security_id, kind, ex_date"
        if model is PriceBar:
            event_day = "trading_day"
            partition = "security_id, trading_day, price_basis"
            where += " AND price_basis = ?"
            parameters.append(basis)
        if as_of is not None:
            if as_of.tzinfo is None or as_of.utcoffset() is None:
                raise ValueError("as_of must be timezone-aware")
            cutoff = as_of.astimezone(UTC)
            where += f" AND retrieved_at <= ? AND {event_day} <= ?"
            parameters.extend([cutoff, cutoff.date()])
        return self._query(
            model,
            f"""
            WITH visible AS (
                SELECT *, MIN(seq) OVER (PARTITION BY {partition}) AS first_visible,
                    ROW_NUMBER() OVER (PARTITION BY {partition}
                        ORDER BY retrieved_at DESC, seq DESC) AS winner
                FROM {_SPECS[model].table} WHERE {where}
            )
            SELECT {_projection(model)} FROM visible
            WHERE winner = 1 ORDER BY first_visible
            """,
            parameters,
        )
