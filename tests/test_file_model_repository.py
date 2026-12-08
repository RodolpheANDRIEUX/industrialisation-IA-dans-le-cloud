import logging
import re
from pathlib import Path

import pytest

from livraison_express.domain.errors import ModelIntegrityError, ModelNotFoundError
from livraison_express.infrastructure.file_model_repository import (
    CARD_FILE,
    CHECKSUM_FILE,
    CURRENT_FILE,
    MODEL_FILE,
    FileModelRepository,
)
from tests.conftest import make_card

A, B, C = "20260101-000000-aaaaaa", "20260102-000000-bbbbbb", "20260103-000000-cccccc"


@pytest.fixture
def repository(tmp_path: Path) -> FileModelRepository:
    return FileModelRepository(tmp_path / "models")


def test_a_saved_model_is_loaded_with_its_card(repository: FileModelRepository) -> None:
    repository.save({"weights": [1, 2]}, make_card(A))

    model = repository.load()

    assert model.pipeline == {"weights": [1, 2]}
    assert model.card.model_version == A


def test_the_last_saved_model_becomes_current(repository: FileModelRepository) -> None:
    repository.save("old", make_card(A))
    repository.save("new", make_card(B))

    assert repository.current_version() == B
    assert repository.versions() == [A, B]
    assert repository.load().pipeline == "new"


def test_an_older_version_can_still_be_loaded_for_a_rollback(repository: FileModelRepository) -> None:
    repository.save("old", make_card(A))
    repository.save("new", make_card(B))

    assert repository.load(A).pipeline == "old"


def test_a_saved_version_is_immutable(repository: FileModelRepository) -> None:
    repository.save("first", make_card(A))
    with pytest.raises(FileExistsError):
        repository.save("second", make_card(A))
    assert repository.load(A).pipeline == "first"


def test_an_empty_repository_has_no_model(repository: FileModelRepository) -> None:
    assert repository.current_version() is None
    assert repository.versions() == []
    with pytest.raises(ModelNotFoundError, match="livraison-express train"):
        repository.load()


def test_an_unknown_version_is_reported(repository: FileModelRepository) -> None:
    repository.save("model", make_card(A))
    with pytest.raises(ModelNotFoundError):
        repository.load(B)


@pytest.mark.parametrize("name", [MODEL_FILE, CHECKSUM_FILE, CARD_FILE])
def test_a_missing_file_is_reported(repository: FileModelRepository, tmp_path: Path, name: str) -> None:
    repository.save("model", make_card(A))
    (tmp_path / "models" / A / name).unlink()
    with pytest.raises(ModelNotFoundError):
        repository.load()


def test_a_modified_model_is_refused(repository: FileModelRepository, tmp_path: Path) -> None:
    repository.save("model", make_card(A))
    with (tmp_path / "models" / A / MODEL_FILE).open("ab") as file:
        file.write(b"altered")
    with pytest.raises(ModelIntegrityError):
        repository.load()


def test_the_checksum_file_works_with_sha256sum(repository: FileModelRepository, tmp_path: Path) -> None:
    repository.save("model", make_card(A))
    raw = (tmp_path / "models" / A / CHECKSUM_FILE).read_bytes()
    assert re.fullmatch(rb"[0-9a-f]{64}  model\.joblib\n", raw)


def test_old_versions_are_pruned_but_never_the_current_one(tmp_path: Path) -> None:
    repository = FileModelRepository(tmp_path / "models", keep=2)
    for version in (A, B, C):
        repository.save(version, make_card(version))

    assert repository.versions() == [B, C]
    assert repository.current_version() == C


def test_the_current_version_is_kept_even_when_it_is_the_oldest(tmp_path: Path) -> None:
    repository = FileModelRepository(tmp_path / "models", keep=1)
    repository.save("a", make_card(A))
    (tmp_path / "models" / CURRENT_FILE).write_text(A)
    # Cas limite : retour arrière manuel vers la plus ancienne version.
    repository._prune()

    assert repository.versions() == [A]


@pytest.mark.parametrize("version", ["../evil", "/abs", "", "a b"])
def test_a_version_name_cannot_escape_the_directory(repository: FileModelRepository, version: str) -> None:
    with pytest.raises((ValueError, ModelNotFoundError)):
        repository.load(version or "..")


def test_keep_must_be_positive(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="keep"):
        FileModelRepository(tmp_path, keep=0)


def test_a_different_scikit_learn_version_is_reported(
    repository: FileModelRepository, caplog: pytest.LogCaptureFixture
) -> None:
    repository.save("model", make_card(A, sklearn_version="0.1"))
    with caplog.at_level(logging.WARNING):
        repository.load()
    assert "scikit-learn" in caplog.text
