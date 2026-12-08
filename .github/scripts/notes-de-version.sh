#!/bin/sh
# notes-de-version.sh <version> : la section de cette version dans CHANGELOG.md, sans son titre (sortie standard).
# Sert aux notes de la GitHub Release ; la CI vérifie, sur chaque PR de release, qu'elle n'est pas vide.
set -eu

VERSION=${1:?version X.Y.Z}
awk -v titre="## [$VERSION]" '
    index($0, titre) == 1 { dedans = 1; next }
    dedans && (/^## / || /^\[[^]]+\]: /) { exit }
    dedans { print }
' CHANGELOG.md | sed -e '/[^[:space:]]/,$!d'
