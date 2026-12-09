"""Versionierte, unveränderliche Datenverträge ohne Infrastrukturzugriffe."""

import re
from datetime import UTC, date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Literal, Self
from urllib.parse import urlsplit

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

CONTRACT_VERSION = "1.2.0"


def _utc(value: datetime) -> datetime:
    return value.astimezone(UTC)


def _decimal_input(value: object) -> object:
    if isinstance(value, (float, bool)):
        raise ValueError("Decimal-Eingaben dürfen weder float noch bool sein")
    return value


def _cik(value: object) -> str:
    if isinstance(value, int) and not isinstance(value, bool):
        value = str(value)
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,10}", value):
        raise ValueError("CIK benötigt eine bis zehn ASCII-Ziffern")
    return value.zfill(10)


# ISO-4217-Codes: geschlossene Offline-Liste, einschließlich historischer Codes
# für historische Berichtsperioden; Änderungen an der Liste bewusst versionieren.
_CURRENCIES = frozenset(
    "AED AFN ALL AMD ANG AOA ARS AUD AWG AZN BAM BBD BDT BGN BHD BIF BMD BND BOB "
    "BOV BRL BSD BTN BWP BYN BZD CAD CDF CHE CHF CHW CLF CLP CNY COP COU CRC CUP "
    "CVE CZK DJF DKK DOP DZD EGP ERN ETB EUR FJD FKP GBP GEL GHS GIP GMD GNF GTQ "
    "GYD HKD HNL HTG HUF IDR ILS INR IQD IRR ISK JMD JOD JPY KES KGS KHR KMF "
    "KPW KRW KWD KYD KZT LAK LBP LKR LRD LSL LYD MAD MDL MGA MKD MMK MNT MOP "
    "MRU MUR MVR MWK MXN MXV MYR MZN NAD NGN NIO NOK NPR NZD OMR PAB PEN PGK "
    "PHP PKR PLN PYG QAR RON RSD RUB RWF SAR SBD SCR SDG SEK SGD SHP SLE SOS "
    "SRD SSP STN SVC SYP SZL THB TJS TMT TND TOP TRY TTD TWD TZS UAH UGX USD "
    "USN UYI UYU UYW UZS VED VES VND VUV WST XAF XAG XAU XBA XBB XBC XBD XCD "
    "XCG XDR XOF XPD XPF XPT XSU XTS XUA XXX YER ZAR ZMW ZWG "
    "ADP ATS BEF BYR CYP DEM EEK ESP FIM FRF GRD HRK IEP ITL LTL LUF LVL MRO "
    "MTL NLG PTE ROL SLL SKK STD TRL VEF ZMK ZWL".split()
)


def _currency(value: str) -> str:
    if value not in _CURRENCIES:
        raise ValueError("Unbekannter ISO-4217-Code")
    return value


def _isin(value: str) -> str:
    if not re.fullmatch(r"[A-Z]{2}[A-Z0-9]{9}[0-9]", value):
        raise ValueError("Ungültiges ISIN-Format")
    digits = "".join(str(ord(char) - 55) if char.isalpha() else char for char in value)
    total = 0
    for index, digit in enumerate(reversed(digits)):
        number = int(digit) * (2 if index % 2 else 1)
        total += number // 10 + number % 10
    if total % 10:
        raise ValueError("Ungültige ISIN-Prüfziffer")
    return value


def _endpoint(value: str) -> str:
    # Keine Heuristik für geheime Query-Schlüssel: alle Queries zurückweisen.
    if any(char in value for char in "?#@") or any(char.isspace() for char in value):
        raise ValueError("Endpunkt muss ohne Query, Fragment oder Zugangsdaten sein")
    if "://" in value:
        parsed = urlsplit(value)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise ValueError("Ungültige HTTP(S)-URL")
    elif not re.fullmatch(r"[A-Za-z0-9_./-]+", value):
        raise ValueError("Ungültiger Provider-Endpunkt")
    return value


def _url(value: str) -> str:
    _endpoint(value)
    if urlsplit(value).scheme not in {"http", "https"}:
        raise ValueError("HTTP(S)-URL erforderlich")
    return value


