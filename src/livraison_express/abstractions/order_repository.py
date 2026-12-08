"""Abstraction : où l'application lit et range les commandes historiques (avec leur issue connue).

Les données viennent de systèmes externes (ERP, base analytique) et peuvent être sales : le dépôt
les rend telles quelles, comme la couche « bronze » d'une architecture médaillon. Les nettoyer et
les valider est le travail de la pipeline de données (`livraison_express.data.quality`), pas du
stockage. D'où un échange en `DataFrame` : c'est une lecture analytique, en masse.

Implémentations : `InMemoryOrderRepository` (dev, tests), `CsvOrderRepository` (fichier).
La base PostgreSQL ou MongoDB de la suite du projet s'ajoutera ici, sans toucher au reste (ADR 0003).
"""

from abc import ABC, abstractmethod

import pandas as pd


class OrderRepository(ABC):
    """Persistance des commandes historiques.

    Contrat attendu de toute implémentation (vérifié par `tests/test_order_repositories.py`) :

    - `save` ajoute ou remplace des commandes selon leur `order_id`, sans créer de doublon ;
    - `get_all` rend toutes les commandes, colonnes comprises, sans les valider ;
    - un dépôt vide rend un `DataFrame` vide, jamais une erreur.
    """

    @abstractmethod
    def save(self, orders: pd.DataFrame) -> None:
        """Ajoute des commandes, ou remplace celles dont l'`order_id` existe déjà.

        Args:
            orders: Commandes à enregistrer, avec au moins la colonne `order_id`.

        Raises:
            DataQualityError: Si la colonne `order_id` est absente.
        """

    @abstractmethod
    def get_all(self) -> pd.DataFrame:
        """Rend toutes les commandes enregistrées, brutes (non validées)."""

    @abstractmethod
    def count(self) -> int:
        """Rend le nombre de commandes enregistrées."""
