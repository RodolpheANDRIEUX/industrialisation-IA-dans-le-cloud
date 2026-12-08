# Architecture

Livraison express prédit si une commande peut être livrée en express. Le notebook d'origine faisait tout dans une
seule suite de cellules ; l'application sépare ces responsabilités pour qu'elles évoluent, se testent et se
déploient indépendamment. Les décisions et leurs raisons sont dans les [ADR](adr/README.md).

## Vue d'ensemble

```mermaid
flowchart LR
    subgraph clients[Clients]
        C1[Application logistique]
        C2[Opérateur]
    end
    subgraph serveur[Serveur — une instance par environnement]
        API["API (conteneur)<br/>FastAPI · lecture seule"]
        TRAIN["Job d'entraînement<br/>(conteneur éphémère)"]
        BATCH["Job batch<br/>(conteneur éphémère)"]
        VOL[("Volume « modeles »<br/>versions + CURRENT")]
        GITOPS["Réconciliateur GitOps"]
    end
    subgraph sources[Sources de données]
        ERP[("Commandes<br/>synthétiques ou export CSV<br/>(ERP : PostgreSQL / MongoDB)")]
    end
    subgraph github[GitHub]
        REPO["Dépôt<br/>develop · main"]
        GHCR[("GHCR<br/>images signées")]
        MLF[("MLflow<br/>(développement)")]
    end
    C1 -- "POST /v1/predict<br/>X-API-Key" --> API
    C2 -- "train · predict-batch" --> TRAIN & BATCH
    ERP --> TRAIN
    TRAIN -- "écrit une version" --> VOL
    VOL -- "lecture seule" --> API & BATCH
    TRAIN -. "suivi facultatif" .-> MLF
    GITOPS -- "tire l'état" --> REPO
    GITOPS -- "tire et vérifie" --> GHCR
    GITOPS -- "docker compose up --wait" --> API & TRAIN
```

| Composant | Technologie | Rôle |
|---|---|---|
| API | FastAPI, Uvicorn | Prédiction en temps réel, santé, fiche du modèle ; ne réentraîne jamais |
| Job d'entraînement | CLI `train` | Extrait, nettoie, valide, entraîne, évalue, contrôle la qualité, enregistre |
| Job batch | CLI `predict-batch` | Prédit un fichier de commandes (CSV) avec le modèle courant |
| Stockage des modèles | Dossier ou volume Docker | Une version immuable par entraînement, la version servie désignée par `CURRENT` |
| Source des commandes | Mémoire (données synthétiques) ou CSV | Derrière une abstraction : la base de l'ERP s'ajoutera sans toucher au reste |
| Suivi des expériences | MLflow (facultatif) | Paramètres, métriques et modèle de chaque entraînement, refusés compris |
| Image Docker | Distroless, Python géré par uv | La même image pour l'API et les jobs, dans tous les environnements |
| Réconciliateur GitOps | Script POSIX, cosign, Docker Compose | Déploie sur le serveur l'état décrit par une branche |

## Couches du code

Inspirée de l'architecture hexagonale : le métier ne dépend d'aucun choix technique, et chaque choix technique se
remplace par configuration ([ADR 0001](adr/0001-architecture-en-couches.md)).

```mermaid
flowchart TB
    subgraph entrees[Points d'entrée]
        CLI[cli.py]
        APP[api/app.py]
    end
    BOOT["bootstrap.py<br/>racine de composition"]
    subgraph coeur[Cœur]
        ML["ml/<br/>ModelTrainer · Predictor · pipeline"]
        DATA["data/<br/>nettoyage · validation"]
        DOM["domain/<br/>Order · Prediction · ModelCard · erreurs"]
        ABS["abstractions/<br/>OrderRepository · ModelRepository · ExperimentTracker"]
    end
    INFRA["infrastructure/<br/>InMemory · Csv · FileModel · Mlflow · Null"]
    SET[settings.py]
    CLI & APP --> BOOT
    BOOT --> SET
    BOOT -- "choisit et injecte" --> INFRA
    BOOT --> ML
    ML --> DATA --> DOM
    ML --> ABS
    INFRA -. "implémente" .-> ABS
```

