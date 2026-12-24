"""Un traitement Airflow (DAG) par marque, créé à partir de la liste de catalogue.py.

Deux étapes : recevoir le fichier, puis préparer les destinataires dans PostgreSQL.
"""
import os
import sys

import pendulum
from airflow.exceptions import AirflowFailException
from airflow.sdk import Param, dag, get_current_context, task

sys.path.insert(0, "/opt/projet")
from catalogue import TRAITEMENTS  # noqa: E402
from historique.base import noter  # noqa: E402
from moteur import BasePostgres, executer  # noqa: E402


def creer(traitement):
    heures, minutes = traitement["heure"].split(":")

    @dag(
        dag_id=traitement["id"],
        dag_display_name=f"{traitement['nom']}, {traitement['marque']}",
        schedule=f"{int(minutes)} {int(heures)} * * *",
        start_date=pendulum.datetime(2026, 12, 1, tz="Europe/Paris"),
        catchup=False,
        max_active_runs=1,
        is_paused_upon_creation=False,
        params={
            "panne": Param(False, type="boolean", title="Recevoir un fichier abîmé"),
            "correction": Param(None, type=["null", "string"], title="Correction validée"),
        },
    )
    def campagne():
        @task
        def recevoir_fichier():
            return str(traitement["fichier"](get_current_context()["params"]["panne"]))

        @task
        def preparer_destinataires(fichier):
            contexte = get_current_context()
            resultat = executer(
                traitement,
                correction=contexte["params"]["correction"],
                fichier=fichier,
                base=BasePostgres(os.environ["ENTREPOT"], traitement["id"]),
            )
            print("\n".join(resultat["journal"]))
            noter(traitement["id"], resultat, contexte["params"]["correction"])
            # La page lit ce résultat, même quand le traitement a échoué.
            contexte["ti"].xcom_push(key="resultat", value=resultat)
            if not resultat["ok"]:
                raise AirflowFailException(resultat["journal"][-2])

        preparer_destinataires(recevoir_fichier())

    return campagne()


for _traitement in TRAITEMENTS:
    globals()[_traitement["id"]] = creer(_traitement)
