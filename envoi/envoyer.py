"""Joue le rôle de l'outil d'envoi d'emails. Il dépose chaque événement dans Kafka.

Il ne sait pas qui lira ces messages. Aucun vrai email n'est envoyé.
"""
import json
import threading
import time
from contextlib import closing

from kafka import KafkaProducer

from envoi.base import connecter, lire
from envoi.evenements import SUJET, imaginer

PAR_SECONDE = 3000
arret = threading.Event()  # un nouveau par envoi : arrêter l'ancien ne touche pas le suivant
verrou = threading.Lock()


def changer_statut(numero, statut):
    with closing(connecter()) as connexion, connexion, connexion.cursor() as c:
        c.execute("UPDATE envois SET statut = %s WHERE numero = %s", (statut, numero))


def envoyer(numero, total, incident, arret):
    statut, perdus = "arrete", []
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
            producteur.send(SUJET, key=str(evenement["client"]), value=evenement).add_errback(perdus.append)
            avance = debut + evenement["client"] / PAR_SECONDE - time.monotonic()
            if avance > 0.02:
                time.sleep(avance)
        else:
            statut = "fini"
        producteur.flush()
        producteur.close()
        if perdus:
            # Kafka n'a pas tout reçu : on ne dit pas que l'envoi est fini.
            print(f"{len(perdus)} événements perdus, par exemple : {perdus[0]}", flush=True)
            statut = "arrete"
    finally:
        changer_statut(numero, statut)


def commencer(total, incident):
    global arret
    with verrou, closing(connecter()) as connexion:
        if lire(connexion)["statut"] == "en_cours":
            raise ValueError("Un envoi est déjà en cours")
        with connexion, connexion.cursor() as c:
            c.execute("INSERT INTO envois (total, statut) VALUES (%s, 'en_cours') RETURNING numero", (total,))
            numero = c.fetchone()[0]
            c.execute("DELETE FROM evenements WHERE envoi <= %s", (numero - 5,))  # on garde les cinq derniers
        arret = threading.Event()
        threading.Thread(target=envoyer, args=(numero, total, incident, arret), daemon=True).start()


def oublier():
    """« Remettre au début » : l'envoi en cours s'arrête et les anciens disparaissent."""
    arret.set()
    with closing(connecter()) as connexion, connexion, connexion.cursor() as c:
        c.execute("DELETE FROM envois")
        c.execute("DELETE FROM evenements")


def reprendre_apres_redemarrage():
    """Un envoi coupé par un redémarrage n'est plus en cours."""
    with closing(connecter()) as connexion, connexion, connexion.cursor() as c:
        c.execute("UPDATE envois SET statut = 'arrete' WHERE statut = 'en_cours'")
