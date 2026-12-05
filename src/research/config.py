"""Typisierte Offline-Konfiguration mit vertraulichem SEC-Kontakt (E32).

Keine implizite .env-Suche: Laden nur explizit mit Settings(_env_file=pfad).
Den Filter an jeden ausgebenden Logging-Handler hängen (auch für Kind-Logger).
Der HTTP-Header darf ausschließlich über sec_user_agent() gebildet werden.
"""

import logging
import re
import traceback
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Any, Literal, Self

from pydantic import Field, SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict, SettingsError

PositiveSeconds = Annotated[float, Field(gt=0, allow_inf_nan=False)]
Port = Annotated[int, Field(ge=1, le=65535)]


class ConfigurationError(ValueError):
    """Ungültige Einstellungen; enthält ausschließlich sichere Feldnamen."""


class SecAccessBlocked(ValueError):
    """Der SEC-Kontakt ist noch nicht einsatzbereit."""


def _validated[T](validate: Callable[[], T]) -> T:
    """Keine Eingaben, Pydantic-Details oder verketteten Fehler weitergeben."""
    try:
        return validate()
    except (ValidationError, ConfigurationError, OSError, UnicodeError, SettingsError):
        pass
    # Auch __context__ darf den ursprünglichen Fehler nicht mehr referenzieren.
    raise ConfigurationError("Ungültige Konfiguration.")


class Settings(BaseSettings):
    """Defaults gemäß .env.example; Umgebungsvariablen überschreiben Defaults.

    Die Kontaktprüfung ist eine lokale Plausibilitätsprüfung, keine Zustellprüfung
    und keine Live-Freigabe. Netzwerkzugriffe bleiben separat opt-in.
    """

    model_config = SettingsConfigDict(
        env_file=None,
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
        frozen=True,
    )

    data_dir: Path = Path("./var")
    sec_app_name: str = Field(default="AktienresearchPrivat", min_length=1, pattern=r"^[^\r\n]+$")
    sec_contact_email: SecretStr = Field(
        default=SecretStr("<kontakt-email>"), exclude=True, repr=False
    )
    sec_max_requests_per_second: PositiveSeconds = 2
    ollama_base_url: str = "http://<OLLAMA-IP>:11434"
    ollama_model: str = "<installed-model-tag>"
    ollama_embed_model: str = "<installed-embedding-model-tag>"
    ollama_timeout_seconds: PositiveSeconds = 300
    ollama_max_concurrent_jobs: int = Field(default=1, ge=1)
    api_host: str = "127.0.0.1"
    api_port: Port = 8000
    ui_host: str = "127.0.0.1"
    ui_port: Port = 8501
    api_base_url: str = "http://127.0.0.1:8000"
    http_timeout_seconds: PositiveSeconds = 30
    http_max_retries: int = Field(default=3, ge=0)
    run_live_tests: bool = False
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    def __init__(self, **values: Any) -> None:
        initialize = super().__init__
        _validated(lambda: initialize(**values))

    @classmethod
    def model_validate(cls, *args: Any, **kwargs: Any) -> Self:
        validate = super().model_validate
        return _validated(lambda: validate(*args, **kwargs))

    @classmethod
    def model_validate_json(cls, *args: Any, **kwargs: Any) -> Self:
        validate = super().model_validate_json
        return _validated(lambda: validate(*args, **kwargs))

    @classmethod
    def model_validate_strings(cls, *args: Any, **kwargs: Any) -> Self:
        validate = super().model_validate_strings
        return _validated(lambda: validate(*args, **kwargs))

    @property
    def sec_block_reason(self) -> str | None:
        """Sicherer Sperrgrund ohne Kontaktwert."""
        contact = self.sec_contact_email.get_secret_value()
        if not contact.strip():
            return "SEC-Kontakt fehlt."
        if "<" in contact or ">" in contact:
            return "SEC-Kontakt ist ein Platzhalter."
        # Bewusst konservativ, ASCII und ohne Header-Steuerzeichen. Kein DNS.
        if (
            not re.fullmatch(
                r"[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+"
                r"(?:\.[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+)*@"
                r"(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+"
                r"[A-Za-z]{2,63}",
                contact,
            )
            or len(contact) > 254
        ):
            return "SEC-Kontakt ist ungültig."
        return None

    @property
    def sec_live_available(self) -> bool:
        """Kontakt ist plausibel; ersetzt keine Freigabe für echte Abrufe."""
        return self.sec_block_reason is None

    def sec_user_agent(self) -> str:
        """Vertraulicher Wert nur für HTTP-Header; niemals loggen/speichern."""
        if reason := self.sec_block_reason:
            raise SecAccessBlocked(reason)
        return f"{self.sec_app_name} {self.sec_contact_email.get_secret_value()}"

    def redact(self, text: str) -> str:
        """Maskiert auch Kontakte, die noch nicht plausibel oder freigegeben sind."""
        contact = self.sec_contact_email.get_secret_value()
        return text.replace(contact, "[REDACTED]") if contact else text


class ContactRedactionFilter(logging.Filter):
    """An Ausgabe-Handlern installieren; formatiert und maskiert vor der Ausgabe."""

    def __init__(self, settings: Settings) -> None:
        super().__init__()
        self._settings = settings

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = self._settings.redact(record.getMessage())
        record.args = ()
        if record.exc_info:
            record.exc_text = "".join(traceback.format_exception(*record.exc_info))
            record.exc_info = None
        if record.exc_text:
            record.exc_text = self._settings.redact(record.exc_text)
        if record.stack_info:
            record.stack_info = self._settings.redact(record.stack_info)
        return True
