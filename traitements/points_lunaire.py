"""Café Lunaire : charger les tickets de caisse, puis calculer les points de fidélité."""
import csv


def lancer(fichier, base, journal, correction=None):
    # Un ticket ne peut exister qu'une fois : c'est la clé primaire qui l'interdit.
    base.execute("CREATE TABLE achats (ticket TEXT PRIMARY KEY, client INTEGER, montant NUMERIC(8, 2))")

    ajout = "INSERT INTO achats VALUES (?, ?, ?)"
    if correction == "ignorer_tickets_deja_charges":
        ajout += " ON CONFLICT (ticket) DO NOTHING"
        journal("Correction : un ticket déjà chargé est ignoré")

    with open(fichier, encoding="utf-8") as f:
        lignes = list(csv.DictReader(f))
    differents = len({ligne["ticket"] for ligne in lignes})
    journal(f"{len(lignes)} lignes dans le fichier reçu, dont {len(lignes) - differents} tickets écrits deux fois dans ce même fichier")

    for ligne in lignes:
        try:
            base.execute(ajout, (ligne["ticket"], ligne["client"], ligne["montant"]))
        except Exception:
            journal(f"Arrêt sur le ticket {ligne['ticket']}")
            raise

    charges = base.execute("SELECT COUNT(*) FROM achats").fetchone()[0]
    journal(f"{charges} tickets différents en base")

    # 1 euro = 1 point. Le café est offert à partir de 30 points.
    return base.execute(
        """SELECT COUNT(*) FROM (
               SELECT client FROM achats GROUP BY client HAVING SUM(montant) >= 30
           ) AS clients_a_30_points"""
    ).fetchone()[0]
