"""La fiche d'identité d'un modèle entraîné (cellule 56 du notebook, complétée pour la traçabilité)."""

from datetime import datetime

from pydantic import BaseModel, Field

DEFAULT_LIMITATIONS = [
    "Le jeu de données utilisé est synthétique.",
    "La décision ne doit pas être utilisée sans validation des règles métier.",
    "Les performances peuvent varier sur des données réelles.",
    "Le modèle ne remplace pas une analyse des contraintes opérationnelles.",
]


class ModelCard(BaseModel):
    """Métadonnées enregistrées à côté de chaque modèle.

    Elles répondent aux questions d'exploitation : quel modèle tourne, entraîné quand, sur quelles
    données (empreinte), avec quel code et quelles bibliothèques, et avec quelles performances.
    """

    project: str = "livraison-express"
    model_version: str = Field(description="Identifiant unique du modèle, attribué à l'entraînement.")
    code_version: str = Field(description="Version de l'application qui l'a entraîné.")
    trained_at: datetime
    model_type: str = "LogisticRegression"
    task: str = "classification binaire"
    target: str
    features: list[str]
    threshold: float = Field(ge=0, le=1, description="Seuil utilisé pour l'évaluation.")
    metrics: dict[str, float]
    training_rows: int
    test_rows: int
    data_fingerprint: str = Field(description="Empreinte SHA-256 des données d'entraînement.")
    sklearn_version: str
    python_version: str
    mlflow_run_id: str | None = Field(default=None, description="Run MLflow, si le suivi est activé.")
    limitations: list[str] = Field(default_factory=lambda: list(DEFAULT_LIMITATIONS))
