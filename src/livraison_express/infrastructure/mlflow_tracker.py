"""`ExperimentTracker` MLflow : paramètres, métriques et modèle de chaque entraînement (cellule 27).

MLflow est une dépendance facultative (`uv sync --extra tracking`) : il n'est importé qu'ici, au
moment de l'enregistrement, et l'image Docker de production ne l'embarque pas.
"""

from collections.abc import Mapping
from typing import Any

from livraison_express.abstractions.experiment_tracker import ExperimentTracker

EXPERIMENT_NAME = "livraison-express"

# MLflow sérialise le modèle avec skops (format sûr, sans pickle arbitraire) : seuls les types
# listés ici sont autorisés au rechargement. `numpy.dtype` vient du `OneHotEncoder` de la pipeline.
SKOPS_TRUSTED_TYPES = ["numpy.dtype"]


class MlflowTracker(ExperimentTracker):
    """Enregistre chaque entraînement dans MLflow.

    Args:
        tracking_uri: Adresse du suivi : base locale (`sqlite:///mlflow.db`) ou serveur MLflow.
        experiment: Nom de l'expérience MLflow.
    """

    def __init__(self, tracking_uri: str, experiment: str = EXPERIMENT_NAME) -> None:
        self._tracking_uri = tracking_uri
        self._experiment = experiment

    def log_run(
        self,
        *,
        params: Mapping[str, str | int | float],
        metrics: Mapping[str, float],
        pipeline: Any,
    ) -> str:
        """Crée un run MLflow et rend son identifiant."""
        import mlflow  # noqa: PLC0415 - dépendance facultative, importée seulement si utilisée
        import mlflow.sklearn  # noqa: PLC0415

        mlflow.set_tracking_uri(self._tracking_uri)
        mlflow.set_experiment(self._experiment)
        with mlflow.start_run(run_name="logistic-regression") as run:
            mlflow.log_params(dict(params))
            mlflow.log_metrics(dict(metrics))
            mlflow.sklearn.log_model(pipeline, name="model", skops_trusted_types=SKOPS_TRUSTED_TYPES)
            return str(run.info.run_id)
