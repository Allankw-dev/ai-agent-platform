"""The settings that infrastructure/self-host/setup.sh writes for a server of one's own."""

import json

import jwt
import pytest

from app.api import deps
from app.core.config import Settings
from app.core.self_host import SetupError, env_file
from app.core.vault import parse_key


def settings_in(text: str) -> dict[str, str]:
    lines = [line for line in text.splitlines() if line and not line.startswith("#")]
    return {name: value.strip("'") for name, value in (line.split("=", 1) for line in lines)}


def test_every_secret_is_new_each_time() -> None:
    first = settings_in(env_file("https://ackgate.example.com"))
    second = settings_in(env_file("https://ackgate.example.com"))
    secrets = {
        "POSTGRES_PASSWORD",
        "APP_DB_PASSWORD",
        "AUTH_DB_PASSWORD",
        "AUTH_JWT_SECRET",
        "AUTH_JWT_KEYS",
        "CREDENTIAL_ENCRYPTION_KEY",
        "BACKUP_PASSPHRASE",
    }
    assert secrets <= first.keys()
    for name in secrets:
        assert first[name] != second[name]
        assert len(first[name]) >= 32
    assert len({first[name] for name in secrets}) == len(secrets)


def test_passwords_need_no_escaping_in_an_address_or_in_sql() -> None:
    values = settings_in(env_file("https://ackgate.example.com"))
    for name in ("POSTGRES_PASSWORD", "APP_DB_PASSWORD", "AUTH_DB_PASSWORD"):
        assert values[name].isalnum()


def test_the_vault_accepts_its_key() -> None:
    values = settings_in(env_file("https://ackgate.example.com"))
    assert len(parse_key(values["CREDENTIAL_ENCRYPTION_KEY"])) == 32


def test_the_sign_in_key_signs_with_an_algorithm_the_api_accepts() -> None:
    values = settings_in(env_file("https://ackgate.example.com"))
    (key,) = json.loads(values["AUTH_JWT_KEYS"])
    assert key["alg"] == "ES256"
    assert key["key_ops"] == ["sign", "verify"]
    assert key["kid"]
    signing = jwt.PyJWK(key)
    token = jwt.encode({"sub": "1"}, signing.key, algorithm="ES256")
    public = jwt.PyJWK({name: key[name] for name in ("kty", "crv", "x", "y", "alg")})
    assert jwt.decode(token, public.key, algorithms=["ES256"]) == {"sub": "1"}


def test_a_real_address_gets_https_and_has_to_be_given_a_mail_server() -> None:
    values = settings_in(env_file("https://Ackgate.Example.com/"))
    assert values["SITE_URL"] == "https://ackgate.example.com"
    assert values["PROXY_ADDRESS"] == "https://ackgate.example.com"
    assert values["SMTP_HOST"] == ""
    assert values["COMPOSE_FILE"] == "compose.yml"


def test_trying_it_on_this_computer_catches_the_mail_instead_of_sending_it() -> None:
    values = settings_in(env_file("http://localhost:8080"))
    assert values["SITE_URL"] == "http://localhost:8080"
    assert values["PROXY_ADDRESS"] == "http://"
    assert values["TRY_PORT"] == "8080"
    assert values["SMTP_HOST"] == "mail"
    assert values["COMPOSE_FILE"] == "compose.yml,compose.try.yml"
    assert settings_in(env_file("http://localhost"))["TRY_PORT"] == "80"


@pytest.mark.parametrize(
    "address",
    [
        "",
        "ackgate.example.com",
        "http://ackgate.example.com",  # passwords would travel unencrypted
        "https://ackgate.example.com/app",
        "https://ackgate.example.com:8443",
        "https://user:pw@ackgate.example.com",
        "https://203.0.113.5",  # no certificate for a bare address
        "https://localhost",
        "https://ackgate",
        "https://ackgate.example.com\nEVIL=1",
        "https://ack'gate.example.com",
        "http://localhost:99999",
        "http://localhost:abc",
    ],
)
def test_an_address_that_cannot_work_is_refused(address: str) -> None:
    with pytest.raises(SetupError):
        env_file(address)


def test_the_api_reaches_sign_in_inside_the_server_but_trusts_the_public_issuer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = Settings(
        supabase_url="https://ackgate.example.com",
        supabase_internal_url="http://proxy:9000/",
        supabase_publishable_key="self-hosted",
    )
    monkeypatch.setattr(deps, "get_settings", lambda: settings)
    verifier = deps.get_token_verifier()
    assert verifier._issuer == "https://ackgate.example.com/auth/v1"
    assert verifier._keys.uri == "http://proxy:9000/auth/v1/.well-known/jwks.json"  # type: ignore[attr-defined]
    assert deps.get_auth_server()._url == "http://proxy:9000/auth/v1/user"  # type: ignore[attr-defined]


def test_without_an_internal_address_the_public_one_is_used(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = Settings(
        supabase_url="https://abc.supabase.co/",
        supabase_internal_url=None,
        supabase_publishable_key="sb_publishable_x",
    )
    monkeypatch.setattr(deps, "get_settings", lambda: settings)
    verifier = deps.get_token_verifier()
    assert verifier._issuer == "https://abc.supabase.co/auth/v1"
    assert verifier._keys.uri == "https://abc.supabase.co/auth/v1/.well-known/jwks.json"  # type: ignore[attr-defined]
    assert deps.get_auth_server()._url == "https://abc.supabase.co/auth/v1/user"  # type: ignore[attr-defined]
