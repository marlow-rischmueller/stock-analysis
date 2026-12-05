"""Offline-Verträge: ausschließlich synthetische Konfiguration und Testadresse."""

import json
import logging
from pathlib import Path

import pytest

from research.config import ConfigurationError, ContactRedactionFilter, SecAccessBlocked, Settings


@pytest.fixture(autouse=True)
def isolated_environment(monkeypatch, tmp_path):
    # Keine geerbte App-Konfiguration und niemals die echte .env verwenden.
    monkeypatch.setattr("os.environ", {})
    monkeypatch.chdir(tmp_path)


def test_defaults():
    settings = Settings(_env_file=None)
    assert settings.model_dump() == {
        "data_dir": Path("var"),
        "sec_app_name": "AktienresearchPrivat",
        "sec_max_requests_per_second": 2.0,
        "ollama_base_url": "http://<OLLAMA-IP>:11434",
        "ollama_model": "<installed-model-tag>",
        "ollama_embed_model": "<installed-embedding-model-tag>",
        "ollama_timeout_seconds": 300.0,
        "ollama_max_concurrent_jobs": 1,
        "api_host": "127.0.0.1",
        "api_port": 8000,
        "ui_host": "127.0.0.1",
        "ui_port": 8501,
        "api_base_url": "http://127.0.0.1:8000",
        "http_timeout_seconds": 30.0,
        "http_max_retries": 3,
        "run_live_tests": False,
        "log_level": "INFO",
    }
    assert not settings.sec_live_available


def test_environment(monkeypatch):
    values = {
        "DATA_DIR": "offline-data",
        "SEC_APP_NAME": "TestApp",
        "SEC_CONTACT_EMAIL": "kontakt.test@example.invalid",
        "SEC_MAX_REQUESTS_PER_SECOND": "1.5",
        "OLLAMA_BASE_URL": "http://localhost:11434",
        "OLLAMA_MODEL": "test-model",
        "OLLAMA_EMBED_MODEL": "test-embed",
        "OLLAMA_TIMEOUT_SECONDS": "12.5",
        "OLLAMA_MAX_CONCURRENT_JOBS": "2",
        "API_HOST": "localhost",
        "API_PORT": "8100",
        "UI_HOST": "localhost",
        "UI_PORT": "8600",
        "API_BASE_URL": "http://localhost:8100",
        "HTTP_TIMEOUT_SECONDS": "5.5",
        "HTTP_MAX_RETRIES": "0",
        "RUN_LIVE_TESTS": "1",
        "LOG_LEVEL": "DEBUG",
    }
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    settings = Settings(_env_file=None)
    assert settings.data_dir == Path("offline-data")
    assert settings.sec_user_agent() == "TestApp kontakt.test@example.invalid"
    expected = dict(values)
    expected.pop("SEC_CONTACT_EMAIL")
    for key, value in expected.items():
        actual = getattr(settings, key.lower())
        if key == "RUN_LIVE_TESTS":
            assert actual is True
        else:
            assert str(actual) == value


@pytest.mark.parametrize(
    "contact, reason",
    [
        ("", "fehlt"),
        ("<kontakt-email>", "Platzhalter"),
        ("keine-adresse", "ungültig"),
        ("a@b", "ungültig"),
        ("a@b..invalid", "ungültig"),
        ("a b@example.invalid", "ungültig"),
        ("kontakt.test@example.invalid\r\nInjected: yes", "ungültig"),
    ],
)
def test_blocked_contact(contact, reason):
    settings = Settings(_env_file=None, sec_contact_email=contact)
    assert not settings.sec_live_available
    with pytest.raises(SecAccessBlocked, match=reason):
        settings.sec_user_agent()


def test_contact_never_serialized():
    contact = "kontakt.test@example.invalid"
    settings = Settings(_env_file=None, sec_contact_email=contact)
    assert settings.sec_live_available
    assert contact in settings.sec_user_agent()
    for output in (
        repr(settings),
        str(settings),
        str(settings.model_dump()),
        settings.model_dump_json(),
        str(settings.model_dump(mode="json")),
        str(settings.model_dump(include={"sec_contact_email"})),
    ):
        assert contact not in output
    assert settings.redact(f"User-Agent: {settings.sec_user_agent()}") == (
        "User-Agent: AktienresearchPrivat [REDACTED]"
    )


@pytest.mark.parametrize(
    "field, value",
    [
        ("api_port", "kontakt.test@example.invalid"),
        ("ui_port", 0),
        ("http_max_retries", -1),
        ("http_timeout_seconds", 0),
        ("sec_contact_email", {"bad": "kontakt.test@example.invalid"}),
        ("log_level", "bad"),
        ("sec_app_name", "bad\r\nheader"),
    ],
)
def test_validation_errors_are_safe(field, value):
    with pytest.raises(ConfigurationError) as caught:
        Settings(
            _env_file=None,
            **{field: value},
            **(
                {}
                if field == "sec_contact_email"
                else {"sec_contact_email": "kontakt.test@example.invalid"}
            ),
        )
    assert "kontakt.test@example.invalid" not in str(caught.value)
    assert "kontakt.test@example.invalid" not in repr(caught.value)


