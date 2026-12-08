"""`OrderRepository` sur un fichier CSV : une source de données simple, lisible et versionnable.

Sert à entraîner sur un export (par exemple `livraison-express generate-data`), et montre qu'une
deuxième implémentation remplit le même contrat que la première sans toucher au métier.
"""

import os
from pathlib import Path

import pandas as pd

from livraison_express.abstractions.order_repository import OrderRepository
from livraison_express.data.quality import require_columns
from livraison_express.domain.order import ORDER_ID_COLUMN


class CsvOrderRepository(OrderRepository):
    """Commandes stockées dans un fichier CSV (séparateur virgule, en-tête, UTF-8).

    L'écriture passe par un fichier temporaire puis un renommage atomique : un lecteur ne voit
    jamais un fichier à moitié écrit.

    Args:
        path: Chemin du fichier. Il est créé au premier `save` s'il n'existe pas.
    """

    def __init__(self, path: Path) -> None:
        self._path = path

    def save(self, orders: pd.DataFrame) -> None:
        """Ajoute des commandes, ou remplace celles dont l'`order_id` existe déjà."""
        require_columns(orders, [ORDER_ID_COLUMN])
        existing = self.get_all()
        combined = orders if existing.empty else pd.concat([existing, orders])
        combined = combined.drop_duplicates(subset=ORDER_ID_COLUMN, keep="last")

        self._path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self._path.with_name(f".{self._path.name}.tmp")
        combined.to_csv(temporary, index=False)
        os.replace(temporary, self._path)

    def get_all(self) -> pd.DataFrame:
        """Lit toutes les commandes du fichier ; un fichier absent est un dépôt vide."""
        if not self._path.is_file():
            return pd.DataFrame()
        return pd.read_csv(self._path, dtype={ORDER_ID_COLUMN: str})

    def count(self) -> int:
        """Rend le nombre de commandes du fichier."""
        return len(self.get_all())
