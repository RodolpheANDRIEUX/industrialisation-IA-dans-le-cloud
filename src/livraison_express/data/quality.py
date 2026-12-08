"""Nettoyage et validation des commandes (cellules 15 et 19 du notebook), testés en CI.

La pipeline de données d'entraînement :

```text
OrderRepository.get_all()   extraction : données brutes, éventuellement sales (« bronze »)
  → clean_orders()          transformation : doublons et lignes hors contrat retirés (« argent »)
  → validate_orders()       contrôle : tout ce qui reste respecte le contrat, sinon on s'arrête
  → entraînement
```

Les règles de validité ne sont pas réécrites ici : chaque ligne est confrontée au contrat `Order`,
le même que celui de l'API.
"""

import logging
from collections.abc import Sequence

import numpy as np
import pandas as pd
from pydantic import ValidationError

from livraison_express.domain.errors import DataQualityError
from livraison_express.domain.order import FEATURE_COLUMNS, ORDER_ID_COLUMN, TARGET_COLUMN, Order

logger = logging.getLogger(__name__)

TRAINING_COLUMNS = [ORDER_ID_COLUMN, *FEATURE_COLUMNS, TARGET_COLUMN]
"""Colonnes indispensables à l'entraînement."""


def require_columns(frame: pd.DataFrame, columns: Sequence[str]) -> None:
    """Vérifie que toutes les colonnes demandées sont présentes.

    Raises:
        DataQualityError: En nommant les colonnes manquantes.
    """
    missing = sorted(set(columns) - set(frame.columns))
    if missing:
        msg = f"Colonnes manquantes : {missing}"
        raise DataQualityError(msg)


def find_invalid_rows(frame: pd.DataFrame) -> dict[int, str]:
    """Associe la position (à partir de 0) de chaque ligne hors contrat à la raison du refus."""
    invalid: dict[int, str] = {}
    for position, record in enumerate(frame[FEATURE_COLUMNS].to_dict("records")):
        try:
            Order.model_validate(record)
        except ValidationError as error:
            first = error.errors()[0]
            field = ".".join(str(part) for part in first["loc"])
            invalid[position] = f"{field} : {first['msg']}" if field else first["msg"]
    return invalid


def check_features(frame: pd.DataFrame) -> None:
    """Vérifie que chaque ligne respecte le contrat `Order` (utilisé aussi par le batch).

    Raises:
        DataQualityError: En indiquant le nombre de lignes invalides et la première d'entre elles.
    """
    require_columns(frame, FEATURE_COLUMNS)
    invalid = find_invalid_rows(frame)
    if invalid:
        position, reason = next(iter(invalid.items()))
        msg = f"{len(invalid)} ligne(s) invalide(s). Première : ligne {position} (à partir de 0) : {reason}"
        raise DataQualityError(msg)


def clean_orders(orders: pd.DataFrame) -> pd.DataFrame:
    """Retire les doublons d'identifiant et les lignes qui ne respectent pas le contrat.

    Un doublon garde sa dernière occurrence : c'est la version la plus récente de la commande.

    Args:
        orders: Commandes brutes, avec au moins les colonnes de `TRAINING_COLUMNS`.

    Returns:
        Une copie nettoyée, réindexée à partir de 0. L'entrée n'est pas modifiée.

    Raises:
        DataQualityError: Si des colonnes indispensables manquent.
    """
    require_columns(orders, TRAINING_COLUMNS)

    cleaned = orders.drop_duplicates(subset=ORDER_ID_COLUMN, keep="last")
    duplicates = len(orders) - len(cleaned)
    cleaned = cleaned[cleaned[TARGET_COLUMN].isin([0, 1])]
    bad_target = len(orders) - duplicates - len(cleaned)

    keep = np.ones(len(cleaned), dtype=bool)
    keep[list(find_invalid_rows(cleaned))] = False
    cleaned = cleaned[keep].reset_index(drop=True)
    cleaned[TARGET_COLUMN] = cleaned[TARGET_COLUMN].astype(int)

    logger.info(
        "nettoyage des commandes",
        extra={
            "rows_in": len(orders),
            "rows_out": len(cleaned),
            "duplicates": duplicates,
            "invalid_target": bad_target,
            "invalid_features": int((~keep).sum()),
        },
    )
    return cleaned


def validate_orders(orders: pd.DataFrame) -> None:
    """Vérifie que les données d'entraînement sont entièrement valides.

    Raises:
        DataQualityError: Au premier problème : colonne manquante, doublon, cible hors {0, 1},
            variable hors contrat, ou jeu de données vide.
    """
    require_columns(orders, TRAINING_COLUMNS)
    if orders.empty:
        msg = "Aucune commande valide : impossible d'entraîner."
        raise DataQualityError(msg)
    if orders[ORDER_ID_COLUMN].duplicated().any():
        msg = "Des valeurs de order_id sont dupliquées."
        raise DataQualityError(msg)
    if not orders[TARGET_COLUMN].isin([0, 1]).all():
        msg = f"{TARGET_COLUMN} doit valoir 0 ou 1 sur chaque ligne."
        raise DataQualityError(msg)
    check_features(orders)


def prepare_training_data(raw_orders: pd.DataFrame) -> pd.DataFrame:
    """Transforme des commandes brutes en données d'entraînement valides (nettoyage puis contrôle)."""
    cleaned = clean_orders(raw_orders)
    validate_orders(cleaned)
    return cleaned
