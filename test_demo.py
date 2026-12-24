"""python3 -m unittest"""
import json
import os
import unittest
from pathlib import Path

os.environ["ECHELLE"] = "0.01"  # mêmes défauts, cent fois moins de lignes

from catalogue import CORRECTIONS, TRAITEMENTS, urgent
from diagnostic import verifier
from moteur import executer

# La bonne correction de chaque sorte de panne, décidée par une personne et non par le LLM.
ATTENDU = {
    "clients": "accepter_nouveau_nom_colonne",
    "points": "garder_un_seul_exemplaire",
    "relance": "lire_dates_jour_mois_annee",
}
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
            correction = ATTENDU[t["sorte"]]
            self.assertEqual(
                executer(t, panne=True, correction=correction)["destinataires"],
                executer(t)["destinataires"],
                t["marque"],
            )

    def test_une_mauvaise_correction_ne_repare_rien(self):
        for t in TRAITEMENTS:
            bonne = ATTENDU[t["sorte"]]
            for autre in CORRECTIONS:
                if autre != bonne:
                    self.assertFalse(executer(t, panne=True, correction=autre)["ok"])

    def test_le_llm_a_propose_la_bonne_correction(self):
        for t in TRAITEMENTS:
            self.assertEqual(DIAGNOSTICS[t["id"]]["correction"], ATTENDU[t["sorte"]], t["marque"])

    def test_une_correction_hors_de_la_liste_est_refusee(self):
        with self.assertRaises(ValueError):
            verifier({**DIAGNOSTICS["orane"], "correction": "supprimer_tous_les_clients"})

    def test_seules_les_campagnes_de_ce_matin_sont_urgentes(self):
        self.assertEqual([t["id"] for t in TRAITEMENTS if urgent(t)], ["orane", "cimora"])


if __name__ == "__main__":
    unittest.main()
