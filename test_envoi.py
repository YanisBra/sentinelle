"""python3 -m unittest"""
import unittest
from collections import Counter

from envoi.evenements import imaginer


def uniques(evenements):
    return {(e["client"], e["genre"], e["messagerie"]) for e in evenements}


class Envoi(unittest.TestCase):
    def test_chaque_client_recoit_une_seule_reponse(self):
        clients = Counter(c for c, genre, _ in uniques(imaginer(1, 5000, True)) if genre in ("envoye", "refuse"))
        self.assertEqual(len(clients), 5000)
        self.assertEqual(max(clients.values()), 1)

    def test_des_messages_arrivent_en_double(self):
        evenements = list(imaginer(1, 5000, False))
        self.assertGreater(len(evenements), len(uniques(evenements)))

    def test_l_incident_ne_touche_que_courrielo_apres_un_cinquieme(self):
        refus = [e for e in imaginer(1, 5000, True) if e["genre"] == "refuse"]
        apres = [e for e in refus if e["client"] > 1000]
        self.assertGreater(sum(e["messagerie"] == "Courrielo" for e in apres) / len(apres), 0.9)
        self.assertLess(len(refus) - len(apres), 30)


if __name__ == "__main__":
    unittest.main()
