"""M2.8/M2.19 contract snapshot: hand written paths, methods and required fields (1.1.0).

1.1.0 (M2.19) is additive: securities, prices and quality as of a point in time.

A change here is a deliberate contract change and must come with a version decision.
"""

EXPECTED_OPERATIONS = {
    ("/api/v1/health", "get"),
    ("/api/v1/companies", "get"),
    ("/api/v1/companies/{company_id}", "get"),
    ("/api/v1/companies/{company_id}/facts", "get"),
    ("/api/v1/companies/{company_id}/ir-sources", "get"),
    ("/api/v1/companies/{company_id}/securities", "get"),
    ("/api/v1/companies/{company_id}/quality", "get"),
    ("/api/v1/securities/{security_id}/prices", "get"),
    ("/api/v1/jobs", "get"),
    ("/api/v1/jobs/status", "get"),
    ("/api/v1/mass-intake", "get"),
    ("/api/v1/mass-intake/approve", "post"),
    ("/api/v1/mass-intake/revoke", "post"),
}

EXPECTED_REQUIRED = {
    "HealthResponse": {"status", "contract_version", "software_version"},
    "CompanyResponse": {"id", "name", "cik", "reporting_currency", "lei", "sector"},
    "CompaniesResponse": {"items"},
    "ProvenanceResponse": {
        "snapshot_id",
        "provider",
        "original_field",
        "retrieved_at",
        "accession",
        "filed_at",
    },
    "FactResponse": {
        "company_id",
        "taxonomy",
        "concept",
        "value",
        "missing_reason",
        "unit",
        "currency",
        "period_start",
        "period_end",
        "fiscal_year",
        "fiscal_period",
        "form",
        "accession",
        "filed_at",
        "provenance",
    },
    "FactsResponse": {"company_id", "as_of", "items"},
    "IrSourceResponse": {
        "company_id",
        "url",
        "kind",
        "status",
        "origin",
        "origin_reference",
        "valid_from",
        "valid_to",
        "verified_at",
        "verified_by",
        "note",
        "recorded_at",
        "mode",
        "retroactive",
    },
    "IrCoverageResponse": {
        "company_id",
        "day",
        "status",
        "source_count",
        "mode",
        "retroactive_count",
        "retroactively_removed_count",
    },
    "IrSourcesResponse": {"company_id", "day", "mode", "coverage", "items"},
    "JobResponse": {
        "id",
        "kind",
        "key",
        "company_id",
        "provider",
        "priority",
        "next_run",
        "trigger",
        "status",
        "attempts",
        "last_attempt",
        "last_success",
        "error",
    },
    "JobsResponse": {"items"},
    "JobStatusResponse": {
        "kind",
        "key",
        "status",
        "last_attempt",
        "last_success",
        "next_run",
        "error",
    },
    "MassIntakeResponse": {"approved", "changed_at"},
    "SecurityResponse": {"id", "company_id", "share_class", "trading_currency", "isin", "mic"},
    "SecuritiesResponse": {"company_id", "items"},
    "PriceResponse": {
        "security_id",
        "trading_day",
        "open",
        "high",
        "low",
        "close",
        "volume",
        "price_basis",
        "currency",
        "delayed",
        "provenance",
    },
    "PricesResponse": {"security_id", "basis", "as_of", "from_day", "to_day", "items"},
    "VersionsResponse": {"service", "normalization", "quality", "history"},
    "IdentityRefResponse": {"kind", "key"},
    "SegmentResponse": {
        "issuer_id",
        "cik",
        "valid_from",
        "valid_to",
        "boundary",
        "reason",
        "gap_days",
    },
    "SeriesResponse": {"series", "series_id", "current", "ciks", "fact_count", "segments"},
    "PeriodResponse": {"kind", "start", "end", "fiscal_year", "quarter", "calendar_issue"},
    "MeasurementResponse": {"key", "value"},
    "FindingResponse": {
        "rule_id",
        "severity",
        "status",
        "metric",
        "period",
        "measured",
        "tolerance",
        "reason",
        "provenance",
        "affected_periods",
    },
    "ComponentResponse": {
        "name",
        "score",
        "weight",
        "effective_weight",
        "formula",
        "inputs",
        "reason",
    },
    "QualityAssessmentResponse": {
        "quality_version",
        "score",
        "coverage",
        "weights_validated",
        "valuation_blocked",
        "blocking_reasons",
        "components",
        "findings",
    },
    "QualityResponse": {
        "company_id",
        "as_of",
        "versions",
        "identity_basis",
        "lookback_risk",
        "recorded_unknown",
        "series",
        "unassigned_fact_count",
        "security_id",
        "security_note",
        "price_basis",
        "price_count",
        "action_count",
        "schedule_note",
        "quality",
        "quality_note",
    },
    "ErrorResponse": {"error"},
    "ErrorDetail": {"code", "message"},
}

