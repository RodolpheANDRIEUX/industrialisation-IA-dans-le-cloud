from pathlib import Path

import pytest

from livraison_express.bootstrap import build_model_repository, build_trainer
from livraison_express.data.synthetic import generate_orders
from tests.conftest import make_settings

mlflow = pytest.importorskip("mlflow", reason="suivi MLflow non installé (uv sync --extra tracking)")


def test_training_is_recorded_in_mlflow(tmp_path: Path) -> None:
    settings = make_settings(tmp_path, mlflow_tracking_uri=f"sqlite:///{(tmp_path / 'mlflow.db').as_posix()}")

    card = build_trainer(settings).train(generate_orders(n_rows=800))

    assert card.mlflow_run_id is not None
    run = mlflow.get_run(card.mlflow_run_id)
    assert run.data.metrics["roc_auc"] == pytest.approx(card.metrics["roc_auc"])
    assert run.data.params["quality_gate"] == "accepté"
    assert build_model_repository(settings).current_version() == card.model_version
