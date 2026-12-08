# Exploitation

Procédures pour le serveur : mise en place, opérations courantes, incidents. Les opérations manuelles d'une
instance passent par le même compose que son réconciliateur, avec l'image qui tourne :

```bash
RACINE=/srv/livraison-express ; INSTANCE=production          # ou staging
PROJET=livraison-express-$INSTANCE
IMAGE=$(docker inspect --format '{{.Config.Image}}' "$PROJET-api-1")
dc() {
    LIVRAISON_IMAGE_TAG=${IMAGE##*:} docker compose -p "$PROJET" --env-file "$RACINE/$INSTANCE/instance.env" \
        -f "$RACINE/$INSTANCE/depot/deploy/compose.yml" "$@"
}
```

L'image n'a pas de shell : pas de `docker exec`, mais `docker logs` et des `docker run --rm` avec la même image.

## Mise en place (une fois)

1. Faire les réglages GitHub décrits dans [ci-cd.md](ci-cd.md#réglages-à-faire-dans-github-une-fois).
2. Sur le serveur (Linux, Docker et Compose v2) :

   ```bash
   sudo mkdir -p /srv/livraison-express/{staging,production} && sudo chown -R "$USER": /srv/livraison-express
   cd /srv/livraison-express
   curl -fsSLO https://raw.githubusercontent.com/RodolpheANDRIEUX/industrialisation-IA-dans-le-cloud/main/deploy/gitops/compose.yml
   curl -fsSL -o .env https://raw.githubusercontent.com/RodolpheANDRIEUX/industrialisation-IA-dans-le-cloud/main/deploy/gitops/.env.example
   ```

   Compléter `.env` (version du réconciliateur, `id -u`, `id -g`, `stat -c %g /var/run/docker.sock`).
3. Pour chaque instance, créer `staging/instance.env` et `production/instance.env` (modèle :
   [deploy/gitops/instance.env.example](../deploy/gitops/instance.env.example)), droits `600`, avec un port
   différent et les empreintes de clés de l'instance (voir « Clés d'API »).
4. Facultatif : `gitops.env` avec `GITHUB_JETON` (jeton à grain fin, droit « Commit statuses : write » sur ce dépôt
   seulement) et `NTFY_URL`.
5. `docker compose up -d`, puis `docker compose logs -f` : chaque réconciliateur clone le dépôt et déploie.
6. Exposer l'API (TLS) avec le reverse proxy du serveur, vers `127.0.0.1:<port de l'instance>`.

## Opérations courantes

### Clés d'API : créer, faire tourner, révoquer

```bash
docker run --rm ghcr.io/rodolpheandrieux/industrialisation-ia-dans-le-cloud:<version> api-key
```

La clé va au client (une seule fois, par un canal sûr) ; l'empreinte s'ajoute à `LIVRAISON_API_KEY_HASHES` dans
`instance.env`, séparée par une virgule. Rotation : ajouter la nouvelle empreinte, redémarrer l'API, laisser le
client basculer, retirer l'ancienne, redémarrer. Révocation : retirer l'empreinte, redémarrer.
Redémarrer l'API : `docker restart livraison-express-<instance>-api-1` ne relit pas `instance.env` ; recréer le
conteneur avec `dc up -d --force-recreate api`.

### Réentraîner le modèle

L'entraînement est un job, jamais déclenché par l'API :

```bash
dc run --rm train train        # nouvelle version, devient la courante si elle passe le contrôle qualité
dc up -d --force-recreate api  # l'API charge la nouvelle version au démarrage
```

Si le modèle n'atteint pas la ROC AUC minimale, le job sort en erreur et rien ne change. Planifier un
réentraînement (par exemple hebdomadaire) : une tâche `cron` ou un timer systemd qui lance ces deux commandes.

### Prédire un lot (batch)

```bash
docker run --rm --read-only --cap-drop ALL --security-opt no-new-privileges:true \
  -v livraison-express-production_modeles:/models:ro -v "$PWD/lots:/lots" \
  ghcr.io/rodolpheandrieux/industrialisation-ia-dans-le-cloud:<version> \
  predict-batch --input /lots/commandes.csv --output /lots/predictions.csv
```

Le fichier de sortie reprend chaque commande avec `eligibility_probability`, `express_eligible` et `decision`.
Une ligne invalide fait échouer le lot entier, avec la ligne fautive dans le message.

### Lister les versions de modèle

```bash
docker run --rm -v livraison-express-production_modeles:/models:ro \
  ghcr.io/rodolpheandrieux/industrialisation-ia-dans-le-cloud:<version> models
```

## Retours arrière

| Problème | Action | Effet |
|---|---|---|
| Le nouveau modèle se comporte mal | `LIVRAISON_MODEL_VERSION=<version précédente>` dans `instance.env`, puis `dc up -d --force-recreate api` | L'API sert l'ancienne version ; l'image ne change pas |
| La nouvelle image ne démarre pas | Rien : le réconciliateur revient seul au commit précédent | Statut `failure` sur le commit |
| La nouvelle version démarre mais est fautive | `git revert` sur `develop` (staging) ou un hotfix sur `main` (production) | Le réconciliateur déploie le commit correctif : l'historique git reste l'historique des déploiements |

Un commit en échec n'est jamais retenté : il faut un nouveau commit. Pour forcer une nouvelle tentative du même
commit (après avoir corrigé le serveur) : supprimer `<RACINE>/<instance>/etat/echoue`.

## Incidents

| Symptôme | Où regarder | Causes probables |
|---|---|---|
| `/health/ready` répond 503 | `docker logs livraison-express-<instance>-api-1` | Aucun modèle (job `train` en échec), modèle altéré (empreinte), version demandée absente |
| Le job `train` échoue | `docker logs livraison-express-<instance>-train-1` | Données invalides (colonne manquante), ROC AUC sous le seuil |
| 401 pour un client | Journaux de l'API (`X-Request-ID` du client) | Clé absente, révoquée ou mal copiée |
| Déploiement bloqué en `pending` | `docker compose logs <instance>` (réconciliateur) | Image pas encore publiée (livraison en cours, approbation en attente), paquet GHCR privé |
| Déploiement en `failure` sans retour arrière | Journal du réconciliateur | Image non signée ou signée depuis une autre branche, compose invalide, variable manquante dans `instance.env` |
| Réconciliateur `unhealthy` | `docker compose ps` | Aucun cycle terminé depuis 15 min : Docker ou le réseau bloqué |

Toutes les lignes de journal sont du JSON : `docker logs … | jq 'select(.level == "ERROR")'`.
