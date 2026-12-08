"""Les contrats que l'application attend de son infrastructure (inversion de dépendance).

Le code métier (entraînement, prédiction, API) ne dépend que de ces classes abstraites. Les
implémentations vivent dans `livraison_express.infrastructure`, et le seul endroit qui les choisit
est la racine de composition `livraison_express.bootstrap`, selon la configuration de
l'environnement (dev, test, staging, production). Changer de stockage ne touche donc ni au
métier ni à l'API.
"""

from livraison_express.abstractions.experiment_tracker import ExperimentTracker
from livraison_express.abstractions.model_repository import ModelRepository, StoredModel
from livraison_express.abstractions.order_repository import OrderRepository

__all__ = ["ExperimentTracker", "ModelRepository", "OrderRepository", "StoredModel"]
