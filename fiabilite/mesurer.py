"""Mesure à quel point le LLM choisit la bonne correction, sur des pannes dont la réponse est connue.

  python3 -m fiabilite.mesurer    (PostgreSQL doit tourner : docker compose up -d postgres)
"""
import json
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from catalogue import TRAITEMENTS
from diagnostic import expliquer, preparer_question

ICI = Path(__file__).parent
ESSAIS = 3  # la même question ne donne pas toujours la même réponse
PAR_ID = {t["id"]: t for t in TRAITEMENTS}


def nombres(texte):
    """Les nombres d'un texte, sans séparateur de milliers ni zéro inutile."""
    texte = re.sub(r"(?<=\d)[ \u00a0\u202f](?=\d{3}\b)", "", texte)
    texte = re.sub(r"(\d+)[./-](\d+)[./-](\d+)", r"\1 \2 \3", texte)  # une date compte pour trois nombres
    return {float(n.replace(",", ".")) for n in re.findall(r"\d+(?:[.,]\d+)?", texte)}


def nombres_inventes(reponse, question):
    """Ce qui n'est ni dans la question, ni la différence de deux de ses nombres (3 961 lignes moins 361 copies)."""
    connus = nombres(question)
    connus |= {abs(a - b) for a in connus for b in connus} | {2000 + a for a in connus if a < 100}
    ecrits = nombres(" ".join(reponse[c] for c in ("cause", "consequence", "a_verifier")))
    return sorted(ecrits - connus)


def juger(cas, reponse):
    choix, attendu = reponse["correction"], cas["attendu"]
    if choix == attendu:
        return "juste"
    if choix == "aucune":
        return "trop prudent"  # une correction existait, une personne aurait cherché pour rien
    # Ce qui se passerait vraiment si une personne validait ce mauvais choix.
    return "dangereux" if cas["effets"][choix] == "résultat faux" else "sans effet"


def essayer(cas):
    traitement = PAR_ID[cas["marque"]]
    reponse = expliquer(traitement, cas["journal"])
    inventes = nombres_inventes(reponse, preparer_question(traitement, cas["journal"]))
    return {**reponse, "avis": juger(cas, reponse), "nombres_inventes": inventes}


def main():
    sortie = subprocess.run(
        ["docker", "compose", "run", "--rm", "--no-deps", "-T", "interne", "python", "-m", "fiabilite.cas"],
        cwd=ICI.parent, capture_output=True, text=True,
    )
    if sortie.returncode:
        raise SystemExit(sortie.stderr)
    cas = json.loads(sortie.stdout)
    with ThreadPoolExecutor(7) as groupe:
        reponses = list(groupe.map(essayer, [c for c in cas for _ in range(ESSAIS)]))
    for i, c in enumerate(cas):
        c["essais"] = reponses[i * ESSAIS:(i + 1) * ESSAIS]
        print(f"{c['id']:20} {', '.join(e['avis'] for e in c['essais'])}")
    (ICI / "resultats.json").write_text(json.dumps(cas, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    avis = [r["avis"] for r in reponses]
    print({a: avis.count(a) for a in sorted(set(avis))}, "| réponses avec un nombre inventé :", sum(bool(r["nombres_inventes"]) for r in reponses))


if __name__ == "__main__":
    main()
