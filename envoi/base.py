"""Les tables de l'envoi dans PostgreSQL, et la règle d'alerte."""
import os

import psycopg2
from psycopg2.extras import execute_values

SEUIL = 0.05  # alerte si plus de 5 % des 1 000 derniers emails sont refusés


def connecter():
    connexion = psycopg2.connect(os.environ["ENTREPOT"])
    with connexion, connexion.cursor() as c:
        c.execute("SELECT pg_advisory_xact_lock(1)")  # deux programmes démarrent en même temps
        c.execute("""CREATE TABLE IF NOT EXISTS envois (
            numero SERIAL PRIMARY KEY, total INTEGER, statut TEXT)""")
        c.execute("""CREATE TABLE IF NOT EXISTS evenements (
            envoi INTEGER, client INTEGER, genre TEXT, messagerie TEXT,
            PRIMARY KEY (envoi, client, genre))""")
    return connexion


def ranger(connexion, evenements):
    """Un événement déjà connu est ignoré : le recevoir deux fois ne change rien."""
    with connexion, connexion.cursor() as c:
        execute_values(
            c,
            "INSERT INTO evenements VALUES %s ON CONFLICT DO NOTHING",
            [(e["envoi"], e["client"], e["genre"], e["messagerie"]) for e in evenements],
            page_size=1000,
        )


def lire(connexion):
    with connexion, connexion.cursor() as c:
        c.execute("SELECT numero, total, statut FROM envois ORDER BY numero DESC LIMIT 1")
        dernier = c.fetchone()
        if dernier is None:
            return {"statut": "jamais"}
        numero, total, statut = dernier
        c.execute(
            """SELECT COUNT(*) FILTER (WHERE genre = 'envoye'),
                      COUNT(*) FILTER (WHERE genre = 'refuse'),
                      COUNT(*) FILTER (WHERE genre = 'ouvert'),
                      COUNT(*) FILTER (WHERE genre = 'clic')
               FROM evenements WHERE envoi = %s""",
            (numero,),
        )
        envoyes, refuses, ouverts, clics = c.fetchone()
        c.execute(
            """WITH derniers AS (
                   SELECT genre, messagerie FROM evenements
                   WHERE envoi = %s AND genre IN ('envoye', 'refuse') ORDER BY client DESC LIMIT 1000
               )
               SELECT messagerie, COUNT(*), (SELECT COUNT(*) FROM derniers)
               FROM derniers WHERE genre = 'refuse' GROUP BY messagerie ORDER BY COUNT(*) DESC""",
            (numero,),
        )
        refus = c.fetchall()
    alerte = None
    if refus:
        nombre, lus = sum(r[1] for r in refus), refus[0][2]
        if lus >= 200 and nombre / lus > SEUIL:
            alerte = {"taux": round(100 * nombre / lus), "messagerie": refus[0][0],
                      "part": round(100 * refus[0][1] / nombre)}
    return {"numero": numero, "total": total, "statut": statut, "envoyes": envoyes,
            "refuses": refuses, "ouverts": ouverts, "clics": clics, "alerte": alerte}
