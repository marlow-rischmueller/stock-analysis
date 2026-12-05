"""Typed model boundary; SQL identifiers are private constants, values are bound."""

import hashlib
import json
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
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
    MissingValue,
    PriceBar,
    PriceBasis,
    Security,
    SourceSnapshot,
    TickerAssignment,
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
)


class Repository(Protocol):
    """Storage-independent interface; order is committed insertion order unless stated."""

    def put(self, model: StorageModel) -> None: ...
    def write_batch(self, models: Iterable[StorageModel]) -> None: ...
    def companies(self) -> tuple[Company, ...]: ...
    def securities(self, company_id: str) -> tuple[Security, ...]: ...
    def ticker_assignments(self, ticker: str, exchange: str) -> tuple[TickerAssignment, ...]: ...
    def company_links(self, company_id: str) -> tuple[CompanyLink, ...]: ...
    def snapshots(self) -> tuple[SourceSnapshot, ...]: ...
    def filings(self, cik: str) -> tuple[Filing, ...]: ...
    def facts(self, company_id: str) -> tuple[FinancialFact, ...]: ...
    def facts_as_of(
        self,
        company_id: str,
        as_of: datetime,
        concepts: Sequence[str] | None = None,
    ) -> tuple[FinancialFact, ...]: ...
    def revisions(self, key: FactKey) -> tuple[FinancialFact, ...]: ...
    def prices(self, security_id: str, *, basis: PriceBasis) -> tuple[PriceBar, ...]: ...
    def corporate_actions(self, security_id: str) -> tuple[CorporateAction, ...]: ...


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
    SourceSnapshot: _Spec("source_snapshot", ("id",)),
    Filing: _Spec("filing", ("accession",)),
    FinancialFact: _Spec("financial_fact", ("record_id",), True),
    PriceBar: _Spec("price_bar", ("record_id",), True),
    CorporateAction: _Spec("corporate_action", ("record_id",), True),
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
    if isinstance(provenance, dict):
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

    def __init__(self, writer: WriterService) -> None:
        self._writer = writer

    def put(self, model: StorageModel) -> None:
        self.write_batch([model])

    def write_batch(self, models: Iterable[StorageModel]) -> None:
        def persist(connection: duckdb.DuckDBPyConnection) -> None:
            for model in models:
                self._put(connection, model)

        self._writer._write(persist)

    @staticmethod
    def _put(connection: duckdb.DuckDBPyConnection, model: StorageModel) -> None:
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
            if spec.content_key or _decode(model_type, existing) == model:
                return
            raise StorageError("conflicting primary key; existing record is immutable")
        if isinstance(model, TickerAssignment):
            rows = connection.execute(
                f"SELECT {_projection(TickerAssignment)} FROM ticker_assignment "
                "WHERE ticker = ? AND exchange = ?",
                [model.ticker, model.exchange],
            ).fetchall()
            validate_ticker_assignments([*(_decode(TickerAssignment, row) for row in rows), model])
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

    def companies(self) -> tuple[Company, ...]:
        return self._read(Company)

    def securities(self, company_id: str) -> tuple[Security, ...]:
        return self._read(Security, "company_id = ?", [company_id])

    def ticker_assignments(self, ticker: str, exchange: str) -> tuple[TickerAssignment, ...]:
        return self._read(TickerAssignment, "ticker = ? AND exchange = ?", [ticker, exchange])

    def company_links(self, company_id: str) -> tuple[CompanyLink, ...]:
        return self._read(
            CompanyLink, "predecessor_id = ? OR successor_id = ?", [company_id, company_id]
        )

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
    ) -> tuple[FinancialFact, ...]:
        if as_of.tzinfo is None or as_of.utcoffset() is None:
            raise ValueError("as_of must be timezone-aware")
        parameters: list[Any] = [company_id, as_of.astimezone(UTC)]
        concept_filter = ""
        if concepts is not None:
            if not concepts:
                return ()
            concept_filter = " AND concept IN (" + ", ".join("?" for _ in concepts) + ")"
            parameters.extend(concepts)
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
                WHERE company_id = ? AND filed_at <= ? {concept_filter}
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
        basis = PriceBasis(basis)
        return self._read(PriceBar, "security_id = ? AND price_basis = ?", [security_id, basis])

    def corporate_actions(self, security_id: str) -> tuple[CorporateAction, ...]:
        return self._read(CorporateAction, "security_id = ?", [security_id])
