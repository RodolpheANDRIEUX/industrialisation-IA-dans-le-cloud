# CI/CD : du poste du développeur à la production

Chaque changement suit le même chemin : une PR vérifiée par la CI, une fusion qui publie une image signée, un
réconciliateur qui la déploie. Rien n'arrive sur le serveur sans être passé par la CI, et GitHub n'a aucun accès au
serveur. Les décisions : [ADR 0004](adr/0004-organisation-du-depot-gitflow.md) (branches),
[ADR 0005](adr/0005-chaine-ci-cd.md) (chaîne), [ADR 0006](adr/0006-deploiement-gitops.md) (déploiement).

## Vue d'ensemble

```mermaid
flowchart TB
    DEV["Développeur<br/>branche feature/*"] -- "pull request" --> PR
    subgraph PR["Pull request → develop ou main"]
        direction LR
        R["Règles de la PR<br/>titre · flux GitFlow · version"]
        CI["CI<br/>lint · types · ETL · tests · image · GitOps"]
        Q["CodeQL<br/>dependency review"]
    end
    PR -- "fusion (squash) si tout est vert" --> D[(develop)]
    D -- "push" --> LS["Livraison : staging<br/>build · Trivy · signature<br/>image sha-commit"]
    LS --> GHCR[(GHCR)]
    D -- "release/X.Y.Z" --> PR2["Pull request → main<br/>mêmes contrôles + version et CHANGELOG"]
    PR2 -- "fusion" --> M[(main)]
    M -- "push" --> AP{{"Approbation manuelle<br/>environnement production"}}
    AP --> LP["Livraison : production<br/>build · Trivy · signature<br/>image X.Y.Z, tag vX.Y.Z, Release"]
    LP --> GHCR
    subgraph SRV[Serveur]
        RS["Réconciliateur staging<br/>suit develop"]
        RP["Réconciliateur production<br/>suit main"]
        ST["Livraison express<br/>staging"]
        PROD["Livraison express<br/>production"]
    end
    RS -- "tire" --> D
    RP -- "tire" --> M
    RS -- "tire, vérifie la signature" --> GHCR
    RP -- "tire, vérifie la signature" --> GHCR
    RS -- "up --wait, sinon retour arrière" --> ST
    RP -- "up --wait, sinon retour arrière" --> PROD
```

## 1. Pull request : les contrôles

Chaque PR vers `develop` ou `main` déclenche trois workflows. La protection des branches exige `ci-ok` et
`Règles de la PR` ; CodeQL remonte ses alertes dans l'onglet Security.

| Workflow | Job | Ce qu'il vérifie |
|---|---|---|
| [Règles de la PR](../.github/workflows/regles-pr.yml) | Règles de la PR | Titre au format Conventional Commits ; flux GitFlow autorisé (ex. `release/*` → `main`) ; pour une release : version SemVer qui monte, `uv.lock` cohérent, tag libre, section du CHANGELOG remplie. Relancé quand le titre ou la cible change |
| [CI](../.github/workflows/ci.yml) | Workflows, scripts, Dockerfiles et compose | actionlint (et shellcheck des scripts des workflows), shellcheck, Hadolint, validité des trois fichiers compose |
| | Dépendances de la PR | Revue des dépendances ajoutées : bloque une faille HIGH ou CRITICAL |
| | Qualité du code | ruff (lint, dont sécurité et docstrings), format, mypy strict, **tests de la pipeline de données (ETL)** à part, puis tous les tests avec couverture ≥ 90 % (rapport dans le résumé du job) |
| | Image Docker | Build (cache GitHub), Trivy bloquant (rapport SARIF dans Security), **test de fumée** : entraînement dans un volume, API en mode production en lecture seule, clé d'API, prédiction, refus d'une commande invalide, non-root, sans shell, refus de démarrer sans clé |
| | Réconciliateur GitOps | Build, Trivy, **test d'intégration** : attente d'une image, déploiement, retour arrière automatique, refus d'une image non signée, étiquette par version |
| | ci-ok | Synthèse : échoue si un job a échoué ou a été annulé |
| [CodeQL](../.github/workflows/codeql.yml) | Analyse (python, actions) | Failles dans le code Python et dans les workflows ; aussi à chaque fusion et chaque semaine |

## 2. Fusion sur develop : staging

[Livraison](../.github/workflows/livraison.yml), job « Publier pour le staging », dans l'environnement GitHub
`staging` :
1. build de l'image, poussée sur GHCR : `ghcr.io/rodolpheandrieux/industrialisation-ia-dans-le-cloud:sha-<commit>`
   (et `:develop`), avec **SBOM** et **provenance** attachés ;
