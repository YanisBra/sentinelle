"""Trouver les clients d'une marque qui ne sont pas venus depuis plus de six mois."""
import csv
from datetime import datetime, timedelta

from temps import AUJOURDHUI
from traitements.contacts import charger_contacts, compter, garder_les_accords, voisin

LIMITE = AUJOURDHUI - timedelta(days=183)


def lire_date(texte, correction):
    if correction == "lire_dates_jour_mois_annee" and "/" in texte:
        return datetime.strptime(texte, "%d/%m/%Y").date()
    return datetime.strptime(texte, "%Y-%m-%d").date()


def lancer(marque, fichier, base, journal, correction=None):
    base.execute("CREATE TABLE visites (client INTEGER PRIMARY KEY, derniere_visite DATE NOT NULL)")
    if correction == "lire_dates_jour_mois_annee":
        journal("Correction : les dates écrites jour/mois/année sont acceptées")

    with open(fichier, encoding="utf-8") as f:
        base.charger(
            "visites",
            ((l["client"], lire_date(l["derniere_visite"], correction).isoformat()) for l in csv.DictReader(f)),
        )
    journal(f"{compter(base, 'SELECT COUNT(*) FROM visites')} dernières visites chargées")

    charger_contacts(marque, voisin(fichier, marque, "contacts"), base, journal, correction)
    return garder_les_accords(
        marque, base, journal, correction,
        "SELECT client FROM visites WHERE derniere_visite < ?", (LIMITE.isoformat(),),
    )
