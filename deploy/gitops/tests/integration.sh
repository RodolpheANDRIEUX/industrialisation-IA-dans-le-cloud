#!/bin/sh
# Test d'intégration du réconciliateur, sur le Docker de la machine (en CI : le runner GitHub).
# Le réconciliateur tourne avec les restrictions du serveur (uid de l'hôte, lecture seule, sans capacités),
# contre un registre local, des images de test signées ou non et un dépôt git local. Scénarios :
#   1. commit publié avant son image : rien n'est touché, le réconciliateur attend ;
#   2. image publiée, signée et saine : déployée (étiquette sha-<commit>, comme en staging) ;
#   3. image signée mais en mauvaise santé : retour automatique à la précédente ;
#   4. image non signée : jamais démarrée ;
#   5. aucun nouveau commit : rien ne bouge ;
#   6. étiquette lue dans pyproject.toml (comme en production) : l'image de la version est déployée.
# La signature y est vérifiée par clé : la vérification sans clé (OIDC de GitHub) n'existe qu'en ligne.
# Usage : tests/integration.sh <image du réconciliateur>
set -eu

IMAGE=${1:?image du réconciliateur à tester}
ICI=$(cd "$(dirname "$0")" && pwd)
TRAVAIL=$(mktemp -d)
REGISTRE=localhost:5555
DEPOT_IMAGES=$REGISTRE/livraison-test/app
PROJET=gitops-test
DOCKER_GID=$(stat -c %g /var/run/docker.sock)
REGISTRY_IMAGE=registry:3@sha256:d4032d4cc323c1731c707931ecada07a53076eac38e3b61ae57533f170f2c6c3
BUSYBOX_IMAGE=busybox:1.37@sha256:bdf57e528e45e4433820e045b29b4597825a1c9e38353532d90a01445013f82e

nettoyer() {
    docker compose -p "$PROJET" down --remove-orphans > /dev/null 2>&1 || true
    docker rm -f gitops-test-registre > /dev/null 2>&1 || true
    rm -rf "$TRAVAIL"
}
trap nettoyer EXIT

etape() { printf '\n== %s\n' "$*"; }
verifier() { # verifier <obtenu> <attendu> <description>
    if [ "$1" = "$2" ]; then
        echo "ok : $3"
    else
        echo "ÉCHEC : $3 (attendu « $2 », obtenu « $1 »)"
        exit 1
    fi
}

# Un outil de l'image testée (cosign), sur le réseau de l'hôte pour joindre le registre local.
outil() {
    commande=$1
    shift
    docker run --rm --network host --user "$(id -u):$(id -g)" -v "$TRAVAIL:$TRAVAIL" -w "$TRAVAIL" \
        -e COSIGN_PASSWORD=test --entrypoint "$commande" "$IMAGE" "$@"
}

# construire <étiquette> <true|false> : une image qui dort, avec un healthcheck qui réussit ou échoue.
# Le label la rend unique : cosign signe une empreinte, et deux images identiques partageraient leur signature.
construire() {
    printf 'FROM %s\nLABEL test.etiquette="%s"\nHEALTHCHECK --interval=1s --timeout=2s --retries=3 CMD ["%s"]\nCMD ["sleep", "3600"]\n' \
        "$BUSYBOX_IMAGE" "$1" "$2" | docker build --quiet -t "$DEPOT_IMAGES:$1" - > /dev/null
    docker push --quiet "$DEPOT_IMAGES:$1" > /dev/null
}

# signer <étiquette> : clé de test, ni journal de transparence ni horodatage (registre hors ligne).
signer() {
    outil cosign sign --yes --key cosign.key --signing-config signing-config.json --allow-http-registry \
        "$DEPOT_IMAGES:$1" > /dev/null 2>&1
}

# publier <message> [version] : pousse sur main un commit (vide ou non : chaque commit a son image) dont le compose
# utilise l'image de l'étiquette calculée par le réconciliateur, et un pyproject.toml si une version est donnée.
publier() {
    # shellcheck disable=SC2016 # ${LIVRAISON_IMAGE_TAG:?} est lue par compose, pas par ce shell
    printf 'services:\n  app:\n    image: %s:${LIVRAISON_IMAGE_TAG:?}\n' "$DEPOT_IMAGES" > "$TRAVAIL/source/compose.yml"
    if [ -n "${2:-}" ]; then
        printf '[project]\nname = "test"\nversion = "%s"\n' "$2" > "$TRAVAIL/source/pyproject.toml"
    fi
    git -C "$TRAVAIL/source" add .
    git -C "$TRAVAIL/source" -c user.name=test -c user.email=test@exemple.invalid commit --quiet --allow-empty -m "$1"
    git -C "$TRAVAIL/source" push --quiet origin HEAD:main
    git -C "$TRAVAIL/source" rev-parse HEAD
}

