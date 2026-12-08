"""Journaux structurés : un objet JSON par ligne, sur la sortie d'erreur (cours 7).

Chaque ligne porte la date, le service émetteur et sa version, le niveau, le message, et les
champs passés en `extra` (identifiant de requête, durée, version du modèle…). Aucune donnée de
commande n'est journalisée : seulement ce qui sert à superviser (RGPD, minimisation).
"""

import json
import logging
from datetime import UTC, datetime
from typing import Any

from livraison_express import __version__

SERVICE_NAME = "livraison-express"

# Attributs présents sur tout LogRecord : le reste vient de `extra=` et part dans le JSON.
_STANDARD_ATTRIBUTES = set(vars(logging.makeLogRecord({}))) | {"message", "asctime", "taskName"}


class JsonFormatter(logging.Formatter):
    """Formate un enregistrement de journal en une ligne JSON."""

    def format(self, record: logging.LogRecord) -> str:
        """Rend l'enregistrement sous forme d'objet JSON sur une seule ligne."""
        payload: dict[str, Any] = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "service": SERVICE_NAME,
            "version": __version__,
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        payload.update({key: value for key, value in vars(record).items() if key not in _STANDARD_ATTRIBUTES})
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False, default=str)


def configure_logging(level: str) -> None:
    """Remplace la configuration des journaux par une sortie JSON au niveau demandé."""
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    logging.basicConfig(level=level, handlers=[handler], force=True)
