<!-- Titre au format Conventional Commits : type(portée): description. Flux : feature/* → develop,
     release/X.Y.Z et hotfix/* → main (voir CONTRIBUTING.md). -->

## Quoi et pourquoi

<!-- Le changement en une ou deux phrases, et sa raison. Lien vers l'issue ou l'ADR s'il y en a. -->

## Vérifications

- [ ] La CI est verte (`ci-ok`, `Règles de la PR`)
- [ ] Tests ajoutés ou mis à jour si le code change
- [ ] `CHANGELOG.md` : entrée sous `[Unreleased]` si le changement est visible (API, modèle, déploiement)
- [ ] Contrat `docs/openapi.json` régénéré si l'API change
- [ ] Documentation et ADR à jour si une décision structurante a été prise
- [ ] Aucun secret ni donnée personnelle (commandes réelles, clés)

## Release (PR vers main uniquement)

- [ ] Version montée dans `pyproject.toml` (SemVer) et `uv lock` relancé
- [ ] Section `## [X.Y.Z] - AAAA-MM-JJ` dans `CHANGELOG.md`
