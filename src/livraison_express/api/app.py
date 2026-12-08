"""Application FastAPI : prédiction, état de santé et fiche du modèle servi.

| Route              | Rôle                                              | Clé d'API |
|--------------------|---------------------------------------------------|-----------|
| `GET /health`      | Vivacité (liveness) : le processus répond          | non       |
| `GET /health/ready`| Disponibilité (readiness) : un modèle est chargé   | non       |
| `GET /v1/model`    | Fiche du modèle servi                              | oui       |
| `POST /v1/predict` | Éligibilité d'une commande à la livraison express  | oui       |

Le modèle est chargé une seule fois, au démarrage, jamais réentraîné. S'il est absent ou altéré,
l'API démarre quand même mais n'est pas prête : `/health/ready` et `/v1/predict` répondent 503,
et le healthcheck du conteneur (qui interroge `/health/ready`) le signale à l'orchestrateur.
"""

import logging
import re
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Annotated, Any, Literal

from fastapi import Depends, FastAPI, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from livraison_express import __version__
from livraison_express.api.security import require_api_key
from livraison_express.bootstrap import load_predictor
from livraison_express.domain.errors import ConfigurationError, LivraisonExpressError, ModelIntegrityError
from livraison_express.domain.model_card import ModelCard
from livraison_express.domain.order import Order
from livraison_express.domain.prediction import Prediction
from livraison_express.ml.predictor import Predictor
from livraison_express.settings import Settings

logger = logging.getLogger(__name__)

REQUEST_ID_HEADER = "X-Request-ID"
_VALID_REQUEST_ID = re.compile(r"^[\w.-]{1,64}$")
_QUIET_PATHS = {"/health", "/health/ready"}


class Health(BaseModel):
    """Réponse de `/health` : le processus vit, avec la version et le commit servis."""

    status: Literal["ok"] = "ok"
    version: str
    commit: str
    environment: str


class Ready(BaseModel):
    """Réponse de `/health/ready` quand un modèle est chargé."""

    status: Literal["ready"] = "ready"
    model_version: str


class NotReady(BaseModel):
    """Réponse de `/health/ready` (503) quand aucun modèle n'est chargé."""

    status: Literal["not_ready"] = "not_ready"
    reason: str


def _load_predictor_or_none(settings: Settings) -> Predictor | None:
    """Charge le modèle ; en cas d'échec, l'API démarre sans modèle et le signale."""
    try:
        return load_predictor(settings)
    except ModelIntegrityError:
        logger.critical("modèle altéré : refusé, l'API n'est pas prête", exc_info=True)
    except LivraisonExpressError as error:
        logger.error("modèle indisponible : l'API n'est pas prête", extra={"reason": str(error)})
    return None


def get_predictor(request: Request) -> Predictor:
    """Dépendance FastAPI : le prédicteur chargé au démarrage, ou 503 s'il n'y en a pas."""
    predictor: Predictor | None = request.app.state.predictor
    if predictor is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Aucun modèle chargé.")
    return predictor


async def _log_requests(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    """Journalise chaque requête (sans son contenu) et propage un identifiant de requête.

    L'identifiant reçu dans `X-Request-ID` est repris s'il est sûr, sinon un nouveau est créé :
    il relie les journaux d'une même requête entre services (traçabilité, cours 7).
    """
    received = request.headers.get(REQUEST_ID_HEADER, "")
    request_id = received if _VALID_REQUEST_ID.fullmatch(received) else uuid.uuid4().hex
    request.state.request_id = request_id
    started = time.perf_counter()
    response = await call_next(request)
    response.headers[REQUEST_ID_HEADER] = request_id
    path = request.url.path
    logger.log(
        logging.DEBUG if path in _QUIET_PATHS else logging.INFO,
        "requête HTTP",
        extra={
            "request_id": request_id,
            "method": request.method,
            "path": path,
            "status": response.status_code,
            "duration_ms": round((time.perf_counter() - started) * 1000, 2),
        },
    )
    return response


def create_app(settings: Settings | None = None) -> FastAPI:
    """Construit l'application ; le modèle est chargé au démarrage du serveur (lifespan).

    Args:
        settings: Configuration ; par défaut, lue dans l'environnement.

    Raises:
        ConfigurationError: En staging ou en production sans clé d'API : l'API ne s'ouvre jamais sans contrôle.
    """
    settings = settings or Settings()
    if settings.api_key_required and not settings.auth_enabled:
        msg = f"LIVRAISON_API_KEY_HASHES est obligatoire pour démarrer l'API en {settings.environment}."
        raise ConfigurationError(msg)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.predictor = _load_predictor_or_none(settings)
        yield

    docs = settings.docs_exposed
    app = FastAPI(
        title="Livraison express",
        summary="Prédit si une commande peut être livrée en express.",
        version=__version__,
        lifespan=lifespan,
        docs_url="/docs" if docs else None,
        redoc_url=None,
        openapi_url="/openapi.json" if docs else None,
    )
    app.state.settings = settings
    app.state.predictor = None
    app.middleware("http")(_log_requests)

    predictor_dependency = Annotated[Predictor, Depends(get_predictor)]
    protected = [Depends(require_api_key)]
    unavailable: dict[int | str, dict[str, Any]] = {503: {"description": "Aucun modèle chargé."}}
    unauthorized: dict[int | str, dict[str, Any]] = {401: {"description": "Clé d'API absente ou invalide."}}

    @app.get("/health", tags=["santé"])
    def health() -> Health:
        """Vivacité : le processus répond (ne dit rien du modèle)."""
        return Health(version=__version__, commit=settings.commit, environment=settings.environment)

    @app.get(
        "/health/ready",
        tags=["santé"],
        response_model=Ready,
        responses={503: {"model": NotReady, "description": "Aucun modèle chargé."}},
    )
    def ready(request: Request) -> Ready | JSONResponse:
        """Disponibilité : un modèle est chargé et l'API peut prédire."""
        predictor: Predictor | None = request.app.state.predictor
        if predictor is None:
            body = NotReady(reason="model_unavailable").model_dump()
            return JSONResponse(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, content=body)
        return Ready(model_version=predictor.model_version)

    @app.get(
        "/v1/model",
        tags=["modèle"],
        dependencies=protected,
        responses=unauthorized | unavailable,
    )
    def model(predictor: predictor_dependency) -> ModelCard:
        """Fiche du modèle servi : version, date, métriques, variables, empreinte des données."""
        return predictor.card

    @app.post(
        "/v1/predict",
        tags=["prédiction"],
        dependencies=protected,
        responses=unauthorized | unavailable,
    )
    def predict(order: Order, request: Request, predictor: predictor_dependency) -> Prediction:
        """Prédit l'éligibilité d'une commande à la livraison express."""
        prediction = predictor.predict(order)
        # La commande n'est pas journalisée : seulement ce qui sert à superviser le modèle.
        logger.info(
            "prédiction",
            extra={
                "request_id": request.state.request_id,
                "model_version": prediction.model_version,
                "express_eligible": prediction.express_eligible,
                "probability": prediction.probability,
            },
        )
        return prediction

    return app
