"""Prédiction unitaire (API, cellule 35) et par lot (batch, cellule 47), sans aucune entrée-sortie.

Le modèle est fourni déjà chargé : `Predictor` ne lit aucun fichier, il est donc rapide à
tester et indifférent au stockage.
"""

from datetime import UTC, datetime

import numpy as np
import pandas as pd

from livraison_express.abstractions.model_repository import StoredModel
from livraison_express.data.quality import check_features
from livraison_express.domain.model_card import ModelCard
from livraison_express.domain.order import FEATURE_COLUMNS, Order
from livraison_express.domain.prediction import Prediction

PROBABILITY_COLUMN = "eligibility_probability"
ELIGIBLE_COLUMN = "express_eligible"
DECISION_COLUMN = "decision"


class Predictor:
    """Transforme des commandes en décisions, avec un seuil réglable sans réentraîner.

    Args:
        model: Le modèle chargé et sa fiche.
        threshold: Probabilité minimale pour déclarer une commande éligible.
    """

    def __init__(self, model: StoredModel, threshold: float) -> None:
        if not 0 <= threshold <= 1:
            msg = "Le seuil doit être compris entre 0 et 1."
            raise ValueError(msg)
        self._pipeline = model.pipeline
        self.card: ModelCard = model.card
        self.threshold = threshold

    @property
    def model_version(self) -> str:
        """Version du modèle servi."""
        return self.card.model_version

    def _probabilities(self, features: pd.DataFrame) -> np.ndarray:
        probabilities: np.ndarray = self._pipeline.predict_proba(features[FEATURE_COLUMNS])[:, 1]
        return probabilities

    def predict(self, order: Order) -> Prediction:
        """Prédit l'éligibilité d'une commande déjà validée par son contrat."""
        probability = float(self._probabilities(pd.DataFrame([order.model_dump()]))[0])
        eligible = probability >= self.threshold
        return Prediction(
            express_eligible=eligible,
            decision="oui" if eligible else "non",
            probability=round(probability, 4),
            threshold=self.threshold,
            model_version=self.model_version,
            prediction_timestamp=datetime.now(UTC),
        )

    def predict_batch(self, orders: pd.DataFrame) -> pd.DataFrame:
        """Prédit un lot de commandes, refusé en entier si une seule ligne est hors contrat.

        Returns:
            Une copie de `orders` avec trois colonnes de plus : `eligibility_probability`,
            `express_eligible` (0 ou 1) et `decision` (« oui » ou « non »).

        Raises:
            DataQualityError: En nommant la première ligne invalide.
        """
        check_features(orders)
        probabilities = self._probabilities(orders)
        eligible = probabilities >= self.threshold
        result = orders.copy()
        result[PROBABILITY_COLUMN] = probabilities.round(4)
        result[ELIGIBLE_COLUMN] = eligible.astype(int)
        result[DECISION_COLUMN] = np.where(eligible, "oui", "non")
        return result
