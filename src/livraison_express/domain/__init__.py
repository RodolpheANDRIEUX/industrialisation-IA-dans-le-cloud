"""Le métier : ce qu'est une commande, une prédiction, un modèle, et les erreurs attendues.

Cette couche ne dépend d'aucune autre couche du paquet, ni d'aucune technologie de stockage ou
de service (pas de FastAPI, de scikit-learn ni de fichiers). Pydantic y sert de langage de contrat.
"""

from livraison_express.domain.errors import (
    DataQualityError,
    LivraisonExpressError,
    ModelIntegrityError,
    ModelNotFoundError,
    QualityGateError,
)
from livraison_express.domain.model_card import ModelCard
from livraison_express.domain.order import (
    CATEGORICAL_FEATURES,
    FEATURE_COLUMNS,
    NUMERIC_FEATURES,
    ORDER_DATE_COLUMN,
    ORDER_ID_COLUMN,
    TARGET_COLUMN,
    Order,
)
from livraison_express.domain.prediction import Decision, Prediction

__all__ = [
    "CATEGORICAL_FEATURES",
    "FEATURE_COLUMNS",
    "NUMERIC_FEATURES",
    "ORDER_DATE_COLUMN",
    "ORDER_ID_COLUMN",
    "TARGET_COLUMN",
    "DataQualityError",
    "Decision",
    "LivraisonExpressError",
    "ModelCard",
    "ModelIntegrityError",
    "ModelNotFoundError",
    "Order",
    "Prediction",
    "QualityGateError",
]