# reconcilier [ETIQUETTE] [ATTENTE_MAX] : un cycle du réconciliateur, configuré comme sur le serveur.
reconcilier() {
    docker run --rm --network host --user "$(id -u):$(id -g)" --group-add "$DOCKER_GID" \
        --read-only --tmpfs /tmp --cap-drop ALL --security-opt no-new-privileges:true \
        -v /var/run/docker.sock:/var/run/docker.sock -v "$TRAVAIL:$TRAVAIL" \
        -e DOSSIER="$TRAVAIL/gitops" -e DEPOT_URL="file://$TRAVAIL/depot.git" -e ENVIRONNEMENT=test \
        -e PROJET="$PROJET" -e COMPOSE_FICHIER=compose.yml -e ETIQUETTE="${1:-commit}" \
        -e IMAGES_SIGNEES="$REGISTRE/" -e CLE_COSIGN="$TRAVAIL/cosign.pub" -e COSIGN_OPTIONS=--allow-http-registry \
        -e UNE_FOIS=1 -e DELAI_SANTE=30 -e ATTENTE_MAX="${2:-0}" "$IMAGE"
}

etat() { cat "$TRAVAIL/gitops/etat/$1" 2> /dev/null || true; }
image_app() { docker inspect --format '{{.Config.Image}}' "$PROJET-app-1" 2> /dev/null | grep . || echo aucune; }
sante_app() { docker inspect --format '{{.State.Health.Status}}' "$PROJET-app-1"; }

etape "Préparation : registre local, clés cosign, dépôt git"
docker run -d --name gitops-test-registre -p 127.0.0.1:5555:5000 "$REGISTRY_IMAGE" > /dev/null
outil cosign generate-key-pair > /dev/null
cp "$ICI/signing-config.json" "$TRAVAIL/signing-config.json"
git init --quiet --bare --initial-branch=main "$TRAVAIL/depot.git"
git clone --quiet "$TRAVAIL/depot.git" "$TRAVAIL/source" 2> /dev/null

etape "1. Commit publié avant son image : on attend, sans rien toucher"
A=$(publier sain)
reconcilier commit 600
verifier "$(etat attente | cut -d ' ' -f 1)" "$A" "le commit est en attente de son image"
verifier "$(etat deploye)" "" "rien n'est déployé"
verifier "$(image_app)" aucune "aucun service n'a démarré"

etape "2. Image publiée, signée et saine : déployée"
construire "sha-$A" true
signer "sha-$A"
reconcilier commit 600
verifier "$(etat deploye)" "$A" "le commit est enregistré comme déployé"
verifier "$(etat attente)" "" "plus rien en attente"
verifier "$(image_app)" "$DEPOT_IMAGES:sha-$A" "le service tourne sur l'image de ce commit"
verifier "$(sante_app)" healthy "le service est en bonne santé"

etape "3. Image signée mais en mauvaise santé : retour automatique"
B=$(publier malade)
construire "sha-$B" false
signer "sha-$B"
reconcilier
verifier "$(etat echoue)" "$B" "le commit est enregistré en échec"
verifier "$(etat deploye)" "$A" "le dernier état déployé reste le précédent"
verifier "$(image_app)" "$DEPOT_IMAGES:sha-$A" "le service est revenu à l'image précédente"
verifier "$(sante_app)" healthy "le service est de nouveau en bonne santé"

etape "4. Image non signée : jamais démarrée"
C=$(publier nonsigne)
construire "sha-$C" true
reconcilier
verifier "$(etat echoue)" "$C" "le commit est enregistré en échec"
verifier "$(image_app)" "$DEPOT_IMAGES:sha-$A" "le service n'a pas été touché"

etape "5. Aucun nouveau commit : rien ne bouge"
reconcilier
verifier "$(etat deploye)" "$A" "l'état déployé est inchangé"
verifier "$(etat echoue)" "$C" "l'échec reste enregistré, sans nouvelle tentative"

etape "6. Étiquette lue dans pyproject.toml (production) : l'image de la version est déployée"
D=$(publier release 1.2.3)
construire 1.2.3 true
signer 1.2.3
reconcilier version
verifier "$(etat deploye)" "$D" "le commit de la release est déployé"
verifier "$(image_app)" "$DEPOT_IMAGES:1.2.3" "le service tourne sur l'image de la version"

printf '\nTous les scénarios passent.\n'
