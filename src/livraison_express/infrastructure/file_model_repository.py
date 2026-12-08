"""`ModelRepository` sur un dossier : disque local en développement, volume Docker en production.

Un sous-dossier par version, immuable, et un fichier `CURRENT` qui désigne la version servie :

```text
models/
├── CURRENT                        « 20261208-143012-3fa9c1 »
├── 20261207-090000-a1b2c3/
└── 20261208-143012-3fa9c1/
    ├── model.joblib               la pipeline scikit-learn entraînée
    ├── model.sha256               son empreinte, au format de `sha256sum -c`
    └── model_card.json            sa fiche : version, métriques, données, bibliothèques
```

Un fichier joblib est un pickle : le charger peut exécuter du code. L'empreinte détecte une
corruption ou une modification accidentelle ; elle ne protège pas d'un attaquant qui peut écrire
dans le dossier. D'où un volume monté en lecture seule dans le conteneur de l'API (ADR 0002).
"""

import hashlib
import logging
import os
import re
import shutil
from pathlib import Path
from typing import Any

import joblib
import sklearn

from livraison_express.abstractions.model_repository import ModelRepository, StoredModel
from livraison_express.domain.errors import ModelIntegrityError, ModelNotFoundError
from livraison_express.domain.model_card import ModelCard

logger = logging.getLogger(__name__)

MODEL_FILE = "model.joblib"
CHECKSUM_FILE = "model.sha256"
CARD_FILE = "model_card.json"
CURRENT_FILE = "CURRENT"
_VERSION_PATTERN = re.compile(r"^[0-9A-Za-z][0-9A-Za-z._-]*$")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _check_version_name(version: str) -> None:
    """Refuse un nom de version qui sortirait du dossier (`../`, chemin absolu…)."""
    if not _VERSION_PATTERN.fullmatch(version):
        msg = f"Nom de version invalide : {version!r}"
        raise ValueError(msg)


def _write_atomically(path: Path, content: str) -> None:
    temporary = path.with_name(f".{path.name}.tmp")
    # newline="\n" : mêmes octets sous Windows et Linux, `sha256sum -c` fonctionne partout.
    temporary.write_text(content, encoding="utf-8", newline="\n")
    os.replace(temporary, path)


class FileModelRepository(ModelRepository):
    """Modèles versionnés dans un dossier.

    Args:
        root: Dossier racine du stockage (créé au premier enregistrement).
        keep: Nombre de versions conservées ; les plus anciennes sont supprimées après un
            enregistrement, sauf la version courante.
    """

    def __init__(self, root: Path, keep: int = 5) -> None:
        if keep < 1:
            msg = "keep doit valoir au moins 1"
            raise ValueError(msg)
        self._root = root
        self._keep = keep

    def save(self, pipeline: Any, card: ModelCard) -> None:
        """Écrit le modèle dans un dossier temporaire, le publie, puis en fait la version courante."""
        version = card.model_version
        _check_version_name(version)
        target = self._root / version
        if target.exists():
            msg = f"La version {version} existe déjà : une version enregistrée est immuable."
            raise FileExistsError(msg)

        staging = self._root / f".tmp-{version}"
        shutil.rmtree(staging, ignore_errors=True)
        staging.mkdir(parents=True)
        joblib.dump(pipeline, staging / MODEL_FILE)
        checksum = f"{_sha256(staging / MODEL_FILE)}  {MODEL_FILE}\n"
        (staging / CHECKSUM_FILE).write_text(checksum, encoding="utf-8", newline="\n")
        (staging / CARD_FILE).write_text(card.model_dump_json(indent=2) + "\n", encoding="utf-8", newline="\n")
        os.replace(staging, target)
        _write_atomically(self._root / CURRENT_FILE, version + "\n")
        logger.info("modèle enregistré", extra={"model_version": version, "path": str(target)})
        self._prune()

    def load(self, version: str | None = None) -> StoredModel:
        """Charge une version (la courante par défaut) après avoir vérifié son empreinte."""
        version = version or self.current_version()
        if version is None:
            msg = f"Aucun modèle dans {self._root}. Lancer `livraison-express train`."
            raise ModelNotFoundError(msg)
        _check_version_name(version)
        directory = self._root / version
        for name in (MODEL_FILE, CHECKSUM_FILE, CARD_FILE):
            if not (directory / name).is_file():
                msg = f"{directory / name} introuvable. Lancer `livraison-express train`."
                raise ModelNotFoundError(msg)

        expected = (directory / CHECKSUM_FILE).read_text(encoding="utf-8").split()[0]
        if _sha256(directory / MODEL_FILE) != expected:
            msg = f"{directory / MODEL_FILE} ne correspond pas à {CHECKSUM_FILE}."
            raise ModelIntegrityError(msg)

        card = ModelCard.model_validate_json((directory / CARD_FILE).read_text(encoding="utf-8"))
        if card.sklearn_version != sklearn.__version__:
            logger.warning(
                "modèle entraîné avec une autre version de scikit-learn : réentraîner si besoin",
                extra={"trained_with": card.sklearn_version, "running": sklearn.__version__},
            )
        pipeline = joblib.load(directory / MODEL_FILE)
        logger.info("modèle chargé", extra={"model_version": version})
        return StoredModel(pipeline=pipeline, card=card)

    def current_version(self) -> str | None:
        """Lit la version désignée par le fichier `CURRENT`."""
        current = self._root / CURRENT_FILE
        if not current.is_file():
            return None
        return current.read_text(encoding="utf-8").strip() or None

    def versions(self) -> list[str]:
        """Liste les versions complètes ; leur nom commence par la date, d'où l'ordre chronologique."""
        if not self._root.is_dir():
            return []
        return sorted(
            entry.name
            for entry in self._root.iterdir()
            if entry.is_dir() and not entry.name.startswith(".") and (entry / CARD_FILE).is_file()
        )

    def _prune(self) -> None:
        """Supprime les versions les plus anciennes au-delà de `keep`, jamais la courante."""
        current = self.current_version()
        for version in self.versions()[: -self._keep]:
            if version != current:
                shutil.rmtree(self._root / version)
                logger.info("ancienne version supprimée", extra={"model_version": version})
