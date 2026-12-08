"""Erreurs attendues de l'application.

Ce sont des situations prévues (donnée invalide, modèle absent…), pas des bugs : la CLI les affiche
en une ligne et sort avec le code 1, l'API les traduit en code HTTP. Les implémentations techniques
(fichiers, base de données) lèvent ces erreurs et jamais les leurs : le reste de l'application ne
connaît pas l'infrastructure.
"""


class LivraisonExpressError(Exception):
    """Classe mère de toutes les erreurs attendues."""


class ConfigurationError(LivraisonExpressError):
    """La configuration ne permet pas de démarrer ce service (par exemple, une API sans clé en production)."""


class DataQualityError(LivraisonExpressError):
    """Des données ne respectent pas le contrat défini par `Order`."""


class QualityGateError(LivraisonExpressError):
    """Le modèle entraîné n'atteint pas la performance minimale : il n'est pas enregistré."""


class ModelNotFoundError(LivraisonExpressError):
    """Aucun modèle (ou pas la version demandée) n'est disponible dans le stockage."""


class ModelIntegrityError(LivraisonExpressError):
    """Le fichier du modèle ne correspond pas à son empreinte : il a été modifié ou corrompu."""
