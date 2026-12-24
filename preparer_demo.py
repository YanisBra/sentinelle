"""Joue chaque matin possible pour de vrai et enregistre les résultats pour la page.

  python3 preparer_demo.py        relance les traitements, garde les explications enregistrées
  python3 preparer_demo.py --llm   redemande aussi les explications au LLM
"""
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from catalogue import CORRECTIONS, TRAITEMENTS, urgent
from diagnostic import expliquer
from moteur import executer

ICI = Path(__file__).parent
ENREGISTRES = ICI / "diagnostics.json"


def main():
    avec_llm = "--llm" in sys.argv
    if avec_llm:
        # Les trois questions partent en même temps : on attend la plus longue, pas la somme.
        with ThreadPoolExecutor() as groupe:
            reponses = groupe.map(lambda t: expliquer(t, executer(t, panne=True)["journal"]), TRAITEMENTS)
            diagnostics = {t["id"]: r for t, r in zip(TRAITEMENTS, reponses)}
    else:
        diagnostics = json.loads(ENREGISTRES.read_text(encoding="utf-8"))
    resultats = []

    for t in TRAITEMENTS:
        normal = executer(t)
        panne = executer(t, panne=True)
        d = diagnostics[t["id"]]
        corrige = executer(t, panne=True, correction=d["correction"])
        resultats.append(
            {
                **{k: t[k] for k in ("id", "nom", "marque", "heure", "campagne", "canal")},
                "envoi": t["envoi"].isoformat(),
                "urgent": urgent(t),
                "normal": normal,
                "panne": panne,
                "corrige": corrige,
                "diagnostic": {**d, "action": CORRECTIONS[d["correction"]]},
            }
        )
        print(t["marque"], "| normal", normal["destinataires"], "| corrigé", corrige["destinataires"])

    ENREGISTRES.write_text(json.dumps(diagnostics, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    modele = (ICI / "page" / "modele.html").read_text(encoding="utf-8")
    donnees = json.dumps(resultats, ensure_ascii=False).replace("<", "\\u003c")
    (ICI / "page" / "index.html").write_text(modele.replace("/*DONNEES*/[]", donnees), encoding="utf-8")


if __name__ == "__main__":
    main()
