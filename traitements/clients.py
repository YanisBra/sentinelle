"""Charger les clients d'une marque, puis compter qui peut recevoir l'email."""
import csv
from pathlib import Path

LIMITE_DESABONNES = 0.01


class TropDeDesabonnes(Exception):
    pass


def lancer(fichier, base, journal, correction=None):
    base.execute("CREATE TABLE clients (id INTEGER PRIMARY KEY, email TEXT NOT NULL, accord TEXT NOT NULL)")
    base.execute("CREATE TABLE desabonnes (client INTEGER PRIMARY KEY)")

    with open(fichier, encoding="utf-8") as f:
        lecteur = csv.DictReader(f)
        journal(f"Colonnes reçues : {', '.join(lecteur.fieldnames)}")

        colonne = "email"
        if correction == "accepter_nouveau_nom_colonne" and "adresse_email" in lecteur.fieldnames:
            colonne = "adresse_email"
            journal("Correction : la colonne « adresse_email » est lue comme « email »")

        base.charger("clients", ((l["id"], l[colonne], l["accord_email"]) for l in lecteur))

    with open(str(fichier).replace("_clients.csv", "_desabonnes.csv"), encoding="utf-8") as f:
        base.charger("desabonnes", ([l["client"]] for l in csv.DictReader(f)))

    # On n'écrit qu'aux personnes qui ont donné leur accord.
    accords = compter(base, "SELECT COUNT(*) FROM clients WHERE accord = 'oui'")
    journal(f"{compter(base, 'SELECT COUNT(*) FROM clients')} clients chargés, dont {accords} avec un accord")

    # Une personne désabonnée ne reçoit rien, même si le fichier de la marque dit encore « oui ».
    a_retirer = compter(
        base,
        "SELECT COUNT(*) FROM clients JOIN desabonnes ON desabonnes.client = clients.id WHERE accord = 'oui'",
    )
    part = a_retirer / accords if accords else 0
    if part > LIMITE_DESABONNES and correction != "retirer_les_desabonnes":
        # Quelques-unes chaque nuit, c'est normal. Autant à la fois, c'est sans doute un ancien fichier.
        raise TropDeDesabonnes(
            f"{a_retirer} personnes désabonnées ont encore leur accord dans le fichier reçu, "
            f"soit {100 * part:.1f} % des accords (limite : {100 * LIMITE_DESABONNES:.0f} %)"
        )
    journal(f"{a_retirer} personnes désabonnées retirées de la liste")

    return compter(
        base,
        """SELECT COUNT(*) FROM clients
           WHERE accord = 'oui'
             AND NOT EXISTS (SELECT 1 FROM desabonnes WHERE desabonnes.client = clients.id)""",
    )


def compter(base, requete):
    return base.execute(requete).fetchone()[0]
