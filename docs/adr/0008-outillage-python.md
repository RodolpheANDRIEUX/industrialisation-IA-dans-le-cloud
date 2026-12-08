# ADR 0008 : Outillage Python

- **Statut** : acceptée
- **Date** : 2026-12-08

## Contexte

Le code doit être reproductible (mêmes versions partout), lisible, documenté et typé, et sa qualité vérifiée
automatiquement, en local comme en CI. Notre TP1 utilisait uv ; la correction du cours, `pip` et un
`requirements.txt` non verrouillé.

## Décision

| Besoin | Outil | Réglage |
|---|---|---|
| Python, environnements, dépendances, build | **uv** | Python 3.14 (`.python-version`), `uv.lock` verrouillé et vérifié (`--locked`), backend de build `uv_build` ; MLflow en extra facultatif |
| Lint et mise en forme | **ruff** | Règles E, W, F, I, N, UP, B, S (sécurité), C4, SIM, RUF, PT, PL (pylint), **D (docstrings, convention Google)** ; lignes de 120 caractères |
| Types | **mypy strict** | Plugin Pydantic ; toutes les fonctions annotées, y compris les tests |
| Tests | **pytest** | Avertissements traités comme des erreurs, marqueurs stricts, marqueur `etl` pour la pipeline de données, couverture de branches avec **seuil de 90 %** |
| Configuration | **pydantic-settings** | Variables `LIVRAISON_*` validées au démarrage |
| Contrats de données | **Pydantic** | `Order` : bornes, valeurs permises, champs inconnus refusés, cohérence entre champs |

Chaque module, classe et fonction publique a une docstring ; chaque signature est typée : la documentation du code
est vérifiée par ruff et mypy, pas seulement recommandée.

## Options écartées

- **pip + requirements.txt** : pas de verrouillage des dépendances transitives, pas de gestion de Python.
- **Poetry** : plus lent, et uv gère aussi l'installation de Python, y compris dans l'image Docker.
- **flake8 + black + isort + pylint** : quatre outils pour ce que ruff fait seul, bien plus vite.
- **pyright** : équivalent ; mypy a un plugin Pydantic officiel.

## Conséquences

- La CI et le poste du développeur lancent exactement les mêmes commandes (CONTRIBUTING).
- Les avertissements de dépréciation d'une bibliothèque cassent les tests : on les découvre à la mise à jour
  (Dependabot), pas en production.
