"""Structural rules for secrets, checked by reading the source.

Only one service decrypts a credential, only repositories touch the encrypted column, and no
response schema has a field that could carry a secret.
"""

import re
from pathlib import Path

import pytest

from app.schemas.integration import IntegrationRead
from app.schemas.webhook import DeliveryRead, WebhookRead, WebhookWithSecret

APP = Path(__file__).resolve().parents[1] / "app"


def _python_files() -> list[Path]:
    return [path for path in APP.rglob("*.py") if "__pycache__" not in path.parts]


def test_only_the_credentials_service_decrypts() -> None:
    allowed = {APP / "core" / "vault.py", APP / "services" / "credentials.py"}
    offenders = [
        path.relative_to(APP).as_posix()
        for path in _python_files()
        if re.search(r"\.decrypt\(", path.read_text()) and path not in allowed
    ]
    assert offenders == []


def test_only_the_model_and_repository_touch_the_encrypted_column() -> None:
    allowed = {
        APP / "models" / "integrations.py",
        APP / "repositories" / "credentials.py",
        APP / "services" / "credentials.py",
    }
    offenders = [
        path.relative_to(APP).as_posix()
        for path in _python_files()
        if "encrypted_payload" in path.read_text() and path not in allowed
    ]
    assert offenders == []


def test_the_credentials_service_is_only_used_by_the_integrations_service_and_tool_access() -> None:
    users = {
        path.relative_to(APP).as_posix()
        for path in _python_files()
        if re.search(r"services\.credentials|services import credentials", path.read_text())
    }
    # Saving/removing a secret (the integrations service), handing it to a running tool call
    # (tools/integration_access.py), and sealing or checking a webhook's signing secret (Phase 6D)
    # are the only legitimate uses.
    assert users <= {
        "services/integrations.py",
        "tools/integration_access.py",
        "services/webhooks.py",
        "services/webhook_receiver.py",
    }


def test_only_the_webhook_code_touches_the_encrypted_signing_secret() -> None:
    allowed = {
        APP / "models" / "webhooks.py",
        APP / "services" / "webhooks.py",
        APP / "services" / "webhook_receiver.py",
    }
    offenders = [
        path.relative_to(APP).as_posix()
        for path in _python_files()
        if "encrypted_secret" in path.read_text() and path not in allowed
    ]
    assert offenders == []


def test_a_webhook_secret_is_only_in_the_answer_to_creating_or_rotating() -> None:
    """The signing secret is shown once. No other response model has a field that could hold it,
    and only the create and rotate endpoints answer with the one that does."""
    for model in (WebhookRead, DeliveryRead):
        assert not {n for n in model.model_fields if re.search(r"secret$|token|password", n)}
    assert "secret" in WebhookWithSecret.model_fields
    users = {
        path.relative_to(APP).as_posix()
        for path in _python_files()
        if "WebhookWithSecret" in path.read_text()
    }
    assert users == {"schemas/webhook.py", "services/webhooks.py", "api/v1/webhooks.py"}
    router = (APP / "api" / "v1" / "webhooks.py").read_text()
    assert router.count("response_model=WebhookWithSecret") == 2


def test_no_response_model_has_a_field_for_the_secret() -> None:
    names = set(IntegrationRead.model_fields)
    assert not {name for name in names if re.search(r"secret|token|password|payload", name)}


def test_only_the_ai_connection_code_and_tools_open_an_integration() -> None:
    """`open_integration` hands over an integration with its secret, so its callers are few."""
    callers = {
        path.relative_to(APP).as_posix()
        for path in _python_files()
        if "open_integration" in path.read_text()
    }
    assert callers == {"tools/integration_access.py", "engine/connections.py"}


def test_only_tool_access_and_the_credentials_service_read_a_secret() -> None:
    """`reveal_secret` is the one function that returns a plaintext secret."""
    callers = {
        path.relative_to(APP).as_posix()
        for path in _python_files()
        if "reveal_secret" in path.read_text()
    }
    assert callers == {"services/credentials.py", "tools/integration_access.py"}


def test_the_code_that_opens_ai_connections_never_logs() -> None:
    source = (APP / "engine" / "connections.py").read_text()
    assert "log." not in source and "logging" not in source and "print(" not in source


@pytest.mark.parametrize("name", ["http.py", "slack.py", "netsafety.py"])
def test_the_tools_that_handle_secrets_never_log(name: str) -> None:
    """These files see credentials or the requests that carry them, so they must not print or log
    anything themselves."""
    source = (APP / "tools" / name).read_text()
    assert "log." not in source and "logging" not in source and "print(" not in source
