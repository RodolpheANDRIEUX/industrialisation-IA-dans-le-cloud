# syntax=docker/dockerfile:1
# Image de Livraison express : l'API (commande par défaut) et les jobs (train, predict-batch…), même image.
#
# Étape 1 (build) : uv installe Python 3.14 et l'environnement virtuel de l'application (versions de uv.lock).
# Étape 2 (finale) : seulement ce Python et cet environnement, sur une base distroless non-root :
#   ni shell, ni gestionnaire de paquets, ni compilateur ; ni MLflow, ni outils de développement.
# Les deux étapes partagent Debian 13 (même glibc) et les mêmes chemins (/python, /app/.venv).
# Images de base épinglées par empreinte : un build se rejoue à l'identique ; Dependabot propose les mises à jour.
# Le modèle n'est PAS dans l'image : il est produit par le job d'entraînement dans un volume (ADR 0002).

FROM ghcr.io/astral-sh/uv:0.13.5@sha256:32a7bb39b496babbd997b0a39a4d66c126bdaf5661b302bf6f06abda8deca6ff AS uv

FROM debian:trixie-slim@sha256:8aa5a7bf5a1955bddbe7d74fcdd0b91ab30e74362a8b73af672b0481b35b44a0 AS build
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_PYTHON_INSTALL_DIR=/python \
    UV_PYTHON_PREFERENCE=only-managed \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy
WORKDIR /app

# strip (binutils) retire les symboles de débogage des modules compilés. Version non épinglée : l'outil ne sert
# qu'à cette étape, et Debian retire les anciennes versions de ses dépôts.
# hadolint ignore=DL3008
RUN apt-get update \
 && apt-get install -y --no-install-recommends binutils \
 && rm -rf /var/lib/apt/lists/*

RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=.python-version,target=.python-version \
    uv python install

# Python allégé : sans Tk, IDLE, en-têtes, pages de manuel ni pip. L'exécutable embarque libpython (lié
# statiquement) : la bibliothèque partagée, qui ne sert qu'à intégrer Python dans un autre programme, part aussi.
WORKDIR /python/cpython-3.14-linux-x86_64-gnu
RUN rm -rf include share lib/pkgconfig lib/tcl* lib/tk* lib/itcl* lib/thread* lib/libtcl* lib/libtk* lib/libpython3* \
           bin/idle* bin/pydoc* bin/pip* bin/*-config \
           lib/python3.14/test lib/python3.14/idlelib lib/python3.14/tkinter lib/python3.14/turtledemo \
           lib/python3.14/ensurepip lib/python3.14/site-packages/* lib/python3.14/lib-dynload/_tkinter* \
 && strip --strip-debug lib/python3.14/lib-dynload/*.so

WORKDIR /app

# Dépendances d'abord : cette couche, la plus lourde (scikit-learn, pandas, numpy, scipy), ne se reconstruit que
# si uv.lock change.
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    --mount=type=bind,source=.python-version,target=.python-version \
    uv sync --locked --no-dev --no-install-project

# Puis l'application, installée comme un paquet (non éditable) : l'image finale n'a pas besoin des sources.
# Les suites de tests embarquées par les bibliothèques (pandas, scipy, scikit-learn…) ne servent pas à l'exécution.
COPY pyproject.toml uv.lock .python-version README.md LICENSE ./
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-editable \
 && find /app/.venv -type d -name tests -path '*/site-packages/*' -prune -exec rm -rf {} + \
 && find /app/.venv -name '*.so' -exec strip --strip-debug {} + \
 && mkdir -p /out/models


FROM gcr.io/distroless/cc-debian13:nonroot@sha256:29ee70762214fe8190cea04ef1c0a84a8365879e047ce8f911ae5a5ab2355fa2
ARG GIT_SHA=inconnu
LABEL org.opencontainers.image.title="livraison-express" \
      org.opencontainers.image.description="Prédit si une commande peut être livrée en express : API et jobs" \
      org.opencontainers.image.source="https://github.com/RodolpheANDRIEUX/industrialisation-IA-dans-le-cloud" \
      org.opencontainers.image.revision="${GIT_SHA}" \
      org.opencontainers.image.licenses="MIT"

COPY --from=build /python /python
COPY --from=build /app/.venv /app/.venv
# Dossier des modèles, à l'utilisateur non-root : un volume nommé monté ici hérite de ce propriétaire.
COPY --from=build --chown=65532:65532 /out/models /models

# Le bytecode est compilé au build : rien à écrire à l'exécution (système de fichiers en lecture seule).
ENV PATH=/app/.venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    LIVRAISON_HOST=0.0.0.0 \
    LIVRAISON_MODEL_DIR=/models \
    LIVRAISON_COMMIT=${GIT_SHA}

# Vérifié dès le build : les bibliothèques natives se chargent (OpenMP, BLAS) et l'application s'importe.
RUN ["/app/.venv/bin/python", "-c", "import sklearn.linear_model, pandas, livraison_express.api.app, livraison_express.cli"]

# Utilisateur « nonroot » de l'image distroless, en numérique : un orchestrateur peut vérifier qu'il n'est pas root.
USER 65532:65532
WORKDIR /home/nonroot
EXPOSE 8000
# Pas de shell ni de curl dans l'image : le healthcheck passe par Python. Il interroge la disponibilité
# (/health/ready) : sans modèle chargé, le conteneur n'est pas sain et le déploiement est annulé.
HEALTHCHECK --interval=30s --timeout=3s --start-period=20s --retries=3 \
    CMD ["/app/.venv/bin/python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health/ready', timeout=2)"]
ENTRYPOINT ["/app/.venv/bin/livraison-express"]
CMD ["serve"]