SUCCESS_SCHEMAS = {
    ("/api/v1/health", "get"): "HealthResponse",
    ("/api/v1/companies", "get"): "CompaniesResponse",
    ("/api/v1/companies/{company_id}", "get"): "CompanyResponse",
    ("/api/v1/companies/{company_id}/facts", "get"): "FactsResponse",
    ("/api/v1/companies/{company_id}/ir-sources", "get"): "IrSourcesResponse",
    ("/api/v1/companies/{company_id}/securities", "get"): "SecuritiesResponse",
    ("/api/v1/companies/{company_id}/quality", "get"): "QualityResponse",
    ("/api/v1/securities/{security_id}/prices", "get"): "PricesResponse",
    ("/api/v1/jobs", "get"): "JobsResponse",
    ("/api/v1/jobs/status", "get"): "JobStatusResponse",
    ("/api/v1/mass-intake", "get"): "MassIntakeResponse",
    ("/api/v1/mass-intake/approve", "post"): "MassIntakeResponse",
    ("/api/v1/mass-intake/revoke", "post"): "MassIntakeResponse",
}


def schema(client):
    return client.get("/api/v1/openapi.json").json()


def test_info_version_and_exact_operations(client):
    doc = schema(client)
    assert doc["info"]["version"] == "1.1.0"
    got = {(path, method) for path, item in doc["paths"].items() for method in item}
    assert got == EXPECTED_OPERATIONS


def test_required_fields_per_schema_are_exact_and_closed(client):
    schemas = schema(client)["components"]["schemas"]
    for name, required in EXPECTED_REQUIRED.items():
        assert set(schemas[name]["required"]) == required, name
        assert schemas[name]["additionalProperties"] is False, name
        assert set(schemas[name]["properties"]) == required, name


def test_success_response_schema_per_operation(client):
    paths = schema(client)["paths"]
    for (path, method), name in SUCCESS_SCHEMAS.items():
        ref = paths[path][method]["responses"]["200"]["content"]["application/json"]["schema"]
        assert ref == {"$ref": f"#/components/schemas/{name}"}, (path, method)


def test_decimal_values_are_typed_as_string(client):
    value = schema(client)["components"]["schemas"]["FactResponse"]["properties"]["value"]
    assert {"type": "string"} in value["anyOf"] and {"type": "null"} in value["anyOf"]


def test_new_decimal_fields_are_typed_as_string(client):
    schemas = schema(client)["components"]["schemas"]
    for name, field in (
        ("PriceResponse", "close"),
        ("QualityAssessmentResponse", "score"),
        ("ComponentResponse", "score"),
        ("FindingResponse", "tolerance"),
        ("MeasurementResponse", "value"),
    ):
        prop = schemas[name]["properties"][field]
        assert {"type": "string"} in prop["anyOf"] and {"type": "null"} in prop["anyOf"], name
    for name, field in (
        ("QualityAssessmentResponse", "coverage"),
        ("ComponentResponse", "effective_weight"),
    ):
        assert schemas[name]["properties"][field]["type"] == "string", name
