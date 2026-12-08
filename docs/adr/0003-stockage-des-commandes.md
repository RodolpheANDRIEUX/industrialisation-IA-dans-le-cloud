# ADR 0003 : Les commandes derrière un dépôt abstrait

- **Statut** : acceptée
- **Date** : 2026-12-08

## Contexte

Le notebook génère des commandes synthétiques. En production, les commandes viendront de l'ERP de l'entreprise
(PostgreSQL ou MongoDB, voir le TP 4 du cours). Les données réelles sont sales : doublons, valeurs manquantes ou
hors bornes, incohérences.

## Décision

- Une interface `OrderRepository` : `save` (insertion ou remplacement par `order_id`), `get_all` (données
  **brutes**), `count`. Deux implémentations : en mémoire (données synthétiques du notebook, reproductibles) et CSV
  (export de l'ERP), choisies par `LIVRAISON_ORDER_STORE`.
- Le dépôt rend les données telles quelles ; le **nettoyage** (`clean_orders`) et la **validation**
  (`validate_orders`) appartiennent à la pipeline de données, testée à part (marqueur `etl`) et dans la CI.
- Le nettoyage écarte les lignes invalides au regard du contrat `Order` et garde la dernière version d'une commande
  en double ; la validation refuse un jeu inutilisable (colonne manquante, cible invalide, jeu vide), avec un
  message qui nomme la colonne ou la ligne fautive.
- Des **tests de contrat** communs à toutes les implémentations.

## Options écartées

- **Brancher PostgreSQL tout de suite** : pas encore de base de l'ERP pour ce projet ; une dépendance et un service
  de plus sans valeur aujourd'hui.
- **Nettoyer dans le dépôt** : chaque implémentation dupliquerait les règles, et on ne pourrait plus tester la
  pipeline de données indépendamment du stockage.

## Conséquences

- Ajouter la base de l'ERP = une classe `PostgresOrderRepository`, ajoutée aux tests de contrat, et une valeur de
  plus pour `LIVRAISON_ORDER_STORE`.
- L'écriture CSV est atomique (fichier temporaire puis renommage) : un export interrompu ne corrompt pas le
  précédent.
