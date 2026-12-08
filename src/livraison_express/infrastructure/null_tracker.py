"""`ExperimentTracker` qui n'enregistre rien : suivi désactivé (image Docker, tests rapides)."""

from collections.abc import Mapping
from typing import Any

from livraison_express.abstractions.experiment_tracker import ExperimentTracker


class NullTracker(ExperimentTracker):
    """Ne fait rien : la fiche du modèle garde tout de même ses métriques et l'empreinte des données."""

    def log_run(
        self,
        *,
        params: Mapping[str, str | int | float],
        metrics: Mapping[str, float],
        pipeline: Any,
    ) -> str | None:
        """N'enregistre rien et rend `None`."""
        del params, metrics, pipeline
        return None
