"""Racine de composition : le seul module qui choisit les implémentations concrètes.

```text
abstractions/OrderRepository     ← InMemoryOrderRepository | CsvOrderRepository | (PostgreSQL…)
abstractions/ModelRepository     ← FileModelRepository     | (registre de modèles…)
abstractions/ExperimentTracker   ← MlflowTracker           | NullTracker
            ↓ injectées dans
ml/ModelTrainer, ml/Predictor    → utilisés par api/ et cli
```

Le choix dépend uniquement de `Settings`, donc de l'environnement : ajouter une base de données,
c'est une implémentation de plus et une branche de plus ici, sans toucher au métier ni à l'API.
Pas de singleton ni d'état global : chaque appel construit des objets neufs, et les tests
construisent les leurs.
"""

from livraison_express.abstractions.experiment_tracker import ExperimentTracker
from livraison_express.abstractions.model_repository import ModelRepository
from livraison_express.abstractions.order_repository import OrderRepository
from livraison_express.data.synthetic import generate_orders
from livraison_express.infrastructure.csv_order_repository import CsvOrderRepository
from livraison_express.infrastructure.file_model_repository import FileModelRepository
from livraison_express.infrastructure.in_memory_order_repository import InMemoryOrderRepository
from livraison_express.infrastructure.mlflow_tracker import MlflowTracker
from livraison_express.infrastructure.null_tracker import NullTracker
from livraison_express.ml.predictor import Predictor
from livraison_express.ml.training import ModelTrainer, TrainingConfig
from livraison_express.settings import Settings


def build_order_repository(settings: Settings) -> OrderRepository:
    """Source des commandes d'entraînement, selon `LIVRAISON_ORDER_STORE`."""
    if settings.order_store == "csv":
        return CsvOrderRepository(settings.orders_csv)
    return InMemoryOrderRepository(generate_orders(n_rows=settings.synthetic_rows, random_state=settings.random_state))


def build_model_repository(settings: Settings) -> ModelRepository:
    """Stockage des modèles, dans `LIVRAISON_MODEL_DIR`."""
    return FileModelRepository(settings.model_dir, keep=settings.models_to_keep)


def build_tracker(settings: Settings) -> ExperimentTracker:
    """Suivi MLflow si `LIVRAISON_MLFLOW_TRACKING_URI` est renseignée, aucun sinon."""
    if settings.mlflow_tracking_uri:
        return MlflowTracker(settings.mlflow_tracking_uri)
    return NullTracker()


def build_trainer(settings: Settings) -> ModelTrainer:
    """Le cas d'usage d'entraînement, avec ses dépendances."""
    return ModelTrainer(
        model_repository=build_model_repository(settings),
        tracker=build_tracker(settings),
        config=TrainingConfig(
            random_state=settings.random_state,
            test_size=settings.test_size,
            threshold=settings.threshold,
            min_roc_auc=settings.min_roc_auc,
        ),
    )


def load_predictor(settings: Settings) -> Predictor:
    """Charge le modèle servi (`LIVRAISON_MODEL_VERSION`, ou la version courante).

    Raises:
        ModelNotFoundError: Si aucun modèle n'est disponible.
        ModelIntegrityError: Si le modèle ne correspond pas à son empreinte.
    """
    model = build_model_repository(settings).load(settings.model_version)
    return Predictor(model, threshold=settings.threshold)
