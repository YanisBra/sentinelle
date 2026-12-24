"""Joue le rôle de l'outil d'envoi d'emails. Il dépose chaque événement dans Kafka.

Il ne sait pas qui lira ces messages. Aucun vrai email n'est envoyé.
"""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from kafka import KafkaProducer

from envoi.base import connecter, lire
from envoi.evenements import SUJET, imaginer

PAR_SECONDE = 250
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
            bootstrap_servers="kafka:9092", acks="all",
            key_serializer=str.encode, value_serializer=lambda v: json.dumps(v).encode(),
        )
        debut = time.monotonic()
        for evenement in imaginer(numero, total, incident):
            if arret.is_set():
                break
            # La clé est le client : ses événements restent dans l'ordre.
            producteur.send(SUJET, key=str(evenement["client"]), value=evenement)
            time.sleep(max(0, debut + evenement["client"] / PAR_SECONDE - time.monotonic()))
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
        finally:
            connexion.close()
        arret.clear()
        threading.Thread(target=envoyer, args=(numero, total, incident), daemon=True).start()


class Portier(BaseHTTPRequestHandler):
    def repondre(self, code, corps):
        donnees = json.dumps(corps).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(donnees)))
        self.end_headers()
        self.wfile.write(donnees)

    def do_GET(self):
        connexion = connecter()
        try:
            self.repondre(200, lire(connexion))
        finally:
            connexion.close()

    def do_POST(self):
        if self.headers.get("Content-Type") != "application/json":
            return self.repondre(403, {})
        demande = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        try:
            if self.path == "/commencer":
                commencer(int(demande["total"]), bool(demande["incident"]))
            elif self.path == "/arreter":
                arret.set()
            self.repondre(200, {"ok": True})
        except ValueError as erreur:
            self.repondre(409, {"erreur": str(erreur)})

    def log_message(self, *_):
        pass


if __name__ == "__main__":
    connexion = connecter()
    with connexion, connexion.cursor() as c:  # un envoi coupé par un redémarrage n'est plus en cours
        c.execute("UPDATE envois SET statut = 'arrete' WHERE statut = 'en_cours'")
    connexion.close()
    ThreadingHTTPServer(("0.0.0.0", 8000), Portier).serve_forever()
