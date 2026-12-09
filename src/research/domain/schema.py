"""Deterministischer JSON-Schema-Export: python -m research.domain.schema --out DIR."""

import argparse
import json
from pathlib import Path

from .models import (
    Company,
    CompanyLink,
    ContractModel,
    CorporateAction,
    Filing,
    FinancialFact,
    HistoryContinuity,
    IssuerCikLink,
    MissingValue,
    PriceBar,
    Provenance,
    Security,
    SourceSnapshot,
    TickerAssignment,
)

MODELS: tuple[type[ContractModel], ...] = (
    Company,
    Security,
    TickerAssignment,
    CompanyLink,
    IssuerCikLink,
    HistoryContinuity,
    SourceSnapshot,
    Provenance,
    Filing,
    FinancialFact,
    MissingValue,
    PriceBar,
    CorporateAction,
)


def export_schemas(out: Path) -> None:
    """Serialisierungs-Schemas beschreiben das verlustfreie JSON-Drahtformat."""
    out.mkdir(parents=True, exist_ok=True)
    for model in MODELS:
        content = json.dumps(
            model.model_json_schema(mode="serialization"),
            ensure_ascii=False,
            sort_keys=True,
            indent=2,
        )
        (out / f"{model.__name__}.json").write_text(content + "\n", encoding="utf-8", newline="\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Versionierte Domänen-Schemas exportieren")
    parser.add_argument("--out", type=Path, required=True)
    export_schemas(parser.parse_args().out)


if __name__ == "__main__":
    main()
