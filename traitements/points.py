"""Charger les tickets de caisse d'une marque, puis calculer les points de fidélité."""
import csv


def lancer(fichier, base, journal, correction=None):
    # Un ticket ne peut exister qu'une fois : c'est la clé primaire qui l'interdit.
    base.execute("CREATE TABLE achats (ticket TEXT PRIMARY KEY, client INTEGER, montant NUMERIC(8, 2))")

    with open(fichier, encoding="utf-8") as f:
        lignes = [(l["ticket"], l["client"], l["montant"]) for l in csv.DictReader(f)]
    repetes = len(lignes) - len({ticket for ticket, _, _ in lignes})
    journal(f"{len(lignes)} lignes dans le fichier reçu, dont {repetes} tickets écrits deux fois dans ce même fichier")

    ignorer = correction == "garder_un_seul_exemplaire"
    if ignorer:
        journal("Correction : un ticket répété n'est compté qu'une fois")
    base.charger("achats", lignes, ignorer_doublons=ignorer)

    charges = base.execute("SELECT COUNT(*) FROM achats").fetchone()[0]
    journal(f"{charges} tickets différents en base")

    # 1 euro = 1 point. La récompense arrive à 30 points.
    return base.execute(
        """SELECT COUNT(*) FROM (
               SELECT client FROM achats GROUP BY client HAVING ROUND(SUM(montant), 2) >= 30
           ) AS clients_a_30_points"""
    ).fetchone()[0]
