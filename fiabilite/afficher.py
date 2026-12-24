"""Met les résultats de la mesure en forme, pour la page."""
import json
import re
from html import escape
from pathlib import Path

from catalogue import CORRECTIONS

ICI = Path(__file__).parent
# Du meilleur au pire. Une réponse trop prudente fait perdre du temps, une réponse dangereuse fausse un envoi.
SENS = {
    "juste": "bonne réponse",
    "trop prudent": "trop prudent : une correction existait",
    "sans effet": "mauvais choix, sans danger : le traitement s'arrête encore",
    "dangereux": "mauvais choix dangereux : l'envoi partirait avec une liste fausse",
}

# Ce que la mesure a appris, à réécrire si une nouvelle mesure change les erreurs.
LECON = (
    "Le fichier donnait l'accord de tous les clients, même de ceux qui avaient dit non, et l'IA proposait seulement "
    "de retirer les désabonnés. Depuis, une règle simple arrête ce fichier, quelle que soit la réponse de l'IA."
)


def section():
    cas = json.loads((ICI / "resultats.json").read_text(encoding="utf-8"))
    avant = [e["avis"] for c in json.loads((ICI / "premiere_mesure.json").read_text(encoding="utf-8")) for e in c["essais"]]
    nouvelles = [e["avis"] for c in cas if c["nouvelle"] for e in c["essais"]]
    connues = [e["avis"] for c in cas if not c["nouvelle"] for e in c["essais"]]
    essais = [e for c in cas for e in c["essais"]]
    avis = [e["avis"] for e in essais]
    justes, dangereux = avis.count("juste"), (avis + avant).count("dangereux")
    inventes = sum(bool(e["nombres_inventes"]) for e in essais)

    comptes = "".join(
        f'<li><i class="{nom.replace(" ", "-")}"></i>{avis.count(nom)} × {escape(sens)}</li>'
        for nom, sens in SENS.items() if avis.count(nom)
    )
    comptes = f'<ul class="legende">{comptes}</ul>' if justes < len(essais) else ""
    lignes = ""
    for c in sorted(cas, key=lambda c: sum(e["avis"] == "juste" for e in c["essais"])):
        carres = "".join(f'<i class="{e["avis"].replace(" ", "-")}" title="{escape(e["avis"])}"></i>' for e in c["essais"])
        rates = sorted({CORRECTIONS[e["correction"]] for e in c["essais"] if e["avis"] != "juste"})
        detail = f'<small>L\'IA a proposé : {escape("; ".join(rates))}.</small>' if rates else ""
        lignes += (
            f'<li><span>{escape(c["titre"])}{detail}</span><span>{escape(CORRECTIONS[c["attendu"]])}</span>'
            f'<span class="essais" role="img" aria-label="{sum(e["avis"] == "juste" for e in c["essais"])} bonnes réponses sur {len(c["essais"])}">{carres}</span></li>'
        )
    danger = "Aucun de ses mauvais choix, même à la première mesure, n'aurait faussé un envoi." if not dangereux else f"{dangereux} mauvais choix auraient faussé un envoi. {LECON}"
    nombres = "Aucune explication ne contient de nombre inventé." if not inventes else f"{inventes} explication{'s' * (inventes > 1)} sur {len(essais)} contien{'nent' if inventes > 1 else 't'} un nombre qui ne vient pas du journal."
    html = f"""<section class="detail" id="fiabilite">
<h2>L'IA a fait le bon choix {justes} fois sur {len(essais)}</h2>
<p>{len(cas)} pannes différentes, {len(cas[0]["essais"])} essais chacune. La bonne réponse est fixée avant, puis vérifiée en essayant vraiment chaque correction dans PostgreSQL.</p>
<p>À la première mesure, c'était {avant.count("juste")} fois sur {len(avant)} : l'IA proposait parfois la correction la plus proche, même si elle ne suffisait pas. Les consignes ont été précisées grâce à ces erreurs.</p>
<p>Ensuite, sur les mêmes {sum(not c["nouvelle"] for c in cas)} pannes : {connues.count("juste")} sur {len(connues)}. Ce score est favorable, puisqu'elles ont servi à préciser les consignes. Sur {sum(c["nouvelle"] for c in cas)} pannes jamais vues, dont beaucoup de pièges : {nouvelles.count("juste")} sur {len(nouvelles)}.</p>
<p>{danger} {nombres} Une panne d'un autre genre peut encore la tromper : une personne valide toujours.</p>
{comptes}
<details><summary>Voir les {len(cas)} pannes</summary><ul class="pannes"><li class="tete" aria-hidden="true"><span>Panne</span><span>Bonne réponse</span><span>Essais</span></li>{lignes}</ul></details>
</section>
<style>
#fiabilite p{{max-width:68ch}}#fiabilite p+p{{margin-top:12px}}
#fiabilite i{{display:inline-block;width:16px;height:16px;border-radius:2px;flex:none;background:var(--ok)}}
#fiabilite i.trop-prudent,#fiabilite i.sans-effet{{background:none;box-shadow:inset 0 0 0 2px var(--panne)}}
#fiabilite i.trop-prudent{{box-shadow:inset 0 0 0 2px var(--doux)}}#fiabilite i.dangereux{{background:var(--panne)}}
#fiabilite ul{{list-style:none;padding:0}}
#fiabilite .legende{{display:grid;gap:8px;margin:24px 0}}#fiabilite .legende li{{display:flex;gap:10px;align-items:center}}
#fiabilite .pannes{{margin-top:16px}}
#fiabilite .pannes li{{display:grid;grid-template-columns:1fr 1fr 54px;gap:4px 24px;padding:12px 0;border-top:1px solid var(--trait);font-size:15px}}
#fiabilite .tete,#fiabilite small,#fiabilite .pannes li span:nth-child(2){{color:var(--doux)}}
#fiabilite small{{display:block;font-size:14px}}#fiabilite .essais{{display:flex;gap:3px}}
@media(max-width:640px){{#fiabilite .pannes li{{grid-template-columns:1fr auto}}#fiabilite .pannes li span:nth-child(2){{grid-row:2;grid-column:1/-1}}#fiabilite .tete span:nth-child(2){{display:none}}}}
</style>"""
    # Espaces insécables : un guillemet ou un deux-points ne passe jamais seul à la ligne.
    return re.sub(r" (?=[»:;?!])", "\u00a0", html.replace("« ", "«\u00a0"))
