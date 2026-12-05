"""M1.5: unabhängige synthetische Erwartungen; kein echtes HTTP."""

import copy
import hashlib
import json
from http.client import IncompleteRead, RemoteDisconnected
from pathlib import Path
from urllib.error import HTTPError, URLError

import pytest

from spikes.ollama.contracts import load_tasks, schema_valid
from spikes.ollama.run import Response, run
from spikes.ollama.score import evaluate, report

EXAMPLES = Path("spikes/ollama/tasks/beispiel.json")
ANSWER = {
    "umsatz": 120,
    "personal": None,
    "widerspruch": False,
    "belege": [{"id": "A1", "zitat": "Der Umsatz beträgt 120 Millionen Euro."}],
}


@pytest.fixture
def task():
    return {
        "id": "umsatz",
        "typ": "extraktion",
        "texte": [{"id": "A1", "text": "Beispiel AG: Der Umsatz beträgt 120 Millionen Euro."}],
        "anweisung": "Umsatz und Personal nennen; fehlendes Personal als null.",
        "schema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["umsatz", "personal", "widerspruch", "belege"],
            "properties": {
                "umsatz": {"type": "number"},
                "personal": {"type": ["number", "null"]},
                "widerspruch": {"type": "boolean"},
                "belege": {
                    "type": "array",
                    "minItems": 1,
                    "items": {
                        "type": "object",
                        "required": ["id", "zitat"],
                        "additionalProperties": False,
                        "properties": {"id": {"type": "string"}, "zitat": {"type": "string"}},
                    },
                },
            },
        },
        "gold": {
            "felder": {"umsatz": {"wert": 120, "vergleich": "zahl"}},
            "erlaubte_beleg_ids": ["A1"],
            "fehlende_fakten": ["personal"],
            "widerspruch": False,
        },
    }


def write_tasks(tmp_path, task):
    path = tmp_path / "tasks.json"
    path.write_text(json.dumps({"version": 1, "tasks": [task]}), encoding="utf-8")
    return path


class Fake:
    def __init__(self, answers=None, failures=None):
        self.calls = []
        self.answers = iter(answers or [ANSWER] * 100)
        self.failures = list(failures or [])
        self.raw = b""

    def __call__(self, base, endpoint, payload, timeout):
        assert base == "http://ollama.test:11434"
        self.calls.append((endpoint, payload, timeout))
        if endpoint == "/api/chat":
            if self.failures:
                failure = self.failures.pop(0)
                if isinstance(failure, Exception):
                    raise failure
                return Response(failure, b'{"error":"synthetisch"}')
            answer = next(self.answers)
            content = answer if isinstance(answer, str) else json.dumps(answer)
            self.raw = (
                " {\n"
                + '"message": {"content": '
                + json.dumps(content)
                + '}, "eval_count":100,"eval_duration":2000000000,'
                + '"prompt_eval_count":20,"prompt_eval_duration":1000000000,'
                + '"total_duration":4000000000,"load_duration":1000000000} '
            ).encode()
            return Response(200, self.raw)
        data = {
            "/api/version": {"version": "synthetisch"},
            "/api/tags": {
                "models": [{"name": "m1", "digest": "abc"}, {"name": "m2", "digest": "def"}]
            },
            "/api/show": {"model_info": {"context_length": 8192}},
            "/api/ps": {
                "models": [{"name": "m1", "size": 10, "size_vram": 8, "context_length": 8192}]
            },
        }[endpoint]
        return Response(200, json.dumps(data).encode())


def test_full_points_and_independent_metrics(task):
    row = evaluate(task, json.dumps(ANSWER))
    assert row["punkte"] == 1
    assert row["schema_gueltig"] is True
    assert row["feldtreffer"] == 1
    assert row["belegfehler"] == 0
    assert row["halluzinationen"] == 0
    assert row["widerspruch_richtig"] is True


@pytest.mark.parametrize(
    "change, key, expected",
    [
        ({"belege": [{"id": "A1", "zitat": "Erfundener Umsatz."}]}, "belegfehler", 1),
        ({"belege": [{"id": "FALSCH", "zitat": "Der Umsatz"}]}, "belegfehler", 1),
        ({"personal": 500}, "halluzinationen", 1),
        ({"widerspruch": True}, "widerspruch_richtig", False),
        ({"umsatz": 121}, "feldtreffer", 0),
    ],
)
def test_bad_answers(task, change, key, expected):
    assert evaluate(task, json.dumps(ANSWER | change))[key] == expected


