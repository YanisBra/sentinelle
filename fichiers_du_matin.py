"""Fabrique les faux fichiers que dix marques inventées enverraient chaque nuit.

Avec panne=True, le fichier contient un vrai défaut, courant dans la vie réelle.
Le hasard part d'un nombre fixe : une marque reçoit toujours les mêmes données.
"""
import csv
import os
import random
from datetime import date, timedelta
from pathlib import Path

DOSSIER = Path(os.environ.get("DOSSIER", Path(__file__).parent / "donnees"))
AUJOURDHUI = date(2026, 12, 28)
ECHELLE = float(os.environ.get("ECHELLE", 1))  # 0.01 pour des tests rapides


def _hasard(marque):
    return random.Random(marque["id"])


def _volume(marque):
    return max(200, int(marque["volume"] * ECHELLE))


def _ecrire(nom, colonnes, lignes):
    DOSSIER.mkdir(parents=True, exist_ok=True)
    chemin = DOSSIER / nom
    # Le fichier prend son vrai nom une fois complet : personne ne peut en lire la moitié.
    brouillon = DOSSIER / f"{nom}.{os.getpid()}"
    with open(brouillon, "w", newline="", encoding="utf-8") as f:
        sortie = csv.writer(f)
        sortie.writerow(colonnes)
        sortie.writerows(lignes)
    brouillon.replace(chemin)
    return chemin


def clients(marque, panne=False):
    """Panne : la marque a renommé la colonne « email » en « adresse_email »."""
    hasard = _hasard(marque)
    lignes = (
        (i, f"client{i}@exemple.fr", "oui" if hasard.random() < 0.72 else "non")
        for i in range(1, _volume(marque) + 1)
    )
    colonne = "adresse_email" if panne else "email"
    return _ecrire(f"{marque['id']}_clients.csv", ["id", colonne, "accord_email"], lignes)


def achats(marque, panne=False):
    """Panne : la caisse a envoyé deux fois une partie des tickets."""
    hasard, volume = _hasard(marque), _volume(marque)
    lignes = [
        (f"T{i:06d}", hasard.randint(1, volume // 3), f"{hasard.uniform(2, 18):.2f}")
        for i in range(1, volume + 1)
    ]
    if panne:
        lignes += lignes[-(volume // 14):]
    return _ecrire(f"{marque['id']}_achats.csv", ["ticket", "client", "montant"], lignes)


def visites(marque, panne=False):
    """Panne : les dates passent de 2026-12-28 à 28/12/2026."""
    hasard = _hasard(marque)

    def lignes():
        for i in range(1, _volume(marque) + 1):
            jour = AUJOURDHUI - timedelta(days=hasard.randint(1, 500))
            yield i, jour.strftime("%d/%m/%Y") if panne else jour.isoformat()

    return _ecrire(f"{marque['id']}_visites.csv", ["client", "derniere_visite"], lignes())
