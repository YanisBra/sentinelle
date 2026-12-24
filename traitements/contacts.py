"""Ce que les trois traitements partagent : charger les contacts, puis garder ceux à qui on a le droit d'écrire."""
import csv
from pathlib import Path

LIMITE_DESABONNES = 0.01
LIMITE_ACCORDS = 0.95  # au-delà, le fichier dit « oui » pour tout le monde : personne n'y croit


class TropDeDesabonnes(Exception):
    pass


class AucunDestinataire(Exception):
    pass


class TropDAccords(Exception):
    pass


def voisin(fichier, marque, nom):
    """Un autre fichier reçu la même nuit pour la même marque."""
    return Path(fichier).with_name(f"{marque['id']}_{nom}.csv")


def compter(base, requete, valeurs=()):
    return base.execute(requete, valeurs).fetchone()[0]


def charger_contacts(marque, fichier, base, journal, correction):
    base.execute(
        """CREATE TABLE contacts (
               client INTEGER PRIMARY KEY, email TEXT NOT NULL, telephone TEXT NOT NULL,
               segment TEXT NOT NULL CHECK (segment IN ('nouveau', 'regulier', 'fidele', 'inactif')),
               accord_email TEXT NOT NULL CHECK (accord_email IN ('oui', 'non')),
               accord_sms TEXT NOT NULL CHECK (accord_sms IN ('oui', 'non')),
               accord_push TEXT NOT NULL CHECK (accord_push IN ('oui', 'non')))"""
    )
    # Un canal mal écrit ferait oublier un désabonnement sans aucune erreur : la base le refuse.
    base.execute(
        """CREATE TABLE desabonnes (
               client INTEGER, canal TEXT CHECK (canal IN ('email', 'sms', 'push')), PRIMARY KEY (client, canal))"""
    )

    with open(fichier, encoding="utf-8") as f:
        lecteur = csv.DictReader(f)
        colonnes = lecteur.fieldnames or []
        journal(f"Colonnes reçues : {', '.join(colonnes)}")
        colonne = "email"
        if correction == "accepter_nouveau_nom_colonne" and "adresse_email" in colonnes:
            colonne = "adresse_email"
            journal("Correction : la colonne « adresse_email » est lue comme « email »")
        base.charger(
            "contacts",
            (
                (l["client"], l[colonne], l["telephone"], l["segment"],
                 l["accord_email"], l["accord_sms"], l["accord_push"])
                for l in lecteur
            ),
        )
    with open(voisin(fichier, marque, "desabonnes"), encoding="utf-8") as f:
        base.charger("desabonnes", ((l["client"], l["canal"]) for l in csv.DictReader(f)))


def garder_les_accords(marque, base, journal, correction, choisis, valeurs=()):
    """Range dans la table « destinataires » les clients choisis par la campagne, d'accord pour ce canal et pas désabonnés."""
    canal = marque["canal"].lower()
    accord = f"accord_{canal} = 'oui'"
    contacts = compter(base, "SELECT COUNT(*) FROM contacts")
    accords = compter(base, f"SELECT COUNT(*) FROM contacts WHERE {accord}")
    journal(f"{contacts} contacts chargés, dont {accords} avec un accord {marque['canal']}")

    if accords > LIMITE_ACCORDS * contacts:
        # Sans cette règle, retirer les désabonnés semblerait suffire, et l'on écrirait à ceux qui ont dit non.
        raise TropDAccords(
            f"{accords} contacts sur {contacts} ont un accord {marque['canal']} : la colonne des accords est sans doute fausse"
        )

    # Une personne désabonnée ne reçoit rien, même si le fichier de la marque dit encore « oui ».
    a_retirer = compter(
        base,
        f"SELECT COUNT(*) FROM contacts JOIN desabonnes USING (client) WHERE canal = ? AND {accord}",
        (canal,),
    )
    part = a_retirer / accords if accords else 0
    if part > LIMITE_DESABONNES and correction != "retirer_les_desabonnes":
        # Quelques-unes chaque nuit, c'est normal. Autant à la fois, c'est sans doute un ancien fichier.
        raise TropDeDesabonnes(
            f"{a_retirer} personnes désabonnées ont encore leur accord dans le fichier reçu, "
            f"soit {100 * part:.1f} % des accords (limite : {100 * LIMITE_DESABONNES:.0f} %)"
        )
    journal(f"{a_retirer} personnes désabonnées écartées")

    base.execute("CREATE TABLE destinataires (client INTEGER PRIMARY KEY)")
    base.execute(
        f"""INSERT INTO destinataires
            SELECT client FROM contacts
            WHERE {accord}
              AND client IN ({choisis})
              AND NOT EXISTS (
                  SELECT 1 FROM desabonnes WHERE desabonnes.client = contacts.client AND canal = ?)""",
        (*valeurs, canal),
    )
    destinataires = compter(base, "SELECT COUNT(*) FROM destinataires")
    if not destinataires:
        # Rien n'a planté, mais une campagne sans personne vient sûrement d'un fichier vide ou incomplet.
        raise AucunDestinataire("La liste des destinataires est vide")
    return destinataires
