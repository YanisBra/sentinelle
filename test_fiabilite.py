"""python3 -m unittest"""
import json
import unittest
from pathlib import Path

from catalogue import CORRECTIONS
from fiabilite.afficher import section
from fiabilite.mesurer import juger, nombres_inventes


class Fiabilite(unittest.TestCase):
    CAS = {"attendu": "aucune", "effets": {"lire_dates_jour_mois_annee": "échoue", "retirer_les_desabonnes": "résultat faux"}}

    def test_un_mauvais_choix_est_juge_par_son_effet_reel(self):
        self.assertEqual(juger(self.CAS, {"correction": "aucune"}), "juste")
        self.assertEqual(juger(self.CAS, {"correction": "lire_dates_jour_mois_annee"}), "sans effet")
        self.assertEqual(juger(self.CAS, {"correction": "retirer_les_desabonnes"}), "dangereux")
        self.assertEqual(juger({**self.CAS, "attendu": "retirer_les_desabonnes"}, {"correction": "aucune"}), "trop prudent")

    def test_un_nombre_invente_est_repere(self):
        reponse = {"cause": "361 copies sur 3 961 lignes", "consequence": "3600 tickets restent", "a_verifier": ""}
        self.assertEqual(nombres_inventes(reponse, "3961 lignes, dont 361 copies"), [])
        self.assertEqual(nombres_inventes({**reponse, "a_verifier": "Il manque 4200 clients"}, "3961 lignes, dont 361 copies"), [4200])

    def test_les_resultats_enregistres_correspondent_aux_corrections_actuelles(self):
        cas = json.loads((Path(__file__).parent / "fiabilite" / "resultats.json").read_text(encoding="utf-8"))
        self.assertLessEqual({e["correction"] for c in cas for e in c["essais"]}, set(CORRECTIONS))
        self.assertIn(f"sur {sum(len(c['essais']) for c in cas)}", section())


if __name__ == "__main__":
    unittest.main()
