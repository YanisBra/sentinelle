"""Maison Orane : charger les clients, puis compter qui peut recevoir l'email."""
import csv


def lancer(fichier, base, journal, correction=None):
    base.execute("CREATE TABLE clients (id INTEGER PRIMARY KEY, email TEXT NOT NULL, accord TEXT)")

    with open(fichier, encoding="utf-8") as f:
        lecteur = csv.DictReader(f)
        journal(f"Colonnes reçues : {', '.join(lecteur.fieldnames)}")

        colonne = "email"
        if correction == "accepter_nouveau_nom_colonne" and "adresse_email" in lecteur.fieldnames:
            colonne = "adresse_email"
            journal("Correction : la colonne « adresse_email » est lue comme « email »")

        for ligne in lecteur:
            base.execute(
                "INSERT INTO clients VALUES (?, ?, ?)",
                (ligne["id"], ligne[colonne], ligne["accord_email"]),
            )

    # On n'écrit qu'aux personnes qui ont donné leur accord.
    return base.execute("SELECT COUNT(*) FROM clients WHERE accord = 'oui'").fetchone()[0]
