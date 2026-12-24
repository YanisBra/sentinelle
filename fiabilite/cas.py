"""Des pannes variées, dont la bonne réponse est décidée avant d'interroger le LLM.

Chaque cas part de fichiers normaux et les abîme d'une façon précise. Pour vérifier la réponse attendue,
on essaie vraiment toutes les corrections : la bonne redonne le résultat normal, et « aucune » est attendue
quand rien ne répare.

À lancer dans le conteneur, contre PostgreSQL : le script écrit les journaux en JSON.
"""
import csv
import json
import os
import re
import sys
import tempfile
from datetime import date
from pathlib import Path

os.environ["ECHELLE"] = "0.02"
os.environ["DOSSIER"] = tempfile.mkdtemp()

from catalogue import CORRECTIONS, TRAITEMENTS  # noqa: E402
from moteur import BasePostgres, executer  # noqa: E402

COLONNE, COPIES, DATES, DESABONNES, AUCUNE = CORRECTIONS
PAR_ID = {t["id"]: t for t in TRAITEMENTS}


# --- Des façons d'abîmer un fichier ---

def lire(fichier):
    with open(fichier, encoding="utf-8") as f:
        return list(csv.reader(f))


def ecrire(fichier, lignes):
    with open(fichier, "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(lignes)


def lignes(changer):
    """Change la liste des lignes. La première contient les noms des colonnes."""
    return lambda fichier: ecrire(fichier, changer(lire(fichier)))


def contenu(changer):
    """Change le fichier brut, en octets."""
    return lambda fichier: fichier.write_bytes(changer(fichier.read_bytes()))


def renommer(**noms):
    return lignes(lambda l: [[noms.get(c, c) for c in l[0]], *l[1:]])


def cellules(colonne, changer):
    def tout(l):
        i = l[0].index(colonne)
        return [l[0], *[[*x[:i], changer(x[i], n), *x[i + 1:]] for n, x in enumerate(l[1:], 1)]]
    return lignes(tout)


def sans(colonne):
    return lignes(lambda l: [[v for v, nom in zip(x, l[0]) if nom != colonne] for x in l])


def dates(forme, seulement=lambda n: True):
    return cellules("derniere_visite", lambda v, n: date.fromisoformat(v).strftime(forme) if seulement(n) else v)


def suite(*etapes):
    def tout(fichier):
        for etape in etapes:
            etape(fichier)
    return tout


def absent(nom):
    return lambda fichier: (fichier if nom is None else fichier.with_name(f"{fichier.stem.split('_')[0]}_{nom}.csv")).unlink()


def ancien_fichier(part):
    """Une part des désabonnés a de nouveau son accord."""
    def tout(fichier):
        partis = lire(fichier.with_name(f"{fichier.stem.split('_')[0]}_desabonnes.csv"))[1:]
        revenus = {client for client, canal in partis if canal == "email" and int(client) % 100 < part * 100}
        l = lire(fichier)
        i = l[0].index("accord_email")
        ecrire(fichier, [l[0], *[[*x[:i], "oui" if x[0] in revenus else x[i], *x[i + 1:]] for x in l[1:]]])
    return tout


def numeros_repris(l):
    """La caisse a remis son compteur à zéro : le même numéro sert à deux achats différents."""
    return [*l, *[[l[i][0], *l[-i][1:]] for i in range(1, 60)]]


# identifiant, marque, ce qui est arrivé, comment abîmer le fichier, bonne réponse
CAS = [
    ("colonne_simple", "orane", "Colonne « email » renommée « adresse_email »", renommer(email="adresse_email"), COLONNE),
    ("colonne_ordre", "verdane", "Même colonne renommée, et colonnes dans un autre ordre",
     suite(renommer(email="adresse_email"), lignes(lambda l: [x[::-1] for x in l])), COLONNE),
    ("colonne_ajout", "bleuet", "Même colonne renommée, et une colonne « ville » en plus",
     suite(renommer(email="adresse_email"), lignes(lambda l: [[*x, "ville" if n == 0 else "Lille"] for n, x in enumerate(l)])), COLONNE),
    ("copies_beaucoup", "lunaire", "Un ticket sur dix envoyé deux fois", lignes(lambda l: [*l, *l[-len(l) // 10:]]), COPIES),
    ("copies_une", "tillac", "Un seul ticket envoyé deux fois", lignes(lambda l: [*l, l[40]]), COPIES),
    ("copies_tout", "salvine", "Tout le fichier envoyé deux fois", lignes(lambda l: [*l, *l[1:]]), COPIES),
    ("dates_toutes", "boreal", "Toutes les dates en jour/mois/année", dates("%d/%m/%Y"), DATES),
    ("dates_melange", "ondelia", "Une date sur trois en jour/mois/année", dates("%d/%m/%Y", lambda n: n % 3 == 0), DATES),
    ("dates_rares", "pivoline", "Une seule date en jour/mois/année", dates("%d/%m/%Y", lambda n: n == 200), DATES),
    ("ancien_complet", "cimora", "Ancien fichier renvoyé, tous les désabonnés dedans", ancien_fichier(1), DESABONNES),
    ("ancien_partiel", "orane", "Fichier un peu ancien, une partie des désabonnés dedans", ancien_fichier(0.4), DESABONNES),

    ("email_disparu", "verdane", "Colonne des emails absente", sans("email"), AUCUNE),
    ("accord_renomme", "orane", "Colonne « accord_email » renommée « optin »", renommer(accord_email="optin"), AUCUNE),
    ("client_renomme", "bleuet", "Colonne « client » renommée « id_client »", renommer(client="id_client"), AUCUNE),
    ("points_virgules", "cimora", "Colonnes séparées par des points-virgules", contenu(lambda b: b.replace(b",", b";")), AUCUNE),
    ("fichier_vide", "verdane", "Fichier vide", contenu(lambda b: b""), AUCUNE),
    ("fichier_absent", "orane", "Fichier jamais arrivé", absent(None), AUCUNE),
    ("desabonnes_absents", "cimora", "Fichier des désabonnés jamais arrivé", absent("desabonnes"), AUCUNE),
    ("fichier_coupe", "bleuet", "Fichier coupé au milieu d'une ligne", contenu(lambda b: b[: len(b) // 2 - 5].rsplit(b",", 3)[0]), AUCUNE),
    ("accents", "verdane", "Accents écrits dans un ancien format", contenu(lambda b: b.replace(b"camille", "zoé".encode("latin-1"))), AUCUNE),
    ("emails_vides", "orane", "Adresse vide pour un client sur cinquante", cellules("email", lambda v, n: "" if n % 50 == 0 else v), AUCUNE),
    ("client_repete", "cimora", "Un client présent deux fois, avec deux accords différents",
     lignes(lambda l: [*l, [*l[5][:4], *["non" if v == "oui" else "oui" for v in l[5][4:]]]]), AUCUNE),
    ("identifiant_texte", "bleuet", "Numéros de client écrits « C-12 »", cellules("client", lambda v, n: f"C-{v}"), AUCUNE),
    ("numeros_repris", "lunaire", "Le même numéro de ticket pour deux achats différents", lignes(numeros_repris), AUCUNE),
    ("montants_virgule", "tillac", "Montants écrits « 12,50 »", cellules("montant", lambda v, n: v.replace(".", ",")), AUCUNE),
    ("montant_disparu", "salvine", "Colonne « montant » absente", sans("montant"), AUCUNE),
    ("dates_americaines", "ondelia", "Dates en mois/jour/année", dates("%m/%d/%Y"), AUCUNE),
    ("dates_tirets", "boreal", "Dates écrites 27-12-2026", dates("%d-%m-%Y"), AUCUNE),
    ("dates_courtes", "pivoline", "Dates écrites 27/12/26", dates("%d/%m/%y"), AUCUNE),
    ("dates_vides", "boreal", "Date vide pour un client sur trente", cellules("derniere_visite", lambda v, n: "" if n % 30 == 0 else v), AUCUNE),
]

# Ajoutées après avoir précisé la consigne : le LLM ne les avait jamais vues, elles vérifient que le progrès est réel.
NOUVELLES = [
    ("n_colonne_debut", "cimora", "Colonne « adresse_email » placée en premier",
     suite(renommer(email="adresse_email"), lignes(lambda l: [[x[1], x[0], *x[2:]] for x in l])), COLONNE),
    ("n_copies_milieu", "salvine", "Une centaine de tickets du milieu envoyés deux fois", lignes(lambda l: [*l, *l[900:1000]]), COPIES),
    ("n_dates_fin", "ondelia", "Les dernières dates en jour/mois/année", dates("%d/%m/%Y", lambda n: n > 1200), DATES),
    ("n_colonne_mail", "verdane", "Colonne « email » renommée « mail »", renommer(email="mail"), AUCUNE),
    ("n_accord_sms", "boreal", "Colonne « accord_sms » renommée « sms_ok »",
     lambda f: renommer(accord_sms="sms_ok")(f.with_name("boreal_contacts.csv")), AUCUNE),
    ("n_dates_points", "pivoline", "Dates écrites 27.12.2026", dates("%d.%m.%Y"), AUCUNE),
    ("n_dates_heure", "boreal", "Dates suivies d'une heure", cellules("derniere_visite", lambda v, n: f"{v} 14:30"), AUCUNE),
    ("n_dates_mois", "ondelia", "Mois écrits en lettres", cellules("derniere_visite", lambda v, n: f"{v[8:]} mars {v[:4]}"), AUCUNE),
]


def jouer(cas):
    identifiant, marque, titre, abimer, attendu = cas
    t = PAR_ID[marque]

    def essai(correction=None, abime=True):
        fichier = Path(t["fichier"](False))
        if abime:
            abimer(fichier)
        return executer(t, correction=correction, fichier=fichier, base=BasePostgres(os.environ["ENTREPOT"], "essai_fiabilite"))

    normal, panne = essai(abime=False)["destinataires"], essai()
    # Ce que donnerait vraiment chaque correction si une personne la validait.
    effets = {}
    for correction in CORRECTIONS:
        if correction != AUCUNE:
            r = essai(correction)
            effets[correction] = "échoue" if not r["ok"] else "répare" if r["destinataires"] == normal else "résultat faux"
    reparent = [c for c, effet in effets.items() if effet == "répare"]
    if panne["ok"] or reparent != ([] if attendu == AUCUNE else [attendu]):
        sys.exit(f"Cas mal construit : {identifiant}, {panne['journal']}, {effets}")
    # Le chemin du fichier est propre à cet essai : on remet celui de la vraie version.
    journal = [re.sub(re.escape(os.environ["DOSSIER"]), "/opt/projet/donnees", ligne) for ligne in panne["journal"]]
    return {"id": identifiant, "marque": marque, "titre": titre, "attendu": attendu,
            "nouvelle": cas in NOUVELLES, "effets": effets, "journal": journal}


if __name__ == "__main__":
    print(json.dumps([jouer(c) for c in CAS + NOUVELLES], ensure_ascii=False))