@pytest.mark.parametrize(
    "content", ["kein JSON", "NaN", "[]", '{"umsatz":true}', '{"umsatz":120,"umsatz":121}']
)
def test_invalid_json_or_schema(task, content):
    row = evaluate(task, content)
    assert row["schema_gueltig"] is False
    assert row["punkte"] == 0


def test_normalized_values(task):
    task["schema"]["properties"]["umsatz"] = {"type": ["string", "number"]}
    assert evaluate(task, json.dumps(ANSWER | {"umsatz": "120,00"}))["feldtreffer"] == 1
    task["gold"]["felder"] = {"umsatz": {"wert": "Beispiel AG", "vergleich": "text"}}
    assert evaluate(task, json.dumps(ANSWER | {"umsatz": " BEISPIEL  ag "}))["feldtreffer"] == 1


def test_archive_matrix_and_report(tmp_path, task):
    fake = Fake([ANSWER, ANSWER, ANSWER | {"umsatz": 121}])
    out = tmp_path / "run"
    run(out, "http://ollama.test:11434", ["m1"], write_tasks(tmp_path, task), repeat=3, client=fake)
    manifest = json.loads((out / "manifest.json").read_text())
    assert manifest["jobs"][0]["digest"] == "abc"
    assert [c[0] for c in fake.calls] == [
        "/api/version",
        "/api/tags",
        "/api/show",
        "/api/chat",
        "/api/ps",
        "/api/chat",
        "/api/ps",
        "/api/chat",
        "/api/ps",
    ]
    payload = fake.calls[3][1]
    assert payload["format"] == task["schema"]
    assert payload["stream"] is False
    assert payload["options"] == {"temperature": 0, "num_ctx": 8192}
    assert "gold" not in payload["messages"][1]["content"]
    assert all(c[2] == 300 for c in fake.calls)
    record = manifest["requests"][7]
    assert (out / record["path"]).read_bytes() == fake.raw
    rows = report(out, out / "bericht.md")
    assert len(rows) == 3
    assert rows[0]["tokens_s"] == 50
    assert rows[0]["auslagerung"] is True
    assert rows[0]["stabilitaet"] == pytest.approx(2 / 3)
    assert rows[0]["latenz_s"] == 4
    assert "Rangliste" in (out / "bericht.md").read_text(encoding="utf-8")
    assert (out / "bericht.csv").exists()


def test_variants_and_missing_ps_model(tmp_path, task):
    fake = Fake()
    out = tmp_path / "run"
    run(
        out,
        "http://ollama.test:11434",
        ["m1", "m2"],
        write_tasks(tmp_path, task),
        repeat=1,
        think="both",
        num_ctx=[8192, 16384],
        temperature=0.2,
        client=fake,
    )
    chats = [c[1] for c in fake.calls if c[0] == "/api/chat"]
    assert len(chats) == 8
    assert {c["think"] for c in chats} == {True, False}
    rows = report(out, out / "report.md")
    assert all(r["auslagerung"] is None for r in rows if r["modell"] == "m2")


@pytest.mark.parametrize(
    "failures, attempts",
    [
        ([TimeoutError(), TimeoutError()], 3),
        ([URLError("synthetisch")], 3),
        ([503, 503], 3),
        ([400], 2),
    ],
)
def test_retry_limit_and_continue(tmp_path, task, failures, attempts):
    fake = Fake(failures=failures)
    out = tmp_path / "run"
    run(out, "http://ollama.test:11434", ["m1"], write_tasks(tmp_path, task), repeat=2, client=fake)
    assert len([c for c in fake.calls if c[0] == "/api/chat"]) == attempts
    assert len([c for c in fake.calls if c[0] == "/api/ps"]) == 2
    manifest = json.loads((out / "manifest.json").read_text())
    assert len(manifest["jobs"]) == 2
    if len(failures) == 2 or failures == [400]:
        assert manifest["jobs"][0]["error"]
    assert not manifest["jobs"][1]["error"]


def test_archive_tampering_refused(tmp_path, task):
    out = tmp_path / "run"
    run(
        out,
        "http://ollama.test:11434",
        ["m1"],
        write_tasks(tmp_path, task),
        repeat=1,
        client=Fake(),
    )
    (out / "raw/000003.bin").write_bytes(b"{}")
    with pytest.raises(ValueError):
        report(out, out / "report.md")


