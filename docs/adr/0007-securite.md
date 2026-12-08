# ADR 0007 : Sécurité

- **Statut** : acceptée
- **Date** : 2026-12-08

## Contexte

L'API expose un modèle et reçoit des données de commandes ; le dépôt est public ; le serveur héberge d'autres
services. Il faut protéger l'accès, les secrets, l'exécution et la chaîne de production des images.

## Décision

**Accès à l'API**
- Clé d'API dans l'en-tête `X-API-Key`. On ne configure que des **empreintes SHA-256** : une fuite de la
  configuration ne révèle aucune clé. Comparaison en temps constant ; plusieurs empreintes à la fois pour la rotation.
- En staging et en production, l'API **refuse de démarrer** sans clé : jamais d'accès ouvert par oubli. Les jobs, qui
  n'exposent rien, n'en ont pas besoin.
- `/health` et `/health/ready` restent publics (orchestrateur, supervision) et ne révèlent ni donnée ni modèle.
- Documentation interactive masquée en production. Réponses d'erreur sans trace d'appels ; en-tête `Server` retiré.

**Secrets et configuration**
- Aucun secret dans le code, l'image ou le dépôt : variables d'environnement ; sur le serveur, un fichier par
  instance hors du dépôt (droits 600). `.env` et `*.env` sont ignorés par git ; `.env.example` documente tout.
- En CI : aucun secret durable. `GITHUB_TOKEN` éphémère, aux permissions minimales par job ; signature par l'identité
  OIDC du workflow. Secret scanning et push protection activés sur le dépôt.

**Ports et réseau**
- L'image n'expose que le port 8000 ; sur le serveur, l'API n'écoute que sur `127.0.0.1` (port propre à chaque
  instance) ; l'exposition et le TLS passent par le reverse proxy. Le déploiement est tiré : aucun port ouvert
  pour GitHub.

**Conteneurs**
- Image distroless : ni shell, ni gestionnaire de paquets, ni compilateur ; utilisateur non-root numérique (65532).
- À l'exécution : système de fichiers en lecture seule, `/tmp` en mémoire, aucune capacité Linux,
  `no-new-privileges`, mémoire et nombre de processus limités ; modèles montés en lecture seule dans l'API.
- Le moteur Docker peut lui-même tourner en mode **rootless** sur le serveur ; nos conteneurs n'exigent aucun
  privilège et le permettent.

**Chaîne d'approvisionnement**
- Dépendances verrouillées (`uv.lock`, vérifié par `uv sync --locked`) ; images de base et actions épinglées par
  empreinte ; Dependabot avec un délai de 7 jours ; revue des dépendances de chaque PR.
- Scans : CodeQL, ruff (règles bandit), Trivy bloquant sur les failles HIGH et CRITICAL corrigeables ; exceptions
  justifiées et datées dans `.github/trivy/`.
- Images avec SBOM et provenance ; signées sans clé ; le serveur n'exécute que des images signées par le workflow de
  livraison, sur la branche de son environnement.
- Modèles vérifiés par empreinte avant chargement (ADR 0002).

**Données personnelles (RGPD)** : minimisation dans les journaux (aucun contenu de commande), pas de stockage des
commandes reçues par l'API, conservation limitée des modèles (voir [architecture.md](../architecture.md)).

## Options écartées

- **OAuth2 / JWT** : pertinent avec des utilisateurs et des rôles ; pour des clients machine en petit nombre, une clé
  par client est plus simple à émettre, faire tourner et révoquer.
- **Clés en clair dans la configuration** : une fuite de `instance.env` ou d'un journal exposerait les clés.
- **Image `python:slim`** : un shell et apt dans l'image ; utile pour déboguer, mais autant d'outils pour un
  attaquant. On débogue avec `docker run --rm` de la même image et les journaux JSON.

## Conséquences

- Pas de `docker exec` possible dans les conteneurs : les diagnostics passent par les journaux et `/health*`.
- Émettre une clé demande un redémarrage de l'API (configuration lue au démarrage) : acceptable au rythme prévu.
