# ADR 0005 : Chaîne CI/CD sur GitHub Actions

- **Statut** : acceptée
- **Date** : 2026-12-08

## Contexte

Chaque changement doit être vérifié avant d'entrer sur `develop` ou `main`, puis livré sans geste manuel risqué.
La chaîne reprend celle d'un projet personnel (ai-hub), éprouvée en production, adaptée à un dépôt public en
GitFlow. Le schéma complet est dans [ci-cd.md](../ci-cd.md).

## Décision

**Intégration continue**, sur chaque PR vers `develop` ou `main` :
- « Règles de la PR », workflow à part, rejoué quand le titre ou la cible change : titre, flux GitFlow, et pour une
  release, version, `uv.lock`, tag et CHANGELOG ;
- « CI » : lint des workflows, scripts, Dockerfiles et compose ; revue des dépendances ; qualité Python (ruff,
  mypy strict, **tests ETL à part**, couverture ≥ 90 %) ; image (build, Trivy bloquant, test de fumée durci) ;
  réconciliateur (build, Trivy, test d'intégration) ; synthèse `ci-ok`, seul contrôle à exiger avec les règles ;
- CodeQL (Python et workflows), aussi à chaque fusion et chaque semaine.

**Livraison continue**, sur chaque fusion :
- `develop` → image `sha-<commit>` pour le **staging**, sans approbation ;
- `main` → image `X.Y.Z` pour la **production**, après **approbation manuelle** (environnement GitHub
  `production`), puis image du réconciliateur, tag et GitHub Release.

Chaque image : buildx avec cache GitHub, **SBOM** et **provenance** attachés, scan Trivy de l'image publiée,
**signature cosign sans clé** (OIDC) seulement si le scan passe, par empreinte, puis vérification avec l'identité
exigée par le serveur.

Principes transverses : actions et images d'outils **épinglées par empreinte** ; permissions minimales, par job ;
aucun secret durable ; pas de test refait après la fusion (la PR a tout vérifié, les branches sont protégées) ;
concurrence : une nouvelle poussée annule la CI en cours, jamais une livraison.

## Options écartées

- **Une seule chaîne de jobs séquentiels** : plus lente ; les jobs indépendants tournent en parallèle (dépôt public :
  minutes gratuites).
- **Signature avec une clé** (comme ai-hub, dépôt privé) : une clé à protéger et à faire tourner. Le dépôt étant
  public, la signature sans clé est plus simple et plus forte : le certificat dit quel workflow, sur quelle branche,
  a signé, et l'entrée publique du journal de transparence ne révèle rien qui ne soit déjà public.
- **Promouvoir l'image du staging en production** au lieu de reconstruire : le commit de `main` diffère de celui de
  `develop` (fusion) ; on reconstruit depuis `main`, avec les mêmes versions verrouillées (`uv.lock`, images de base
  par empreinte) et le même cache.
- **Pousser vers le serveur depuis GitHub (SSH)** : voir l'ADR 0006.

## Conséquences

- Une PR verte garantit que l'image démarre, sert des prédictions et se déploie (test d'intégration du
  réconciliateur), pas seulement que les tests unitaires passent.
- Les actions épinglées ne se mettent pas à jour seules : Dependabot les propose chaque semaine. Les images d'outils
  citées dans les workflows (Trivy, Hadolint…) se mettent à jour à la main.
- Une faille sans correctif dans l'image de base est listée sans bloquer ; une faille corrigeable bloque, sauf
  exception datée dans `.github/trivy/`, qui expire d'elle-même.
