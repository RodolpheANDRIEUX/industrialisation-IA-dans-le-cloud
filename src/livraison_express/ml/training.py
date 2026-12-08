"""Le cas d'usage « entraîner un modèle » : un job, lancé à la demande ou par un orchestrateur.

```text
commandes brutes → nettoyage et validation → découpage 80/20 stratifié → entraînement
  → évaluation → suivi de l'expérience → contrôle qualité → enregistrement du modèle
```

L'entraînement n'est jamais déclenché par l'API : c'est un processus d'exécution, pas de
construction de l'application, et il consomme des ressources que le service de prédiction ne
doit pas partager (cours 4, ADR 0002).
"""

import hashlib
import logging
import platform
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import pandas as pd
import sklearn
from sklearn.metrics import (
    accuracy_score,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split

from livraison_express import __version__
from livraison_express.abstractions.experiment_tracker import ExperimentTracker
from livraison_express.abstractions.model_repository import ModelRepository
from livraison_express.data.quality import TRAINING_COLUMNS, prepare_training_data
from livraison_express.domain.errors import QualityGateError
from livraison_express.domain.model_card import ModelCard
from livraison_express.domain.order import FEATURE_COLUMNS, TARGET_COLUMN
from livraison_express.ml.pipeline import build_pipeline

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class TrainingConfig:
    """Paramètres d'un entraînement.

    Attributes:
        random_state: Graine du découpage et du classifieur : même données, même modèle.
        test_size: Part des commandes gardées pour l'évaluation.
        threshold: Seuil de décision utilisé pour évaluer (enregistré dans la fiche).
        min_roc_auc: Performance minimale : en dessous, le modèle n'est pas enregistré.
    """

    random_state: int = 42
    test_size: float = 0.20
    threshold: float = 0.5
    min_roc_auc: float = 0.80


def evaluate(pipeline: Any, features: pd.DataFrame, target: pd.Series, threshold: float) -> dict[str, float]:
    """Calcule les métriques du notebook (cellule 29) sur un jeu de test.

    La précision, le rappel et le F1 dépendent du seuil ; la ROC AUC mesure le classement des
    probabilités, indépendamment du seuil : c'est elle que le contrôle qualité utilise.
    """
    probability = pipeline.predict_proba(features)[:, 1]
    predicted = probability >= threshold
    return {
        "accuracy": float(accuracy_score(target, predicted)),
        "precision": float(precision_score(target, predicted, zero_division=0)),
        "recall": float(recall_score(target, predicted, zero_division=0)),
        "f1_score": float(f1_score(target, predicted, zero_division=0)),
        "roc_auc": float(roc_auc_score(target, probability)),
    }


def fingerprint(orders: pd.DataFrame) -> str:
    """Empreinte SHA-256 des données d'entraînement : relie un modèle aux données exactes vues."""
    hashed = pd.util.hash_pandas_object(orders[TRAINING_COLUMNS], index=False)
    return hashlib.sha256(hashed.to_numpy().tobytes()).hexdigest()


def new_model_version(trained_at: datetime) -> str:
    """Identifiant unique et triable par date, par exemple `20261208-143012-3fa9c1`."""
    return f"{trained_at:%Y%m%d-%H%M%S}-{secrets.token_hex(3)}"


class ModelTrainer:
    """Entraîne, évalue, contrôle et enregistre un modèle.

    Ses dépendances sont des abstractions, injectées par la racine de composition : il ne sait
    ni où sont rangés les modèles, ni si le suivi MLflow est actif.

    Args:
        model_repository: Où enregistrer le modèle accepté.
        tracker: Où suivre l'expérience (MLflow, ou rien).
        config: Paramètres de l'entraînement.
    """

    def __init__(
        self,
        model_repository: ModelRepository,
        tracker: ExperimentTracker,
        config: TrainingConfig,
    ) -> None:
        self._repository = model_repository
        self._tracker = tracker
        self._config = config

    def train(self, raw_orders: pd.DataFrame) -> ModelCard:
        """Entraîne un modèle sur des commandes brutes et l'enregistre s'il est assez bon.

        Args:
            raw_orders: Commandes historiques, telles que rendues par un `OrderRepository`.

        Returns:
            La fiche du modèle enregistré, devenu la version courante.

        Raises:
            DataQualityError: Si les données ne permettent pas d'entraîner.
            QualityGateError: Si la ROC AUC est sous le minimum : rien n'est enregistré.
        """
        config = self._config
        orders = prepare_training_data(raw_orders)
        x_train, x_test, y_train, y_test = train_test_split(
            orders[FEATURE_COLUMNS],
            orders[TARGET_COLUMN],
            test_size=config.test_size,
            random_state=config.random_state,
            stratify=orders[TARGET_COLUMN],
        )

        pipeline = build_pipeline(config.random_state)
        pipeline.fit(x_train, y_train)
        metrics = evaluate(pipeline, x_test, y_test, config.threshold)
        accepted = metrics["roc_auc"] >= config.min_roc_auc
        logger.info(
            "modèle évalué",
            extra={"metrics": {name: round(value, 4) for name, value in metrics.items()}},
        )

        # Le run est suivi même refusé : c'est utile pour comprendre une dégradation.
        run_id = self._tracker.log_run(
            params={
                "model_type": "LogisticRegression",
                "random_state": config.random_state,
                "test_size": config.test_size,
                "threshold": config.threshold,
                "feature_count": len(FEATURE_COLUMNS),
                "training_rows": len(x_train),
                "quality_gate": "accepté" if accepted else "refusé",
            },
            metrics=metrics,
            pipeline=pipeline,
        )
        if not accepted:
            msg = f"ROC AUC {metrics['roc_auc']:.4f} sous le minimum {config.min_roc_auc} : modèle non enregistré."
            raise QualityGateError(msg)

        trained_at = datetime.now(UTC)
        card = ModelCard(
            model_version=new_model_version(trained_at),
            code_version=__version__,
            trained_at=trained_at,
            target=TARGET_COLUMN,
            features=FEATURE_COLUMNS,
            threshold=config.threshold,
            metrics=metrics,
            training_rows=len(x_train),
            test_rows=len(x_test),
            data_fingerprint=fingerprint(orders),
            sklearn_version=sklearn.__version__,
            python_version=platform.python_version(),
            mlflow_run_id=run_id,
        )
        self._repository.save(pipeline, card)
        return card
