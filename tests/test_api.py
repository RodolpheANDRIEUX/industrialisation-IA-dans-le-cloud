import shutil
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from livraison_express.api.app import create_app
from livraison_express.api.security import hash_api_key
from livraison_express.bootstrap import build_model_repository
from livraison_express.domain.errors import ConfigurationError
from livraison_express.infrastructure.file_model_repository import MODEL_FILE
from livraison_express.settings import Environment, Settings

API_KEY = "cle-de-test"


@pytest.fixture
def client(trained_settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(trained_settings)) as test_client:
        yield test_client


@pytest.fixture
def secured_client(trained_settings: Settings) -> Iterator[TestClient]:
    settings = trained_settings.model_copy(update={"api_key_hashes": [hash_api_key(API_KEY)]})
    with TestClient(create_app(settings)) as test_client:
        yield test_client


@pytest.fixture
def empty_client(new_settings: Callable[..., Settings]) -> Iterator[TestClient]:
    """Une API démarrée sans aucun modèle."""
    with TestClient(create_app(new_settings())) as test_client:
        yield test_client


def test_health_reports_version_commit_and_environment(client: TestClient) -> None:
    body = client.get("/health").json()

    assert body["status"] == "ok"
    assert body["commit"] == "inconnu"
    assert body["environment"] == "dev"


def test_ready_reports_the_model_served(client: TestClient, trained_settings: Settings) -> None:
    response = client.get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "model_version": build_model_repository(trained_settings).current_version(),
    }


def test_predict_returns_a_decision(client: TestClient, valid_order: dict[str, Any]) -> None:
    response = client.post("/v1/predict", json=valid_order)

    body = response.json()
    assert response.status_code == 200
    assert (body["express_eligible"], body["decision"]) == (True, "oui")
    assert 0.5 < body["probability"] <= 1
    assert body["threshold"] == 0.5
    assert body["model_version"]
    assert body["prediction_timestamp"]


@pytest.mark.parametrize("change", [{"hour": 30}, {"weather": "tornade"}, {"coupon": "PROMO"}, {"weekend": 1}])
def test_predict_rejects_an_invalid_order(
    client: TestClient, valid_order: dict[str, Any], change: dict[str, Any]
) -> None:
    assert client.post("/v1/predict", json={**valid_order, **change}).status_code == 422


def test_predict_rejects_a_missing_field(client: TestClient, valid_order: dict[str, Any]) -> None:
    del valid_order["distance_km"]
    assert client.post("/v1/predict", json=valid_order).status_code == 422


def test_the_model_card_is_exposed(client: TestClient) -> None:
    card = client.get("/v1/model").json()

    assert card["features"][0] == "hour"
    assert "roc_auc" in card["metrics"]


def test_without_a_model_the_api_lives_but_is_not_ready(empty_client: TestClient, valid_order: dict[str, Any]) -> None:
    assert empty_client.get("/health").status_code == 200
    assert empty_client.get("/health/ready").status_code == 503
    assert empty_client.get("/health/ready").json() == {"status": "not_ready", "reason": "model_unavailable"}
    assert empty_client.post("/v1/predict", json=valid_order).status_code == 503


def test_an_altered_model_is_refused_at_startup(trained_settings: Settings, tmp_path: Path) -> None:
    settings = trained_settings.model_copy(update={"model_dir": tmp_path / "copy"})
    shutil.copytree(trained_settings.model_dir, settings.model_dir)
    version = build_model_repository(settings).current_version()
    assert version is not None
    with (settings.model_dir / version / MODEL_FILE).open("ab") as file:
        file.write(b"altered")

    with TestClient(create_app(settings)) as altered:
        assert altered.get("/health/ready").status_code == 503


@pytest.mark.parametrize("headers", [{}, {"X-API-Key": "mauvaise-cle"}])
def test_predict_requires_a_valid_api_key(
    secured_client: TestClient, valid_order: dict[str, Any], headers: dict[str, str]
) -> None:
    response = secured_client.post("/v1/predict", json=valid_order, headers=headers)

    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "X-API-Key"


def test_a_valid_api_key_is_accepted(secured_client: TestClient, valid_order: dict[str, Any]) -> None:
    headers = {"X-API-Key": API_KEY}
    assert secured_client.post("/v1/predict", json=valid_order, headers=headers).status_code == 200
    assert secured_client.get("/v1/model", headers=headers).status_code == 200


def test_health_checks_do_not_require_a_key(secured_client: TestClient) -> None:
    assert secured_client.get("/health").status_code == 200
    assert secured_client.get("/health/ready").status_code == 200


def test_a_safe_request_id_is_propagated(client: TestClient) -> None:
    response = client.get("/health", headers={"X-Request-ID": "abc-123"})
    assert response.headers["X-Request-ID"] == "abc-123"


@pytest.mark.parametrize("received", [None, "x" * 65, "bad\nid"])
def test_a_missing_or_unsafe_request_id_is_replaced(client: TestClient, received: str | None) -> None:
    headers = {} if received is None else {"X-Request-ID": received}
    request_id = client.get("/health", headers=headers).headers["X-Request-ID"]
    assert len(request_id) == 32
    assert request_id != received


def test_predictions_are_logged_without_the_order(
    client: TestClient, valid_order: dict[str, Any], caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("INFO")
    client.post("/v1/predict", json=valid_order, headers={"X-Request-ID": "req-1"})

    record = next(record for record in caplog.records if record.getMessage() == "prédiction")
    assert record.__dict__["request_id"] == "req-1"
    assert "distance_km" not in str(record.__dict__)


@pytest.mark.parametrize("environment", [Environment.STAGING, Environment.PRODUCTION])
def test_the_api_does_not_start_without_a_key_in_staging_and_production(
    trained_settings: Settings, environment: Environment
) -> None:
    with pytest.raises(ConfigurationError, match="LIVRAISON_API_KEY_HASHES"):
        create_app(trained_settings.model_copy(update={"environment": environment}))


def test_interactive_docs_are_hidden_in_production(trained_settings: Settings) -> None:
    settings = trained_settings.model_copy(
        update={"environment": Environment.PRODUCTION, "api_key_hashes": [hash_api_key(API_KEY)]}
    )
    with TestClient(create_app(settings)) as production:
        assert production.get("/docs").status_code == 404
        assert production.get("/openapi.json").status_code == 404


def test_interactive_docs_are_available_in_dev(client: TestClient) -> None:
    assert client.get("/docs").status_code == 200
