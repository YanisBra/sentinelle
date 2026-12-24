"""Les dix marques inventées, leurs campagnes, et les corrections autorisées."""
from datetime import datetime
from functools import partial

import fichiers_du_matin as fichiers
from traitements import clients, points, relance

MAINTENANT = datetime(2026, 12, 28, 8, 30)

# Trois sortes de traitements, réutilisées par toutes les marques.
SORTES = {
    "clients": ("Import des clients", fichiers.contacts, clients.lancer),
    "points": ("Calcul des points de fidélité", fichiers.achats, points.lancer),
    "relance": ("Clients à relancer", fichiers.visites, relance.lancer),
}

ACTIFS = ("nouveau", "regulier", "fidele")

# identifiant, marque, sorte, contacts, heure, campagne, canal, jour et heure d'envoi, réglages de la campagne
MARQUES = [
    ("verdane", "Verdane Jardins", "clients", 120_000, "05:20", "Préparer le printemps", "email", (29, 14),
     {"segments": ACTIFS}),
    ("salvine", "Maison Salvine", "points", 150_000, "05:35", "Points doublés", "SMS", (28, 18),
     {"tickets": 140_000, "panier": (12, 34, 95), "points": 60}),
    ("ondelia", "Ondélia Voyages", "relance", 75_000, "05:50", "Partir en février", "email", (31, 9), {}),
    ("orane", "Maison Orane", "clients", 240_000, "06:10", "Vente privée d'hiver", "email", (28, 10),
     {"segments": ("regulier", "fidele")}),
    ("tillac", "Librairie Tillac", "points", 40_000, "06:20", "Un livre offert", "email", (29, 11),
     {"tickets": 60_000, "panier": (7, 19, 60), "points": 50}),
    ("cimora", "Cimora Sport", "clients", 160_000, "06:30", "Tout pour la neige", "email", (28, 12),
     {"segments": ACTIFS}),
    ("lunaire", "Café Lunaire", "points", 60_000, "06:40", "Un café offert", "push", (29, 9),
     {"tickets": 180_000, "panier": (2, 6, 18), "points": 30}),
    ("pivoline", "Pivoline Déco", "relance", 45_000, "06:50", "Votre salon vous attend", "email", (31, 10), {}),
    ("bleuet", "Le Kiosque Bleuet", "clients", 95_000, "06:55", "Vos lectures reprennent", "email", (29, 10),
     {"segments": ("inactif",)}),
    ("boreal", "Vélo Boréal", "relance", 38_000, "07:05", "Révision d'hiver", "SMS", (31, 11), {}),
]

EN_PANNE_AU_DEPART = ("orane", "cimora", "lunaire")

# Le défaut que contient le fichier abîmé de chaque marque, désigné par la correction qui le répare.
DEFAUTS = {
    "clients": "accepter_nouveau_nom_colonne",
    "points": "garder_un_seul_exemplaire",
    "relance": "lire_dates_jour_mois_annee",
}
DEFAUTS_PARTICULIERS = {"cimora": "retirer_les_desabonnes"}


def _traitement(identifiant, marque, sorte, contacts, heure, campagne, canal, envoi, reglages):
    nom, fabriquer, lancer = SORTES[sorte]
    infos = {
        "id": identifiant,
        "marque": marque,
        "sorte": sorte,
        "nom": nom,
        "contacts": contacts,
        "heure": heure,
        "campagne": campagne,
        "canal": canal,
        "envoi": datetime(2026, 12, *envoi),
        "depart": "panne" if identifiant in EN_PANNE_AU_DEPART else "normal",
        "defaut": DEFAUTS_PARTICULIERS.get(identifiant, DEFAUTS[sorte]),
        **reglages,
    }
    infos["fichier"] = partial(fabriquer, infos)
    infos["lancer"] = partial(lancer, infos)
    return infos


TRAITEMENTS = [_traitement(*m) for m in MARQUES]

# Le LLM ne peut proposer qu'une correction de cette liste, écrite et testée à l'avance.
CORRECTIONS = {
    "accepter_nouveau_nom_colonne": "Lire la colonne « adresse_email » comme la colonne « email », puis relancer",
    "garder_un_seul_exemplaire": "Compter une seule fois les tickets copiés à l'identique, puis relancer",
    "lire_dates_jour_mois_annee": "Accepter les dates écrites jour/mois/année, comme 27/12/2026, puis relancer",
    "retirer_les_desabonnes": "Retirer de la liste toutes les personnes désabonnées, puis relancer",
    "aucune": "Aucune correction prévue : prévenir un data engineer",
}

# Les mêmes, dites comme des causes, pour l'historique.
CAUSES = {
    "accepter_nouveau_nom_colonne": "Colonne renommée",
    "garder_un_seul_exemplaire": "Tickets en double",
    "lire_dates_jour_mois_annee": "Format de date changé",
    "retirer_les_desabonnes": "Ancien fichier renvoyé",
}


def urgent(traitement):
    """Règle simple, sans LLM : urgent si la campagne part dans moins de 4 heures."""
    return (traitement["envoi"] - MAINTENANT).total_seconds() < 4 * 3600
