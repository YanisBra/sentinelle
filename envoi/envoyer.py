"""Joue le rôle de l'outil d'envoi d'emails. Il dépose chaque événement dans Kafka.

Il ne sait pas qui lira ces messages. Aucun vrai email n'est envoyé.
"""
import json
import threading
import time

from kafka import KafkaProducer

from envoi.base import connecter, lire
from envoi.evenements import SUJET, imaginer

PAR_SECONDE = 3000
arret = threading.Event()
verrou = threading.Lock()


def changer_statut(numero, statut):
    connexion = connecter()
    with connexion, connexion.cursor() as c:
        c.execute("UPDATE envois SET statut = %s WHERE numero = %s", (statut, numero))
    connexion.close()


def envoyer(numero, total, incident):
    statut = "arrete"
    try:
        producteur = KafkaProducer(
            bootstrap_servers="kafka:9092", acks="all", linger_ms=20,
            key_serializer=str.encode, value_serializer=lambda v: json.dumps(v).encode(),
        )
        debut = time.monotonic()
        for evenement in imaginer(numero, total, incident):
            if arret.is_set():
                break
            # La clé est le client : ses événements restent dans l'ordre.
            producteur.send(SUJET, key=str(evenement["client"]), value=evenement)
            avance = debut + evenement["client"] / PAR_SECONDE - time.monotonic()
            if avance > 0.02:
                time.sleep(avance)
        else:
            statut = "fini"
        producteur.flush()
        producteur.close()
    finally:
        changer_statut(numero, statut)


def commencer(total, incident):
    with verrou:
        connexion = connecter()
        try:
            if lire(connexion)["statut"] == "en_cours":
                raise ValueError("Un envoi est déjà en cours")
            with connexion, connexion.cursor() as c:
                c.execute("INSERT INTO envois (total, statut) VALUES (%s, 'en_cours') RETURNING numero", (total,))
                numero = c.fetchone()[0]
                c.execute("DELETE FROM evenements WHERE envoi <= %s", (numero - 5,))  # on garde les cinq derniers
        finally:
            connexion.close()
        arret.clear()
        threading.Thread(target=envoyer, args=(numero, total, incident), daemon=True).start()


def oublier():
    """« Remettre au début » : l'envoi en cours s'arrête et les anciens disparaissent."""
    arret.set()
    connexion = connecter()
    with connexion, connexion.cursor() as c:
        c.execute("DELETE FROM envois")
        c.execute("DELETE FROM evenements")
    connexion.close()


def reprendre_apres_redemarrage():
    """Un envoi coupé par un redémarrage n'est plus en cours."""
    connexion = connecter()
    with connexion, connexion.cursor() as c:
        c.execute("UPDATE envois SET statut = 'arrete' WHERE statut = 'en_cours'")
    connexion.close()
