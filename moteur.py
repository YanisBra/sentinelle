"""Lance un traitement et garde son journal, qu'il réussisse ou qu'il plante."""
import sqlite3
import traceback


class BasePostgres:
    """L'entrepôt PostgreSQL de la version complète. Chaque marque a son propre espace (schéma).

    Tout se passe dans une seule transaction : si le traitement plante, rien n'est enregistré
    et les dernières bonnes données restent en place.
    """

    def __init__(self, adresse, espace):
        import psycopg2  # présent seulement dans Airflow

        self.connexion = psycopg2.connect(adresse)
        self.curseur = self.connexion.cursor()
        self.curseur.execute(f"DROP SCHEMA IF EXISTS {espace} CASCADE")
        self.curseur.execute(f"CREATE SCHEMA {espace}")
        self.curseur.execute(f"SET search_path TO {espace}")

    def execute(self, requete, valeurs=()):
        # SQLite écrit « ? » là où PostgreSQL écrit « %s » : les traitements restent les mêmes.
        self.curseur.execute(requete.replace("?", "%s"), valeurs)
        return self.curseur

    def commit(self):
        self.connexion.commit()

    def close(self):
        self.connexion.close()  # sans commit avant, PostgreSQL annule tout


def executer(traitement, panne=False, correction=None, fichier=None, base=None):
    journal = [f"Début : {traitement['nom']} ({traitement['marque']})"]
    fichier = fichier or traitement["fichier"](panne)
    base = base or sqlite3.connect(":memory:")  # base neuve : relancer ne crée pas de doublon
    try:
        destinataires = traitement["lancer"](fichier, base, journal.append, correction)
        base.commit()
        journal.append(f"Réussi : {destinataires} destinataires prêts")
        return {"ok": True, "destinataires": destinataires, "journal": journal}
    except Exception as erreur:
        # La dernière ligne de nos propres traitements, pas celle d'une bibliothèque Python.
        ou = [e for e in traceback.extract_tb(erreur.__traceback__) if "traitements" in e.filename][-1]
        journal.append(f"ÉCHEC : {type(erreur).__name__}: {str(erreur).strip()}")
        journal.append(f"Ligne en cause : {ou.line}")
        return {"ok": False, "destinataires": None, "journal": journal}
    finally:
        base.close()
