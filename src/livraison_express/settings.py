"""Configuration, lue dans les variables d'environnement `LIVRAISON_*` (ou un fichier `.env` local).

La même image sert en dev, test, staging et production : seul l'environnement change. Aucun
secret n'est écrit dans le code ni dans l'image ; la liste complète est dans `.env.example`.
"""

import re
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

_SHA256_HEX = re.compile(r"^[0-9a-f]{64}$")


class Environment(StrEnum):
    """Environnements d'exécution (cours 1) : chacun a ses données et son niveau d'exigence."""

    DEV = "dev"
    TEST = "test"
    STAGING = "staging"
    PRODUCTION = "production"


class Settings(BaseSettings):
    """Configuration de l'application ; chaque champ correspond à une variable `LIVRAISON_<NOM>`."""

    # Une variable vide vaut une variable absente : un compose peut transmettre `${VAR:-}` sans casser la valeur
    # par défaut.
    model_config = SettingsConfigDict(
        env_prefix="LIVRAISON_", env_file=".env", env_file_encoding="utf-8", env_ignore_empty=True, extra="ignore"
    )

    # --- Général ---
    environment: Environment = Environment.DEV
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    commit: str = Field("inconnu", description="Commit de l'image, fixé à sa construction.")

    # --- API ---
    host: str = "127.0.0.1"
    port: int = Field(8000, ge=1, le=65535)
    api_key_hashes: Annotated[list[str], NoDecode] = Field(
        default_factory=list,
        description="Empreintes SHA-256 des clés d'API acceptées, séparées par des virgules.",
    )
    docs_enabled: bool | None = Field(
        None, description="Documentation interactive (/docs) ; par défaut, sauf en production."
    )

    # --- Modèles ---
    model_dir: Path = Path("models")
    model_version: str | None = Field(
        None, description="Version servie ; par défaut la courante. Sert au retour arrière."
    )
    models_to_keep: int = Field(5, ge=1)
    threshold: float = Field(0.5, ge=0, le=1, description="Seuil de décision.")

    # --- Commandes (source des données d'entraînement) ---
    order_store: Literal["synthetic", "csv"] = "synthetic"
    orders_csv: Path = Path("data/orders.csv")
    synthetic_rows: int = Field(6000, ge=100)

    # --- Entraînement ---
    random_state: int = 42
    test_size: float = Field(0.20, gt=0, lt=1)
    min_roc_auc: float = Field(0.80, ge=0, le=1)
    mlflow_tracking_uri: str | None = Field(
        None, description="Suivi MLflow (ex. sqlite:///mlflow.db) ; vide = désactivé."
    )

    @field_validator("api_key_hashes", mode="before")
    @classmethod
    def _split_hashes(cls, value: object) -> object:
        """Accepte une liste séparée par des virgules, plus simple à écrire qu'un JSON."""
        if isinstance(value, str):
            return [item.strip().lower() for item in value.split(",") if item.strip()]
        return value

    @field_validator("api_key_hashes")
    @classmethod
    def _check_hashes(cls, hashes: list[str]) -> list[str]:
        """Refuse une valeur qui n'est pas une empreinte : une clé en clair, par exemple."""
        for item in hashes:
            if not _SHA256_HEX.fullmatch(item):
                msg = (
                    "LIVRAISON_API_KEY_HASHES attend des empreintes SHA-256 (64 caractères "
                    "hexadécimaux), pas des clés : voir `livraison-express api-key`."
                )
                raise ValueError(msg)
        return hashes

    @property
    def api_key_required(self) -> bool:
        """En staging et en production, l'API ne démarre pas sans clé : jamais d'accès ouvert.

        Les jobs (entraînement, batch) n'exposent rien : ils n'en ont pas besoin.
        """
        return self.environment in {Environment.STAGING, Environment.PRODUCTION}

    @property
    def auth_enabled(self) -> bool:
        """L'authentification est active dès qu'au moins une clé est configurée."""
        return bool(self.api_key_hashes)

    @property
    def docs_exposed(self) -> bool:
        """La documentation interactive est exposée partout sauf en production, sauf choix explicite."""
        if self.docs_enabled is not None:
            return self.docs_enabled
        return self.environment != Environment.PRODUCTION
