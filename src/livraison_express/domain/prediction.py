"""Le résultat d'une prédiction, avec les mêmes champs que la fonction métier du notebook."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

Decision = Literal["oui", "non"]


class Prediction(BaseModel):
    """Éligibilité d'une commande à la livraison express.

    La probabilité et la décision sont distinctes : 0,51 et 0,99 donnent toutes deux « oui » avec un
    seuil de 0,5, mais pas avec la même confiance. Le seuil traduit le score en décision : il se
    règle sans réentraîner le modèle.
    """

    express_eligible: bool = Field(description="Décision, pour les machines.")
    decision: Decision = Field(description="Décision, pour les humains.")
    probability: float = Field(ge=0, le=1, description="Probabilité d'éligibilité estimée.")
    threshold: float = Field(ge=0, le=1, description="Seuil de décision appliqué.")
    model_version: str = Field(description="Version du modèle qui a produit la prédiction.")
    prediction_timestamp: datetime = Field(description="Date de la prédiction (UTC).")