def test_example_contracts_and_fail_closed(tmp_path, task):
    tasks = load_tasks(EXAMPLES)
    assert len(tasks) == 4
    assert {t["typ"] for t in tasks} == {
        "extraktion",
        "qualitativ",
        "klassifikation",
        "zusammenfassung",
    }
    task["schema"]["oneOf"] = []
    with pytest.raises(ValueError):
        load_tasks(write_tasks(tmp_path, task))


@pytest.mark.parametrize("mutation", ["version", "duplicate", "evidence", "mode"])
def test_invalid_contracts(tmp_path, task, mutation):
    data = {"version": 1, "tasks": [copy.deepcopy(task)]}
    if mutation == "version":
        data["version"] = 2
    elif mutation == "duplicate":
        data["tasks"].append(task)
    elif mutation == "evidence":
        data["tasks"][0]["gold"]["erlaubte_beleg_ids"] = ["absent"]
    else:
        data["tasks"][0]["gold"]["felder"]["umsatz"]["vergleich"] = "guess"
    path = tmp_path / "invalid.json"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        load_tasks(path)


@pytest.mark.parametrize(
    "url", ["", "file:///x", "http://user:pass@ollama.test", "http://ollama.test/?q=x"]
)
def test_bad_configuration_before_http(tmp_path, task, url):
    fake = Fake()
    with pytest.raises(ValueError):
        run(tmp_path / "run", url, ["m1"], write_tasks(tmp_path, task), client=fake)
    assert fake.calls == []


def test_schema_checks_nested_and_additional():
    schema = {
        "type": "array",
        "minItems": 1,
        "items": {"type": "integer", "minimum": 0, "maximum": 4},
    }
    assert schema_valid([0, 4], schema)
    assert not schema_valid([True], schema)
    assert not schema_valid([5], schema)
    assert not schema_valid([], schema)


def test_existing_output_refused(tmp_path, task):
    with pytest.raises(FileExistsError):
        run(
            tmp_path, "http://ollama.test:11434", ["m1"], write_tasks(tmp_path, task), client=Fake()
        )


def test_required_counterevidence(task):
    task["texte"].append({"id": "A2", "text": "Gegenbeleg."})
    task["gold"]["erlaubte_beleg_ids"].append("A2")
    task["gold"]["erforderliche_beleg_ids"] = ["A1", "A2"]
    assert evaluate(task, json.dumps(ANSWER))["belegfehler"] == 1


def test_metadata_in_markdown(tmp_path, task):
    out = tmp_path / "run"
    run(
        out,
        "http://ollama.test:11434",
        ["m1"],
        write_tasks(tmp_path, task),
        repeat=1,
        client=Fake(),
    )
    report(out, out / "report.md")
    text = (out / "report.md").read_text(encoding="utf-8")
    assert "Tokens/s" in text
    assert "50.0" in text
    assert "Auslagerung" in text


def test_no_overwriting_input_tasks(tmp_path, task):
    path = write_tasks(tmp_path, task)
    out = tmp_path / "run"
    run(out, "http://ollama.test:11434", ["m1"], path, repeat=1, client=Fake())
    with pytest.raises(ValueError):
        report(out, out / "manifest.json")


def test_no_path_escape():
    from spikes.ollama.contracts import safe_path

    with pytest.raises(ValueError):
        safe_path(Path("tmp/archive"), "../../escape")


def test_symlink_output_refused(tmp_path, task):
    from spikes.ollama.contracts import safe_path

    link = tmp_path / "link"
    try:
        link.symlink_to(tmp_path, target_is_directory=True)
    except OSError:
        pytest.skip("Windows erlaubt keine Symlinks ohne entsprechendes Recht")
    with pytest.raises(ValueError):
        safe_path(link, "escaped")


def test_invalid_api_response_recorded_and_continue(tmp_path, task):
    fake = Fake()

    def client(base, endpoint, payload, timeout):
        if endpoint == "/api/chat":
            return Response(200, b'{"error":"synthetisch"}')
        return fake(base, endpoint, payload, timeout)

    out = tmp_path / "run"
    run(
        out,
        "http://ollama.test:11434",
        ["m1"],
        write_tasks(tmp_path, task),
        repeat=3,
        client=client,
    )
    rows = report(out, out / "report.md")
    assert len(rows) == 3
    assert all(r["punkte"] == 0 and r["stabilitaet"] == 0 for r in rows)


