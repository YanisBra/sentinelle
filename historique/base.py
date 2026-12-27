"""Remplit et lit l'historique dans PostgreSQL."""
import os
import random
from contextlib import closing
from datetime import date, datetime, timedelta
from pathlib import Path

import psycopg2
from psycopg2.extras import RealDictCursor, execute_values

from catalogue import CAUSES, CORRECTIONS, TRAITEMENTS

JOURS = 30
# Certaines marques changent souvent leurs fichiers : c'est ce que l'historique doit faire ressortir.
RISQUE = {"sncf": 0.24, "danone": 0.16}


def connecter():
    return psycopg2.connect(os.environ["ENTREPOT"])


def inventer(aujourdhui):
    """Un mois d'exécutions passées, inventées, toujours les mêmes."""
    lignes = []
    for t in TRAITEMENTS:
        heures, minutes = map(int, t["heure"].split(":"))
        for recul in range(JOURS, 0, -1):
            jour = aujourdhui - timedelta(days=recul)
            hasard = random.Random(f"{t['id']} {recul}")
            fin = datetime.combine(jour, datetime.min.time()) + timedelta(
                hours=heures, minutes=minutes, seconds=hasard.randint(20, 90)
            )
            destinataires = int(t["contacts"] * 0.45 * hasard.uniform(0.97, 1.03))
            if hasard.random() < RISQUE.get(t["id"], 0.05):
                lignes.append((t["id"], fin, False, None, None, True))
                fin += timedelta(minutes=hasard.randint(15, 140))
                lignes.append((t["id"], fin, True, destinataires, t["defaut"], True))
            else:
                lignes.append((t["id"], fin, True, destinataires, None, True))
    return lignes


def preparer():
    """Crée les tables et renouvelle la partie inventée. Les vraies exécutions restent."""
    with closing(connecter()) as connexion, connexion, connexion.cursor() as c:
        c.execute((Path(__file__).parent / "schema.sql").read_text(encoding="utf-8"))
        # Une marque retirée du catalogue disparaît aussi de l'historique.
        gardees = ([t["id"] for t in TRAITEMENTS],)
        c.execute("DELETE FROM executions WHERE traitement_id <> ALL(%s)", gardees)
        c.execute("DELETE FROM traitements WHERE id <> ALL(%s)", gardees)
        c.execute("DELETE FROM marques WHERE id <> ALL(%s)", gardees)
        execute_values(c, "INSERT INTO marques VALUES %s ON CONFLICT DO NOTHING",
                       [(t["id"], t["marque"]) for t in TRAITEMENTS])
        execute_values(c, "INSERT INTO traitements VALUES %s ON CONFLICT DO NOTHING",
                       [(t["id"], t["id"], t["nom"], t["heure"]) for t in TRAITEMENTS])
        execute_values(c, "INSERT INTO causes VALUES %s ON CONFLICT DO NOTHING", list(CAUSES.items()))
        c.execute("DELETE FROM executions WHERE invente")
        execute_values(
            c,
            """INSERT INTO executions (traitement_id, fini_le, reussi, destinataires, cause_id, invente) VALUES %s""",
            inventer(date.today()),
        )


def oublier_les_essais():
    """« Remettre au début » efface les essais faits à la main, pas le mois d'historique."""
    with closing(connecter()) as connexion, connexion, connexion.cursor() as c:
        c.execute("DELETE FROM executions WHERE NOT invente")


def noter(traitement_id, resultat, correction):
    """Appelé par Airflow après chaque exécution."""
    if correction is not None and correction not in CORRECTIONS:
        raise ValueError(f"Correction inconnue : {correction}")
    with closing(connecter()) as connexion, connexion, connexion.cursor() as c:
        c.execute(
            """INSERT INTO executions (traitement_id, fini_le, reussi, destinataires, cause_id)
               VALUES (%s, LOCALTIMESTAMP, %s, %s, %s)""",
            (traitement_id, resultat["ok"], resultat["destinataires"], correction if resultat["ok"] else None),
        )


# Une panne commence au premier échec après une réussite : LAG regarde l'exécution d'avant.
# Elle finit à la réussite suivante, même s'il a fallu plusieurs essais.
PANNES = """
    WITH suites AS (
        SELECT traitement_id, id, fini_le, reussi,
               LAG(reussi) OVER (PARTITION BY traitement_id ORDER BY fini_le, id) AS avant
        FROM executions
        WHERE fini_le >= CURRENT_DATE - 30
    ),
    pannes AS (
        SELECT s.traitement_id, s.fini_le, reparation.cause_id,
               EXTRACT(EPOCH FROM reparation.fini_le - s.fini_le) / 60 AS minutes
        FROM suites s
        LEFT JOIN LATERAL (
            SELECT e.fini_le, e.cause_id FROM executions e
            WHERE e.traitement_id = s.traitement_id AND e.reussi AND (e.fini_le, e.id) > (s.fini_le, s.id)
            ORDER BY e.fini_le, e.id LIMIT 1
        ) reparation ON TRUE
        WHERE NOT s.reussi AND s.avant IS NOT FALSE
    )
"""


def lire():
    with closing(connecter()) as connexion, connexion, connexion.cursor(cursor_factory=RealDictCursor) as c:
        c.execute("""SELECT COUNT(*) AS executions, COUNT(DISTINCT traitement_id) AS traitements
                     FROM executions WHERE fini_le >= CURRENT_DATE - 30""")
        resume = dict(c.fetchone())
        c.execute(PANNES + """
            SELECT COUNT(*) AS pannes,
                   ROUND(PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY minutes))::INTEGER AS minutes
            FROM pannes""")
        resume.update(c.fetchone())
        c.execute(PANNES + """
            SELECT p.traitement_id AS id, m.nom AS marque, p.cause_id AS correction, ca.libelle AS cause,
                   COUNT(*) AS fois, ROUND(SUM(p.minutes))::INTEGER AS minutes
            FROM pannes p
            JOIN traitements t ON t.id = p.traitement_id
            JOIN marques m ON m.id = t.marque_id
            JOIN causes ca ON ca.id = p.cause_id
            GROUP BY 1, 2, 3, 4 ORDER BY fois DESC, minutes DESC""")
        recidives = [dict(l) for l in c.fetchall()]
        c.execute("""
            SELECT m.nom AS marque, (CURRENT_DATE - e.fini_le::date) AS recul, BOOL_OR(NOT e.reussi) AS panne
            FROM executions e JOIN traitements t ON t.id = e.traitement_id JOIN marques m ON m.id = t.marque_id
            WHERE e.fini_le >= CURRENT_DATE - 30
            GROUP BY m.nom, t.heure, recul ORDER BY t.heure, recul DESC""")
        jours = {}
        for l in c.fetchall():
            jours.setdefault(l["marque"], {})[l["recul"]] = l["panne"]
    return {**resume, "recidives": recidives, "jours": jours}
