"""Petit service interne : donne à la page ce qui se trouve dans PostgreSQL, et lance ou arrête l'envoi."""
import json
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from envoi import envoyer
from envoi.base import connecter
from envoi.base import lire as lire_envoi
from historique import base as historique


def etat_envoi():
    with closing(connecter()) as connexion:
        return lire_envoi(connexion)


LECTURES = {"/envoi": etat_envoi, "/historique": historique.lire}


class Portier(BaseHTTPRequestHandler):
    def repondre(self, code, corps):
        donnees = json.dumps(corps).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(donnees)))
        self.end_headers()
        self.wfile.write(donnees)

    def do_GET(self):
        lecture = LECTURES.get(self.path)
        self.repondre(200, lecture()) if lecture else self.repondre(404, {})

    def do_POST(self):
        if self.headers.get("Content-Type") != "application/json":
            return self.repondre(403, {})
        demande = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        try:
            if self.path == "/commencer":
                envoyer.commencer(int(demande["total"]), bool(demande["incident"]))
            elif self.path == "/arreter":
                envoyer.arret.set()
            elif self.path == "/oublier":
                envoyer.oublier()
                historique.oublier_les_essais()
            else:
                return self.repondre(404, {})
            self.repondre(200, {"ok": True})
        except ValueError as erreur:
            self.repondre(409, {"erreur": str(erreur)})

    def log_message(self, *_):
        pass


if __name__ == "__main__":
    envoyer.reprendre_apres_redemarrage()
    historique.preparer()
    ThreadingHTTPServer(("0.0.0.0", 8000), Portier).serve_forever()
