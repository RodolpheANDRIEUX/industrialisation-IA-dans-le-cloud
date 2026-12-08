# ADR 0002 : Modèles versionnés sur disque, entraînés par un job séparé

- **Statut** : acceptée
- **Date** : 2026-12-08

## Contexte

L'API ne doit jamais réentraîner le modèle à son démarrage : l'entraînement est long, consomme des ressources que
le service ne doit pas partager, et un service doit démarrer en quelques secondes. Il faut donc sauvegarder le
modèle entraîné, le recharger, savoir lequel est servi, et pouvoir revenir au précédent.

Notre TP1 écrivait un seul fichier `.joblib` dans l'image ; la correction le cherchait dans MLflow. Le premier
mélange le cycle de vie du code et celui du modèle (réentraîner = reconstruire l'image) ; le second impose un
serveur MLflow en production.

## Décision

- L'entraînement est un **job** (`livraison-express train`), lancé à la demande, par un ordonnanceur, ou au premier
  déploiement (`--if-missing`). L'API ne fait que charger.
- Le modèle n'est **pas dans l'image** : il vit dans un dossier, un volume Docker en production, écrit par le job et
  monté **en lecture seule** dans l'API.
- Une **version immuable par entraînement** (`AAAAMMJJ-HHMMSS-xxxxxx`), dans son dossier : la pipeline
  (`model.joblib`), son empreinte SHA-256 et sa **fiche** (`model_card.json` : métriques, données, versions des
  bibliothèques, run MLflow). Un fichier `CURRENT` désigne la version servie.
- Écritures **atomiques** (dossier temporaire puis renommage) : un entraînement interrompu ne laisse jamais de
  version à moitié écrite. Les `LIVRAISON_MODELS_TO_KEEP` dernières versions sont gardées.
- Un **contrôle qualité** : en dessous de `LIVRAISON_MIN_ROC_AUC`, le modèle est suivi mais pas enregistré.
- Le chargement vérifie l'empreinte ; un modèle altéré est refusé et l'API se déclare non prête.
- Retour arrière : `LIVRAISON_MODEL_VERSION=<version>`, sans reconstruire ni redéployer l'image.
- **MLflow** reste l'outil de suivi des expériences en développement (extra facultatif `tracking`) : il n'est pas
  dans l'image de production.

## Options écartées

- **Modèle dans l'image** : chaque réentraînement imposerait un build et une release ; impossible de séparer le
  retour arrière du code et celui du modèle.
- **Registre MLflow en production** : un service de plus à exploiter et sécuriser pour un seul modèle ; l'abstraction
  `ModelRepository` permet de l'ajouter plus tard sans toucher au reste.
- **Stockage objet (S3)** : pas de cloud dans ce déploiement (ADR 0006) ; même remarque.

## Conséquences

- L'image est la même quel que soit le modèle ; un réentraînement ne passe pas par la CI/CD du code.
- Un fichier joblib est un pickle : le charger peut exécuter du code. L'empreinte détecte une corruption, pas un
  attaquant qui peut écrire dans le volume : d'où le volume en lecture seule pour l'API, et l'écriture réservée au
  job.
- Un modèle entraîné avec une autre version de scikit-learn est signalé dans les journaux au chargement :
  réentraîner après une montée de version de scikit-learn.
