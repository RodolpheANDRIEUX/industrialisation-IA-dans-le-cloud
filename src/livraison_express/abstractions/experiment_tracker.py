"""Abstraction : le suivi des expériences d'entraînement (paramètres, métriques, modèle).

Implémentations : `MlflowTracker` (développement, ou serveur MLflow) et `NullTracker` (aucun
suivi : c'est le cas de l'image Docker, qui n'embarque pas MLflow). L'entraînement ne sait pas
lequel il utilise.
"""

from abc import ABC, abstractmethod
from collections.abc import Mapping
from typing import Any


class ExperimentTracker(ABC):
    """Enregistre un entraînement pour pouvoir le comparer aux autres."""

    @abstractmethod
    def log_run(
        self,
        *,
        params: Mapping[str, str | int | float],
        metrics: Mapping[str, float],
        pipeline: Any,
    ) -> str | None:
        """Enregistre un entraînement.

        Args:
            params: Paramètres de l'entraînement (type de modèle, graine…).
            metrics: Métriques d'évaluation sur le jeu de test.
            pipeline: La pipeline entraînée.

        Returns:
            L'identifiant du run, ou `None` si le suivi est désactivé.
        """
