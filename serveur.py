"""Relie la page à Airflow, à Kafka et au LLM. À lancer sur le Mac, après « docker compose up »."""
import json
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import quote

from catalogue import CORRECTIONS, TRAITEMENTS, urgent
from diagnostic import expliquer
from fiabilite.afficher import section

ICI = Path(__file__).parent
PORT = 4174
AIRFLOW = "http://127.0.0.1:8088"
INTERNE = "http://127.0.0.1:8089"
PATIENCE = 30  # secondes : Airflow répond lentement quand le Mac est très occupé
PAR_ID = {t["id"]: t for t in TRAITEMENTS}

explications = {}  # une par exécution en panne : le LLM n'est interrogé qu'une fois
resultats = {}  # une exécution finie ne change plus : on ne la relit pas
verrou = threading.Lock()
jeton = None
derniere_vue = {"heure": 0, "etats": None}
une_a_la_fois = threading.Lock()


# --- Parler à Airflow ---

def airflow(chemin, corps=None):
    global jeton
    for essai in range(2):
        if jeton is None:
            with urllib.request.urlopen(f"{AIRFLOW}/auth/token", timeout=PATIENCE) as r:
                jeton = json.load(r)["access_token"]
        demande = urllib.request.Request(
            f"{AIRFLOW}/api/v2{chemin}",
            data=None if corps is None else json.dumps(corps).encode(),
            headers={"Authorization": f"Bearer {jeton}", "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(demande, timeout=PATIENCE) as r:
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


def dernieres_executions():
    """Une seule question à Airflow pour toutes les marques, au lieu d'une par marque."""
    trouvees = {}
    for execution in airflow("/dags/~/dagRuns?order_by=-run_after&limit=100")["dag_runs"]:
        trouvees.setdefault(execution["dag_id"], execution)
    return {i: trouvees.get(i) or derniere_execution(i) for i in PAR_ID}


def resultat(identifiant, execution):
    if execution in resultats:
        return resultats[execution]
    chemin = f"/dags/{identifiant}/dagRuns/{quote(execution, safe='')}/taskInstances/preparer_destinataires/xcomEntries/resultat"
    try:
        valeur = airflow(chemin)["value"]
    except urllib.error.HTTPError as erreur:
        if erreur.code != 404:
            raise
        return {"destinataires": None, "journal": ["Airflow n'a pas gardé de journal pour cette exécution."]}
    resultats[execution] = json.loads(valeur) if isinstance(valeur, str) else valeur
    return resultats[execution]


# --- Lire PostgreSQL et piloter l'envoi, par le service interne ---

def interne(chemin, corps=None):
    demande = urllib.request.Request(
        f"{INTERNE}/{chemin}",
        data=None if corps is None else json.dumps(corps).encode(),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(demande, timeout=PATIENCE) as r:
        return json.load(r)


def commencer_envoi(incident):
    """L'envoi ne part que si la liste des destinataires est prête."""
    execution = derniere_execution("loreal")
    if execution is None or execution["state"] != "success":
        raise ValueError("La liste des destinataires n'est pas prête")
    total = resultat("loreal", execution["dag_run_id"])["destinataires"]
    interne("commencer", {"total": total, "incident": incident})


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

def tous_les_etats():
    """Plusieurs pages ouvertes partagent la même réponse pendant une seconde."""
    with une_a_la_fois:
        if time.monotonic() - derniere_vue["heure"] > 1:
            executions = dernieres_executions()
            recidives = lire_recidives()
            derniere_vue["etats"] = [etat(t, executions[t["id"]], recidives) for t in TRAITEMENTS]
            derniere_vue["heure"] = time.monotonic()
        return derniere_vue["etats"]


def etat(traitement, execution, recidives):
    vue = {k: traitement[k] for k in ("id", "nom", "marque", "heure", "campagne", "canal")}
    vue.update(envoi=traitement["envoi"].isoformat(), urgent=urgent(traitement))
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
        diagnostic = explications.get(numero, {"attente": True})
        direct["diagnostic"] = diagnostic
        direct["deja_vue"] = deja_vue(traitement["id"], diagnostic.get("correction"), recidives)
    return {**vue, "direct": direct}


def lire_recidives():
    """Les pannes déjà réparées, d'après l'historique. Sans lui, la page marche quand même."""
    try:
        return interne("historique")["recidives"]
    except OSError:
        return []


def deja_vue(identifiant, correction, recidives):
    """Combien de fois cette panne a déjà été réparée chez cette marque."""
    return next((r["fois"] for r in recidives if (r["id"], r["correction"]) == (identifiant, correction)), None)


def remettre_au_debut():
    """Ne relance que ce qui n'est pas déjà dans l'état voulu."""
    interne("oublier", {})
    executions = dernieres_executions()
    for t in TRAITEMENTS:
        panne = t["depart"] == "panne"
        execution = executions[t["id"]]
        normal = execution and execution["state"] == "success" and not (execution.get("conf") or {}).get("correction")
        if panne or not normal:
            lancer(t["id"], panne=panne)


def agir(action, demande):
    derniere_vue["heure"] = 0  # la page doit voir tout de suite ce qui vient de changer
    if action == "debut":
        return remettre_au_debut()
    if action == "envoyer":
        return commencer_envoi(incident=demande.get("incident") is True)
    if action == "arreter":
        return interne("arreter", {})
    t = PAR_ID[demande["id"]]
    if action == "expliquer":
        # Seulement après un échec : une explication réussie n'est jamais redemandée.
        numero = derniere_execution(t["id"])["dag_run_id"]
        with verrou:
            if explications.get(numero, {}).get("erreur"):
                del explications[numero]
        return None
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
    return page.replace("<!--LOGO-->", lire("prive/logo.svg")).replace(
        "<!--ENVOI-->", lire("envoi.html") + lire("historique.html")
    ).replace("<!--FIABILITE-->", section())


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
                return self.repondre(200, tous_les_etats())
            except Exception as erreur:
                print("Airflow ne répond pas :", erreur)
                return self.repondre(503, {})
        if self.path in ("/api/envoi", "/api/historique"):
            try:
                return self.repondre(200, interne(self.path[5:]))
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


def attendre_les_traitements():
    """Au tout premier démarrage, Airflow répond avant d'avoir lu les dix traitements."""
    for _ in range(120):
        try:
            if PAR_ID.keys() <= {d["dag_id"] for d in airflow("/dags?limit=100")["dags"]}:
                return
        except OSError:
            pass
        time.sleep(1)
    raise SystemExit("Airflow n'a pas trouvé les traitements. Regarde « docker compose logs airflow ».")


if __name__ == "__main__":
    try:
        serveur = ThreadingHTTPServer(("127.0.0.1", PORT), Page)
    except OSError:
        raise SystemExit(f"Sentinelle tourne déjà : http://localhost:{PORT}")
    attendre_les_traitements()
    remettre_au_debut()
    print(f"Page : http://localhost:{PORT}   Airflow : {AIRFLOW}")
    try:
        serveur.serve_forever()
    except KeyboardInterrupt:
        print("\nPage arrêtée. Pour arrêter le reste : ./arreter.sh")
