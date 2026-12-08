"""Livraison express : prédire si une commande peut être livrée dans la journée.

Le paquet transforme le notebook `notebooks/project_test_v1_final_final2.ipynb` en application :
entraînement (job), prédiction (API HTTP et batch) et stockage du modèle, derrière des abstractions
qui séparent le métier des choix techniques (voir `docs/architecture.md`).
"""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("livraison-express")
except PackageNotFoundError:  # pragma: no cover - code lu sans être installé
    __version__ = "0.0.0"
