"""Abstraction : où l'application range les modèles entraînés et d'où l'API les charge.

Trois besoins, à ne pas confondre :

1. **écrire** un modèle et sa fiche à la fin d'un entraînement (job) ;
2. **lire** un modèle déjà entraîné au démarrage de l'API : un service de prédiction ne
   réentraîne jamais, il charge un artefact produit ailleurs ;
3. **savoir quelle version est en service**, et pouvoir revenir à la précédente sans réentraîner.

Implémentation : `FileModelRepository` (dossier local ou volume Docker). Un registre de modèles
(MLflow, stockage objet) pourra la remplacer sans toucher au reste (ADR 0002).
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any

from livraison_express.domain.model_card import ModelCard


@dataclass(frozen=True)
class StoredModel:
    """Un modèle chargé depuis le stockage, avec sa fiche.

    Attributes:
        pipeline: La pipeline scikit-learn entraînée (prétraitement et classifieur).
        card: Sa fiche d'identité : version, métriques, variables, empreinte des données.
    """

    pipeline: Any
    card: ModelCard


class ModelRepository(ABC):
    """Stockage versionné des modèles entraînés.

    Contrat attendu de toute implémentation :

    - une version enregistrée est immuable : `save` refuse d'écraser une version existante ;
    - `save` rend la nouvelle version courante, de façon atomique : un lecteur voit l'ancienne ou
      la nouvelle, jamais un état intermédiaire ;
    - `load` vérifie l'intégrité de l'artefact avant de le charger ;
    - les erreurs levées sont celles du domaine (`ModelNotFoundError`, `ModelIntegrityError`).
    """

    @abstractmethod
    def save(self, pipeline: Any, card: ModelCard) -> None:
        """Enregistre un modèle sous la version `card.model_version` et en fait la version courante.

        Raises:
            FileExistsError: Si cette version existe déjà.
        """

    @abstractmethod
    def load(self, version: str | None = None) -> StoredModel:
        """Charge une version précise, ou la version courante si `version` vaut `None`.

        Raises:
            ModelNotFoundError: Si aucun modèle (ou pas cette version) n'est disponible.
            ModelIntegrityError: Si l'artefact ne correspond pas à son empreinte enregistrée.
        """

    @abstractmethod
    def current_version(self) -> str | None:
        """Rend la version courante, ou `None` si aucun modèle n'a encore été enregistré."""

    @abstractmethod
    def versions(self) -> list[str]:
        """Rend les versions disponibles, de la plus ancienne à la plus récente."""
