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
from fiabilite.afficher import section
from moteur import executer

ICI = Path(__file__).parent
ENREGISTRES = ICI / "diagnostics.json"


def main():
    avec_llm = "--llm" in sys.argv
    if avec_llm:
        # Les questions partent par cinq.
        with ThreadPoolExecutor(5) as groupe:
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
                **{k: t[k] for k in ("id", "nom", "marque", "heure", "campagne", "canal", "depart")},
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
    # La page en ligne n'a pas de base : elle montre le mois d'historique lu une fois dans PostgreSQL.
    mois = json.loads((ICI / "historique" / "enregistre.json").read_text(encoding="utf-8"))
    historique = (ICI / "page" / "historique.html").read_text(encoding="utf-8").replace(
        "/*HISTORIQUE*/null", json.dumps(mois, ensure_ascii=False).replace("<", "\\u003c")
    )
    page = modele.replace("/*DONNEES*/[]", donnees).replace("<!--ENVOI-->", historique).replace("<!--FIABILITE-->", section())
    (ICI / "page" / "index.html").write_text(page, encoding="utf-8")
    # La version à envoyer dit à qui le projet s'adresse. Comme le logo, elle reste hors du dépôt.
    logo = ICI / "page" / "prive" / "logo.svg"
    if logo.exists():
        pour = "préparé pour " + logo.read_text(encoding="utf-8")
        (logo.parent / "en_ligne.html").write_text(page.replace("<!--POUR-->", pour), encoding="utf-8")


if __name__ == "__main__":
    main()
