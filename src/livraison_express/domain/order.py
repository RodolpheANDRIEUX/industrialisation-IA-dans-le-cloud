"""Le contrat de données : le seul endroit qui dit à quoi ressemble une commande valide.

Les mêmes règles protègent l'entrée de l'API, les fichiers du batch et les données d'entraînement :
impossible que les trois divergent. Les listes de variables (`FEATURE_COLUMNS`…) sont dérivées
du même contrat, et un test vérifie qu'elles correspondent exactement aux champs de `Order`.
"""

from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator

TARGET_COLUMN = "express_eligible"
"""Variable à prédire : 1 si la commande a pu être livrée en express, 0 sinon."""

ORDER_ID_COLUMN = "order_id"
"""Identifiant métier d'une commande : il sert au dédoublonnage, jamais au modèle."""

ORDER_DATE_COLUMN = "order_date"
"""Date de la commande : présente dans les données historiques, inutilisée par le modèle."""

NUMERIC_FEATURES = [
    "hour",
    "day_of_week",
    "weekend",
    "distance_km",
    "order_value_eur",
    "weight_kg",
    "stock_available",
    "preparation_time_min",
    "carrier_capacity",
]
CATEGORICAL_FEATURES = ["weather", "delivery_zone", "customer_type"]
FEATURE_COLUMNS = [*NUMERIC_FEATURES, *CATEGORICAL_FEATURES]

NonNegative = Annotated[float, Field(ge=0, allow_inf_nan=False)]
Flag = Literal[0, 1]

EXAMPLE_ORDER: dict[str, JsonValue] = {
    "hour": 14,
    "day_of_week": 2,
    "weekend": 0,
    "distance_km": 3.5,
    "order_value_eur": 89.9,
    "weight_kg": 2.4,
    "stock_available": 1,
    "preparation_time_min": 18,
    "carrier_capacity": 0.85,
    "weather": "normal",
    "delivery_zone": "centre",
    "customer_type": "premium",
}


class Order(BaseModel):
    """Les caractéristiques d'une commande, telles que le modèle les attend.

    Un champ inconnu est refusé plutôt qu'ignoré : une faute de frappe côté client doit se voir.
    `order_id` n'en fait pas partie, car l'identifiant ne doit jamais influencer la prédiction.
    """

    model_config = ConfigDict(extra="forbid", frozen=True, json_schema_extra={"examples": [EXAMPLE_ORDER]})

    hour: int = Field(ge=0, le=23, description="Heure de la commande (0 à 23).")
    day_of_week: int = Field(ge=0, le=6, description="Jour de la semaine : 0 = lundi, 6 = dimanche.")
    weekend: Flag = Field(description="1 si la commande est passée le samedi ou le dimanche.")
    distance_km: NonNegative = Field(description="Distance de livraison, en kilomètres.")
    order_value_eur: NonNegative = Field(description="Montant de la commande, en euros.")
    weight_kg: NonNegative = Field(description="Poids du colis, en kilogrammes.")
    stock_available: Flag = Field(description="1 si tous les articles sont en stock.")
    preparation_time_min: NonNegative = Field(description="Temps de préparation estimé, en minutes.")
    carrier_capacity: float = Field(
        ge=0, le=1, allow_inf_nan=False, description="Capacité restante du transporteur (0 à 1)."
    )
    weather: Literal["normal", "pluie", "neige", "orage"] = Field(description="Météo prévue.")
    delivery_zone: Literal["centre", "proche_banlieue", "banlieue", "rurale"] = Field(description="Zone de livraison.")
    customer_type: Literal["standard", "premium"] = Field(description="Type de client.")

    @model_validator(mode="after")
    def _weekend_matches_day_of_week(self) -> Self:
        """Refuse une commande dont `weekend` contredit `day_of_week`."""
        if self.weekend != (self.day_of_week >= 5):  # noqa: PLR2004 - samedi = 5
            msg = "weekend doit valoir 1 exactement quand day_of_week vaut 5 ou 6"
            raise ValueError(msg)
        return self
