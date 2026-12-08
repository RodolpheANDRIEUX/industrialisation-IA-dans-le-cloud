#!/bin/sh
# test-de-fumee.sh <image> [commit attendu]
# Démarre l'image comme en production (lecture seule, sans capacités, non-root) et vérifie le parcours complet :
#   job d'entraînement dans un volume → API en mode production sur ce volume (lecture seule) → prédiction.
# Lancé par la CI sur chaque PR, et en local : sh .github/scripts/test-de-fumee.sh livraison-express:dev
set -eu

IMAGE=${1:?image à tester}
COMMIT=${2:-}
NOM=livraison-fumee-$$
VOLUME=$NOM-modeles
PORT=${PORT:-18000}
URL=http://127.0.0.1:$PORT
DURCI="--read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges:true --pids-limit 128"

nettoyer() {
    if [ "${ECHEC:-0}" = 1 ]; then docker logs "$NOM" 2>&1 | tail -50 || true; fi
    docker rm -f "$NOM" > /dev/null 2>&1 || true
    docker volume rm "$VOLUME" > /dev/null 2>&1 || true
}
trap nettoyer EXIT
echouer() { ECHEC=1; echo "ÉCHEC : $*" >&2; exit 1; }
ok() { echo "ok : $*"; }

# shellcheck disable=SC2086 # DURCI contient volontairement plusieurs options
docker run --rm $DURCI -v "$VOLUME:/models" -e LIVRAISON_ENVIRONMENT=test -e LIVRAISON_SYNTHETIC_ROWS=3000 \
    "$IMAGE" train > /dev/null || echouer "le job d'entraînement a échoué"
ok "le job d'entraînement enregistre un modèle dans le volume"

# Une clé d'API créée par l'image elle-même : la clé pour le client, l'empreinte pour la configuration.
SORTIE=$(docker run --rm "$IMAGE" api-key)
CLE=$(echo "$SORTIE" | sed -n 's/^Clé.* : //p')
EMPREINTE=$(echo "$SORTIE" | sed -n 's/^Empreinte.* : //p')
[ -n "$CLE" ] && [ -n "$EMPREINTE" ] || echouer "aucune clé d'API générée : $SORTIE"

# shellcheck disable=SC2086
docker run -d --name "$NOM" $DURCI --memory 512m -v "$VOLUME:/models:ro" -p "127.0.0.1:$PORT:8000" \
    -e LIVRAISON_ENVIRONMENT=production -e LIVRAISON_API_KEY_HASHES="$EMPREINTE" --health-interval 2s \
    "$IMAGE" > /dev/null
for _ in $(seq 1 30); do
    [ "$(docker inspect --format '{{.State.Health.Status}}' "$NOM")" = healthy ] && break
    sleep 2
done
[ "$(docker inspect --format '{{.State.Health.Status}}' "$NOM")" = healthy ] || echouer "l'API n'est pas saine"
ok "l'API démarre en production, en lecture seule, et son healthcheck passe"

[ "$(docker inspect --format '{{.Config.User}}' "$IMAGE")" = 65532:65532 ] || echouer "l'image tourne en root"
ok "utilisateur non-root (65532)"
if docker exec "$NOM" sh -c true > /dev/null 2>&1; then echouer "l'image finale contient un shell"; fi
ok "aucun shell dans l'image"

SANTE=$(curl -fsS "$URL/health") || echouer "/health ne répond pas"
case $SANTE in *'"environment":"production"'*) ;; *) echouer "/health : $SANTE" ;; esac
if [ -n "$COMMIT" ]; then
    case $SANTE in *"\"commit\":\"$COMMIT\""*) ;; *) echouer "/health ne donne pas le commit $COMMIT : $SANTE" ;; esac
fi
ok "/health : $SANTE"
curl -fsS "$URL/health/ready" > /dev/null || echouer "/health/ready ne répond pas 200"
ok "/health/ready : un modèle est chargé"

code() { curl -s -o /dev/null -w '%{http_code}' "$@"; }
[ "$(code "$URL/docs")" = 404 ] || echouer "la documentation interactive est exposée en production"
ok "documentation interactive masquée en production"
COMMANDE=$(cat "$(dirname "$0")/../../examples/order.json")
[ "$(code -X POST -H 'Content-Type: application/json' -d "$COMMANDE" "$URL/v1/predict")" = 401 ] \
    || echouer "une prédiction sans clé d'API est acceptée"
ok "sans clé d'API : 401"
REPONSE=$(curl -fsS -X POST -H 'Content-Type: application/json' -H "X-API-Key: $CLE" -d "$COMMANDE" "$URL/v1/predict") \
    || echouer "la prédiction avec clé a échoué"
case $REPONSE in *'"decision":"'*) ;; *) echouer "réponse inattendue : $REPONSE" ;; esac
ok "prédiction : $REPONSE"
[ "$(code -X POST -H 'Content-Type: application/json' -H "X-API-Key: $CLE" -d '{"hour": 99}' "$URL/v1/predict")" = 422 ] \
    || echouer "une commande invalide n'est pas refusée"
ok "commande invalide : 422"

if docker run --rm -e LIVRAISON_ENVIRONMENT=production "$IMAGE" serve > /dev/null 2>&1; then
    echouer "l'API démarre sans clé d'API en production"
fi
ok "sans clé configurée, l'API refuse de démarrer en production"

printf '\nTest de fumée réussi.\n'
