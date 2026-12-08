# Livraison express

[![CI](https://github.com/RodolpheANDRIEUX/industrialisation-IA-dans-le-cloud/actions/workflows/ci.yml/badge.svg?branch=develop)](https://github.com/RodolpheANDRIEUX/industrialisation-IA-dans-le-cloud/actions/workflows/ci.yml)
[![Livraison](https://github.com/RodolpheANDRIEUX/industrialisation-IA-dans-le-cloud/actions/workflows/livraison.yml/badge.svg)](https://github.com/RodolpheANDRIEUX/industrialisation-IA-dans-le-cloud/actions/workflows/livraison.yml)
[![CodeQL](https://github.com/RodolpheANDRIEUX/industrialisation-IA-dans-le-cloud/actions/workflows/codeql.yml/badge.svg?branch=develop)](https://github.com/RodolpheANDRIEUX/industrialisation-IA-dans-le-cloud/actions/workflows/codeql.yml)
[![Licence MIT](https://img.shields.io/badge/licence-MIT-blue.svg)](LICENSE)

Prédit si une commande peut être livrée **en express**. Un notebook d'exploration
([`notebooks/project_test_v1_final_final2.ipynb`](notebooks/project_test_v1_final_final2.ipynb)) devenu une
application prête pour la production : une API, des jobs d'entraînement et de prédiction par lot, une image Docker
durcie, une CI/CD complète et un déploiement GitOps sur deux environnements (staging, production).

| Brique | Rôle |
|---|---|
| API HTTP (FastAPI) | Prédit l'éligibilité d'une commande en temps réel, avec clé d'API |
| Job d'entraînement | Extrait, nettoie et valide les commandes, entraîne, contrôle la qualité, enregistre une version du modèle |
| Job batch | Prédit toutes les commandes d'un fichier CSV |
| Image Docker | La même image pour l'API et les jobs : distroless, non-root, sans shell, signée |
| CI/CD (GitHub Actions) | Teste chaque PR, publie les images sur GHCR, livre en staging puis en production après approbation |
| Réconciliateur GitOps | Applique sur le serveur l'état décrit par `develop` (staging) et `main` (production) |

Architecture : [docs/architecture.md](docs/architecture.md) · CI/CD : [docs/ci-cd.md](docs/ci-cd.md) ·
Exploitation : [docs/runbook.md](docs/runbook.md) · Décisions : [docs/adr](docs/adr/README.md).

## Démarrage rapide

### Avec Docker (le plus simple)

Prérequis : Docker et Docker Compose v2.

```bash
docker compose up --build
```

Le job `train` entraîne un modèle dans le volume `modeles` (une seule fois), puis l'API démarre et le sert sur
<http://127.0.0.1:8000> (documentation interactive : <http://127.0.0.1:8000/docs>).

```bash
curl -s http://127.0.0.1:8000/health/ready
curl -s -X POST http://127.0.0.1:8000/v1/predict -H "Content-Type: application/json" -d @examples/order.json
```

```json
{"express_eligible": true, "decision": "oui", "probability": 0.9632, "threshold": 0.5,
 "model_version": "20261208-132108-3ddeeb", "prediction_timestamp": "2026-12-08T13:21:15.008745Z"}
```

En local (`dev`), aucune clé n'est exigée. Réentraîner : `docker compose run --rm train train`, puis
`docker compose restart api`.

### Avec Python (développement)

Prérequis : [uv](https://docs.astral.sh/uv/) 0.13 ; il installe lui-même Python 3.14.

```bash
uv sync                                     # environnement et dépendances exactes (uv.lock)
uv run livraison-express train              # entraîne et enregistre un modèle dans models/
uv run livraison-express serve              # API sur http://127.0.0.1:8000
uv run livraison-express predict --file examples/order.json
uv run livraison-express predict-batch --input examples/orders.csv --output predictions/orders.csv
```

Suivi des expériences avec MLflow (facultatif) :

```bash
uv sync --extra tracking
LIVRAISON_MLFLOW_TRACKING_URI=sqlite:///mlflow.db uv run livraison-express train
uv run mlflow ui --backend-store-uri sqlite:///mlflow.db
```

## API

| Route | Rôle | Clé d'API |
|---|---|---|
| `GET /health` | Vivacité : le processus répond ; version, commit, environnement | non |
| `GET /health/ready` | Disponibilité : un modèle est chargé (503 sinon) ; sert au healthcheck | non |
| `GET /v1/model` | Fiche du modèle servi : version, date, métriques, données d'entraînement | oui |
| `POST /v1/predict` | Éligibilité d'une commande à la livraison express | oui |

Le contrat complet est publié dans [docs/openapi.json](docs/openapi.json) (vérifié par les tests). Une commande
invalide (valeur hors bornes, champ inconnu, week-end incohérent avec le jour) est refusée avec un code 422.
En staging et en production, chaque appel protégé porte l'en-tête `X-API-Key` ; chaque réponse renvoie un
`X-Request-ID`, repris dans les journaux.

## Ligne de commande

| Commande | Rôle |
|---|---|
| `train [--if-missing]` | Job d'entraînement ; `--if-missing` : seulement s'il n'existe aucun modèle (premier déploiement) |
| `predict-batch --input … --output …` | Job batch : ajoute probabilité et décision à chaque ligne d'un CSV |
| `predict --file …` | Prédit une commande JSON (`-` pour l'entrée standard), sans serveur |
| `serve` | Démarre l'API |
| `models` | Liste les versions de modèle, et la courante |
| `generate-data --output …` | Exporte des commandes synthétiques (celles du notebook) en CSV |
| `api-key` | Crée une clé d'API et son empreinte SHA-256 |
| `openapi [--output …]` | Écrit le contrat OpenAPI |

Code de sortie 0 en cas de succès, 1 pour une erreur attendue (donnée invalide, modèle absent, configuration
incorrecte), affichée en une ligne de journal.

## Configuration

Tout se règle par variables d'environnement `LIVRAISON_*` (ou un fichier `.env` local) : la même image sert dans
tous les environnements. La liste complète, commentée, est dans [.env.example](.env.example). Les principales :

| Variable | Défaut | Rôle |
|---|---|---|
| `LIVRAISON_ENVIRONMENT` | `dev` | `dev`, `test`, `staging` ou `production` |
| `LIVRAISON_API_KEY_HASHES` | vide | Empreintes des clés acceptées ; obligatoire pour l'API en staging et en production |
| `LIVRAISON_MODEL_DIR` | `models` | Dossier des versions de modèle (`/models` dans l'image) |
| `LIVRAISON_MODEL_VERSION` | courante | Version servie ; sert au retour arrière du modèle |
| `LIVRAISON_ORDER_STORE` | `synthetic` | Source d'entraînement : `synthetic` ou `csv` (`LIVRAISON_ORDERS_CSV`) |
| `LIVRAISON_MIN_ROC_AUC` | `0.80` | Seuil de qualité : en dessous, le modèle n'est pas enregistré |

## Versions utilisées

| Outil | Version | Rôle |
|---|---|---|
| Python | 3.14 | Langage ([.python-version](.python-version)) |
| uv | 0.13 | Environnements, dépendances verrouillées ([uv.lock](uv.lock)), build |
| scikit-learn | 1.9 | Modèle : régression logistique dans une pipeline de prétraitement |
| pandas / NumPy | 3.1 / 2.5 | Données |
| FastAPI / Uvicorn / Pydantic | 0.165 / 0.56 / 2.14 | API et contrats de données |
| MLflow (facultatif) | 3.18 | Suivi des expériences |
| ruff / mypy / pytest | 0.17 / 2.4 / 9.2 | Lint, types stricts, tests |
| Docker | Compose v2 | Image distroless Debian 13, Python géré par uv |

Les versions exactes de toutes les dépendances sont figées dans `uv.lock` ; Dependabot propose les mises à jour.

## Qualité et tests

```bash
uv sync --all-extras
uv run ruff check && uv run ruff format --check   # lint (sécurité, pylint, docstrings) et mise en forme
uv run mypy                                       # types stricts
uv run pytest -m etl                              # pipeline de données seule
uv run pytest                                     # tous les tests, couverture minimale 90 %
```

Les mêmes commandes tournent dans la CI, avec en plus le scan de l'image, son test de fumée
([.github/scripts/test-de-fumee.sh](.github/scripts/test-de-fumee.sh), lançable en local) et le test d'intégration
du déploiement.

## Structure du dépôt

```text
src/livraison_express/
├── domain/           le métier : Order (contrat unique), Prediction, ModelCard, erreurs
├── abstractions/     les interfaces : OrderRepository, ModelRepository, ExperimentTracker
├── infrastructure/   leurs implémentations : mémoire, CSV, fichiers versionnés, MLflow
├── data/             pipeline de données : génération, nettoyage, validation
├── ml/               pipeline scikit-learn, entraînement, prédiction
├── api/              application FastAPI et sécurité (clé d'API)
├── bootstrap.py      racine de composition : choisit les implémentations selon la configuration
├── settings.py       configuration (variables LIVRAISON_*)
└── cli.py            ligne de commande (jobs et service)
tests/                tests unitaires, de contrat, d'API et de bout en bout
notebooks/            le notebook d'origine (archive, non exécuté)
examples/             une commande (JSON) et un lot de commandes (CSV)
docs/                 architecture, ADR, CI/CD, exploitation, contrat OpenAPI
deploy/               compose du serveur (état désiré) et réconciliateur GitOps
.github/              workflows, scripts de CI, Dependabot, modèles d'issue et de PR
```

## Déploiement

Chaque fusion sur `develop` publie une image `sha-<commit>` signée, déployée automatiquement en **staging** ;
chaque release fusionnée sur `main` publie une image `X.Y.Z`, déployée en **production** après approbation.
Le serveur n'expose rien et GitHub n'a aucun accès au serveur : un réconciliateur GitOps y tire l'état du dépôt,
vérifie les signatures, attend la bonne santé des services et revient en arrière sinon. Détails :
[docs/ci-cd.md](docs/ci-cd.md) et [deploy/gitops](deploy/gitops/README.md).

## Contribuer

GitFlow allégé, Conventional Commits, SemVer : voir [CONTRIBUTING.md](CONTRIBUTING.md). Failles de sécurité :
[SECURITY.md](SECURITY.md). Code de conduite : [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).

## Licence

[MIT](LICENSE).
