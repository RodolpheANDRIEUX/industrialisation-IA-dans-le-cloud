# Journal des modifications

Toutes les modifications notables de ce projet sont décrites ici.
Format : [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/) ; versions : [SemVer](https://semver.org/lang/fr/).
Chaque release (PR `release/X.Y.Z` vers `main`) transforme la section « Non publié » en section datée ; ses notes
deviennent celles de la GitHub Release (voir [CONTRIBUTING.md](CONTRIBUTING.md)).

## [Unreleased]

### Ajouté

- Application issue du notebook `project_test_v1_final_final2.ipynb` : contrat `Order` unique (API, batch,
  entraînement), pipeline de données (extraction, nettoyage, validation), entraînement avec contrôle qualité
  (ROC AUC), modèles versionnés et vérifiés par empreinte, retour arrière du modèle par configuration.
- API FastAPI : `/health`, `/health/ready`, `/v1/model`, `/v1/predict` ; clé d'API (empreintes SHA-256, rotation),
  identifiant de requête, journaux JSON sans donnée de commande, documentation masquée en production.
- Ligne de commande `livraison-express` : `train`, `predict`, `predict-batch`, `serve`, `models`, `generate-data`,
  `api-key`, `openapi`. Suivi MLflow facultatif.
- Image Docker multi-étapes, distroless, non-root, sans shell ; compose local et compose de déploiement.
- CI (règles de PR, lint, types, tests ETL, couverture, scans, test de fumée de l'image, test d'intégration GitOps),
  CodeQL, Dependabot ; livraison continue vers le staging (develop) et la production (main, avec approbation),
  images signées sans clé (cosign) et déployées par un réconciliateur GitOps.
- Documentation : architecture, ADR, CI/CD, exploitation, contribution, sécurité.

[Unreleased]: https://github.com/RodolpheANDRIEUX/industrialisation-IA-dans-le-cloud/commits/develop
