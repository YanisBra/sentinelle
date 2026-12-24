"""Relie la page à Airflow, à Kafka et au LLM. À lancer sur le Mac, après « docker compose up »."""
import json
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote

from catalogue import CORRECTIONS, TRAITEMENTS, urgent
from diagnostic import expliquer

ICI = Path(__file__).parent
PORT = 4174
AIRFLOW = "http://127.0.0.1:8088"
ENVOI = "http://127.0.0.1:8089"
PAR_ID = {t["id"]: t for t in TRAITEMENTS}

explications = {}  # une par exécution en panne : le LLM n'est interrogé qu'une fois
verrou = threading.Lock()
jeton = None


# --- Parler à Airflow ---

def airflow(chemin, corps=None):
    global jeton
    for essai in range(2):
        if jeton is None:
            with urllib.request.urlopen(f"{AIRFLOW}/auth/token", timeout=10) as r:
                jeton = json.load(r)["access_token"]
        demande = urllib.request.Request(
            f"{AIRFLOW}/api/v2{chemin}",
            data=None if corps is None else json.dumps(corps).encode(),
            headers={"Authorization": f"Bearer {jeton}", "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(demande, timeout=10) as r:
                return json.load(r)
        except urllib.error.HTTPError as erreur:
            if erreur.code == 401 and essai == 0:
                jeton = None  # jeton expiré : on en redemande un
            else:
                raise


def lancer(identifiant, panne, correction=None):
    airflow(
        f"/dags/{identifiant}/dagRuns",
        {"logical_date": None, "conf": {"panne": panne, "correction": correction}},
    )


def derniere_execution(identifiant):
    executions = airflow(f"/dags/{identifiant}/dagRuns?order_by=-run_after&limit=1")["dag_runs"]
    return executions[0] if executions else None


def resultat(identifiant, execution):
    chemin = f"/dags/{identifiant}/dagRuns/{quote(execution, safe='')}/taskInstances/preparer_destinataires/xcomEntries/resultat"
    try:
        valeur = airflow(chemin)["value"]
    except urllib.error.HTTPError as erreur:
        if erreur.code != 404:
            raise
        return {"destinataires": None, "journal": ["Airflow n'a pas gardé de journal pour cette exécution."]}
    return json.loads(valeur) if isinstance(valeur, str) else valeur


# --- Suivre l'envoi de la campagne, message par message (Kafka) ---

def envoi(chemin="", corps=None):
    demande = urllib.request.Request(
        f"{ENVOI}/{chemin}",
        data=None if corps is None else json.dumps(corps).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(demande, timeout=10) as r:
        return json.load(r)


def commencer_envoi(incident):
    """L'envoi ne part que si la liste des destinataires est prête."""
    execution = derniere_execution("orane")
    if execution is None or execution["state"] != "success":
        raise ValueError("La liste des destinataires n'est pas prête")
    total = resultat("orane", execution["dag_run_id"])["destinataires"]
    envoi("commencer", {"total": total, "incident": incident})


# --- Demander une explication au LLM, sans bloquer la page ---

def demander_explication(traitement, execution, journal):
    with verrou:
        if execution in explications:
            return
        explications[execution] = {"attente": True}

    def travail():
        try:
            reponse = expliquer(traitement, journal)
            reponse["action"] = CORRECTIONS[reponse["correction"]]
        except Exception as erreur:
            print("Explication impossible :", erreur)
            reponse = {"erreur": True}
        explications[execution] = reponse

    threading.Thread(target=travail, daemon=True).start()


# --- Ce que la page affiche ---

def etat(traitement):
    vue = {k: traitement[k] for k in ("id", "nom", "marque", "heure", "campagne", "canal")}
    vue.update(envoi=traitement["envoi"].isoformat(), urgent=urgent(traitement))
    execution = derniere_execution(traitement["id"])
    if execution is None or execution["state"] in ("queued", "running"):
        return {**vue, "direct": {"etat": "cours"}}
    numero = execution["dag_run_id"]
    lu = resultat(traitement["id"], numero)
    direct = {
        "etat": "reussi" if execution["state"] == "success" else "panne",
        "corrige": bool((execution.get("conf") or {}).get("correction")),
        "destinataires": lu["destinataires"],
        "journal": lu["journal"],
        "airflow": f"{AIRFLOW}/dags/{traitement['id']}/runs/{quote(numero, safe='')}",
    }
    if direct["etat"] == "panne":
        demander_explication(traitement, numero, lu["journal"])
        direct["diagnostic"] = explications[numero]
    return {**vue, "direct": direct}


def remettre_au_debut():
    for t in TRAITEMENTS:
        lancer(t["id"], panne=t["id"] != "boreal")


def agir(action, demande):
    if action == "debut":
        return remettre_au_debut()
    if action == "envoyer":
        return commencer_envoi(incident=demande.get("incident") is True)
    if action == "arreter":
        return envoi("arreter", {})
    t = PAR_ID[demande["id"]]
    if action == "panne":
        return lancer(t["id"], panne=True)
    if action == "valider":
        # On relance avec la correction proposée par le LLM, jamais avec une autre venue de la page.
        execution = derniere_execution(t["id"])
        correction = explications.get(execution["dag_run_id"], {}).get("correction", "aucune")
        if execution["state"] != "failed" or correction == "aucune":
            raise ValueError("Rien à valider")
        return lancer(t["id"], panne=True, correction=correction)
    raise ValueError("Action inconnue")


def page_complete():
    """La page, avec les parties qui n'existent que dans la version complète."""
    def lire(nom):
        fichier = ICI / "page" / nom
        return fichier.read_text(encoding="utf-8") if fichier.exists() else ""

    page = lire("modele.html").replace("const DIRECT = false", "const DIRECT = true")
    return page.replace("<!--LOGO-->", lire("prive/numberly.svg")).replace("<!--ENVOI-->", lire("envoi.html"))


class Page(BaseHTTPRequestHandler):
    def repondre(self, code, corps, genre="application/json"):
        donnees = corps if isinstance(corps, bytes) else json.dumps(corps, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", f"{genre}; charset=utf-8")
        self.send_header("Content-Length", str(len(donnees)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(donnees)

    def ouvert_ici(self):
        """Refuse les demandes venues d'un autre site ouvert dans le navigateur."""
        ici = (f"127.0.0.1:{PORT}", f"localhost:{PORT}")
        origine = self.headers.get("Origin")
        return self.headers.get("Host") in ici and (origine is None or origine.replace("http://", "") in ici)

    def do_GET(self):
        if not self.ouvert_ici():
            return self.repondre(403, {})
        if self.path == "/api/etat":
            try:
                return self.repondre(200, [etat(t) for t in TRAITEMENTS])
            except Exception as erreur:
                print("Airflow ne répond pas :", erreur)
                return self.repondre(503, {})
        if self.path == "/api/envoi":
            try:
                return self.repondre(200, envoi())
            except Exception:
                return self.repondre(503, {})
        if self.path == "/":
            return self.repondre(200, page_complete().encode(), "text/html")
        self.repondre(404, {})

    def do_POST(self):
        if not self.ouvert_ici() or self.headers.get("Content-Type") != "application/json":
            return self.repondre(403, {})
        try:
            demande = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            agir(self.path.replace("/api/", ""), demande)
            self.repondre(200, {"ok": True})
        except (KeyError, ValueError) as erreur:
            self.repondre(400, {"erreur": str(erreur)})
        except Exception as erreur:
            print("Action impossible :", erreur)
            self.repondre(503, {})

    def log_message(self, *_):
        pass


if __name__ == "__main__":
    if any(derniere_execution(t["id"]) is None for t in TRAITEMENTS):
        remettre_au_debut()
    print(f"Page : http://localhost:{PORT}   Airflow : {AIRFLOW}")
    ThreadingHTTPServer(("127.0.0.1", PORT), Page).serve_forever()
