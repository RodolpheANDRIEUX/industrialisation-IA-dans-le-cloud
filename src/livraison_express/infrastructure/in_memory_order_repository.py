"""`OrderRepository` en mémoire : pour le développement et les tests, sans base de données.

Limites, à connaître : les données sont perdues au redémarrage et ne sont pas partagées entre
processus. Parfait pour un test, inacceptable en production.
"""

import pandas as pd

from livraison_express.abstractions.order_repository import OrderRepository
from livraison_express.data.quality import require_columns
from livraison_express.domain.order import ORDER_ID_COLUMN


class InMemoryOrderRepository(OrderRepository):
    """Commandes gardées dans un `DataFrame` en mémoire.

    Args:
        orders: Commandes initiales, facultatives (par exemple un jeu synthétique).
    """

    def __init__(self, orders: pd.DataFrame | None = None) -> None:
        self._orders = pd.DataFrame()
        if orders is not None:
            self.save(orders)

    def save(self, orders: pd.DataFrame) -> None:
        """Ajoute des commandes, ou remplace celles dont l'`order_id` existe déjà."""
        require_columns(orders, [ORDER_ID_COLUMN])
        combined = orders if self._orders.empty else pd.concat([self._orders, orders])
        self._orders = combined.drop_duplicates(subset=ORDER_ID_COLUMN, keep="last").reset_index(drop=True)

    def get_all(self) -> pd.DataFrame:
        """Rend une copie de toutes les commandes : l'appelant ne peut pas modifier le dépôt."""
        return self._orders.copy()

    def count(self) -> int:
        """Rend le nombre de commandes enregistrées."""
        return len(self._orders)
