"""python3 -m unittest"""
import json
import os
import tempfile
import unittest
from pathlib import Path

os.environ["ECHELLE"] = "0.01"  # mêmes défauts, cent fois moins de lignes

from catalogue import CORRECTIONS, TRAITEMENTS, urgent
from diagnostic import masquer, verifier
from moteur import executer

DIAGNOSTICS = json.loads((Path(__file__).parent / "diagnostics.json").read_text(encoding="utf-8"))


class Demo(unittest.TestCase):
    def test_un_matin_normal_reussit(self):
        for t in TRAITEMENTS:
            self.assertTrue(executer(t)["ok"], t["marque"])

    def test_chaque_panne_arrete_vraiment_le_traitement(self):
        for t in TRAITEMENTS:
            self.assertFalse(executer(t, panne=True)["ok"], t["marque"])

    def test_la_bonne_correction_redonne_le_resultat_normal(self):
        for t in TRAITEMENTS:
            self.assertEqual(
                executer(t, panne=True, correction=t["defaut"])["destinataires"],
                executer(t)["destinataires"],
                t["marque"],
            )

    def test_une_mauvaise_correction_ne_repare_rien(self):
        for t in TRAITEMENTS:
            for autre in CORRECTIONS:
                if autre != t["defaut"]:
                    self.assertFalse(executer(t, panne=True, correction=autre)["ok"])

    def test_le_llm_a_propose_la_bonne_correction(self):
        for t in TRAITEMENTS:
            self.assertEqual(DIAGNOSTICS[t["id"]]["correction"], t["defaut"], t["marque"])

    def test_une_personne_desabonnee_ne_recoit_rien(self):
        with tempfile.TemporaryDirectory() as dossier:
            fichier = Path(dossier) / "bnpparibas_contacts.csv"
            fichier.write_text(
                "client,email,telephone,segment,accord_email,accord_sms,accord_push\n"
                + "".join(f"{i},c{i}@exemple.fr,0639980000,fidele,{'non' if i > 180 else 'oui'},oui,oui\n" for i in range(1, 201))
            )
            # Le client 7 ne veut plus d'emails. Le client 8 ne veut plus de SMS, mais accepte les emails.
            (Path(dossier) / "bnpparibas_desabonnes.csv").write_text("client,canal\n7,email\n8,sms\n")
            resultat = executer(TRAITEMENTS[0], fichier=fichier)
        self.assertEqual(resultat["destinataires"], 179)

    def test_un_ancien_fichier_est_bloque_avant_l_envoi(self):
        clubmed = next(t for t in TRAITEMENTS if t["id"] == "clubmed")
        self.assertIn("TropDeDesabonnes", executer(clubmed, panne=True)["journal"][-2])

    def test_les_coordonnees_d_un_client_ne_partent_pas_au_llm(self):
        ligne = "Failing row contains (50, lea.roux50@exemple.fr, 0639983083, inactif, null)"
        self.assertEqual(masquer(ligne), "Failing row contains (50, [email], [téléphone], inactif, null)")

    def test_un_telephone_est_masque_quelle_que_soit_son_ecriture(self):
        for numero in ("0639983083", "06 39 98 30 83", "+33639983083", "+33 6 39 98 30 83", "0033639983083"):
            self.assertEqual(masquer(f"client 50, {numero}, inactif"), "client 50, [téléphone], inactif")
        self.assertEqual(masquer("16000 lignes, ticket T000123, le 2026-12-27"), "16000 lignes, ticket T000123, le 2026-12-27")

    def fichiers_abimes(self, avant, apres, nom="contacts"):
        """Le résultat de BNP Paribas quand un texte de ses fichiers est remplacé par un autre."""
        fichier = Path(TRAITEMENTS[0]["fichier"](False))
        voisin = fichier.with_name(f"bnpparibas_{nom}.csv")
        voisin.write_text(voisin.read_text(encoding="utf-8").replace(avant, apres), encoding="utf-8")
        return executer(TRAITEMENTS[0], fichier=fichier)

    def test_une_valeur_inconnue_arrete_tout(self):
        self.assertFalse(self.fichiers_abimes("oui", "OUI")["ok"])
        # Sans ce contrôle, ces désabonnements seraient oubliés sans aucune erreur.
        self.assertFalse(self.fichiers_abimes(",email", ",courriel", "desabonnes")["ok"])

    def test_un_fichier_ou_tout_le_monde_est_d_accord_est_bloque(self):
        fichier = Path(TRAITEMENTS[0]["fichier"](False))
        fichier.write_text(fichier.read_text(encoding="utf-8").replace("non", "oui"), encoding="utf-8")
        for correction in CORRECTIONS:
            self.assertFalse(executer(TRAITEMENTS[0], fichier=fichier, correction=correction)["ok"], correction)

    def test_une_liste_vide_n_est_pas_une_reussite(self):
        self.assertIn("AucunDestinataire", self.fichiers_abimes("oui", "non")["journal"][-2])

    def test_une_correction_hors_de_la_liste_est_refusee(self):
        with self.assertRaises(ValueError):
            verifier({**DIAGNOSTICS["loreal"], "correction": "supprimer_tous_les_clients"})

    def test_seules_les_campagnes_de_ce_matin_sont_urgentes(self):
        self.assertEqual([t["id"] for t in TRAITEMENTS if urgent(t)], ["loreal", "clubmed"])


if __name__ == "__main__":
    unittest.main()
