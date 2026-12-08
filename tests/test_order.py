from typing import Any

import pytest
from pydantic import ValidationError

from livraison_express.domain.order import CATEGORICAL_FEATURES, FEATURE_COLUMNS, NUMERIC_FEATURES, Order


def test_valid_order_is_accepted(valid_order: dict[str, Any]) -> None:
    assert Order.model_validate(valid_order).distance_km == 3.5


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("hour", 24),
        ("hour", -1),
        ("day_of_week", 7),
        ("distance_km", -1),
        ("distance_km", float("nan")),
        ("weight_kg", float("inf")),
        ("carrier_capacity", 1.5),
        ("stock_available", 2),
        ("weather", "tornade"),
        ("delivery_zone", "mars"),
        ("customer_type", "vip"),
        ("hour", "quatorze"),
    ],
)
def test_value_outside_the_contract_is_rejected(valid_order: dict[str, Any], field: str, value: object) -> None:
    with pytest.raises(ValidationError, match=field):
        Order.model_validate({**valid_order, field: value})


def test_missing_field_is_rejected(valid_order: dict[str, Any]) -> None:
    del valid_order["distance_km"]
    with pytest.raises(ValidationError, match="distance_km"):
        Order.model_validate(valid_order)


def test_unknown_field_is_rejected_rather_than_ignored(valid_order: dict[str, Any]) -> None:
    with pytest.raises(ValidationError, match="coupon"):
        Order.model_validate({**valid_order, "coupon": "PROMO"})


def test_order_id_is_not_a_feature(valid_order: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        Order.model_validate({**valid_order, "order_id": "CMD-000001"})


@pytest.mark.parametrize(("day", "weekend"), [(6, 0), (2, 1)])
def test_weekend_must_match_day_of_week(valid_order: dict[str, Any], day: int, weekend: int) -> None:
    with pytest.raises(ValidationError, match="weekend"):
        Order.model_validate({**valid_order, "day_of_week": day, "weekend": weekend})


def test_order_is_immutable(valid_order: dict[str, Any]) -> None:
    order = Order.model_validate(valid_order)
    with pytest.raises(ValidationError):
        order.hour = 3  # type: ignore[misc]


def test_feature_lists_are_exactly_the_order_fields() -> None:
    assert sorted(FEATURE_COLUMNS) == sorted(Order.model_fields)
    assert FEATURE_COLUMNS == NUMERIC_FEATURES + CATEGORICAL_FEATURES


def test_the_documented_example_is_valid() -> None:
    examples = Order.model_json_schema()["examples"]
    Order.model_validate(examples[0])
