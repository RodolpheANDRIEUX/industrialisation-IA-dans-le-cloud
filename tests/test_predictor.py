from typing import Any

import pandas as pd
import pytest

from livraison_express.bootstrap import build_model_repository, load_predictor
from livraison_express.domain.errors import DataQualityError
from livraison_express.domain.order import Order
from livraison_express.ml.predictor import Predictor
from livraison_express.settings import Settings


@pytest.fixture
def predictor(trained_settings: Settings) -> Predictor:
    return load_predictor(trained_settings)


def test_an_easy_order_is_eligible_and_a_hard_one_is_not(
    predictor: Predictor, valid_order: dict[str, Any], hard_order: dict[str, Any]
) -> None:
    easy = predictor.predict(Order.model_validate(valid_order))
    hard = predictor.predict(Order.model_validate(hard_order))

    assert (easy.express_eligible, easy.decision) == (True, "oui")
    assert (hard.express_eligible, hard.decision) == (False, "non")
    assert 0 <= hard.probability < 0.5 < easy.probability <= 1


def test_a_prediction_carries_the_model_version_and_threshold(
    predictor: Predictor, trained_settings: Settings, valid_order: dict[str, Any]
) -> None:
    prediction = predictor.predict(Order.model_validate(valid_order))

    assert prediction.model_version == build_model_repository(trained_settings).current_version()
    assert prediction.threshold == 0.5
    assert prediction.prediction_timestamp.tzinfo is not None


@pytest.mark.parametrize(("threshold", "expected"), [(0.0, True), (1.0, False)])
def test_the_threshold_drives_the_decision_without_retraining(
    trained_settings: Settings, valid_order: dict[str, Any], threshold: float, expected: bool
) -> None:
    predictor = Predictor(build_model_repository(trained_settings).load(), threshold=threshold)

    assert predictor.predict(Order.model_validate(valid_order)).express_eligible is expected


def test_the_threshold_must_be_a_probability(trained_settings: Settings) -> None:
    with pytest.raises(ValueError, match="seuil"):
        Predictor(build_model_repository(trained_settings).load(), threshold=1.5)


def test_batch_adds_three_columns_and_keeps_rows_and_input_intact(
    predictor: Predictor, valid_order: dict[str, Any], hard_order: dict[str, Any]
) -> None:
    orders = pd.DataFrame([valid_order, hard_order], index=[10, 20])
    before = orders.copy()

    result = predictor.predict_batch(orders)

    assert list(result.index) == [10, 20]
    assert result["express_eligible"].tolist() == [1, 0]
    assert result["decision"].tolist() == ["oui", "non"]
    assert result["eligibility_probability"].between(0, 1).all()
    pd.testing.assert_frame_equal(orders, before)


def test_batch_matches_single_predictions(predictor: Predictor, valid_order: dict[str, Any]) -> None:
    batch = predictor.predict_batch(pd.DataFrame([valid_order]))
    single = predictor.predict(Order.model_validate(valid_order))

    assert batch["eligibility_probability"].item() == single.probability


def test_batch_refuses_a_file_with_an_invalid_row(predictor: Predictor, valid_order: dict[str, Any]) -> None:
    with pytest.raises(DataQualityError, match="ligne 1"):
        predictor.predict_batch(pd.DataFrame([valid_order, {**valid_order, "hour": 99}]))
