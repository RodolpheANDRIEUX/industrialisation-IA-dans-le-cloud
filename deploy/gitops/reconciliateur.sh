#!/bin/sh
# Réconciliateur GitOps de Livraison express : applique sur ce serveur l'état décrit par une branche du dépôt.
# Une instance par environnement : develop → staging, main → production (deploy/gitops/compose.yml).
#
# En boucle, il récupère la branche suivie. Si elle a changé depuis le dernier déploiement, il applique le compose
# qu'elle décrit (deploy/compose.yml), avec l'image de ce commit :
#   1. calcule l'étiquette de l'image : sha-<commit> (staging) ou la version de pyproject.toml (production) ;
#   2. récupère l'image ; absente, la publication n'est pas finie : nouvel essai au cycle suivant ;
#   3. vérifie sa signature cosign : signée par le workflow de livraison, sur cette branche, sinon jamais démarrée ;
#   4. démarre les services (entraînement si besoin, puis API) et attend qu'ils soient en bonne santé ;
#   5. sinon, revient au dernier état déployé.
# Chaque issue est signalée : journal du conteneur, statut du commit sur GitHub, notification ntfy.
#
# Pas de « set -e » : dans une boucle sans fin, chaque échec est traité explicitement.
set -u

# Pas d'apostrophe dans ces messages : dans ${…:?…}, certains shells la prennent pour une quote.
: "${DOSSIER:?dossier de travail de cette instance, monté au même chemin que sur le serveur}"
: "${DEPOT_URL:?adresse du dépôt git}"
BRANCHE=${BRANCHE:-main}
ENVIRONNEMENT=${ENVIRONNEMENT:-production}
# commit : image sha-<commit> (staging, chaque fusion sur develop) ; version : image X.Y.Z (production, releases).
ETIQUETTE=${ETIQUETTE:-version}
COMPOSE_FICHIER=${COMPOSE_FICHIER:-deploy/compose.yml}
PROJET=${PROJET:-livraison-express-$ENVIRONNEMENT}
ENV_FICHIER=${ENV_FICHIER:-}
IMAGES_SIGNEES=${IMAGES_SIGNEES:-ghcr.io/rodolpheandrieux/industrialisation-ia-dans-le-cloud}
# Signature sans clé (keyless) : le certificat doit avoir été délivré au workflow de livraison, sur la branche
# suivie. Une image de staging (develop) ne peut donc jamais démarrer en production (main).
COSIGN_IDENTITE=${COSIGN_IDENTITE:-https://github.com/RodolpheANDRIEUX/industrialisation-IA-dans-le-cloud/.github/workflows/livraison.yml@refs/heads/$BRANCHE}
COSIGN_EMETTEUR=${COSIGN_EMETTEUR:-https://token.actions.githubusercontent.com}
# Ou une clé publique (tests d'intégration, registre hors ligne) : elle remplace la vérification sans clé.
CLE_COSIGN=${CLE_COSIGN:-}
COSIGN_OPTIONS=${COSIGN_OPTIONS:-}
INTERVALLE=${INTERVALLE:-60}
DELAI_SANTE=${DELAI_SANTE:-300}
ATTENTE_MAX=${ATTENTE_MAX:-3600}
UNE_FOIS=${UNE_FOIS:-0}

DEPOT="$DOSSIER/depot"
ETAT="$DOSSIER/etat"

journal() { printf '%s [%s] %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$ENVIRONNEMENT" "$*"; }
court() { printf '%.7s' "$1"; }
lire() { cat "$ETAT/$1" 2>/dev/null; }
ecrire() { printf '%s\n' "$2" > "$ETAT/$1"; }

# Le compose de déploiement, lu dans la copie du dépôt à la révision extraite.
compose() {
    set -- -p "$PROJET" --project-directory "$DEPOT/$(dirname "$COMPOSE_FICHIER")" -f "$DEPOT/$COMPOSE_FICHIER" "$@"
    if [ -n "$ENV_FICHIER" ]; then
        set -- --env-file "$ENV_FICHIER" "$@"
    fi
    docker compose "$@"
}

# extraire <commit> : place la copie du dépôt sur ce commit et fixe l'étiquette de son image (LIVRAISON_IMAGE_TAG,
# lue par le compose). La version est lue avec sed, comme dans le workflow de livraison.
extraire() {
    git -C "$DEPOT" checkout --quiet --detach "$1" || return 1
    case "$ETIQUETTE" in
        commit) LIVRAISON_IMAGE_TAG="sha-$1" ;;
        version) LIVRAISON_IMAGE_TAG=$(sed -n 's/^version = "\(.*\)"$/\1/p' "$DEPOT/pyproject.toml" 2>/dev/null) ;;
        *) LIVRAISON_IMAGE_TAG= ;;
    esac
    if [ -z "$LIVRAISON_IMAGE_TAG" ]; then
        journal "étiquette introuvable pour $(court "$1") (ETIQUETTE=$ETIQUETTE)"
        return 1
    fi
    export LIVRAISON_IMAGE_TAG
}