def test_explicit_synthetic_dotenv_and_environment_precedence(tmp_path, monkeypatch):
    fixture = tmp_path / "synthetic.env"
    fixture.write_text("SEC_CONTACT_EMAIL=<kontakt-email>\nAPI_PORT=8123\n", encoding="utf-8")
    assert Settings(_env_file=fixture).api_port == 8123
    monkeypatch.setenv("API_PORT", "8222")
    assert Settings(_env_file=fixture).api_port == 8222


def test_dotenv_is_opt_in(tmp_path):
    # Synthetische Datei im isolierten Verzeichnis; kein implizites Lesen.
    (tmp_path / ".env").write_text("API_PORT=8123\n", encoding="utf-8")
    assert Settings().api_port == 8000


def test_logging_redacts_messages_arguments_exceptions_and_stack(caplog):
    contact = "kontakt.test@example.invalid"
    settings = Settings(_env_file=None, sec_contact_email=contact)
    redaction = ContactRedactionFilter(settings)
    caplog.handler.addFilter(redaction)
    logger = logging.getLogger("research.test")
    try:
        with caplog.at_level(logging.INFO):
            logger.info("Header %s", settings.sec_user_agent())
            logger.info("Kontakt %(contact)s", {"contact": contact})
            try:
                raise ValueError(contact)
            except ValueError:
                logger.exception("Abruf fehlgeschlagen: %s", contact)
        record = logging.LogRecord("test", logging.INFO, "", 1, contact, (), None)
        record.stack_info = contact
        record.exc_text = contact
        assert redaction.filter(record)
        assert record.stack_info == "[REDACTED]"
        assert record.exc_text == "[REDACTED]"
    finally:
        caplog.handler.removeFilter(redaction)
    assert contact not in caplog.text
    assert "[REDACTED]" in caplog.text


def test_redaction_without_contact():
    assert Settings(_env_file=None, sec_contact_email="").redact("Text") == "Text"


@pytest.mark.parametrize(
    "entry", ["init", "model_validate", "model_validate_json", "model_validate_strings"]
)
@pytest.mark.parametrize("field", ["api_port", "sec_contact_email"])
def test_all_validation_entries_sever_confidential_exception_chain(entry, field):
    contact = "kontakt.test@example.invalid"
    values = {"sec_contact_email": contact.upper(), "api_port": "8000"}
    values[field] = contact.upper() if field == "api_port" else {"bad": contact.upper()}
    with pytest.raises(ValueError) as caught:
        if entry == "init":
            Settings(**values)
        elif entry == "model_validate_json":
            Settings.model_validate_json(json.dumps(values))
        else:
            getattr(Settings, entry)(values)
    pending = [caught.value]
    visited = set()
    while pending:
        error = pending.pop()
        if id(error) in visited:
            continue
        visited.add(id(error))
        outputs = [str(error), repr(error)]
        if hasattr(error, "errors"):
            outputs.append(repr(error.errors()))
        assert all(contact.lower() not in output.lower() for output in outputs)
        pending.extend(e for e in (error.__cause__, error.__context__) if e is not None)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


@pytest.mark.parametrize(
    "entry", ["model_validate", "model_validate_json", "model_validate_strings"]
)
def test_validation_entries_accept_valid_values(entry):
    values = {"api_port": "8123", "sec_contact_email": "kontakt.test@example.invalid"}
    data = json.dumps(values) if entry == "model_validate_json" else values
    assert getattr(Settings, entry)(data).api_port == 8123


@pytest.mark.parametrize("failure", ["decode", "read"])
def test_dotenv_io_errors_are_sanitized(tmp_path, monkeypatch, failure):
    contact = "kontakt.test" + "@example.invalid"
    fixture = tmp_path / ".env"
    fixture.write_bytes(f"SEC_CONTACT_EMAIL={contact}\n".encode() + b"\xff")
    reads = []
    if failure == "read":
        import builtins

        original_open = builtins.open

        def broken_open(file, *args, **kwargs):
            if file == fixture:
                reads.append(file)
                raise OSError(contact)
            return original_open(file, *args, **kwargs)

        monkeypatch.setattr(builtins, "open", broken_open)
    with pytest.raises(ConfigurationError) as caught:
        Settings(_env_file=fixture)
    assert contact not in str(caught.value)
    assert contact not in repr(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None
    if failure == "read":
        assert reads == [fixture]