def test_real_transport_is_mocked(monkeypatch):
    import io

    from spikes.ollama.run import http

    class Opened(io.BytesIO):
        status = 200

    class Opener:
        def open(self, request, timeout):
            assert request.full_url == "http://ollama.test:11434/api/chat"
            assert request.get_method() == "POST"
            assert json.loads(request.data) == {"stream": False}
            assert timeout == 123
            return Opened(b'  {"ok":true}\n')

    monkeypatch.setattr("spikes.ollama.run.build_opener", lambda *args: Opener())
    response = http("http://ollama.test:11434", "/api/chat", {"stream": False}, 123)
    assert response.body == b'  {"ok":true}\n'


def test_cli_env_and_options_without_dotenv(monkeypatch, tmp_path):
    from spikes.ollama.run import main

    called = []
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://ollama.test:11434")
    monkeypatch.setattr(
        "sys.argv",
        [
            "run",
            "--models",
            "m1",
            "m2",
            "--tasks",
            "tasks.json",
            "--out",
            str(tmp_path),
            "--think",
            "both",
            "--num-ctx",
            "8192",
            "16384",
            "--timeout",
            "22",
            "--repeat",
            "4",
        ],
    )
    monkeypatch.setattr(
        "spikes.ollama.run.run", lambda *args, **kwargs: called.append((args, kwargs))
    )
    main()
    assert called[0][0][1] == "http://ollama.test:11434"
    assert called[0][0][2] == ["m1", "m2"]
    assert called[0][1]["num_ctx"] == [8192, 16384]
    assert called[0][1]["timeout"] == 22
    assert called[0][1]["repeat"] == 4


def test_disk_failure_is_not_retried_as_network(monkeypatch, tmp_path, task):
    tasks_path = write_tasks(tmp_path, task)
    fake = Fake()

    def broken_write(self, data):
        raise OSError("synthetischer Dateifehler")

    monkeypatch.setattr(Path, "write_bytes", broken_write)
    with pytest.raises(OSError):
        run(tmp_path / "run", "http://ollama.test:11434", ["m1"], tasks_path, client=fake)
    assert len(fake.calls) == 1


def test_json_schema_numeric_equality():
    assert schema_valid(1.0, {"type": "integer"})
    assert schema_valid(1.0, {"type": "number", "enum": [1]})
    assert not schema_valid(True, {"type": "boolean", "enum": [1]})


def test_nonfinite_json_exponent(task):
    content = json.dumps(ANSWER).replace('"umsatz": 120', '"umsatz": 1e999')
    assert evaluate(task, content)["json_gueltig"] is False


@pytest.mark.parametrize("endpoint", ["/api/tags", "/api/ps", "/api/chat"])
def test_malformed_api_shape_continues(tmp_path, task, endpoint):
    fake = Fake()

    def client(base, path, payload, timeout):
        if path == endpoint:
            return Response(200, b'{"models":"kein-array"}')
        return fake(base, path, payload, timeout)

    out = tmp_path / "run"
    run(
        out,
        "http://ollama.test:11434",
        ["m1"],
        write_tasks(tmp_path, task),
        repeat=2,
        client=client,
    )
    manifest = json.loads((out / "manifest.json").read_text())
    assert manifest["status"] == "beendet"
    assert all(r["error"] for r in manifest["requests"] if r["endpoint"] == endpoint)
    assert len(report(out, out / "report.md")) == 2


@pytest.mark.parametrize(
    "endpoint", ["/api/version", "/api/tags", "/api/show", "/api/chat", "/api/ps"]
)
@pytest.mark.parametrize("failures", [1, 2])
def test_incomplete_read_retries_archives_and_continues(tmp_path, task, endpoint, failures):
    fake = Fake()
    partials = [b' \n{"abgeschnitten":', b"\xff\x00 zweiter Teil"]
    calls = []

    def client(base, path, payload, timeout):
        if path == endpoint:
            calls.append(path)
            if len(calls) <= failures:
                raise IncompleteRead(partials[len(calls) - 1], 100)
        return fake(base, path, payload, timeout)

    out = tmp_path / "run"
    run(
        out,
        "http://ollama.test:11434",
        ["m1"],
        write_tasks(tmp_path, task),
        repeat=2,
        client=client,
    )
    manifest = json.loads((out / "manifest.json").read_text())
    failed = [r for r in manifest["requests"] if r["endpoint"] == endpoint and r["error"]]
    assert len(failed) == failures
    assert len(calls) == (3 if endpoint in ("/api/chat", "/api/ps") else 2)
    for record, partial in zip(failed, partials, strict=False):
        assert record["error"] == "Netzwerk/Timeout"
        assert record["status"] is None  # Der injizierte Fehler kennt keinen HTTP-Status.
        assert (out / record["path"]).read_bytes() == partial
        assert record["sha256"] == hashlib.sha256(partial).hexdigest()
        assert record["size"] == len(partial)
    assert manifest["status"] == "beendet"
    assert len(manifest["jobs"]) == 2
    assert bool(manifest["jobs"][0]["error"]) == (endpoint == "/api/chat" and failures == 2)
    assert manifest["jobs"][1]["error"] is None
    assert len(report(out, out / "report.md")) == 2


