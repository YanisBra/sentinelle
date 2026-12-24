"""Vélo Boréal : trouver les clients qui ne sont pas venus depuis plus de six mois."""
import csv
from datetime import date, datetime

LIMITE = date(2026, 6, 28)


def lire_date(texte, correction):
    if correction == "lire_dates_jour_mois_annee" and "/" in texte:
        return datetime.strptime(texte, "%d/%m/%Y").date()
    return datetime.strptime(texte, "%Y-%m-%d").date()


def lancer(fichier, base, journal, correction=None):
    base.execute("CREATE TABLE visites (client INTEGER PRIMARY KEY, derniere_visite TEXT)")
    if correction == "lire_dates_jour_mois_annee":
        journal("Correction : les dates écrites jour/mois/année sont acceptées")

    with open(fichier, encoding="utf-8") as f:
        for ligne in csv.DictReader(f):
            jour = lire_date(ligne["derniere_visite"], correction)
            base.execute("INSERT INTO visites VALUES (?, ?)", (ligne["client"], jour.isoformat()))

    return base.execute(
        "SELECT COUNT(*) FROM visites WHERE derniere_visite < ?", (LIMITE.isoformat(),)
    ).fetchone()[0]
