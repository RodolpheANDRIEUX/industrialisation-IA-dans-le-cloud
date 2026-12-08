#!/bin/sh
# verifier-release.sh <référence de base>
# Une PR vers main est une release (release/*) ou un correctif (hotfix/*) : chaque fusion part en production.
# Elle doit donc décrire une nouvelle version, cohérente partout (CONTRIBUTING.md) :
#   - pyproject.toml : version SemVer X.Y.Z, supérieure à celle de main ;
#   - uv.lock : la même version pour le projet (sinon `uv sync --locked` échouerait au build) ;
#   - tag vX.Y.Z : pas encore créé ;
#   - CHANGELOG.md : une section « ## [X.Y.Z] - AAAA-MM-JJ », non vide.
set -eu

BASE=${1:?référence de base, ex. origin/main}
erreurs=0
erreur() { echo "::error::$*"; erreurs=1; }

# Lue avec sed, sans dépendance : même lecture ici, dans la livraison et dans le réconciliateur.
version_de() { git show "$1:pyproject.toml" 2> /dev/null | sed -n 's/^version = "\(.*\)"$/\1/p'; }

VERSION=$(version_de HEAD)
AVANT=$(version_de "$(git merge-base "$BASE" HEAD)")
echo "Version : ${AVANT:-aucune} → $VERSION"

if ! echo "$VERSION" | grep -Eq '^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$'; then
    erreur "pyproject.toml : « $VERSION » n'est pas une version SemVer X.Y.Z"
fi
if [ -n "$AVANT" ] && { [ "$AVANT" = "$VERSION" ] \
    || [ "$(printf '%s\n%s\n' "$AVANT" "$VERSION" | sort -V | tail -n 1)" != "$VERSION" ]; }; then
    erreur "pyproject.toml : la version doit monter (main est en $AVANT, la PR en $VERSION)"
fi

VERROU=$(awk '/^name = "livraison-express"$/ { trouve = 1; next } trouve { sub(/^version = "/, ""); sub(/"$/, ""); print; exit }' uv.lock)
[ "$VERROU" = "$VERSION" ] || erreur "uv.lock indique $VERROU pour le projet : lancer « uv lock »"

if git rev-parse --quiet --verify "refs/tags/v$VERSION" > /dev/null; then
    erreur "le tag v$VERSION existe déjà : monter la version"
fi

if ! grep -Eq "^## \[$VERSION\] - [0-9]{4}-[0-9]{2}-[0-9]{2}$" CHANGELOG.md; then
    erreur "CHANGELOG.md : section « ## [$VERSION] - AAAA-MM-JJ » absente"
elif ! sh "$(dirname "$0")/notes-de-version.sh" "$VERSION" | grep -q '[^[:space:]]'; then
    erreur "CHANGELOG.md : la section $VERSION est vide"
else
    echo "Notes de version :"
    sh "$(dirname "$0")/notes-de-version.sh" "$VERSION"
fi
exit "$erreurs"
