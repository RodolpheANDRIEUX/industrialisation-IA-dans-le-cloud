# Sécurité

## Signaler une vulnérabilité

Ne jamais ouvrir d'issue publique pour une faille. Utiliser le signalement privé de GitHub :
[Security → Report a vulnerability](https://github.com/RodolpheANDRIEUX/industrialisation-IA-dans-le-cloud/security/advisories/new).

Indiquer la version concernée (`/health` ou tag), le composant, et un moyen de reproduire. Réponse sous 7 jours ;
correctif publié par un hotfix (voir [CONTRIBUTING.md](CONTRIBUTING.md)), puis avis de sécurité.

## Versions prises en charge

Seule la dernière version publiée (dernière GitHub Release) reçoit des correctifs de sécurité.

## Mesures en place

Le détail et les raisons sont dans l'[ADR 0007](docs/adr/0007-securite.md). En résumé :

| Domaine | Mesure |
|---|---|
| Accès à l'API | Clé d'API dans l'en-tête `X-API-Key`, obligatoire en staging et en production : l'API refuse de démarrer sans clé. Seules des empreintes SHA-256 sont configurées, comparées en temps constant ; plusieurs clés à la fois pour la rotation |
| Ports | L'API n'écoute sur le serveur que sur `127.0.0.1` ; l'exposition (TLS, reverse proxy) est explicite. Le serveur n'ouvre aucun port à GitHub : le déploiement est tiré (GitOps) |
| Secrets | Aucun dans le code, l'image ou le dépôt : variables d'environnement, fichier de l'instance sur le serveur (droits 600). La CI n'a aucun secret durable : jeton GitHub éphémère et identité OIDC pour signer |
| Conteneurs | Image distroless sans shell ni gestionnaire de paquets, utilisateur non-root (65532), système de fichiers en lecture seule, aucune capacité Linux, `no-new-privileges`, mémoire et processus limités ; modèle monté en lecture seule |
| Chaîne d'approvisionnement | Dépendances verrouillées (`uv.lock`), images de base et actions épinglées par empreinte, Dependabot avec délai de 7 jours, revue des dépendances de chaque PR, SBOM et provenance attachés aux images |
| Analyses | CodeQL (Python et workflows), ruff avec les règles de sécurité (bandit), Trivy bloquant sur les failles HIGH et CRITICAL corrigeables, exceptions datées dans `.github/trivy/` |
| Intégrité | Images signées sans clé (cosign) par le workflow de livraison ; le serveur refuse toute image non signée ou signée depuis une autre branche. Modèles vérifiés par empreinte SHA-256 avant chargement |
| Données personnelles | Les journaux ne contiennent jamais le contenu d'une commande : seulement l'identifiant de requête, la décision et la probabilité (RGPD, minimisation) |
