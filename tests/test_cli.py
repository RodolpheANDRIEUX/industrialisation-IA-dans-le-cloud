import io
import json
from pathlib import Path
from typing import Any

import pandas as pd
import pytest
import uvicorn

from livraison_express import cli
from livraison_express.api.security import hash_api_key
from livraison_express.settings import Settings


@pytest.fixture
def models_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Un dossier de modèles vide, et un jeu de données réduit pour que l'entraînement soit rapide."""
    monkeypatch.setenv("LIVRAISON_MODEL_DIR", str(tmp_path / "models"))
    monkeypatch.setenv("LIVRAISON_SYNTHETIC_ROWS", "1500")
    return tmp_path / "models"


@pytest.fixture
def served_model(trained_settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LIVRAISON_MODEL_DIR", str(trained_settings.model_dir))


def test_train_prints_the_card_and_saves_the_model(models_dir: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["train"]) == 0

    card = json.loads(capsys.readouterr().out)
    assert (models_dir / card["model_version"] / "model.joblib").is_file()


def test_train_if_missing_does_nothing_when_a_model_exists(
    models_dir: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["train"]) == 0
    capsys.readouterr()

    assert cli.main(["train", "--if-missing"]) == 0
    assert capsys.readouterr().out == ""
    assert len([path for path in models_dir.iterdir() if path.is_dir()]) == 1


def test_train_below_the_quality_gate_exits_with_1(models_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LIVRAISON_MIN_ROC_AUC", "0.999")

    assert cli.main(["train"]) == 1
    assert not models_dir.exists()


def test_the_whole_batch_chain_runs_from_a_csv_export(
    tmp_path: Path, models_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Export → entraînement sur le CSV → prédiction batch : la chaîne des jobs de bout en bout."""
    export = tmp_path / "data" / "orders.csv"
    monkeypatch.setenv("LIVRAISON_ORDER_STORE", "csv")
    monkeypatch.setenv("LIVRAISON_ORDERS_CSV", str(export))

    assert cli.main(["generate-data", "--rows", "1500", "--output", str(export)]) == 0
    assert cli.main(["train"]) == 0
    output = tmp_path / "out" / "predictions.csv"
    assert cli.main(["predict-batch", "--input", str(export), "--output", str(output)]) == 0

    result = pd.read_csv(output)
    assert len(result) == 1500
    assert set(result["decision"]) == {"oui", "non"}


def test_predict_reads_a_json_file(
    served_model: None, valid_order: dict[str, Any], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    order = tmp_path / "order.json"
    order.write_text(json.dumps(valid_order))

    assert cli.main(["predict", "--file", str(order)]) == 0
    assert json.loads(capsys.readouterr().out)["decision"] == "oui"


def test_predict_reads_stdin(
    served_model: None,
    hard_order: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(hard_order)))

    assert cli.main(["predict", "--file", "-"]) == 0
    assert json.loads(capsys.readouterr().out)["decision"] == "non"


def test_predict_with_an_invalid_order_exits_with_1(
    served_model: None, valid_order: dict[str, Any], tmp_path: Path
) -> None:
    order = tmp_path / "order.json"
    order.write_text(json.dumps({**valid_order, "hour": 99}))

    assert cli.main(["predict", "--file", str(order)]) == 1


def test_predict_batch_with_invalid_data_exits_with_1_and_writes_nothing(
    served_model: None, valid_order: dict[str, Any], tmp_path: Path
) -> None:
    source, target = tmp_path / "in.csv", tmp_path / "out.csv"
    pd.DataFrame([{**valid_order, "hour": 99}]).to_csv(source, index=False)

    assert cli.main(["predict-batch", "--input", str(source), "--output", str(target)]) == 1
    assert not target.exists()


def test_a_missing_input_file_exits_with_1(served_model: None, tmp_path: Path) -> None:
    assert cli.main(["predict-batch", "--input", str(tmp_path / "absent.csv"), "--output", "out.csv"]) == 1


def test_a_missing_model_exits_with_1(models_dir: Path, valid_order: dict[str, Any], tmp_path: Path) -> None:
    order = tmp_path / "order.json"
    order.write_text(json.dumps(valid_order))

    assert cli.main(["predict", "--file", str(order)]) == 1


def test_models_lists_the_versions_and_marks_the_current_one(
    served_model: None, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.main(["models"]) == 0
    assert capsys.readouterr().out.strip().endswith("(courante)")


def test_api_key_prints_a_key_and_its_hash(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["api-key"]) == 0

    key_line, hash_line = capsys.readouterr().out.splitlines()
    key = key_line.rsplit(" ", 1)[1]
    assert hash_line.rsplit(" ", 1)[1] == hash_api_key(key)


def test_openapi_describes_the_prediction_route(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["openapi"]) == 0
    assert "/v1/predict" in json.loads(capsys.readouterr().out)["paths"]


def test_an_invalid_configuration_exits_with_1(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("LIVRAISON_THRESHOLD", "2")

    assert cli.main(["models"]) == 1
    assert "threshold" in capsys.readouterr().err


def test_jobs_run_in_production_without_an_api_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LIVRAISON_ENVIRONMENT", "production")

    assert cli.main(["models"]) == 0


def test_serve_refuses_to_start_without_a_key_in_production(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(uvicorn, "run", lambda _app, **kwargs: calls.append(kwargs))
    monkeypatch.setenv("LIVRAISON_ENVIRONMENT", "production")

    assert cli.main(["serve"]) == 1
    assert "LIVRAISON_API_KEY_HASHES" in capsys.readouterr().err
    assert calls == []


def test_serve_starts_uvicorn_with_the_configured_address(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(uvicorn, "run", lambda _app, **kwargs: calls.append(kwargs))
    monkeypatch.setenv("LIVRAISON_HOST", "0.0.0.0")  # noqa: S104 - adresse d'écoute d'un conteneur
    monkeypatch.setenv("LIVRAISON_PORT", "9000")

    assert cli.main(["serve"]) == 0
    assert calls == [
        {"host": "0.0.0.0", "port": 9000, "log_config": None, "access_log": False, "server_header": False}  # noqa: S104
    ]
