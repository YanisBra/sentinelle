"""Lance un traitement et garde son journal, qu'il réussisse ou qu'il plante."""
import csv
import io
import itertools
import sqlite3
import traceback


class BaseSQLite:
    """Base en mémoire, pour les tests et la version en ligne."""

    def __init__(self):
        self.connexion = sqlite3.connect(":memory:")
        self.execute = self.connexion.execute
        self.commit = self.connexion.commit
        self.close = self.connexion.close

    def charger(self, table, lignes, ignorer_doublons=False):
        lignes = iter(lignes)
        premiere = next(lignes, None)
        if premiere is None:
            return
        cases = ", ".join("?" * len(premiere))
        ordre = "INSERT OR IGNORE" if ignorer_doublons else "INSERT"
        self.connexion.executemany(f"{ordre} INTO {table} VALUES ({cases})", itertools.chain([premiere], lignes))


class BasePostgres:
    """L'entrepôt PostgreSQL de la version complète. Chaque marque a son propre espace (schéma).

    Tout se passe dans une seule transaction : si le traitement plante, rien n'est enregistré
    et les dernières bonnes données restent en place.
    """

    PAQUET = 20_000

    def __init__(self, adresse, espace):
        import psycopg2  # présent seulement dans les conteneurs

        self.connexion = psycopg2.connect(adresse)
        self.curseur = self.connexion.cursor()
        self.curseur.execute(f"DROP SCHEMA IF EXISTS {espace} CASCADE")
        self.curseur.execute(f"CREATE SCHEMA {espace}")
        self.curseur.execute(f"SET search_path TO {espace}")
        self.commit = self.connexion.commit
        self.close = self.connexion.close  # sans commit avant, PostgreSQL annule tout

    def execute(self, requete, valeurs=()):
        # SQLite écrit « ? » là où PostgreSQL écrit « %s » : les traitements restent les mêmes.
        self.curseur.execute(requete.replace("?", "%s"), valeurs)
        return self.curseur

    def charger(self, table, lignes, ignorer_doublons=False):
        """COPY charge par paquets, bien plus vite que des INSERT ligne par ligne."""
        cible = table
        if ignorer_doublons:
            # COPY ne sait pas ignorer un doublon : on passe par une table d'attente sans clé.
            cible = f"{table}_attente"
            self.curseur.execute(f"CREATE TEMP TABLE {cible} (LIKE {table}) ON COMMIT DROP")
        lignes = iter(lignes)
        while paquet := list(itertools.islice(lignes, self.PAQUET)):
            texte = io.StringIO()
            csv.writer(texte).writerows(paquet)
            texte.seek(0)
            self.curseur.copy_expert(f"COPY {cible} FROM STDIN WITH (FORMAT csv)", texte)
        if ignorer_doublons:
            self.curseur.execute(f"INSERT INTO {table} SELECT * FROM {cible} ON CONFLICT DO NOTHING")


def executer(traitement, panne=False, correction=None, fichier=None, base=None):
    journal = [f"Début : {traitement['nom']} ({traitement['marque']})"]
    fichier = fichier or traitement["fichier"](panne)
    base = base or BaseSQLite()  # base neuve : relancer ne crée pas de doublon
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
