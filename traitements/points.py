"""Charger les tickets de caisse d'une marque, puis compter les clients qui ont assez de points."""
import csv

from traitements.contacts import charger_contacts, compter, garder_les_accords, voisin


def lancer(marque, fichier, base, journal, correction=None):
    # Un ticket ne peut exister qu'une fois : c'est la clé primaire qui l'interdit.
    base.execute(
        "CREATE TABLE achats (ticket TEXT PRIMARY KEY, jour DATE NOT NULL, client INTEGER NOT NULL, montant NUMERIC(8, 2) NOT NULL)"
    )
    with open(fichier, encoding="utf-8") as f:
        lignes = [(l["ticket"], l["jour"], l["client"], l["montant"]) for l in csv.DictReader(f)]

    differentes = list(dict.fromkeys(lignes))
    copies = len(lignes) - len(differentes)
    conflits = len(differentes) - len({ligne[0] for ligne in differentes})
    journal(f"{len(lignes)} lignes reçues, dont {copies} copies exactes d'un ticket déjà présent dans le fichier")
    if conflits:
        journal(f"{conflits} numéros de ticket servent à des achats différents")

    if correction == "garder_un_seul_exemplaire":
        # Seules les copies exactes partent. Deux achats différents sous le même numéro restent refusés.
        lignes = differentes
        journal("Correction : une copie exacte n'est comptée qu'une fois")
    base.charger("achats", lignes)
    journal(f"{compter(base, 'SELECT COUNT(*) FROM achats')} tickets en base")

    charger_contacts(marque, voisin(fichier, marque, "contacts"), base, journal, correction)
    # 1 euro dépensé = 1 point.
    return garder_les_accords(
        marque, base, journal, correction,
        "SELECT client FROM achats GROUP BY client HAVING ROUND(SUM(montant), 2) >= ?", (marque["points"],),
    )
