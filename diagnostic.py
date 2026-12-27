"""Demande à un LLM d'expliquer une panne à partir du vrai journal d'erreur."""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from catalogue import CORRECTIONS
from temps import MAINTENANT

# Petit programme propre à chaque ordinateur, hors du dépôt : voir « Brancher un LLM » dans le README.
PROGRAMME = Path(__file__).parent / "llm.local"

CONSIGNE = """Tu aides une équipe marketing à comprendre pourquoi un traitement de données a échoué.
Écris en français simple, pour quelqu'un qui ne code pas. Pas de jargon, pas de mot anglais.
- cause : une ou deux phrases, ce qui a changé et pourquoi le traitement s'est arrêté.
- consequence : une ou deux phrases, l'effet sur la campagne.
- correction : choisis un identifiant dans la liste. Chaque correction fait exactement ce que dit son texte, rien de plus.
  Compare-la au journal, au nom et au format près. Si elle ne suffit pas à elle seule, choisis « aucune ».
- a_verifier : une phrase, ce qu'une personne doit contrôler avant de valider. Elle commence par un verbe à l'infinitif.
Appuie-toi seulement sur le journal. N'invente ni chiffre ni explication.
N'emploie ni « tu » ni « vous ». Écris les heures ainsi : 10 h, 9 h 30.
Ne calcule et n'écris aucune durée restante : la page l'affiche déjà. Si tu supposes, dis-le une seule fois."""

CHAMPS = ("cause", "consequence", "correction", "a_verifier")
FORMAT = {
    "type": "object",
    "properties": {
        "cause": {"type": "string"},
        "consequence": {"type": "string"},
        "correction": {"type": "string", "enum": list(CORRECTIONS)},
        "a_verifier": {"type": "string"},
    },
    "required": list(CHAMPS),
    "additionalProperties": False,
}


def verifier(reponse):
    """Une réponse incomplète ou une correction hors de la liste est refusée."""
    if not isinstance(reponse, dict) or any(not isinstance(reponse.get(c), str) for c in CHAMPS):
        raise ValueError("Réponse du LLM incomplète")
    if reponse["correction"] not in CORRECTIONS:
        raise ValueError(f"Correction inconnue : {reponse['correction']}")
    return {c: reponse[c] for c in CHAMPS}


def masquer(ligne):
    """Une erreur PostgreSQL peut citer la ligne d'un client : son email et son téléphone ne partent pas au LLM."""
    ligne = re.sub(r"[\w.+-]+@[\w.-]+\w", "[email]", ligne)
    return re.sub(r"(?<!\d)(?:0|(?:\+|00)33 ?)[1-9](?:[ .-]?\d{2}){4}(?!\d)", "[téléphone]", ligne)


def heure(moment):
    return f"{moment.hour} h {moment:%M}".removesuffix(" 00")


def preparer_question(traitement, journal):
    return "\n".join(
        [
            f"Traitement : {traitement['nom']} pour {traitement['marque']}",
            f"Campagne qui en dépend : « {traitement['campagne']} », {traitement['canal']}, "
            f"envoi prévu le {traitement['envoi']:%d/%m/%Y} à {heure(traitement['envoi'])}",
            f"Nous sommes le {MAINTENANT:%d/%m/%Y} à {heure(MAINTENANT)}.",
            "",
            "Journal :",
            *map(masquer, journal),
            "",
            "Corrections possibles :",
            *[f"- {cle} : {texte}" for cle, texte in CORRECTIONS.items()],
        ]
    )


def expliquer(traitement, journal):
    question = preparer_question(traitement, journal)
    demande = json.dumps({"consigne": CONSIGNE, "question": question, "format": FORMAT})
    # Windows ne sait pas lancer un fichier sans extension : là-bas, llm.local est un programme Python.
    commande = [sys.executable, str(PROGRAMME)] if os.name == "nt" else [str(PROGRAMME)]
    sortie = subprocess.run(commande, input=demande, capture_output=True, text=True, encoding="utf-8", timeout=180)
    if sortie.returncode:
        raise RuntimeError(sortie.stderr or sortie.stdout)
    return verifier(json.loads(sortie.stdout))
