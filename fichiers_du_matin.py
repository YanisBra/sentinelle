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

PRENOMS = "camille lea manon chloe ines sarah julie emma lucas hugo karim thomas nicolas mehdi antoine paul".split()
NOMS = "martin bernard petit durand leroy moreau simon laurent garcia roux fournier girard benali nguyen faure blanc".split()

# Part des clients dans chaque segment, puis part de ceux qui ont donné leur accord, par canal.
SEGMENTS = {"nouveau": 0.12, "regulier": 0.38, "fidele": 0.22, "inactif": 0.28}
ACCORDS = {
    "nouveau": {"email": 0.70, "sms": 0.42, "push": 0.34},
    "regulier": {"email": 0.68, "sms": 0.40, "push": 0.27},
    "fidele": {"email": 0.81, "sms": 0.56, "push": 0.41},
    "inactif": {"email": 0.52, "sms": 0.27, "push": 0.09},
}
CANAUX = ("email", "sms", "push")


def _hasard(marque, sujet):
    return random.Random(f"{marque['id']} {sujet}")


def _nombre(volume):
    return max(200, int(volume * ECHELLE))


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


def contacts(marque, panne=False):
    """Les clients de la marque, avec un accord par canal. Deux pannes possibles, selon la marque :

    - la colonne « email » a été renommée en « adresse_email » ;
    - la marque a renvoyé un ancien fichier, où les désabonnés ont encore leur accord.
    """
    defaut = marque["defaut"] if panne else None
    hasard = _hasard(marque, "contacts")
    segments = hasard.choices(list(SEGMENTS), list(SEGMENTS.values()), k=_nombre(marque["contacts"]))
    lignes, desabonnes = [], []
    for client, segment in enumerate(segments, 1):
        accords = []
        for canal in CANAUX:
            accord = hasard.random() < ACCORDS[segment][canal]
            if accord and hasard.random() < 0.06:
                desabonnes.append((client, canal))
                # Un matin normal, la marque a déjà noté presque tous ces désabonnements.
                deja_note = hasard.random() < 0.95
                accord = defaut == "retirer_les_desabonnes" or not deja_note
            accords.append("oui" if accord else "non")
        email = f"{hasard.choice(PRENOMS)}.{hasard.choice(NOMS)}{client}@exemple.fr"
        # 06 39 98 : numéros réservés à la fiction, ils n'appartiennent à personne.
        lignes.append((client, email, f"063998{hasard.randrange(10_000):04d}", segment, *accords))

    # Les désabonnements arrivent par l'outil d'envoi, dans un fichier à part.
    _ecrire(f"{marque['id']}_desabonnes.csv", ["client", "canal"], desabonnes)
    colonne = "adresse_email" if defaut == "accepter_nouveau_nom_colonne" else "email"
    return _ecrire(
        f"{marque['id']}_contacts.csv",
        ["client", colonne, "telephone", "segment", "accord_email", "accord_sms", "accord_push"],
        lignes,
    )


def achats(marque, panne=False):
    """Les tickets de caisse des 30 derniers jours. Panne : la caisse a envoyé deux fois une partie des tickets."""
    contacts(marque)
    hasard, nombre = _hasard(marque, "achats"), _nombre(marque["tickets"])
    jours = [AUJOURDHUI - timedelta(days=recul) for recul in range(30, 0, -1)]
    # Plus de monde le samedi, peu le dimanche, magasins fermés à Noël.
    affluence = [0 if (j.month, j.day) == (12, 25) else {5: 1.8, 6: 0.4}.get(j.weekday(), 1) for j in jours]
    petit, moyen, grand = marque["panier"]
    lignes = [
        (
            f"T{i:06d}",
            jour.isoformat(),
            hasard.randint(1, _nombre(marque["contacts"])),
            f"{hasard.triangular(petit, grand, moyen):.2f}",
        )
        for i, jour in enumerate(sorted(hasard.choices(jours, affluence, k=nombre)), 1)
    ]
    if panne:
        lignes += lignes[-(nombre // 14):]
    return _ecrire(f"{marque['id']}_achats.csv", ["ticket", "jour", "client", "montant"], lignes)


def visites(marque, panne=False):
    """La dernière visite de chaque client. Panne : les dates passent de 2026-12-27 à 27/12/2026."""
    contacts(marque)
    hasard = _hasard(marque, "visites")

    def lignes():
        for client in range(1, _nombre(marque["contacts"]) + 1):
            # Beaucoup de visites récentes, de moins en moins en remontant le temps, sur trois ans au plus.
            recul = 1 + min(1094, int(hasard.expovariate(1 / 240)))
            jour = AUJOURDHUI - timedelta(days=recul)
            yield client, jour.strftime("%d/%m/%Y") if panne else jour.isoformat()

    return _ecrire(f"{marque['id']}_visites.csv", ["client", "derniere_visite"], lignes())
