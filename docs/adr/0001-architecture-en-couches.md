# ADR 0001 : Architecture en couches

- **Statut** : acceptée
- **Date** : 2026-12-08

## Contexte

Le notebook mélange génération des données, nettoyage, entraînement, évaluation et prédiction. Pour en faire une
application, il faut pouvoir : servir des prédictions sans réentraîner ; changer de stockage (fichiers aujourd'hui,
base de l'ERP ou registre de modèles demain) sans toucher au métier ; tester chaque partie seule ; faire tourner le
même code en dev, test, staging et production avec des implémentations différentes.

Deux bases existaient : notre TP1 (un paquet `src/` structuré) et la correction proposée par le cours (ports et
adaptateurs, une interface `OrderStore`). Nous reprenons le meilleur des deux, sans le surdimensionner.

## Décision

Une architecture inspirée de l'hexagonale, en cinq couches (détail dans [architecture.md](../architecture.md)) :

- `domain/` : le métier pur, en Pydantic : `Order` (contrat unique d'une commande), `Prediction`, `ModelCard`,
  erreurs attendues ;
- `abstractions/` : trois interfaces (classes abstraites, nommage du cours) : `OrderRepository`,
  `ModelRepository`, `ExperimentTracker` ;
- `infrastructure/` : leurs implémentations (mémoire, CSV, fichiers versionnés, MLflow, suivi nul) ;
- `data/` et `ml/` : la pipeline de données et les cas d'usage (`ModelTrainer`, `Predictor`), qui ne connaissent
  que les abstractions ;
- `bootstrap.py` : la **racine de composition**, seul endroit qui choisit les implémentations, d'après la
  configuration. Pas de singleton ni d'état global : chaque appel construit ses objets, chaque test les siens.

Les points d'entrée (`api/`, `cli.py`) ne font que traduire HTTP ou la ligne de commande vers ces cas d'usage.

## Options écartées

- **Garder un script unique** : impossible de servir sans réentraîner, ni de tester une partie isolément.
- **Hexagonale complète** (un port par dépendance, y compris scikit-learn et pandas) : de l'indirection sans gain
  pour un modèle tabulaire unique ; on n'abstrait que ce qui change vraiment selon l'environnement (stockages, suivi).
- **Injection de dépendances par conteneur (framework)** : une fonction `build_*` par objet suffit et reste lisible.

## Conséquences

- Ajouter PostgreSQL ou un registre de modèles = une classe dans `infrastructure/` et une branche dans
  `bootstrap.py` ; les tests de contrat garantissent qu'elle se comporte comme les autres (principe de Liskov).
- Les tests unitaires utilisent les implémentations en mémoire : rapides, sans réseau ni disque partagé.
- Un niveau d'indirection de plus à comprendre pour un nouveau venu : documenté dans `bootstrap.py` et
  `architecture.md`.
