from collections.abc import Callable

from livraison_express.bootstrap import build_order_repository, build_tracker, load_predictor
from livraison_express.infrastructure.csv_order_repository import CsvOrderRepository
from livraison_express.infrastructure.in_memory_order_repository import InMemoryOrderRepository
from livraison_express.infrastructure.mlflow_tracker import MlflowTracker
from livraison_express.infrastructure.null_tracker import NullTracker
from livraison_express.settings import Settings


def test_the_order_store_follows_the_configuration(new_settings: Callable[..., Settings]) -> None:
    synthetic = build_order_repository(new_settings(synthetic_rows=150))

    assert isinstance(synthetic, InMemoryOrderRepository)
    assert synthetic.count() == 150
    assert isinstance(build_order_repository(new_settings(order_store="csv")), CsvOrderRepository)


def test_tracking_is_enabled_only_with_a_tracking_uri(new_settings: Callable[..., Settings]) -> None:
    assert isinstance(build_tracker(new_settings()), NullTracker)
    assert isinstance(build_tracker(new_settings(mlflow_tracking_uri="sqlite:///x.db")), MlflowTracker)


def test_the_null_tracker_records_nothing() -> None:
    assert NullTracker().log_run(params={}, metrics={}, pipeline=None) is None


def test_the_served_threshold_comes_from_the_configuration(trained_settings: Settings) -> None:
    settings = trained_settings.model_copy(update={"threshold": 0.8})
    assert load_predictor(settings).threshold == 0.8
