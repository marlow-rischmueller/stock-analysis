"""Aufgabenvertrag und bewusst begrenzter JSON-Schema-Prüfer v1."""

import json
import math
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Section(Contract):
    id: str = Field(min_length=1)
    text: str = Field(min_length=1)


class Rule(Contract):
    wert: Any
    vergleich: Literal["exakt", "zahl", "text"]


class Gold(Contract):
    felder: dict[str, Rule]
    erlaubte_beleg_ids: list[str]
    erforderliche_beleg_ids: list[str] = Field(default_factory=list)
    fehlende_fakten: list[str]
    widerspruch: bool


class Task(Contract):
    id: str = Field(min_length=1)
    typ: Literal["extraktion", "qualitativ", "klassifikation", "zusammenfassung"]
    texte: list[Section] = Field(min_length=1)
    anweisung: str = Field(min_length=1)
    schema_: dict[str, Any] = Field(alias="schema")
    gold: Gold


class TaskSet(Contract):
    version: Literal[1]
    tasks: list[Task] = Field(min_length=1)


def parse_json(raw: str | bytes) -> Any:
    def pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in items:
            if key in result:
                raise ValueError("Doppelter JSON-Schlüssel.")
            result[key] = value
        return result

    def constant(value: str) -> Any:
        raise ValueError("Nicht endliche JSON-Zahl.")

    def finite_float(value: str) -> float:
        number = float(value)
        if not math.isfinite(number):
            raise ValueError("Nicht endliche JSON-Zahl.")
        return number

    return json.loads(
        raw, object_pairs_hook=pairs, parse_constant=constant, parse_float=finite_float
    )


def json_equal(left: Any, right: Any) -> bool:
    if type(left) in (int, float) and type(right) in (int, float):
        return bool(left == right)
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(json_equal(v, right[k]) for k, v in left.items())
    if isinstance(left, list):
        return len(left) == len(right) and all(
            json_equal(a, b) for a, b in zip(left, right, strict=True)
        )
    return bool(left == right)


TYPES = {"object", "array", "string", "number", "integer", "boolean", "null"}
KEYS = {
    "type",
    "properties",
    "required",
    "additionalProperties",
    "items",
    "enum",
    "const",
    "minimum",
    "maximum",
    "minItems",
    "maxItems",
    "minLength",
    "maxLength",
    "title",
    "description",
    "$schema",
}


def check_schema(schema: dict[str, Any]) -> None:
    """Unbekannte Schlüssel nie still ignorieren (kein vollständiger Draft-Validator)."""
    if not isinstance(schema, dict) or set(schema) - KEYS or "type" not in schema:
        raise ValueError("Nicht unterstütztes JSON-Schema.")
    kinds = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
    if not kinds or any(not isinstance(k, str) or k not in TYPES for k in kinds):
        raise ValueError("Unbekannter Schematyp.")
    for key in ("minimum", "maximum"):
        if key in schema and (
            type(schema[key]) not in (int, float) or not math.isfinite(schema[key])
        ):
            raise ValueError("Ungültige Zahlengrenze.")
    for key in ("minItems", "maxItems", "minLength", "maxLength"):
        if key in schema and (type(schema[key]) is not int or schema[key] < 0):
            raise ValueError("Ungültige Längengrenze.")
    if "enum" in schema and (not isinstance(schema["enum"], list) or not schema["enum"]):
        raise ValueError("Ungültiges Enum.")
    if "additionalProperties" in schema and type(schema["additionalProperties"]) is not bool:
        raise ValueError("additionalProperties unterstützt nur bool.")
    props = schema.get("properties", {})
    required = schema.get("required", [])
    if (
        not isinstance(props, dict)
        or not isinstance(required, list)
        or any(not isinstance(k, str) or k not in props for k in required)
    ):
        raise ValueError("Ungültige Objektfelder.")
    for child in props.values():
        check_schema(child)
    if "array" in kinds and "items" not in schema:
        raise ValueError("Array benötigt items.")
    if "items" in schema:
        check_schema(schema["items"])


def schema_valid(value: Any, schema: dict[str, Any]) -> bool:
    kinds = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
    matches = {
        "null": value is None,
        "boolean": type(value) is bool,
        "integer": type(value) is int or (type(value) is float and value.is_integer()),
        "number": type(value) is int or (type(value) is float and math.isfinite(value)),
        "string": isinstance(value, str),
        "array": isinstance(value, list),
        "object": isinstance(value, dict),
    }
    if not any(matches[k] for k in kinds):
        return False
    # JSON-Vergleich unterscheidet true und 1, anders als Python ==.
    if "enum" in schema and not any(json_equal(value, v) for v in schema["enum"]):
        return False
    if "const" in schema and not json_equal(value, schema["const"]):
        return False
    if isinstance(value, dict):
        props = schema.get("properties", {})
        if any(k not in value for k in schema.get("required", [])):
            return False
        if schema.get("additionalProperties") is False and set(value) - props.keys():
            return False
        if any(not schema_valid(v, props[k]) for k, v in value.items() if k in props):
            return False
    if isinstance(value, list):
        if not all(schema_valid(v, schema["items"]) for v in value):
            return False
    for kind, lower, upper in ((list, "minItems", "maxItems"), (str, "minLength", "maxLength")):
        if isinstance(value, kind) and not schema.get(lower, 0) <= len(value) <= schema.get(
            upper, float("inf")
        ):
            return False
    if type(value) in (int, float):
        return bool(
            schema.get("minimum", -float("inf")) <= value <= schema.get("maximum", float("inf"))
        )
    return True


def load_tasks(path: Path) -> list[dict[str, Any]]:
    paths = sorted(path.glob("*.json")) if path.is_dir() else [path]
    tasks: list[dict[str, Any]] = []
    for source in paths:
        data = TaskSet.model_validate(parse_json(source.read_bytes()))
        for item in data.tasks:
            task = item.model_dump(by_alias=True)
            check_schema(task["schema"])
            if task["schema"]["type"] != "object":
                raise ValueError("Antwort muss ein Objekt sein.")
            ids = [s.id for s in item.texte]
            props = task["schema"].get("properties", {})
            fields = set(item.gold.felder) | set(item.gold.fehlende_fakten)
            if (
                len(ids) != len(set(ids))
                or not set(item.gold.erlaubte_beleg_ids) <= set(ids)
                or not set(item.gold.erforderliche_beleg_ids) <= set(item.gold.erlaubte_beleg_ids)
                or not fields <= set(props)
                or set(item.gold.felder) & set(item.gold.fehlende_fakten)
                or not {"belege", "widerspruch"} <= set(props)
            ):
                raise ValueError("Inkonsistenter Goldstandard.")
            tasks.append(task)
    if not tasks or len({t["id"] for t in tasks}) != len(tasks):
        raise ValueError("Leere Aufgaben oder doppelte Aufgaben-ID.")
    return tasks


def safe_path(root: Path, relative: str = ".") -> Path:
    """Keine Symlinks/Junctions und kein Verlassen des expliziten Archivordners."""
    root = root.absolute()
    path = root / relative
    for candidate in (path, *path.parents):
        if candidate.is_symlink() or candidate.is_junction():
            raise ValueError("Verknüpfungen sind gesperrt.")
    if not path.resolve().is_relative_to(root.resolve()):
        raise ValueError("Pfad außerhalb des Ausgabeordners.")
    return path
