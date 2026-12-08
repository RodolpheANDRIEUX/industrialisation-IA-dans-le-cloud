# Décisions d'architecture (ADR)

Chaque décision structurante est consignée ici, avec son contexte, les options écartées et ses conséquences. Une ADR
acceptée ne se modifie plus : une nouvelle décision la remplace (statut « remplacée par … »).

| # | Décision | Statut |
|---|---|---|
| [0001](0001-architecture-en-couches.md) | Architecture en couches : domaine, abstractions, implémentations, racine de composition | Acceptée |
| [0002](0002-stockage-des-modeles.md) | Modèles versionnés sur disque, entraînement par un job séparé de l'API | Acceptée |
| [0003](0003-stockage-des-commandes.md) | Commandes derrière un dépôt abstrait : mémoire et CSV aujourd'hui, base de l'ERP demain | Acceptée |
| [0004](0004-organisation-du-depot-gitflow.md) | Organisation du dépôt : GitFlow allégé, Conventional Commits, SemVer | Acceptée |
| [0005](0005-chaine-ci-cd.md) | Chaîne CI/CD sur GitHub Actions : contrôles des PR, images signées, livraison par environnement | Acceptée |
| [0006](0006-deploiement-gitops.md) | Plateforme et stratégie de déploiement : serveur sur site, GitOps en mode pull | Acceptée |
| [0007](0007-securite.md) | Sécurité : clés d'API, secrets, conteneurs durcis, chaîne d'approvisionnement | Acceptée |
| [0008](0008-outillage-python.md) | Outillage Python : uv, ruff, mypy strict, pytest avec seuil de couverture | Acceptée |

Modèle d'une nouvelle ADR : copier la dernière, garder les sections Contexte, Décision, Options écartées,
Conséquences.
