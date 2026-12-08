# Réconciliateur GitOps

Il applique sur le serveur l'état décrit par une branche du dépôt : le staging est ce que dit `develop`, la
production ce que dit `main` ([ADR 0006](../../docs/adr/0006-deploiement-gitops.md)). Adapté du réconciliateur
d'ai-hub : clone HTTPS (dépôt public, pas de clé de déploiement), signature sans clé liée à la branche, une
instance par environnement, étiquette d'image par commit ou par version.

## Ce qu'il fait

Toutes les minutes ([`reconciliateur.sh`](reconciliateur.sh)) :

1. il récupère sa branche ; si le commit est déjà déployé, ou déjà en échec, il attend le suivant ;
2. il calcule l'image du commit : `sha-<commit>` (`ETIQUETTE=commit`, staging) ou la version de `pyproject.toml`
   (`ETIQUETTE=version`, production) ;
3. il la récupère ; absente, la publication n'est pas finie : nouvel essai au cycle suivant, sans rien toucher ;
4. il vérifie sa **signature cosign** : certificat délivré au workflow `livraison.yml` sur **sa** branche ; une image
   non signée, ou signée depuis une autre branche, n'est jamais démarrée ;
5. il applique [`deploy/compose.yml`](../compose.yml) : job d'entraînement si aucun modèle n'existe, puis l'API, et
   attend que tout soit sain (`docker compose up --wait`) ;
6. sinon, il revient au dernier commit déployé ;
7. il signale l'issue : journal, statut `deploiement/<environnement>` sur le commit GitHub, notification ntfy (les
   deux derniers si configurés).

Image absente ou non signée au-delà d'`ATTENTE_MAX` (1 h en staging, 7 jours en production, le temps de
l'approbation) : le commit passe en échec, sans que rien n'ait été touché.

| Fichier | Rôle |
|---|---|
| `reconciliateur.sh` | Le script (POSIX sh, vérifié par shellcheck) |
| `Dockerfile` | Son image : Alpine, git, clients Docker et Compose, curl, cosign (somme de contrôle vérifiée) |
| `compose.yml`, `.env.example` | Les deux instances (staging, production) sur le serveur |
| `instance.env.example` | Réglages et secrets d'une instance de l'application (clés d'API, port) |
| `tests/integration.sh` | Test d'intégration, lancé par la CI |

## Variables

| Variable | Défaut | Rôle |
|---|---|---|
| `DOSSIER` | obligatoire | Dossier de travail de l'instance (copie du dépôt, état) |
| `DEPOT_URL` | obligatoire | Adresse du dépôt |
| `BRANCHE` | `main` | Branche suivie |
| `ENVIRONNEMENT` | `production` | Nom de l'instance, dans les journaux et le statut GitHub |
| `ETIQUETTE` | `version` | `commit` (`sha-<commit>`) ou `version` (`pyproject.toml`) |
| `COMPOSE_FICHIER` | `deploy/compose.yml` | Compose appliqué, relatif au dépôt |
| `PROJET` | `livraison-express-<environnement>` | Projet compose : isole les instances |
| `ENV_FICHIER` | vide | Fichier de variables de l'instance (`instance.env`) |
| `COSIGN_IDENTITE` | workflow de livraison sur `BRANCHE` | Identité exigée du certificat de signature |
| `CLE_COSIGN` | vide | Clé publique à la place de la signature sans clé (tests, registre hors ligne) |
| `INTERVALLE`, `DELAI_SANTE`, `ATTENTE_MAX` | 60 s, 300 s, 3600 s | Cycle, attente de la santé, attente de l'image |
| `GITHUB_JETON`, `NTFY_URL` | vides | Statut sur le commit, notification |

## Sur le serveur

```text
/srv/livraison-express/
  compose.yml, .env     ce compose et ses variables (version du réconciliateur, uid, gid)
  gitops.env            facultatif : GITHUB_JETON, NTFY_URL
  staging/
    instance.env        LIVRAISON_ENVIRONMENT=staging, port, empreintes des clés d'API
    depot/  etat/       gérés par le réconciliateur
  production/
    instance.env
    depot/  etat/
```

Chaque dossier d'instance est monté **au même chemin** dans le conteneur. Mise en place pas à pas :
[docs/runbook.md](../../docs/runbook.md). Le réconciliateur ne se met pas à jour lui-même : changer
`GITOPS_VERSION` dans `.env`, puis `docker compose up -d`.

## Tester

La CI lance [`tests/integration.sh`](tests/integration.sh) sur le Docker du runner : registre local, dépôt git
local, images de test signées par clé (la signature sans clé n'existe qu'en ligne). Le réconciliateur y tourne avec
les restrictions du serveur : uid de l'hôte, lecture seule, sans capacités. Six scénarios : attente d'une image pas
encore publiée, déploiement, retour arrière automatique, refus d'une image non signée, stabilité sans nouveau
commit, étiquette par version.

En local, sur une machine Linux avec Docker :

```bash
docker build -t gitops:test deploy/gitops
sh deploy/gitops/tests/integration.sh gitops:test
```
