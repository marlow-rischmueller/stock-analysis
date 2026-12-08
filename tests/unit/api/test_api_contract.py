"""M2.8 contract snapshot: hand written paths, methods and required fields (version 1.0.0).

A change here is a deliberate contract change and must come with a version decision.
"""

EXPECTED_OPERATIONS = {
    ("/api/v1/health", "get"),
    ("/api/v1/companies", "get"),
    ("/api/v1/companies/{company_id}", "get"),
    ("/api/v1/companies/{company_id}/facts", "get"),
    ("/api/v1/companies/{company_id}/ir-sources", "get"),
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
    "ErrorResponse": {"error"},
    "ErrorDetail": {"code", "message"},
}

SUCCESS_SCHEMAS = {
    ("/api/v1/health", "get"): "HealthResponse",
    ("/api/v1/companies", "get"): "CompaniesResponse",
    ("/api/v1/companies/{company_id}", "get"): "CompanyResponse",
    ("/api/v1/companies/{company_id}/facts", "get"): "FactsResponse",
    ("/api/v1/companies/{company_id}/ir-sources", "get"): "IrSourcesResponse",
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
    assert doc["info"]["version"] == "1.0.0"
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
