"""Commandes synthétiques : la source de données du notebook (cellule 9), à l'identique.

Même générateur, même ordre de tirage, même score métier, même sigmoïde : les métriques restent
comparables à celles du notebook (ROC AUC d'environ 0,85). Ce n'est pas une vérité métier, c'est
une source pédagogique ; elle sera remplacée par la base de l'ERP (ADR 0003).
"""

import numpy as np
import pandas as pd

from livraison_express.domain.order import ORDER_ID_COLUMN, TARGET_COLUMN

WEATHER_PROBABILITY = {"normal": 0.65, "pluie": 0.20, "neige": 0.10, "orage": 0.05}
WEATHER_PENALTY = {"normal": 0, "pluie": 0.10, "neige": 0.25, "orage": 0.30}
ZONE_PROBABILITY = {"centre": 0.30, "proche_banlieue": 0.30, "banlieue": 0.25, "rurale": 0.15}
ZONE_PENALTY = {"centre": 0, "proche_banlieue": 0.10, "banlieue": 0.25, "rurale": 0.45}
CUSTOMER_PROBABILITY = {"standard": 0.80, "premium": 0.20}
PREMIUM_BONUS = 0.15


def generate_orders(n_rows: int = 6000, random_state: int = 42) -> pd.DataFrame:
    """Génère des commandes historiques dont l'éligibilité suit une règle métier bruitée.

    Args:
        n_rows: Nombre de commandes.
        random_state: Graine aléatoire : la même graine donne exactement les mêmes commandes.

    Returns:
        Les commandes, avec `order_id`, `order_date`, les variables et la cible `express_eligible`.
    """
    rng = np.random.default_rng(random_state)

    order_date = pd.date_range(start="2025-01-01", end="2025-12-31", periods=n_rows)
    day_of_week = pd.Series(order_date).dt.day_of_week.to_numpy()

    orders = pd.DataFrame(
        {
            ORDER_ID_COLUMN: [f"CMD-{i:06d}" for i in range(1, n_rows + 1)],
            "order_date": order_date,
            "hour": rng.integers(7, 23, size=n_rows),
            "day_of_week": day_of_week,
            "weekend": (day_of_week >= 5).astype(int),  # noqa: PLR2004 - samedi = 5
            "distance_km": np.round(rng.gamma(shape=2.0, scale=4.0, size=n_rows), 2),
            "order_value_eur": np.round(rng.uniform(10, 250, size=n_rows), 2),
            "weight_kg": np.round(rng.uniform(0.2, 25, size=n_rows), 2),
            "stock_available": rng.binomial(1, 0.85, size=n_rows),
            "preparation_time_min": np.round(rng.normal(loc=25, scale=10, size=n_rows).clip(5, 90), 1),
            "carrier_capacity": np.round(rng.uniform(0.2, 1.0, size=n_rows), 2),
            "weather": rng.choice(list(WEATHER_PROBABILITY), size=n_rows, p=list(WEATHER_PROBABILITY.values())),
            "delivery_zone": rng.choice(list(ZONE_PROBABILITY), size=n_rows, p=list(ZONE_PROBABILITY.values())),
            "customer_type": rng.choice(list(CUSTOMER_PROBABILITY), size=n_rows, p=list(CUSTOMER_PROBABILITY.values())),
        }
    )

    score = (
        2.5
        - 0.18 * orders["distance_km"]
        - 0.035 * orders["preparation_time_min"]
        - 0.035 * orders["weight_kg"]
        - orders["delivery_zone"].map(ZONE_PENALTY)
        - orders["weather"].map(WEATHER_PENALTY)
        + 1.8 * orders["stock_available"]
        + 1.3 * orders["carrier_capacity"]
        + (orders["customer_type"] == "premium") * PREMIUM_BONUS
        - 0.40 * orders["weekend"]
        - 0.08 * np.maximum(orders["hour"] - 18, 0)
    )
    orders[TARGET_COLUMN] = rng.binomial(1, 1 / (1 + np.exp(-score)))
    return orders
