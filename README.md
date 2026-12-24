# Sentinelle

Chaque nuit, des programmes préparent les listes de destinataires des campagnes marketing. Quand l'un d'eux s'arrête, cette démo dit en français simple ce qui s'est passé, quelle campagne est menacée et quoi faire.

Données fictives, marques inventées. Les explications de la page viennent d'un LLM, à partir des vrais journaux d'erreur, et sont enregistrées sans retouche.

## Deux versions, le même code

| | Version en ligne | Version complète, sur le Mac |
| --- | --- | --- |
| Traitements | déjà joués, résultats enregistrés | lancés par Airflow |
| Base | SQLite, en mémoire | PostgreSQL |
| Explication | enregistrée | demandée au LLM à chaque panne |
| Données | dix marques, 1,2 million de lignes | les mêmes |
| Suivi de l'envoi | absent | en direct, avec Kafka |
| Historique des pannes | absent | 30 jours, lus dans PostgreSQL |
| « Valider la correction » | affiche le résultat enregistré | relance vraiment le traitement |

## Ce qui se passe

1. `fichiers_du_matin.py` fabrique le fichier reçu, avec ou sans défaut.
2. `airflow/dags/campagnes.py` crée un traitement Airflow (DAG) par marque, en deux étapes : recevoir le fichier, préparer les destinataires.
3. `traitements/` contient trois traitements, partagés par les dix marques : les clients, les points de fidélité, les relances. Chacun charge le fichier dans la base et compte les destinataires en SQL.
4. `moteur.py` garde le journal, même si le traitement plante.
5. `diagnostic.py` donne ce journal au LLM, qui explique et choisit une correction dans la liste de `catalogue.py`.
6. `serveur.py` relie la page à Airflow, à Kafka et au LLM.

## Suivre l'envoi avec Kafka

Une fois la liste prête, la campagne part et chaque email produit un événement : accepté, refusé ou ouvert.

1. `envoi/envoyer.py` joue l'outil d'envoi et dépose chaque événement dans Kafka. Aucun vrai email ne part.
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

## Ne jamais écrire à une personne désabonnée

Les désabonnements arrivent par l'outil d'envoi, dans un fichier à part. Avant chaque envoi, `traitements/clients.py` les compare en SQL au fichier de la marque.

- Quelques désabonnés ont encore leur accord dans le fichier : ils sont retirés, et leur nombre est écrit dans le journal.
- Ils dépassent 1 % des accords : la marque a sans doute renvoyé un ancien fichier. Tout s'arrête, et une personne décide.

## Un mois d'historique

`historique/` garde chaque exécution, réussie ou non, dans quatre tables : les marques, les traitements, les causes et les exécutions. Une requête SQL retrouve pour chaque panne la prochaine réussite, donc le temps de réparation, et fait ressortir les marques chez qui la même panne revient.

Les 30 premiers jours sont inventés au démarrage. Les essais faits ensuite s'y ajoutent.

## La version en ligne

`preparer_demo.py` joue tous les cas sans Airflow et écrit la version en ligne, `page/index.html`.

## Les règles

- Le LLM n'écrit pas de code et ne relance rien : une personne valide.
- L'urgence est une règle, pas un avis du LLM : moins de 4 heures avant l'envoi.
- Tout le chargement tient dans une transaction. Si le traitement plante, PostgreSQL garde les dernières bonnes données. Relancer ne crée pas de doublon.

## Les limites

- Quatre pannes connues, chacune avec sa correction prévue.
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

```bash
python3 preparer_demo.py
```

```bash
python3 -m unittest
```

Python 3.9 suffit. L'option `--llm` redemande les explications enregistrées.
