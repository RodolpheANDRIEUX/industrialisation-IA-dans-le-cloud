"""Point d'entrée `python -m livraison_express`, équivalent de la commande `livraison-express`."""

import sys

from livraison_express.cli import main

if __name__ == "__main__":
    sys.exit(main())
