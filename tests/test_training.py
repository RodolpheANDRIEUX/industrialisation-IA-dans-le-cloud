import re
from collections.abc import Callable, Mapping
from typing import Any

import pandas as pd
import pytest

from livraison_express.abstractions.experiment_tracker import ExperimentTracker
from livraison_express.bootstrap import build_model_repository
from livraison_express.data.synthetic import generate_orders
from livraison_express.domain.errors import DataQualityError, QualityGateError
from livraison_express.ml.training import ModelTrainer, TrainingConfig, fingerprint, new_model_version
from livraison_express.settings import Settings


class RecordingTracker(ExperimentTracker):
    """Faux suivi : garde les runs en mémoire, sans le coût de MLflow."""

    def __init__(self) -> None:
        self.runs: list[dict[str, Any]] = []

    def log_run(self, *, params: Mapping[str, str | int | float], metrics: Mapping[str, float], pipeline: Any) -> str:
        self.runs.append({"params": dict(params), "metrics": dict(metrics), "pipeline": pipeline})
        return f"run-{len(self.runs)}"


def make_trainer(settings: Settings, tracker: ExperimentTracker, **config: Any) -> ModelTrainer:
    return ModelTrainer(build_model_repository(settings), tracker, TrainingConfig(**config))


def test_training_produces_a_good_model_and_its_card(trained_settings: Settings) -> None:
    card = build_model_repository(trained_settings).load().card

    assert card.metrics["roc_auc"] > 0.8
    assert set(card.metrics) == {"accuracy", "precision", "recall", "f1_score", "roc_auc"}
    assert (card.training_rows, card.test_rows) == (2400, 600)
    assert re.fullmatch(r"[0-9a-f]{64}", card.data_fingerprint)
    assert card.mlflow_run_id is None


def test_every_run_is_tracked_and_its_id_kept(new_settings: Callable[..., Settings]) -> None:
    tracker = RecordingTracker()

    card = make_trainer(new_settings(), tracker, min_roc_auc=0.5).train(generate_orders(n_rows=500))

    assert card.mlflow_run_id == "run-1"
    assert tracker.runs[0]["params"]["quality_gate"] == "accepté"


def test_a_model_below_the_quality_gate_is_tracked_but_not_saved(new_settings: Callable[..., Settings]) -> None:
    settings, tracker = new_settings(), RecordingTracker()

    with pytest.raises(QualityGateError, match="non enregistré"):
        make_trainer(settings, tracker, min_roc_auc=0.999).train(generate_orders(n_rows=500))

    assert tracker.runs[0]["params"]["quality_gate"] == "refusé"
    assert build_model_repository(settings).versions() == []


def test_training_refuses_data_that_breaks_the_contract(new_settings: Callable[..., Settings]) -> None:
    with pytest.raises(DataQualityError, match="weather"):
        make_trainer(new_settings(), RecordingTracker()).train(generate_orders(n_rows=500).drop(columns="weather"))


def test_training_cleans_dirty_data_before_learning(new_settings: Callable[..., Settings]) -> None:
    orders = generate_orders(n_rows=500)
    orders.loc[0, "distance_km"] = -1

    card = make_trainer(new_settings(), RecordingTracker(), min_roc_auc=0.5).train(orders)

    assert card.training_rows + card.test_rows == 499


def test_the_fingerprint_identifies_the_training_data() -> None:
    orders = generate_orders(n_rows=100)
    changed = orders.copy()
    changed.loc[0, "distance_km"] = 123.45

    assert fingerprint(orders) == fingerprint(orders.copy())
    assert fingerprint(orders) != fingerprint(changed)
    assert fingerprint(orders) == fingerprint(orders.drop(columns="order_date"))


def test_model_versions_are_unique_and_sortable_by_date() -> None:
    first = new_model_version(pd.Timestamp("2026-01-01 08:00:00", tz="UTC").to_pydatetime())
    second = new_model_version(pd.Timestamp("2026-01-02 08:00:00", tz="UTC").to_pydatetime())

    assert re.fullmatch(r"20260101-080000-[0-9a-f]{6}", first)
    assert first < second