# signaler <commit> <pending|success|failure|error> <message>
signaler() {
    journal "[$2] $(court "$1") : $3"
    if [ -n "${GITHUB_JETON:-}" ] && [ -n "${GITHUB_DEPOT:-}" ]; then
        curl -fsS -o /dev/null -X POST \
            -H "Authorization: Bearer $GITHUB_JETON" -H "Accept: application/vnd.github+json" \
            -d "{\"state\":\"$2\",\"context\":\"deploiement/$ENVIRONNEMENT\",\"description\":\"$3\"}" \
            "https://api.github.com/repos/$GITHUB_DEPOT/statuses/$1" \
            || journal "statut GitHub non envoyé"
    fi
    if [ -n "${NTFY_URL:-}" ]; then
        curl -fsS -o /dev/null -H "Title: livraison-express $ENVIRONNEMENT : $2" -d "$(court "$1") : $3" "$NTFY_URL" \
            || journal "notification ntfy non envoyée"
    fi
}

# Toutes nos images (préfixe IMAGES_SIGNEES) doivent porter une signature valide.
verifier_signatures() {
    if [ -n "$CLE_COSIGN" ]; then
        set -- --key "$CLE_COSIGN" --insecure-ignore-tlog
    else
        set -- --certificate-identity "$COSIGN_IDENTITE" --certificate-oidc-issuer "$COSIGN_EMETTEUR"
    fi
    images=$(compose config --images) || return 1
    for image in $images; do
        case "$image" in
            "$IMAGES_SIGNEES"*)
                # shellcheck disable=SC2086 # COSIGN_OPTIONS contient volontairement plusieurs options
                if ! cosign verify "$@" $COSIGN_OPTIONS "$image" > /dev/null 2>&1; then
                    journal "signature absente ou invalide : $image"
                    return 1
                fi
                ;;
        esac
    done
}

# appliquer <commit> : 0 déployé et en bonne santé ; 1 services en mauvaise santé ;
# 2 pas encore prêt (image absente ou pas encore signée) ; 3 révision invalide. Pour 2 et 3, rien n'a été touché.
appliquer() {
    extraire "$1" || return 3
    compose config --quiet || return 3
    compose pull --quiet || return 2
    verifier_signatures || return 2
    compose up --detach --remove-orphans --wait --wait-timeout "$DELAI_SANTE" || return 1
}

# revenir <commit> : réapplique le dernier état déployé (son image, déjà vérifiée, est présente).
revenir() {
    if [ -z "$1" ]; then
        journal "aucun état précédent connu : pas de retour arrière possible"
        return 1
    fi
    extraire "$1" && compose up --detach --remove-orphans --wait --wait-timeout "$DELAI_SANTE"
}

# echec <commit> <message> : le commit ne sera plus retenté ; il faut un nouveau commit (correctif ou revert).
echec() {
    ecrire echoue "$1"
    rm -f "$ETAT/attente"
    signaler "$1" failure "$2"
}

cycle() {
    if ! git -C "$DEPOT" fetch --quiet origin "$BRANCHE"; then
        journal "dépôt injoignable, nouvel essai au prochain cycle"
        return
    fi
    cible=$(git -C "$DEPOT" rev-parse "origin/$BRANCHE") || return
    deploye=$(lire deploye)
    # Déjà déployé, ou déjà en échec : on attend un nouveau commit.
    if [ "$cible" = "$deploye" ] || [ "$cible" = "$(lire echoue)" ]; then
        return
    fi

    attente=$(lire attente)
    if [ "${attente%% *}" != "$cible" ]; then
        attente="$cible $(date +%s)"
        ecrire attente "$attente"
        signaler "$cible" pending "déploiement en cours"
    fi

    appliquer "$cible"
    case $? in
        0)
            ecrire deploye "$cible"
            rm -f "$ETAT/attente"
            signaler "$cible" success "déployé ($LIVRAISON_IMAGE_TAG), tous les services en bonne santé"
            ;;
        2)
            depuis=${attente#* }
            if [ $(($(date +%s) - depuis)) -ge "$ATTENTE_MAX" ]; then
                echec "$cible" "image absente ou non signée après ${ATTENTE_MAX} s : rien n'a été touché"
            else
                journal "image pas encore prête pour $(court "$cible"), nouvel essai au prochain cycle"
            fi
            ;;
        3)
            echec "$cible" "révision invalide (compose ou étiquette) : rien n'a été touché"
            ;;
        *)
            ecrire echoue "$cible"
            rm -f "$ETAT/attente"
            if revenir "$deploye"; then
                signaler "$cible" failure "services en mauvaise santé : retour à $(court "$deploye")"
            else
                signaler "$cible" error "services en mauvaise santé, retour arrière impossible"
            fi
            ;;
    esac
}

# Healthcheck du conteneur : le réconciliateur est sain s'il a terminé un cycle il y a moins de 15 min.
if [ "${1:-}" = "--sante" ]; then
    battement=$(lire battement) || exit 1
    [ $(($(date +%s) - battement)) -lt 900 ]
    exit
fi

mkdir -p "$ETAT" || exit 1
if [ ! -d "$DEPOT/.git" ]; then
    git clone --quiet --no-checkout "$DEPOT_URL" "$DEPOT" || exit 1
fi
trap 'journal "arrêt demandé"; exit 0' TERM INT
journal "démarré : $DEPOT_URL ($BRANCHE, images $ETIQUETTE), cycle toutes les $INTERVALLE s"

while :; do
    cycle
    ecrire battement "$(date +%s)"
    [ "$UNE_FOIS" = 1 ] && exit 0
    sleep "$INTERVALLE" &
    wait $!
done
