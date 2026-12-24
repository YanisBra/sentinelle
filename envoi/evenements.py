"""Imagine l'envoi d'une campagne, message par message."""
import random

SUJET = "evenements"  # un « topic » Kafka : une file de messages qui porte un nom
MESSAGERIES = {"Postalia": 0.5, "Courrielo": 0.3, "Boréamail": 0.2}


def imaginer(numero, total, incident):
    """Donne les événements un par un. Incident : après un cinquième des emails, Courrielo refuse tout."""
    hasard = random.Random(f"{numero}")
    noms, parts = list(MESSAGERIES), list(MESSAGERIES.values())
    for ordre in range(1, total + 1):
        messagerie = hasard.choices(noms, parts)[0]
        refuse = hasard.random() < 0.01 or (incident and ordre > total / 5 and messagerie == "Courrielo")
        base = {"envoi": numero, "client": ordre, "messagerie": messagerie}
        evenement = {**base, "genre": "refuse" if refuse else "envoye"}
        yield evenement
        if hasard.random() < 0.02:
            yield evenement  # dans la vraie vie, un même message peut arriver deux fois
        # Taux plausibles pour des clients réguliers : 24 % d'ouvertures, dont un sur dix clique.
        if not refuse and hasard.random() < 0.24:
            yield {**base, "genre": "ouvert"}
            if hasard.random() < 0.1:
                yield {**base, "genre": "clic"}
