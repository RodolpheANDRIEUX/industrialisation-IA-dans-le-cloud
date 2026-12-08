# Contribuer

Merci de contribuer à Livraison express. Ce guide décrit le flux de travail ; chaque règle est vérifiée
automatiquement par la CI, qui explique ce qui manque quand elle échoue.

## Mettre en place l'environnement

```bash
uv sync --all-extras        # Python 3.14 et les versions exactes de uv.lock, MLflow compris
uv run pytest               # vérifier que tout passe avant de commencer
```

Docker est utile pour tester l'image : `docker compose up --build`, puis
`sh .github/scripts/test-de-fumee.sh livraison-express:dev` (le test de fumée de la CI).

## Branches : GitFlow allégé

Branches `feature/*` et `release/X.Y.Z` (simplifiées dans le schéma) :

```mermaid
gitGraph
    commit id: "v0.1.0" tag: "v0.1.0"
    branch develop
    checkout develop
    branch feature
    commit id: "feat: …"
    checkout develop
    merge feature id: "squash"
    branch release
    commit id: "chore(release): 0.2.0"
    checkout main
    merge release tag: "v0.2.0"
    checkout develop
    merge main id: "report de main"
```

| Branche | Rôle | Part de | Fusionnée dans |
|---|---|---|---|
| `main` | La production : chaque commit y est une version publiée | — | — |
| `develop` | L'intégration, branche par défaut : chaque commit est déployé en staging | — | — |
| `feature/*`, `fix/*`, `docs/*`, `refactor/*`, `test/*`, `perf/*`, `build/*`, `ci/*`, `chore/*` | Le travail courant | `develop` | `develop` |
| `release/X.Y.Z` | Préparer une version : numéro, CHANGELOG, derniers correctifs | `develop` | `main`, puis `main` → `develop` |
| `hotfix/*` | Corriger la production sans attendre la prochaine release | `main` | `main`, puis `main` → `develop` |

`main` et `develop` sont protégées : pas de poussée directe, pas de poussée forcée, une PR dont les contrôles
`ci-ok` et `Règles de la PR` sont verts. Le workflow « Règles de la PR » refuse tout autre flux.

Pourquoi GitFlow allégé plutôt que le développement sur une seule branche : on garde un environnement de staging
alimenté en continu et des versions de production explicites, validées à la main (ADR 0004).

## Commits et titres de PR : Conventional Commits

```text
type(portée facultative): description à l'impératif, en français
```

Types : `feat` (fonctionnalité), `fix` (correction), `perf`, `refactor`, `docs`, `test`, `build` (dépendances,
image), `ci`, `chore`, `revert` ; `!` après le type signale un changement incompatible (`feat(api)!: …`).
Exemples : `feat(api): ajouter la route /v1/model`, `fix(etl): rejeter les commandes sans zone`.

Les PR vers `develop` sont fusionnées en **squash** : le titre de la PR devient le message du commit, d'où la règle
sur le titre. Les PR vers `main`, et le report de `main` vers `develop`, sont fusionnées par **commit de fusion**,
pour que les deux branches partagent leur historique.

## Pull requests

1. Créer une branche depuis `develop` : `git switch -c feature/ma-fonctionnalite develop`.
2. Coder **avec ses tests** ; la couverture ne doit pas descendre sous 90 %.
3. Mettre à jour la documentation concernée : README, `docs/`, une ADR pour une décision structurante
   ([docs/adr](docs/adr/README.md)), le contrat de l'API si elle change :
   `uv run livraison-express openapi --output docs/openapi.json`.
4. Ajouter une ligne sous `## [Unreleased]` dans [CHANGELOG.md](CHANGELOG.md) si le changement est visible
   (API, modèle, configuration, déploiement).
5. Ouvrir la PR vers `develop` en remplissant le modèle ; la CI se lance.

Avant de pousser :

```bash
uv run ruff check --fix && uv run ruff format && uv run mypy && uv run pytest
```

## Versions : SemVer

`MAJEUR.MINEUR.CORRECTIF`, une seule version pour le dépôt (application, image, réconciliateur) :
- **majeur** : changement incompatible du contrat de l'API ou de la configuration ;
- **mineur** : fonctionnalité compatible (nouvelle route, nouvelle variable facultative, nouveau modèle) ;
- **correctif** : correction compatible.

La version vit dans `pyproject.toml` ; le tag `vX.Y.Z`, la GitHub Release et l'image `X.Y.Z` sont créés par le
workflow de livraison, jamais à la main.

## Publier une release

```bash
git switch -c release/0.2.0 develop
# 1. pyproject.toml : version = "0.2.0"
uv lock                                                     # 2. reporte la version dans uv.lock
uv run livraison-express openapi --output docs/openapi.json  # 3. le contrat porte la version
# 4. CHANGELOG.md : « ## [Unreleased] » devient « ## [0.2.0] - AAAA-MM-JJ », et une section vide est recréée
git commit -am "chore(release): 0.2.0"
git push -u origin release/0.2.0
```

Ouvrir la PR `release/0.2.0` → `main`. La CI vérifie que la version monte, que `uv.lock` est cohérent, que le tag
n'existe pas et que la section du CHANGELOG est remplie. Après la fusion :
1. le workflow « Livraison » attend l'**approbation** de l'environnement `production` dans GitHub (Actions) ;
2. il publie et signe l'image `0.2.0`, puis le tag `v0.2.0` et la GitHub Release (notes = section du CHANGELOG) ;
3. le réconciliateur de production la déploie ; le statut `deploiement/production` apparaît sur le commit.

Enfin, ouvrir la PR `main` → `develop` (commit de fusion) pour reporter la release sur `develop`.

Un **hotfix** suit le même chemin depuis `main` : `hotfix/description`, version de correctif, PR vers `main`, puis
report vers `develop`.

## Dépendances

Dependabot ouvre chaque lundi des PR vers `develop` (dépendances Python, actions GitHub, images de base), après un
délai de 7 jours. Elles passent la même CI ; les fusionner si elle est verte. À la main : `uv add paquet`
(production) ou `uv add --dev paquet`, puis committer `pyproject.toml` et `uv.lock`.

## Signaler un problème

Bugs et idées : les modèles d'issue du dépôt. Une faille de sécurité ne passe **jamais** par une issue publique :
voir [SECURITY.md](SECURITY.md).
