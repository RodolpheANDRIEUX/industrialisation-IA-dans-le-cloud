# ADR 0004 : Organisation du dépôt : GitFlow allégé

- **Statut** : acceptée
- **Date** : 2026-12-08

## Contexte

Le projet a deux environnements serveur (staging et production) et doit publier des versions explicites. Le dépôt
est public : tout ce qui y entre doit être vérifié, et son historique doit rester lisible.

## Décision

- **GitFlow allégé** : `main` (production), `develop` (intégration, branche par défaut, déployée en staging),
  `feature/*` et autres branches de travail vers `develop`, `release/X.Y.Z` et `hotfix/*` vers `main`, puis report
  de `main` vers `develop`. Allégé : pas de branche de release longue, pas de `support/*`.
- **Fusions** : squash vers `develop` (un commit lisible par PR, titré par la PR) ; commit de fusion vers `main` et
  pour le report vers `develop` (les deux branches partagent leur historique).
- **Conventional Commits** pour les titres de PR, vérifiés par la CI.
- **SemVer**, une version pour tout le dépôt, dans `pyproject.toml` ; tag `vX.Y.Z` et GitHub Release créés par la
  livraison. **Keep a Changelog** : les notes de version viennent du CHANGELOG, vérifié avant chaque release.
- Branches protégées : PR obligatoire, contrôles `ci-ok` et `Règles de la PR`, pas de poussée forcée. Le workflow
  « Règles de la PR » refuse les flux non prévus (une `feature/*` vers `main`, par exemple).
- Fichiers de collaboration : README, CONTRIBUTING, SECURITY, CODE_OF_CONDUCT, CHANGELOG, LICENSE, modèles d'issue
  et de PR, CODEOWNERS.

## Options écartées

- **Trunk-based** (une seule branche, chaque fusion en production) : plus simple et plus rapide, mais pas de
  staging alimenté en continu distinct de la production, et pas de point de validation explicite d'une version.
- **GitFlow complet** : branches `support/*` et releases longues inutiles pour un seul produit déployé.
- **Versions calculées automatiquement** (semantic-release) : moins de contrôle sur le contenu d'une release ; la
  version reste une décision humaine, vérifiée par la CI.

## Conséquences

- Une release demande quelques gestes (branche, version, CHANGELOG, PR, report) : décrits dans CONTRIBUTING et
  vérifiés par la CI.
- `develop` peut être en avance sur `main` : c'est voulu, le staging montre ce qui partira à la prochaine release.