2. scan **Trivy** de l'image publiée : une faille HIGH ou CRITICAL corrigeable arrête tout, l'image n'est pas signée ;
3. **signature cosign sans clé** : le certificat, délivré par l'OIDC de GitHub, atteste que l'image vient de
   `livraison.yml` sur `refs/heads/develop` ; vérification immédiate avec l'identité qu'exige le serveur.

Le réconciliateur du staging voit le nouveau commit de `develop`, attend son image, vérifie sa signature, entraîne
un modèle si le volume n'en a pas, démarre l'API et attend qu'elle soit saine. Sinon, il revient à l'état précédent.

## 3. Release : production

1. Une branche `release/X.Y.Z` monte la version et date le CHANGELOG ([CONTRIBUTING.md](../CONTRIBUTING.md)) ;
   sa PR vers `main` passe les mêmes contrôles, plus ceux de la release.
2. À la fusion, le job « Publier pour la production » attend l'**approbation manuelle** d'un relecteur de
   l'environnement `production`.
3. Il publie l'image `:X.Y.Z` (même procédé : SBOM, provenance, Trivy, signature liée à `refs/heads/main`) ;
   en parallèle, l'image du réconciliateur `…/gitops:X.Y.Z`.
4. Puis le tag `vX.Y.Z` et la GitHub Release, avec les notes du CHANGELOG, les empreintes des images et la commande
   de vérification de leur signature.
5. Le réconciliateur de production déploie la version de `pyproject.toml` du commit de `main`. Il attend son image
   jusqu'à 7 jours (le temps de l'approbation) en laissant tourner la version précédente.

Enfin, la PR `main` → `develop` reporte la release sur `develop`.

## 4. Sur le serveur : le réconciliateur

Toutes les minutes, chaque instance ([deploy/gitops](../deploy/gitops/README.md)) :

```mermaid
flowchart TB
    F["git fetch de sa branche"] --> N{Nouveau commit ?}
    N -- non --> F
    N -- oui --> T["étiquette de l'image :<br/>sha-commit (staging) · version (production)"]
    T --> P{"image publiée<br/>et signée par la bonne branche ?"}
    P -- "pas encore" --> W["attendre (rien n'est touché)"] --> F
    P -- "jamais (délai dépassé)" --> E1["échec signalé"]
    P -- oui --> U["docker compose up --wait<br/>train --if-missing, puis API saine"]
    U -- saine --> OK["déployé : statut success"]
    U -- "en mauvaise santé" --> RB["retour au dernier commit déployé<br/>statut failure"]
```

Chaque issue est visible sur le commit dans GitHub (`deploiement/staging`, `deploiement/production`), dans le
journal du conteneur, et par notification (ntfy) si elle est configurée.

## Ce qui protège la production

| Risque | Protection |
|---|---|
| Code non testé | Branches protégées : PR obligatoire, `ci-ok` et `Règles de la PR` verts |
| Dépendance ou image de base vulnérable | Revue des dépendances, Trivy bloquant (CI et livraison), Dependabot |
| Action GitHub compromise | Actions épinglées par empreinte, permissions minimales par job, `persist-credentials: false` |
| Image falsifiée ou poussée à la main | Signature sans clé vérifiée par le serveur : seule l'identité du workflow de livraison, sur la bonne branche, est acceptée |
| Image de staging en production | L'identité exigée par la production est `refs/heads/main` |
| Mise en production non voulue | Approbation manuelle de l'environnement `production` |
| Déploiement cassé | `docker compose up --wait` sur le healthcheck de disponibilité, retour arrière automatique |
| Secret exposé | Aucun secret durable en CI (jeton éphémère, OIDC) ; secret scanning et push protection du dépôt public |

## Réglages à faire dans GitHub (une fois)

Ils ne se décrivent pas dans le dépôt ; à faire dans **Settings** :

1. **General** : branche par défaut `develop` ; autoriser « Squash merge » et « Merge commit », désactiver
   « Rebase merge » ; cocher « Automatically delete head branches ».
2. **Rules → Rulesets** (ou Branches), pour `main` et `develop` : pull request obligatoire, contrôles requis
   `ci-ok` et `Règles de la PR`, branche à jour avant fusion, ni poussée forcée ni suppression.
3. **Environments** :
   - `staging` : branches de déploiement limitées à `develop` ;
   - `production` : relecteurs requis (soi-même au minimum), branches de déploiement limitées à `main`.
4. **Code security** : dependency graph, Dependabot alerts et security updates, secret scanning et push
   protection, private vulnerability reporting.
5. **Packages** (après la première publication) : rendre publics les paquets
   `industrialisation-ia-dans-le-cloud` et `industrialisation-ia-dans-le-cloud/gitops`, pour que le serveur les tire
   sans identifiants ; sinon, un `docker login ghcr.io` en lecture sur le serveur.
