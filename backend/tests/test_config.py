import pytest

from app.core.config import Settings


def test_defaults_are_development(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("APP_ENV", "LOG_LEVEL", "REDIS_URL"):
        monkeypatch.delenv(name, raising=False)
    settings = Settings(_env_file=None)
    assert settings.app_env == "development"
    assert settings.is_production is False


def test_environment_overrides_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("REDIS_URL", "redis://example:6379/1")
    settings = Settings(_env_file=None)
    assert settings.is_production is True
    assert settings.redis_url == "redis://example:6379/1"


def test_secrets_are_not_exposed_in_repr(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-secret")
    settings = Settings(_env_file=None)
    assert "sk-test-secret" not in repr(settings)
    assert settings.anthropic_api_key is not None
    assert settings.anthropic_api_key.get_secret_value() == "sk-test-secret"


@pytest.mark.parametrize(
    ("env", "setting", "allowed"),
    [
        ("development", None, True),
        ("test", None, True),
        ("production", None, False),
        ("production", "true", True),
        ("development", "false", False),
    ],
)
def test_who_may_use_the_platforms_own_ai_key(
    monkeypatch: pytest.MonkeyPatch, env: str, setting: str | None, allowed: bool
) -> None:
    """In production everyone brings their own key unless the operator decides otherwise."""
    monkeypatch.setenv("APP_ENV", env)
    if setting is None:
        monkeypatch.delenv("SHARE_PLATFORM_AI_KEY", raising=False)
    else:
        monkeypatch.setenv("SHARE_PLATFORM_AI_KEY", setting)
    assert Settings().platform_ai_key_shared is allowed