def _raw_path(value: str) -> str:
    if "\\" in value or ":" in value or any(part in {"", ".", ".."} for part in value.split("/")):
        raise ValueError("Archivpfad muss relativ und ohne Traversierung sein")
    return value


Text = Annotated[str, StringConstraints(min_length=1, pattern=r"\S")]
Cik = Annotated[str, BeforeValidator(_cik), StringConstraints(pattern=r"^[0-9]{10}$")]
Currency = Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$"), AfterValidator(_currency)]
Isin = Annotated[str, AfterValidator(_isin)]
Accession = Annotated[str, StringConstraints(pattern=r"^[0-9]{10}-[0-9]{2}-[0-9]{6}$")]
Sha256 = Annotated[str, StringConstraints(pattern=r"^[0-9a-fA-F]{64}$")]
UtcTimestamp = Annotated[AwareDatetime, AfterValidator(_utc)]
ExactDecimal = Annotated[Decimal, BeforeValidator(_decimal_input), Field(allow_inf_nan=False)]
PositiveInt = Annotated[int, Field(strict=True, gt=0)]
NonnegativeInt = Annotated[int, Field(strict=True, ge=0)]
Endpoint = Annotated[Text, AfterValidator(_endpoint)]
PublicUrl = Annotated[Text, AfterValidator(_url)]
RawPath = Annotated[Text, AfterValidator(_raw_path)]


class ContractModel(BaseModel):
    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        validate_default=True,
        json_schema_extra={"x-contract-version": CONTRACT_VERSION},
    )


class Provider(StrEnum):
    SEC = "sec"
    YFINANCE = "yfinance"
    IR = "ir"
    MANUAL = "manual"


class SnapshotStatus(StrEnum):
    SUCCESS = "success"
    HTTP_ERROR = "http_error"
    SOURCE_ERROR = "source_error"


class PriceBasis(StrEnum):
    UNADJUSTED = "unadjusted"
    SPLIT_ADJUSTED = "split_adjusted"
    SPLIT_AND_DIVIDEND_ADJUSTED = "split_and_dividend_adjusted"


class Company(ContractModel):
    id: Text
    name: Text
    cik: Cik
    reporting_currency: Currency
    lei: Annotated[str, StringConstraints(pattern=r"^[A-Z0-9]{20}$")] | None = None
    sector: Text | None = None


class Security(ContractModel):
    id: Text
    company_id: Text
    share_class: Text
    trading_currency: Currency
    isin: Isin | None = None
    mic: Annotated[str, StringConstraints(pattern=r"^[A-Z0-9]{4}$")] | None = None


class TickerAssignment(ContractModel):
    security_id: Text
    ticker: Text
    exchange: Text
    valid_from: date
    valid_to: date | None = None

    @model_validator(mode="after")
    def validate_interval(self) -> Self:
        if self.valid_to is not None and self.valid_to <= self.valid_from:
            raise ValueError("Ticker-Zeitraum muss eine positive Länge haben")
        return self


StructureEventKind = Literal[
    "merger", "spin_off", "split_up", "absorption", "reorganization", "other"
]


class CompanyLink(ContractModel):
    """Belegter Übergang zwischen Emittenten; ``kind``/``effective_on`` None = unbekannt (1.2.0)."""

    predecessor_id: Text
    successor_id: Text
    reason: Text
    origin: Literal["official_filing", "manual_confirmed"]
    kind: StructureEventKind | None = None
    effective_on: date | None = None

    @model_validator(mode="after")
    def validate_link(self) -> Self:
        if self.predecessor_id == self.successor_id:
            raise ValueError("Vorgänger und Nachfolger müssen verschieden sein")
        return self


class IssuerCikLink(ContractModel):
    """Zeitlich begrenzte CIK eines Emittenten (issuer_id = Company.id), [von, bis)."""

    issuer_id: Text
    cik: Cik
    valid_from: date
    valid_to: date | None = None
    origin: Literal["official_filing", "manual_confirmed"]
    evidence: Text

    @model_validator(mode="after")
    def validate_interval(self) -> Self:
        if self.valid_to is not None and self.valid_to <= self.valid_from:
            raise ValueError("CIK-Zeitraum muss eine positive Länge haben")
        return self


