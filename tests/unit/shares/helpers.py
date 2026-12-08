"""Builder for small hand-written iXBRL documents (M2.15a tests)."""

from collections.abc import Sequence
from pathlib import Path

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "shares"
CIK = "0000123456"
ACCESSION = "0000123456-26-000001"
AXIS = "us-gaap:StatementClassOfStockAxis"
CONCEPT = "dei:EntityCommonStockSharesOutstanding"


def fixture_text(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="ascii")


def context(
    context_id: str,
    *,
    members: tuple[tuple[str, str], ...] = (),
    typed: tuple[str, ...] = (),
    instant: str = "2026-10-28",
    duration: tuple[str, str] | None = None,
    cik: str = CIK,
) -> str:
    explicit = "".join(
        f'<xbrldi:explicitMember dimension="{dim}">{member}</xbrldi:explicitMember>'
        for dim, member in members
    )
    typed_xml = "".join(
        f'<xbrldi:typedMember dimension="{dim}"><x:id>1</x:id></xbrldi:typedMember>'
        for dim in typed
    )
    segment = (
        f"<xbrli:segment>{explicit}{typed_xml}</xbrli:segment>" if explicit or typed_xml else ""
    )
    if duration is None:
        period = f"<xbrli:instant>{instant}</xbrli:instant>"
    else:
        period = (
            f"<xbrli:startDate>{duration[0]}</xbrli:startDate>"
            f"<xbrli:endDate>{duration[1]}</xbrli:endDate>"
        )
    return (
        f'<xbrli:context id="{context_id}"><xbrli:entity>'
        f'<xbrli:identifier scheme="http://www.sec.gov/CIK">{cik}</xbrli:identifier>'
        f"{segment}</xbrli:entity><xbrli:period>{period}</xbrli:period></xbrli:context>"
    )


def class_context(
    context_id: str, member: str, *, instant: str = "2026-10-28", cik: str = CIK
) -> str:
    return context(context_id, members=((AXIS, member),), instant=instant, cik=cik)


def fact(
    fact_id: str,
    context_ref: str,
    text: str,
    *,
    concept: str = CONCEPT,
    unit: str = "shares",
    fmt: str | None = "ixt:num-dot-decimal",
    scale: str | None = None,
    sign: str | None = None,
    decimals: str = "INF",
) -> str:
    attrs = [
        f'id="{fact_id}"',
        f'contextRef="{context_ref}"',
        f'name="{concept}"',
        f'unitRef="{unit}"',
        f'decimals="{decimals}"',
    ]
    if fmt is not None:
        attrs.append(f'format="{fmt}"')
    if scale is not None:
        attrs.append(f'scale="{scale}"')
    if sign is not None:
        attrs.append(f'sign="{sign}"')
    return f"<ix:nonFraction {' '.join(attrs)}>{text}</ix:nonFraction>"


def document(
    contexts: Sequence[str],
    visible: Sequence[str],
    hidden: Sequence[str] = (),
    body: str = "",
    namespaces: str = "",
) -> str:
    units = (
        '<xbrli:unit id="shares"><xbrli:measure>xbrli:shares</xbrli:measure></xbrli:unit>'
        '<xbrli:unit id="usd"><xbrli:measure>iso4217:USD</xbrli:measure></xbrli:unit>'
    )
    return (
        "<?xml version='1.0' encoding='ASCII'?>\n"
        '<html xmlns="http://www.w3.org/1999/xhtml" xmlns:ix="http://www.xbrl.org/2013/inlineXBRL"'
        f"{namespaces}>"
        '<head><title>t</title></head><body><div style="display:none"><ix:header>'
        f"<ix:hidden>{''.join(hidden)}</ix:hidden>"
        f"<ix:resources>{''.join(contexts)}{units}</ix:resources></ix:header></div>"
        f"<p>{'</p><p>'.join(visible)}</p>{body}</body></html>"
    )
