"""Tests de la pipeline de données (ETL) : génération, nettoyage, validation. Lancés en CI (`-m etl`)."""

from typing import Any

import pandas as pd
import pytest

from livraison_express.data.quality import (
    TRAINING_COLUMNS,
    check_features,
    clean_orders,
    prepare_training_data,
    validate_orders,
)
from livraison_express.data.synthetic import generate_orders
from livraison_express.domain.errors import DataQualityError
from livraison_express.infrastructure.csv_order_repository import CsvOrderRepository

pytestmark = pytest.mark.etl


@pytest.fixture
def orders() -> pd.DataFrame:
    return generate_orders(n_rows=200)


def test_generated_orders_are_valid(orders: pd.DataFrame) -> None:
    validate_orders(orders)
    assert len(orders) == 200
    assert set(TRAINING_COLUMNS) <= set(orders.columns)


def test_generation_is_reproducible_and_depends_on_the_seed() -> None:
    pd.testing.assert_frame_equal(generate_orders(n_rows=50), generate_orders(n_rows=50))
    assert not generate_orders(n_rows=50, random_state=1).equals(generate_orders(n_rows=50, random_state=2))


def test_generation_matches_the_notebook() -> None:
    """Mêmes données que la cellule 9 du notebook : premières valeurs et taux d'éligibilité."""
    orders = generate_orders()
    assert orders.loc[0, "order_id"] == "CMD-000001"
    assert len(orders) == 6000
    assert 0.6 < orders["express_eligible"].mean() < 0.9


def test_duplicated_order_id_is_detected(orders: pd.DataFrame) -> None:
    duplicated = pd.concat([orders, orders.iloc[[0]]], ignore_index=True)
    with pytest.raises(DataQualityError, match="dupliquées"):
        validate_orders(duplicated)


def test_missing_column_is_named(orders: pd.DataFrame) -> None:
    with pytest.raises(DataQualityError, match="distance_km"):
        validate_orders(orders.drop(columns="distance_km"))


def test_invalid_target_is_detected(orders: pd.DataFrame) -> None:
    orders.loc[0, "express_eligible"] = 2
    with pytest.raises(DataQualityError, match="express_eligible"):
        validate_orders(orders)


def test_invalid_feature_is_detected(orders: pd.DataFrame) -> None:
    orders.loc[0, "distance_km"] = -5
    with pytest.raises(DataQualityError, match="distance_km"):
        validate_orders(orders)


def test_empty_data_cannot_be_used_for_training(orders: pd.DataFrame) -> None:
    with pytest.raises(DataQualityError, match="Aucune commande"):
        validate_orders(orders.iloc[0:0])


def test_cleaning_keeps_the_last_version_of_a_duplicated_order(orders: pd.DataFrame) -> None:
    latest = orders.iloc[[0]].assign(distance_km=1.23)
    cleaned = clean_orders(pd.concat([orders, latest], ignore_index=True))

    assert len(cleaned) == len(orders)
    assert cleaned.loc[cleaned["order_id"] == "CMD-000001", "distance_km"].item() == 1.23


def test_cleaning_drops_dirty_rows_and_leaves_valid_data(orders: pd.DataFrame) -> None:
    orders.loc[0, "distance_km"] = -5
    orders.loc[1, "weather"] = None
    orders.loc[2, "express_eligible"] = None
    orders.loc[3, "hour"] = 99
    orders.loc[4, ["day_of_week", "weekend"]] = [6, 0]

    cleaned = clean_orders(orders)

    assert len(cleaned) == len(orders) - 5
    assert cleaned["express_eligible"].dtype.kind == "i"
    validate_orders(cleaned)


def test_cleaning_does_not_modify_its_input(orders: pd.DataFrame) -> None:
    orders.loc[0, "distance_km"] = -5
    before = orders.copy()
    clean_orders(orders)
    pd.testing.assert_frame_equal(orders, before)


def test_cleaning_requires_the_training_columns(orders: pd.DataFrame) -> None:
    with pytest.raises(DataQualityError, match="order_id"):
        clean_orders(orders.drop(columns="order_id"))


def test_check_features_names_the_first_invalid_row(valid_order: dict[str, Any]) -> None:
    frame = pd.DataFrame([valid_order, {**valid_order, "hour": 99}, {**valid_order, "hour": 98}])
    with pytest.raises(DataQualityError, match=r"2 ligne\(s\) invalide\(s\).*ligne 1.*hour"):
        check_features(frame)


def test_extract_from_a_csv_then_clean_and_validate(tmp_path: Any) -> None:
    """ETL de bout en bout : un export CSV sale devient un jeu d'entraînement valide."""
    raw = generate_orders(n_rows=300)
    raw.loc[0, "carrier_capacity"] = 3.0
    raw = pd.concat([raw, raw.iloc[[10]]], ignore_index=True)
    repository = CsvOrderRepository(tmp_path / "export.csv")
    repository.save(raw)

    prepared = prepare_training_data(repository.get_all())

    assert len(prepared) == 299
    assert prepared["order_id"].is_unique
