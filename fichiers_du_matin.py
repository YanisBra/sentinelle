"""Fabrique les faux fichiers que trois marques inventées enverraient chaque nuit.

Avec panne=True, le fichier contient un vrai défaut, courant dans la vie réelle.
Le hasard est fixé (seed) : on obtient toujours les mêmes données.
"""
import csv
import random
from datetime import date, timedelta
from pathlib import Path

DOSSIER = Path(__file__).parent / "donnees"
AUJOURDHUI = date(2026, 12, 28)


def _ecrire(nom, colonnes, lignes):
    DOSSIER.mkdir(exist_ok=True)
    chemin = DOSSIER / nom
    with open(chemin, "w", newline="", encoding="utf-8") as f:
        sortie = csv.writer(f)
        sortie.writerow(colonnes)
        sortie.writerows(lignes)
    return chemin


def clients_orane(panne):
    """Panne : la marque a renommé la colonne « email » en « adresse_email »."""
    hasard = random.Random(1)
    lignes = [
        (i, f"client{i}@exemple.fr", "oui" if hasard.random() < 0.72 else "non")
        for i in range(1, 12001)
    ]
    colonne = "adresse_email" if panne else "email"
    return _ecrire("orane_clients.csv", ["id", colonne, "accord_email"], lignes)


def achats_lunaire(panne):
    """Panne : la caisse a envoyé deux fois une partie des tickets."""
    hasard = random.Random(2)
    lignes = [
        (f"T{i:05d}", hasard.randint(1, 1500), round(hasard.uniform(2, 18), 2))
        for i in range(1, 4201)
    ]
    if panne:
        lignes += lignes[-310:]
    return _ecrire("lunaire_achats.csv", ["ticket", "client", "montant"], lignes)


def visites_boreal(panne):
    """Panne : les dates passent de 2026-12-28 à 28/12/2026."""
    hasard = random.Random(3)
    lignes = []
    for i in range(1, 6501):
        jour = AUJOURDHUI - timedelta(days=hasard.randint(1, 500))
        lignes.append((i, jour.strftime("%d/%m/%Y") if panne else jour.isoformat()))
    return _ecrire("boreal_visites.csv", ["client", "derniere_visite"], lignes)
