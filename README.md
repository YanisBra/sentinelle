# Sentinelle

Chaque nuit, des programmes préparent les listes de destinataires des campagnes marketing. Quand l'un d'eux s'arrête, Sentinelle dit en français simple ce qui s'est passé, quelle campagne est menacée et quoi faire. Une personne valide, et le traitement repart.

Les marques, les clients et l'historique sont inventés. Aucun vrai message n'est envoyé.

## Deux versions, le même code

| | Version en ligne | Version complète, sur le Mac |
| --- | --- | --- |
| Données | dix marques, un million de clients | les mêmes |
| Traitements | déjà joués, résultats enregistrés | lancés par Airflow |
| Base | SQLite, en mémoire | PostgreSQL |
| Explication | enregistrée | demandée au LLM à chaque panne |
| « Valider la correction » | affiche le résultat enregistré | relance vraiment le traitement |
| Suivi de l'envoi | absent | en direct, avec Kafka |
| Historique des pannes | absent | 30 jours, lus dans PostgreSQL |
| Fiabilité de l'IA | mesure enregistrée | la même |

## Ce qui se passe

1. `fichiers_du_matin.py` fabrique les fichiers reçus, avec ou sans défaut.
2. `airflow/dags/campagnes.py` crée un traitement Airflow (DAG) par marque, en deux étapes : recevoir le fichier, préparer les destinataires.
3. `traitements/` contient trois traitements, partagés par les dix marques : la liste des clients, les points de fidélité, les clients à relancer. Chacun charge ses fichiers dans la base et compte les destinataires en SQL.
4. `moteur.py` garde le journal, même si le traitement plante.
5. `diagnostic.py` donne ce journal au LLM, qui explique et choisit une correction dans la liste de `catalogue.py`.
6. `serveur.py` relie la page à Airflow, à Kafka et au LLM.

## Les données

Chaque marque envoie ses contacts : email, téléphone, segment (nouveau, régulier, fidèle, inactif) et un accord par canal (email, SMS, notification). Selon la campagne s'y ajoutent les tickets de caisse des 30 derniers jours ou la date de la dernière visite.

Un destinataire remplit trois conditions : la campagne le vise, il a donné son accord pour ce canal, et il ne s'est pas désabonné.

## Ne jamais écrire à une personne désabonnée

Les désabonnements arrivent par l'outil d'envoi, dans un fichier à part. Avant chaque envoi, `traitements/contacts.py` les compare en SQL au fichier de la marque.

- Quelques désabonnés ont encore leur accord dans le fichier : ils sont écartés, et leur nombre est écrit dans le journal.
- Ils dépassent 1 % des accords : la marque a sans doute renvoyé un ancien fichier. Tout s'arrête, et une personne décide.

## Suivre l'envoi avec Kafka

Une fois la liste prête, la campagne part et chaque email produit un événement : accepté, refusé, ouvert ou cliqué. Le temps est accéléré : 3 000 emails par seconde, et les ouvertures arrivent tout de suite.

1. `envoi/envoyer.py` joue l'outil d'envoi et dépose chaque événement dans Kafka.
2. `envoi/suivre.py` lit Kafka en continu et range les événements dans PostgreSQL.
3. `envoi/base.py` calcule l'alerte en SQL : plus de 5 % de refus sur les 1 000 derniers emails.

Kafka sépare celui qui envoie de celui qui suit. Si le suivi s'arrête, l'envoi continue, les messages attendent, et le suivi reprend là où il en était. Un événement reçu deux fois est ignoré grâce à la clé primaire.

Pour le voir, lance un envoi puis, pendant qu'il tourne :

```bash
docker compose kill suivi
```

```bash
docker compose up -d suivi
```

## Un mois d'historique

`historique/` garde chaque exécution, réussie ou non, dans quatre tables : les marques, les traitements, les causes et les exécutions. Une requête SQL retrouve pour chaque panne la prochaine réussite, donc le temps de réparation, et fait ressortir les marques chez qui la même panne revient.

Les 30 jours sont inventés au démarrage. Les essais s'y ajoutent, et « Remettre au début » les efface.

## La fiabilité de l'IA

`fiabilite/cas.py` abîme des fichiers de 38 façons. Pour chacune, la bonne réponse est fixée avant, puis vérifiée en essayant vraiment toutes les corrections dans PostgreSQL. `fiabilite/mesurer.py` interroge ensuite le LLM trois fois par panne.

| | Bonnes réponses |
| --- | --- |
| Première mesure, 30 pannes | 78 sur 90 |
| Après avoir précisé les consignes, les mêmes 30 pannes | 90 sur 90 |
| 8 pannes nouvelles, ajoutées après ce changement | 24 sur 24 |

À la première mesure, le LLM proposait parfois la correction la plus proche, même si elle ne suffisait pas : lire « 09/25/2026 » comme jour/mois/année, par exemple. Le traitement se serait arrêté une deuxième fois, sans envoyer de liste fausse.

Ces pannes ont été imaginées pour ce projet. Un score parfait ici ne garantit rien sur une panne d'un autre genre.

```bash
python3 -m fiabilite.mesurer
```

## Les règles

- Le LLM n'écrit pas de code et ne relance rien : une personne valide.
- Le LLM ne reçoit que le journal, jamais les fichiers. Les emails et les téléphones cités dans une erreur sont masqués avant.
- L'urgence est une règle, pas un avis du LLM : moins de 4 heures avant l'envoi.
- Tout le chargement tient dans une transaction. Si le traitement plante, PostgreSQL garde les dernières bonnes données. Relancer ne crée pas de doublon.

## Les limites

- Quatre corrections prévues. Pour le reste, le LLM répond « aucune » et une personne cherche.
- Un fichier coupé pile entre deux lignes passe inaperçu : il faudrait comparer son volume à celui de la veille.
- L'heure affichée est fixe : lundi 28 décembre, 8 h 30.
- Airflow tourne en mode « standalone », sans mot de passe, prévu pour essayer et non pour une vraie production. Il n'est ouvert que sur ce Mac.

## Lancer la version complète

Il faut Docker Desktop et un LLM.

```bash
./demarrer.sh
```

La page est sur http://localhost:4174 et Airflow sur http://localhost:8088. Pour arrêter : Ctrl+C, puis :

```bash
./arreter.sh
```

## Brancher un LLM

Le projet ne dépend d'aucun fournisseur. Il appelle un programme `llm.local`, à créer à la racine et à rendre exécutable. Ce programme reçoit sur l'entrée standard un JSON avec `consigne`, `question` et `format` (un schéma JSON), et répond par un JSON qui respecte ce schéma. Il reste hors du dépôt, avec sa clé éventuelle.

Sans lui, tout marche sauf l'explication : la page affiche le journal brut.

## Version en ligne et tests

`preparer_demo.py` joue tous les cas sans Airflow et écrit la version en ligne, `page/index.html`.

```bash
python3 preparer_demo.py
```

```bash
python3 -m unittest
```

Python 3.9 suffit. L'option `--llm` redemande les explications enregistrées.
