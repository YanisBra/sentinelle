"""Les trois traitements, la campagne qui dépend de chacun, et les corrections autorisées."""
from datetime import datetime

import fichiers_du_matin as fichiers
from traitements import clients_orane, points_lunaire, relance_boreal

MAINTENANT = datetime(2026, 12, 28, 8, 30)

TRAITEMENTS = [
    {
        "id": "orane",
        "nom": "Import des clients",
        "marque": "Maison Orane",
        "heure": "06:10",
        "fichier": fichiers.clients_orane,
        "lancer": clients_orane.lancer,
        "campagne": "Vente privée d'hiver",
        "canal": "email",
        "envoi": datetime(2026, 12, 28, 10, 0),
    },
    {
        "id": "lunaire",
        "nom": "Calcul des points de fidélité",
        "marque": "Café Lunaire",
        "heure": "06:40",
        "fichier": fichiers.achats_lunaire,
        "lancer": points_lunaire.lancer,
        "campagne": "Un café offert",
        "canal": "SMS",
        "envoi": datetime(2026, 12, 29, 9, 0),
    },
    {
        "id": "boreal",
        "nom": "Clients à relancer",
        "marque": "Vélo Boréal",
        "heure": "07:05",
        "fichier": fichiers.visites_boreal,
        "lancer": relance_boreal.lancer,
        "campagne": "Révision d'hiver",
        "canal": "email",
        "envoi": datetime(2026, 12, 31, 11, 0),
    },
]

# Le LLM ne peut proposer qu'une correction de cette liste, écrite et testée à l'avance.
CORRECTIONS = {
    "accepter_nouveau_nom_colonne": "Accepter le nouveau nom de la colonne des emails, puis relancer",
    "ignorer_tickets_deja_charges": "Ignorer les tickets déjà chargés, puis relancer",
    "lire_dates_jour_mois_annee": "Accepter les dates écrites jour/mois/année, puis relancer",
    "aucune": "Aucune correction prévue : prévenir un data engineer",
}


def urgent(traitement):
    """Règle simple, sans LLM : urgent si la campagne part dans moins de 4 heures."""
    return (traitement["envoi"] - MAINTENANT).total_seconds() < 4 * 3600
