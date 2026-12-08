# ADR 0006 : Plateforme et stratégie de déploiement : serveur sur site, GitOps en mode pull

- **Statut** : acceptée
- **Date** : 2026-12-08

## Contexte

Il faut une plateforme pour faire tourner deux environnements (staging et production) de l'API et de ses jobs, et
une façon automatique, sûre et réversible d'y déployer chaque version. Un serveur personnel (homelab) est disponible
et exploite déjà un autre projet (ai-hub) avec le même procédé.

## Décision

**Plateforme** : le serveur sur site, sous Docker Compose. Une instance par environnement, isolée (projet compose,
volume de modèles et port distincts), sur la même machine.

**Stratégie** : **GitOps en mode pull**. L'état désiré est décrit dans le dépôt
([deploy/compose.yml](../../deploy/compose.yml)) ; sur le serveur, un **réconciliateur** par environnement
([deploy/gitops](../../deploy/gitops/README.md)) suit sa branche (`develop` pour le staging, `main` pour la
production) et, à chaque nouveau commit :
1. calcule l'image attendue : `sha-<commit>` en staging, la version de `pyproject.toml` en production ;
2. attend qu'elle soit publiée, et vérifie sa **signature** : émise par le workflow de livraison, sur cette branche ;
3. applique le compose : le job d'entraînement si aucun modèle n'existe, puis l'API, et attend que tout soit sain
   (`docker compose up --wait`, healthcheck de disponibilité) ;
4. sinon, **revient seul** au dernier commit déployé ;
5. publie l'issue : statut sur le commit GitHub, journal, notification.

Mise en production : remplacement de l'instance (recréation des conteneurs, quelques secondes d'indisponibilité),
validée en amont par le staging et l'approbation manuelle, et réversible automatiquement.

## Options écartées

- **Déploiement poussé par GitHub (SSH depuis Actions)** : GitHub détiendrait une clé du serveur, et le serveur
  devrait être joignable depuis Internet. En pull, rien n'entre dans le réseau privé.
- **Cloud managé** (Cloud Run, Azure Container Apps, Kubernetes managé) : adapté à une montée en charge, mais coûteux
  et surdimensionné pour ce volume ; le compose et l'image restent portables vers ces plateformes.
- **Kubernetes et Argo CD / Flux** : le GitOps de référence, mais un cluster à exploiter pour deux conteneurs.
- **Outils existants pour Compose** (Doco-CD, Watchtower) : pas de retour arrière sur échec de santé, ni de
  vérification de signature liée à la branche, ni de statut sur le commit.
- **Déploiement bleu-vert ou canari** : zéro interruption, mais un reverse proxy à piloter ; disproportionné pour
  une API interne, au regard d'un retour arrière automatique.

## Conséquences

- Le dépôt est la source de vérité : l'historique git est l'historique des déploiements, et un retour arrière se
  fait par un commit (`git revert`).
- Le réconciliateur a accès au socket Docker, donc l'équivalent des droits root sur le serveur : c'est le prix de
  tout outil de déploiement ; il tourne avec un utilisateur non-root, en lecture seule, sans capacités.
- Il ne se met pas à jour lui-même : sa version est fixée à la main sur le serveur, ce qui évite qu'une erreur dans
  le réconciliateur ne casse son propre déploiement.
- Coût marginal : l'électricité d'un serveur déjà allumé ; GitHub Actions et GHCR sont gratuits pour un dépôt public.
- Une seule machine : pas de haute disponibilité. Acceptable pour ce service ; l'image et le compose se déploient
  tels quels sur une autre plateforme si le besoin change.
