"""Ligne de commande `livraison-express` : les jobs et le service.

| Commande         | Rôle                                                                  |
|------------------|-----------------------------------------------------------------------|
| `train`          | Job d'entraînement : extrait, nettoie, entraîne, contrôle, enregistre |
| `predict-batch`  | Job batch : prédit toutes les commandes d'un CSV                      |
| `predict`        | Prédit une commande lue dans un fichier JSON, sans serveur            |
| `serve`          | Démarre l'API HTTP                                                    |
| `models`         | Liste les versions de modèle disponibles                              |
| `generate-data`  | Exporte des commandes synthétiques en CSV                             |
| `api-key`        | Crée une clé d'API et son empreinte                                   |
| `openapi`        | Écrit le contrat OpenAPI de l'API                                     |

Code de sortie : 0 en cas de succès, 1 pour une erreur attendue (donnée invalide, modèle absent,
configuration incorrecte), affichée en une ligne. Un job qui échoue ne renvoie jamais 0.
"""

import argparse
import json
import logging
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

import pandas as pd
from pydantic import ValidationError

from livraison_express import __version__
from livraison_express.api.security import generate_api_key, hash_api_key
from livraison_express.bootstrap import (
    build_model_repository,
    build_order_repository,
    build_trainer,
    load_predictor,
)
from livraison_express.data.synthetic import generate_orders
from livraison_express.domain.errors import LivraisonExpressError
from livraison_express.domain.order import Order
from livraison_express.log_config import configure_logging
from livraison_express.settings import Settings

logger = logging.getLogger(__name__)

Command = Callable[[argparse.Namespace, Settings], None]


def _train(args: argparse.Namespace, settings: Settings) -> None:
    if args.if_missing:
        current = build_model_repository(settings).current_version()
        if current is not None:
            logger.info("un modèle existe déjà : pas d'entraînement", extra={"model_version": current})
            return
    raw_orders = build_order_repository(settings).get_all()
    card = build_trainer(settings).train(raw_orders)
    print(card.model_dump_json(indent=2))


def _predict(args: argparse.Namespace, settings: Settings) -> None:
    source: Path = args.file
    text = sys.stdin.read() if str(source) == "-" else source.read_text(encoding="utf-8")
    order = Order.model_validate_json(text)
    prediction = load_predictor(settings).predict(order)
    print(prediction.model_dump_json(indent=2))


def _predict_batch(args: argparse.Namespace, settings: Settings) -> None:
    predictor = load_predictor(settings)
    result = predictor.predict_batch(pd.read_csv(args.input))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    result.to_csv(args.output, index=False)
    logger.info(
        "prédictions batch écrites",
        extra={
            "rows": len(result),
            "eligible": int(result["express_eligible"].sum()),
            "output": str(args.output),
            "model_version": predictor.model_version,
        },
    )


def _serve(_: argparse.Namespace, settings: Settings) -> None:
    import uvicorn  # noqa: PLC0415 - inutile aux autres commandes

    from livraison_express.api.app import create_app  # noqa: PLC0415

    # log_config=None : les journaux d'uvicorn passent par le format JSON de l'application.
    # access_log=False : l'application journalise elle-même chaque requête, avec son identifiant.
    uvicorn.run(
        create_app(settings),
        host=settings.host,
        port=settings.port,
        log_config=None,
        access_log=False,
        server_header=False,
    )


def _models(_: argparse.Namespace, settings: Settings) -> None:
    repository = build_model_repository(settings)
    current = repository.current_version()
    for version in repository.versions():
        print(f"{version}{'  (courante)' if version == current else ''}")


def _generate_data(args: argparse.Namespace, settings: Settings) -> None:
    orders = generate_orders(n_rows=args.rows, random_state=settings.random_state)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    orders.to_csv(args.output, index=False)
    logger.info("commandes générées", extra={"rows": len(orders), "output": str(args.output)})


def _api_key(_: argparse.Namespace, __: Settings) -> None:
    key = generate_api_key()
    print(f"Clé (à remettre au client, une seule fois) : {key}")
    print(f"Empreinte (à mettre dans LIVRAISON_API_KEY_HASHES) : {hash_api_key(key)}")


def _openapi(args: argparse.Namespace, settings: Settings) -> None:
    from livraison_express.api.app import create_app  # noqa: PLC0415

    app = create_app(settings.model_copy(update={"docs_enabled": True}))
    spec = json.dumps(app.openapi(), indent=2, ensure_ascii=False) + "\n"
    if args.output is None:
        print(spec, end="")
    else:
        args.output.write_text(spec, encoding="utf-8", newline="\n")


def build_parser() -> argparse.ArgumentParser:
    """Construit l'analyseur des arguments, une sous-commande par usage."""
    parser = argparse.ArgumentParser(
        prog="livraison-express",
        description="Éligibilité des commandes à la livraison express.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)

    train = commands.add_parser("train", help="entraîner le modèle et l'enregistrer")
    train.add_argument(
        "--if-missing",
        action="store_true",
        help="ne rien faire si un modèle existe déjà (premier déploiement)",
    )
    train.set_defaults(run=_train)

    predict = commands.add_parser("predict", help="prédire une commande (fichier JSON, - = stdin)")
    predict.add_argument("--file", type=Path, required=True)
    predict.set_defaults(run=_predict)

    batch = commands.add_parser("predict-batch", help="prédire toutes les commandes d'un CSV")
    batch.add_argument("--input", type=Path, required=True, help="CSV avec les variables")
    batch.add_argument("--output", type=Path, required=True, help="CSV à écrire")
    batch.set_defaults(run=_predict_batch)

    commands.add_parser("serve", help="démarrer l'API HTTP").set_defaults(run=_serve)
    commands.add_parser("models", help="lister les versions de modèle").set_defaults(run=_models)

    data = commands.add_parser("generate-data", help="exporter des commandes synthétiques en CSV")
    data.add_argument("--rows", type=int, default=6000)
    data.add_argument("--output", type=Path, required=True)
    data.set_defaults(run=_generate_data)

    commands.add_parser("api-key", help="créer une clé d'API").set_defaults(run=_api_key)

    openapi = commands.add_parser("openapi", help="écrire le contrat OpenAPI de l'API")
    openapi.add_argument("--output", type=Path, help="fichier à écrire (par défaut : stdout)")
    openapi.set_defaults(run=_openapi)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Exécute une commande et rend son code de sortie (0 succès, 1 échec attendu)."""
    args = build_parser().parse_args(argv)
    try:
        settings = Settings()
    except ValidationError as error:
        print(f"Configuration invalide :\n{error}", file=sys.stderr)
        return 1
    configure_logging(settings.log_level)
    run: Command = args.run
    try:
        run(args, settings)
    except (LivraisonExpressError, ValidationError, FileNotFoundError) as error:
        # Erreur attendue : une ligne lisible, pas de trace d'appels.
        logger.error("%s", error)
        return 1
    return 0
