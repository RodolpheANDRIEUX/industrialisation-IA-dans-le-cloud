"""Le contrat OpenAPI publié dans `docs/openapi.json` doit décrire l'API telle qu'elle est."""

import json
from pathlib import Path

from livraison_express.api.app import create_app
from livraison_express.settings import Settings

PUBLISHED = Path(__file__).parent.parent / "docs" / "openapi.json"


def test_the_published_openapi_contract_is_up_to_date() -> None:
    current = create_app(Settings(_env_file=None, docs_enabled=True)).openapi()

    assert json.loads(PUBLISHED.read_text(encoding="utf-8")) == current, (
        "docs/openapi.json n'est plus à jour : lancer `uv run livraison-express openapi --output docs/openapi.json`"
    )
