# syntax=docker/dockerfile:1
# Image du réconciliateur GitOps : le script et ses outils (git, clients Docker et Compose, curl, cosign).
# Image de base épinglée par empreinte ; cosign vérifié par sa somme de contrôle publiée.
FROM alpine:3.24@sha256:be2656061b536c1883c4034790e21d0a09c5aaaf51968b89368a3c0371ea2c9a

ARG COSIGN_VERSION=3.1.4
ARG COSIGN_SHA256=424e2c97d0b45fd7a6b608a87f090f35633f4c23ece5f092d48bba11aaf4bbfa
ARG GIT_SHA=inconnu
LABEL org.opencontainers.image.title="livraison-express-gitops" \
      org.opencontainers.image.description="Réconciliateur GitOps de Livraison express : applique sur le serveur l'état d'une branche" \
      org.opencontainers.image.source="https://github.com/RodolpheANDRIEUX/industrialisation-IA-dans-le-cloud" \
      org.opencontainers.image.revision="${GIT_SHA}" \
      org.opencontainers.image.licenses="MIT"

# pipefail : si wget échoue, le contrôle de la somme de cosign échoue aussi, au lieu de passer à vide.
SHELL ["/bin/ash", "-eo", "pipefail", "-c"]

# Versions des paquets non épinglées : elles suivent la branche d'Alpine fixée par l'empreinte de l'image,
# et Alpine retire les anciennes versions de ses dépôts. Dépôt public : clone HTTPS, ni SSH ni clé de déploiement.
# hadolint ignore=DL3018
RUN apk add --no-cache git docker-cli docker-cli-compose curl ca-certificates \
 && wget -q -O /usr/local/bin/cosign \
      "https://github.com/sigstore/cosign/releases/download/v${COSIGN_VERSION}/cosign-linux-amd64" \
 && echo "${COSIGN_SHA256}  /usr/local/bin/cosign" | sha256sum -c - \
 && chmod 0755 /usr/local/bin/cosign \
 && git config --system --add safe.directory '*'

COPY --chmod=0755 reconciliateur.sh /usr/local/bin/reconciliateur

# Utilisateur non-root par défaut ; le compose du serveur fixe celui de l'hôte et ajoute le groupe docker.
USER 10001:10001
ENV HOME=/tmp
HEALTHCHECK --interval=60s --timeout=5s --start-period=15m CMD ["/usr/local/bin/reconciliateur", "--sante"]
ENTRYPOINT ["/usr/local/bin/reconciliateur"]