class HistoryContinuity(ContractModel):
    """Belegte Vergleichbarkeit zweier CIK-Abschnitte; ohne Eintrag nicht vergleichbar."""

    from_issuer_id: Text
    from_cik: Cik
    to_issuer_id: Text
    to_cik: Cik
    comparable: Annotated[bool, Field(strict=True)]
    same_reporting_entity: Annotated[bool, Field(strict=True)]
    no_structural_break: Annotated[bool, Field(strict=True)]
    reason: Text
    evidence: Text

    @model_validator(mode="after")
    def validate_continuity(self) -> Self:
        if (self.from_issuer_id, self.from_cik) == (self.to_issuer_id, self.to_cik):
            raise ValueError("Vergleichbarkeit benötigt zwei verschiedene Abschnitte")
        if self.comparable and not (self.same_reporting_entity and self.no_structural_break):
            raise ValueError(
                "Vergleichbar nur bei gleicher Berichtseinheit und ohne strukturellen Bruch"
            )
        return self


class SourceSnapshot(ContractModel):
    id: Text
    provider: Provider
    endpoint: Endpoint
    fetched_at: UtcTimestamp
    sha256: Sha256
    byte_count: NonnegativeInt
    raw_path: RawPath
    status: SnapshotStatus
    library_version: Text | None = None
    http_status: Annotated[int, Field(strict=True, ge=100, le=599)] | None = None


class Provenance(ContractModel):
    snapshot_id: Text
    provider: Provider
    original_field: Text
    retrieved_at: UtcTimestamp
    accession: Accession | None = None
    filed_at: UtcTimestamp | None = None


class Filing(ContractModel):
    accession: Accession
    cik: Cik
    form: Text
    period_end: date
    filed_at: UtcTimestamp
    primary_document: Text
    url: PublicUrl
    sha256: Sha256 | None = None


class MissingValue(ContractModel):
    reason: Literal["not_reported", "not_applicable", "source_error"]


class FinancialFact(ContractModel):
    company_id: Text
    taxonomy: Text
    concept: Text
    value: ExactDecimal | MissingValue
    unit: Text
    currency: Currency | None = None
    period_start: date | None = None
    period_end: date
    fiscal_year: PositiveInt
    fiscal_period: Literal["FY", "Q1", "Q2", "Q3", "Q4"]
    form: Text
    accession: Accession
    filed_at: UtcTimestamp
    provenance: Provenance

    @model_validator(mode="after")
    def validate_period(self) -> Self:
        if self.period_start is not None and self.period_start > self.period_end:
            raise ValueError("Periodenbeginn darf nicht nach Periodenende liegen")
        return self


class PriceBar(ContractModel):
    security_id: Text
    trading_day: date
    open: ExactDecimal | None = None
    high: ExactDecimal | None = None
    low: ExactDecimal | None = None
    close: ExactDecimal | None = None
    volume: NonnegativeInt | None = None
    price_basis: PriceBasis
    currency: Currency
    delayed: Annotated[bool, Field(strict=True)]
    provenance: Provenance


class CorporateAction(ContractModel):
    security_id: Text
    kind: Literal["split", "cash_dividend"]
    ex_date: date
    split_numerator: PositiveInt | None = None
    split_denominator: PositiveInt | None = None
    dividend: ExactDecimal | None = None
    currency: Currency | None = None
    provenance: Provenance

    @model_validator(mode="after")
    def validate_action(self) -> Self:
        if self.kind == "split":
            if self.split_numerator is None or self.split_denominator is None:
                raise ValueError("Split benötigt Zähler und Nenner")
            if self.dividend is not None or self.currency is not None:
                raise ValueError("Split darf keine Dividendenfelder enthalten")
        else:
            if self.dividend is None or self.currency is None:
                raise ValueError("Bardividende benötigt Betrag und Währung")
            if self.split_numerator is not None or self.split_denominator is not None:
                raise ValueError("Bardividende darf kein Split-Verhältnis enthalten")
        return self
