from typing import Any

import pytest
from pydantic import ValidationError

from livraison_express.api.security import hash_api_key
from livraison_express.settings import Environment, Settings

HASH_A, HASH_B = hash_api_key("a"), hash_api_key("b")


def settings(**values: Any) -> Settings:
    return Settings(_env_file=None, **values)


def test_defaults_are_safe_for_local_development() -> None:
    defaults = settings()

    assert defaults.environment is Environment.DEV
    assert defaults.host == "127.0.0.1"
    assert not defaults.auth_enabled


def test_api_key_hashes_are_read_from_a_comma_separated_variable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LIVRAISON_API_KEY_HASHES", f" {HASH_A.upper()} ,{HASH_B},")

    assert settings().api_key_hashes == [HASH_A, HASH_B]


def test_an_empty_variable_keeps_the_default(monkeypatch: pytest.MonkeyPatch) -> None:
    """Le compose de déploiement transmet `${LIVRAISON_LOG_LEVEL:-}` : vide, la valeur par défaut s'applique."""
    monkeypatch.setenv("LIVRAISON_LOG_LEVEL", "")
    monkeypatch.setenv("LIVRAISON_MODEL_VERSION", "")

    current = settings()

    assert (current.log_level, current.model_version) == ("INFO", None)


def test_a_clear_key_is_refused_in_place_of_a_hash() -> None:
    with pytest.raises(ValidationError, match="SHA-256"):
        settings(api_key_hashes="ma-cle-en-clair")


@pytest.mark.parametrize(("environment", "required"), [("dev", False), ("staging", True), ("production", True)])
def test_an_api_key_is_required_in_staging_and_production(environment: str, required: bool) -> None:
    """Exigée par l'API au démarrage, pas par la configuration : les jobs tournent sans clé."""
    configured = settings(environment=environment)

    assert configured.api_key_required is required
    assert not configured.auth_enabled


@pytest.mark.parametrize(
    ("environment", "docs_enabled", "exposed"),
    [("dev", None, True), ("staging", None, True), ("production", None, False), ("production", True, True)],
)
def test_interactive_docs_are_hidden_in_production_by_default(
    environment: str, docs_enabled: bool | None, exposed: bool
) -> None:
    configured = settings(environment=environment, api_key_hashes=HASH_A, docs_enabled=docs_enabled)
    assert configured.docs_exposed is exposed


@pytest.mark.parametrize(("name", "value"), [("port", 0), ("threshold", 1.5), ("test_size", 1), ("environment", "qa")])
def test_out_of_range_values_are_refused(name: str, value: object) -> None:
    with pytest.raises(ValidationError, match=name):
        settings(**{name: value})
