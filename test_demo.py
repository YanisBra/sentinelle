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
            fichier = Path(dossier) / "verdane_contacts.csv"
            fichier.write_text(
                "client,email,telephone,segment,accord_email,accord_sms,accord_push\n"
                + "".join(f"{i},c{i}@exemple.fr,0639980000,fidele,oui,oui,oui\n" for i in range(1, 201))
            )
            # Le client 7 ne veut plus d'emails. Le client 8 ne veut plus de SMS, mais accepte les emails.
            (Path(dossier) / "verdane_desabonnes.csv").write_text("client,canal\n7,email\n8,sms\n")
            resultat = executer(TRAITEMENTS[0], fichier=fichier)
        self.assertEqual(resultat["destinataires"], 199)

    def test_un_ancien_fichier_est_bloque_avant_l_envoi(self):
        cimora = next(t for t in TRAITEMENTS if t["id"] == "cimora")
        self.assertIn("TropDeDesabonnes", executer(cimora, panne=True)["journal"][-2])

    def test_les_coordonnees_d_un_client_ne_partent_pas_au_llm(self):
        ligne = "Failing row contains (50, lea.roux50@exemple.fr, 0639983083, inactif, null)"
        self.assertEqual(masquer(ligne), "Failing row contains (50, [email], [téléphone], inactif, null)")

    def test_une_correction_hors_de_la_liste_est_refusee(self):
        with self.assertRaises(ValueError):
            verifier({**DIAGNOSTICS["orane"], "correction": "supprimer_tous_les_clients"})

    def test_seules_les_campagnes_de_ce_matin_sont_urgentes(self):
        self.assertEqual([t["id"] for t in TRAITEMENTS if urgent(t)], ["orane", "cimora"])


if __name__ == "__main__":
    unittest.main()
