"""Charger les clients d'une marque, puis compter ceux que vise la campagne."""
from traitements.contacts import charger_contacts, garder_les_accords


def lancer(marque, fichier, base, journal, correction=None):
    charger_contacts(marque, fichier, base, journal, correction)
    segments = marque["segments"]
    return garder_les_accords(
        marque, base, journal, correction,
        f"SELECT client FROM contacts WHERE segment IN ({', '.join('?' * len(segments))})", segments,
    )
