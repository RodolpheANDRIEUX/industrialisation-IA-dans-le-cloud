"""Tests de contrat : toute implémentation d'`OrderRepository` s'utilise à la place d'une autre (Liskov).

Ajouter une implémentation (PostgreSQL, MongoDB…), c'est l'ajouter à `repository` ci-dessous :
elle doit passer les mêmes tests.
"""

from collections.abc import Callable
from pathlib import Path

import pandas as pd
import pytest

from livraison_express.abstractions.order_repository import OrderRepository
from livraison_express.data.synthetic import generate_orders
from livraison_express.domain.errors import DataQualityError
from livraison_express.infrastructure.csv_order_repository import CsvOrderRepository
from livraison_express.infrastructure.in_memory_order_repository import InMemoryOrderRepository

pytestmark = pytest.mark.etl

FACTORIES: dict[str, Callable[[Path], OrderRepository]] = {
    "memoire": lambda _: InMemoryOrderRepository(),
    "csv": lambda directory: CsvOrderRepository(directory / "data" / "orders.csv"),
}


@pytest.fixture(params=list(FACTORIES))
def repository(request: pytest.FixtureRequest, tmp_path: Path) -> OrderRepository:
    factory: Callable[[Path], OrderRepository] = FACTORIES[request.param]
    return factory(tmp_path)


def test_an_empty_repository_returns_an_empty_frame(repository: OrderRepository) -> None:
    assert repository.get_all().empty
    assert repository.count() == 0


def test_saved_orders_are_returned(repository: OrderRepository) -> None:
    orders = generate_orders(n_rows=20)
    repository.save(orders)

    stored = repository.get_all()

    assert repository.count() == 20
    assert stored["order_id"].tolist() == orders["order_id"].tolist()
    assert stored["distance_km"].tolist() == orders["distance_km"].tolist()


def test_saving_an_existing_order_replaces_it(repository: OrderRepository) -> None:
    orders = generate_orders(n_rows=5)
    repository.save(orders)
    repository.save(orders.iloc[[0]].assign(distance_km=99.0))

    stored = repository.get_all()

    assert repository.count() == 5
    assert stored.loc[stored["order_id"] == "CMD-000001", "distance_km"].item() == 99.0


def test_saving_requires_an_order_id(repository: OrderRepository) -> None:
    with pytest.raises(DataQualityError, match="order_id"):
        repository.save(generate_orders(n_rows=3).drop(columns="order_id"))


def test_the_caller_cannot_modify_the_repository_through_get_all(repository: OrderRepository) -> None:
    repository.save(generate_orders(n_rows=3))
    stored = repository.get_all()
    stored.loc[0, "distance_km"] = -1.0

    assert (repository.get_all()["distance_km"] >= 0).all()


def test_the_in_memory_repository_can_be_seeded() -> None:
    assert InMemoryOrderRepository(generate_orders(n_rows=7)).count() == 7


def test_the_csv_repository_writes_atomically(tmp_path: Path) -> None:
    repository = CsvOrderRepository(tmp_path / "orders.csv")
    repository.save(generate_orders(n_rows=3))

    assert [path.name for path in tmp_path.iterdir()] == ["orders.csv"]
    assert pd.read_csv(tmp_path / "orders.csv")["order_id"].iloc[0] == "CMD-000001"
