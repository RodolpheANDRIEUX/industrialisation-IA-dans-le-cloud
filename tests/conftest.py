"""Fixtures communes. Chaque test tourne dans son propre dossier, sans `.env` ni variable `LIVRAISON_*`."""

import logging
import os
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from typing import Any

import pytest

from livraison_express.bootstrap import build_order_repository, build_trainer
from livraison_express.domain.model_card import ModelCard
from livraison_express.domain.order import FEATURE_COLUMNS, TARGET_COLUMN
from livraison_express.settings import Settings

VALID_ORDER: dict[str, Any] = {
    "hour": 14,
    "day_of_week": 2,
    "weekend": 0,
    "distance_km": 3.5,
    "order_value_eur": 89.9,
    "weight_kg": 2.4,
    "stock_available": 1,
    "preparation_time_min": 18,
    "carrier_capacity": 0.85,
    "weather": "normal",
    "delivery_zone": "centre",
    "customer_type": "premium",
}

HARD_ORDER: dict[str, Any] = {
    "hour": 21,
    "day_of_week": 6,
    "weekend": 1,
    "distance_km": 28,
    "order_value_eur": 25,
    "weight_kg": 18,
    "stock_available": 0,
    "preparation_time_min": 70,
    "carrier_capacity": 0.25,
    "weather": "orage",
    "delivery_zone": "rurale",
    "customer_type": "standard",
}


def make_settings(directory: Path, **overrides: Any) -> Settings:
    """Configuration qui n'écrit que dans `directory` et ignore tout `.env` local.

    Les tests vérifient le câblage, pas la qualité du modèle : avec peu de données, la ROC AUC
    est bruitée, d'où un contrôle qualité assoupli sauf si un test le fixe.
    """
    defaults: dict[str, Any] = {"min_roc_auc": 0.7, "synthetic_rows": 3000}
    return Settings(
        _env_file=None,
        model_dir=directory / "models",
        orders_csv=directory / "orders.csv",
        **(defaults | overrides),
    )


def make_card(version: str = "20260101-000000-aaaaaa", **overrides: Any) -> ModelCard:
    """Une fiche de modèle valide, pour les tests du stockage."""
    values: dict[str, Any] = {
        "model_version": version,
        "code_version": "0.0.0",
        "trained_at": datetime(2026, 1, 1, tzinfo=UTC),
        "target": TARGET_COLUMN,
        "features": FEATURE_COLUMNS,
        "threshold": 0.5,
        "metrics": {"roc_auc": 0.85},
        "training_rows": 80,
        "test_rows": 20,
        "data_fingerprint": "0" * 64,
        "sklearn_version": "1.9.1",
        "python_version": "3.14.0",
    }
    return ModelCard.model_validate(values | overrides)


@pytest.fixture(autouse=True)
def _isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    """Aucun test ne lit la configuration du développeur ni n'écrit dans le projet."""
    monkeypatch.chdir(tmp_path)
    for name in list(os.environ):
        if name.startswith("LIVRAISON_"):
            monkeypatch.delenv(name)
    root = logging.getLogger()
    handlers, level = root.handlers[:], root.level
    yield
    # La CLI reconfigure les journaux : on rend à pytest sa configuration.
    root.handlers[:] = handlers
    root.setLevel(level)


@pytest.fixture
def new_settings(tmp_path: Path) -> Callable[..., Settings]:
    """Construit une configuration dans le dossier du test : `new_settings(threshold=0.9)`."""
    return partial(make_settings, tmp_path)


@pytest.fixture
def valid_order() -> dict[str, Any]:
    """Une commande facile : proche, en stock, client premium."""
    return dict(VALID_ORDER)


@pytest.fixture
def hard_order() -> dict[str, Any]:
    """Une commande difficile : loin, sans stock, orage, dimanche soir."""
    return dict(HARD_ORDER)


@pytest.fixture(scope="session")
def trained_settings(tmp_path_factory: pytest.TempPathFactory) -> Settings:
    """Configuration qui pointe vers un modèle entraîné une seule fois pour toute la session."""
    settings = make_settings(tmp_path_factory.mktemp("trained"))
    build_trainer(settings).train(build_order_repository(settings).get_all())
    return settings