@pytest.mark.parametrize(
    "failure", [IncompleteRead, RemoteDisconnected, ConnectionResetError, TimeoutError]
)
@pytest.mark.parametrize("http_status", [200, 503, 400])
def test_http_body_read_errors_preserve_received_bytes(
    monkeypatch, tmp_path, task, failure, http_status
):
    """Beide urllib-Lesepfade, ohne Socket: erster Job scheitert, zweiter gelingt."""
    from spikes.ollama.run import http

    prefix = b' \n{"message":'
    tail = b"\xff\x00 Rest" if failure is IncompleteRead else b""
    opened = []
    fake = Fake()

    class BrokenBody:
        status = http_status

        def __init__(self):
            self.reads = 0
            self.closed = False
            opened.append(self)

        def read(self, *args):
            self.reads += 1
            if self.reads == 1:
                return prefix
            if failure is IncompleteRead:
                raise IncompleteRead(tail, 100)
            raise failure("synthetischer fremder Exception-Text")

        read1 = read

        def __enter__(self):
            return self

        def __exit__(self, *args):
            self.close()

        def close(self):
            self.closed = True

    class Opener:
        def open(self, request, timeout):
            body = BrokenBody()
            if http_status >= 400:
                raise HTTPError(request.full_url, http_status, "synthetisch", {}, body)
            return body

    monkeypatch.setattr("spikes.ollama.run.build_opener", lambda *args: Opener())

    def client(base, endpoint, payload, timeout):
        if endpoint == "/api/chat" and len(opened) < 2:
            return http(base, endpoint, payload, timeout)
        return fake(base, endpoint, payload, timeout)

    out = tmp_path / "run"
    run(
        out,
        "http://ollama.test:11434",
        ["m1"],
        write_tasks(tmp_path, task),
        repeat=2,
        client=client,
    )
    manifest = json.loads((out / "manifest.json").read_text())
    attempts = [r for r in manifest["requests"] if r["endpoint"] == "/api/chat"]
    assert len(attempts) == 3
    for record in attempts[:2]:
        assert record["status"] == http_status
        assert record["error"] == "Netzwerk/Timeout"
        assert (out / record["path"]).read_bytes() == prefix + tail
        assert record["sha256"] == hashlib.sha256(prefix + tail).hexdigest()
        assert record["size"] == len(prefix + tail)
    assert all(body.closed for body in opened)
    assert manifest["jobs"][0]["error"] == "Netzwerk/Timeout"
    assert manifest["jobs"][1]["error"] is None
    assert "synthetischer fremder Exception-Text" not in (out / "manifest.json").read_text()
    rows = report(out, out / "report.md")
    assert rows[0]["punkte"] == 0
    assert rows[1]["punkte"] == 1


def test_premature_eof_with_content_length(monkeypatch):
    """Echtes HTTPResponse-Parsing auf Bytes, ohne Socket oder Fake-read-Methode."""
    import io
    from http.client import HTTPResponse

    from spikes.ollama.run import http

    class Socket:
        def makefile(self, *args):
            return io.BytesIO(b"HTTP/1.1 200 OK\r\nContent-Length: 20\r\n\r\nabc")

    class Opener:
        def open(self, request, timeout):
            response = HTTPResponse(Socket())
            response.begin()
            return response

    monkeypatch.setattr("spikes.ollama.run.build_opener", lambda *args: Opener())
    response = http("http://ollama.test:11434", "/api/version", None, 300)
    assert response.body == b"abc"
    assert response.read_error is True