| Couche | Contenu | Dépend de |
|---|---|---|
| `domain/` | `Order` (le contrat d'une commande, validé par Pydantic), `Prediction`, `ModelCard`, erreurs attendues | rien |
| `abstractions/` | Interfaces (classes abstraites) des dépôts et du suivi | `domain` |
| `data/`, `ml/` | Pipeline de données, entraînement, prédiction | `domain`, `abstractions` |
| `infrastructure/` | Implémentations : mémoire, CSV, fichiers versionnés, MLflow, suivi nul | `abstractions` |
| `bootstrap.py` | Seul module qui choisit les implémentations, d'après `Settings` | tout |
| `api/`, `cli.py` | Points d'entrée : HTTP et ligne de commande | `bootstrap` |

Changer de stockage (une base PostgreSQL pour les commandes, un registre de modèles), c'est une implémentation de
plus et une branche de plus dans `bootstrap.py`. Les tests de contrat
([tests/test_order_repositories.py](../tests/test_order_repositories.py)) vérifient que chaque implémentation
d'`OrderRepository` se comporte de la même façon.

## Un seul contrat de données

`Order` ([domain/order.py](../src/livraison_express/domain/order.py)) décrit une commande : 12 variables bornées
(heure 0-23, distance positive, météo parmi quatre valeurs…), aucun champ inconnu accepté, cohérence entre
`weekend` et `day_of_week`. Le même contrat valide :
- chaque requête de l'API (sinon : 422) ;
- chaque ligne d'un lot (`predict-batch`) ;
- chaque ligne des données d'entraînement (sinon : ligne écartée au nettoyage, ou entraînement refusé).

## Entraînement : un job, pas l'API

```mermaid
sequenceDiagram
    participant Op as Opérateur ou déploiement
    participant Job as Job « train »
    participant Src as OrderRepository
    participant Track as ExperimentTracker
    participant Repo as ModelRepository
    Op->>Job: livraison-express train [--if-missing]
    Job->>Src: get_all() (commandes brutes)
    Job->>Job: clean_orders → validate_orders (ETL)
    Job->>Job: découpage 80/20 stratifié, entraînement, évaluation
    Job->>Track: paramètres, métriques, modèle (même refusé)
    alt ROC AUC ≥ seuil
        Job->>Repo: save(pipeline, fiche) → nouvelle version, CURRENT
    else ROC AUC < seuil
        Job-->>Op: QualityGateError, code 1 : rien n'est enregistré
    end
```

Chaque version est un dossier immuable `models/<AAAAMMJJ-HHMMSS-xxxxxx>/` : la pipeline (`model.joblib`), son
empreinte SHA-256 (`model.sha256`) et sa fiche (`model_card.json` : métriques, nombre de lignes, empreinte des
données, versions des bibliothèques). Le fichier `CURRENT` désigne la version servie ; les écritures sont atomiques
et les plus anciennes versions sont supprimées au-delà de `LIVRAISON_MODELS_TO_KEEP`
([ADR 0002](adr/0002-stockage-des-modeles.md)).

## Prédiction : le modèle est chargé une fois

Au démarrage, l'API charge la version courante (ou `LIVRAISON_MODEL_VERSION`) après avoir vérifié son empreinte.
Elle ne réentraîne jamais. Sans modèle valide, elle démarre quand même mais n'est **pas prête** : `/health/ready`
répond 503, le healthcheck du conteneur échoue et le déploiement revient en arrière. Le retour arrière du modèle se
fait par configuration, sans reconstruire l'image.

## Environnements

| | dev | test | staging | production |
|---|---|---|---|---|
| Où | Poste du développeur | CI, tests | Serveur, instance `staging` | Serveur, instance `production` |
| Code déployé | Copie de travail | Commit de la PR | Chaque commit de `develop` | Chaque release de `main` |
| Image | `livraison-express:dev` | `livraison-express:ci` | `…:sha-<commit>` | `…:X.Y.Z` |
| Clé d'API | Facultative | Facultative | Obligatoire | Obligatoire |
| Documentation `/docs` | Oui | Oui | Oui | Non |
| Données | Synthétiques | Synthétiques | Synthétiques ou export | Export de l'ERP |

Une seule image, configurée par variables d'environnement : ce qui a été testé est ce qui tourne.

## Observabilité

- **Santé** : `/health` (le processus vit, avec version, commit et environnement), `/health/ready` (un modèle est
  chargé) ; healthcheck Docker sur `/health/ready`, attendu par chaque déploiement.
- **Journaux** : un objet JSON par ligne, avec service, version, niveau ; chaque requête avec son `X-Request-ID`,
  sa route, son code et sa durée ; chaque prédiction avec la version du modèle, la décision et la probabilité, ce
  qui permet de suivre la dérive des prédictions.
- **Modèle** : `/v1/model` donne la fiche du modèle servi ; chaque entraînement est suivi dans MLflow s'il est
  configuré, et journalise ses métriques.
- **Déploiements** : statut `deploiement/staging` ou `deploiement/production` sur chaque commit, notification
  facultative (ntfy).

## Données personnelles (RGPD)

Les commandes ne contiennent pas d'identité de client, mais elles décrivent un comportement d'achat (heure,
montant, zone de livraison, type de client). Mesures :
- **minimisation** : les journaux ne contiennent jamais le contenu d'une commande ; l'API ne stocke pas les
  commandes reçues ;
- **finalité** : les données d'entraînement ne servent qu'à entraîner le modèle ; la fiche du modèle garde leur
  empreinte, pas les données ;
- **conservation** : les modèles au-delà des `LIVRAISON_MODELS_TO_KEEP` dernières versions sont supprimés ;
- **sécurité** : accès par clé d'API, chiffrement du transport assuré par le reverse proxy du serveur (TLS) ;
- **décision automatisée** : la décision « express » est une aide à la logistique, sans effet juridique pour le
  client ; un humain peut toujours livrer une commande refusée en express.
