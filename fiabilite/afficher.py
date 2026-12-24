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


def score(nom, avis, note):
    justes = avis.count("juste")
    return f'<li class="arrive"><h3>{nom}</h3><p class="score"><b>{justes}</b> sur {len(avis)}</p><i style="--part:{100 * justes / len(avis):.1f}%"></i><p>{note}</p></li>'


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
    vues, neuves = sum(not c["nouvelle"] for c in cas), sum(c["nouvelle"] for c in cas)
    html = f"""<section class="partie cadre" id="fiabilite" data-justes="{justes}" data-essais="{len(essais)}">
<div class="titre-partie"><h2>L'IA a fait le bon choix <strong>{justes} fois sur {len(essais)}</strong></h2><p>{len(cas)} pannes différentes, {len(cas[0]["essais"])} essais chacune.</p></div>
<ul class="scores nuit">
{score("Première mesure", avant, "L'IA proposait parfois la correction la plus proche, même si elle ne suffisait pas. Les consignes ont été précisées grâce à ces erreurs.")}
{score("Mêmes pannes, nouvelles consignes", connues, f"Ce score est favorable : ces {vues} pannes ont servi à préciser les consignes.")}
{score("Pannes jamais vues", nouvelles, f"{neuves} pannes ajoutées avant la mesure, dont beaucoup de pièges. C'est le score le plus honnête.")}
</ul>
<div class="panneau arrive">
<div class="tableau" aria-hidden="true"><svg class="plaque-large" viewBox="0 0 437 542"><path d="M108 1H436L329 541H1z"/></svg><svg class="dessin objet"><use href="#d-lettre"/></svg></div>
<div class="corps"><h3>Ce que la mesure a appris</h3>
<p>La bonne réponse est fixée avant, puis vérifiée en essayant vraiment chaque correction dans PostgreSQL.</p>
<p>{danger}</p><p>{nombres} Une panne d'un autre genre peut encore la tromper : une personne valide toujours.</p>
{comptes}</div>
<details><summary>Voir les {len(cas)} pannes</summary><ul class="pannes"><li class="tete-liste" aria-hidden="true"><span>Panne</span><span>Bonne réponse</span><span>Essais</span></li>{lignes}</ul></details>
</div>
</section>
<style>
.scores{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:16px}}
.scores li{{display:flex;flex-direction:column;background:#151515;border:1px solid transparent;border-radius:6px;padding:24px}}
:root[data-theme=sombre] .scores li{{border-color:#4d4e51}}
.scores li:last-child{{border-color:transparent!important;background:linear-gradient(rgb(15 15 15/.08) 10%,rgb(15 15 15/.72) 96%),var(--bleu-600)}}
.scores h3{{font-size:18px;line-height:26px;font-weight:300}}
.scores .score{{font-size:22px;line-height:1;margin:22px 0 18px}}.scores .score b{{font-size:72px;font-weight:500;letter-spacing:-.03em}}
.scores i{{height:4px;border-radius:2px;margin-bottom:20px;background:linear-gradient(var(--bleu-400),var(--bleu-400)) 0/var(--part) 100% no-repeat #4d4e51}}
.scores li:last-child i{{background:linear-gradient(#fff,#fff) 0/var(--part) 100% no-repeat rgb(255 255 255/.3)}}
.scores p{{font-size:14px;line-height:20px;color:#c8c9cc}}.scores .score,.scores li:last-child p{{color:#fff}}
.panneau{{position:relative;overflow:hidden;overflow:clip;margin-top:16px;background:var(--feuille);border-radius:6px;padding:40px 56px;font-size:15px;view-timeline-name:--panneau}}
.panneau h3{{font-size:20px;line-height:28px;margin-bottom:20px}}
.panneau .corps{{position:relative;max-width:min(616px,calc(100% - 376px))}}.panneau .corps p+p{{margin-top:12px}}
.panneau .tableau{{position:absolute;top:56px;right:35px;width:437px;height:542px;pointer-events:none}}
.plaque-large,.panneau .objet{{position:absolute;transition:translate 1s var(--ressort)}}
.plaque-large{{inset:0;width:100%;height:100%;fill:var(--cadre-dessin);stroke:var(--bleu-600)}}
.panneau .objet{{top:10px;left:96px;width:270px;height:270px}}
.panneau:hover .plaque-large{{translate:-4px 20px}}.panneau:hover .objet{{translate:0 -18px}}
@supports(animation-timeline:view()){{.panneau .tableau{{animation:glisse linear both;animation-timeline:--panneau}}}}
@keyframes glisse{{from{{transform:translateY(40px)}}to{{transform:translateY(-40px)}}}}
.panneau details{{position:relative;margin-top:28px}}.panneau details[open]{{background:var(--feuille)}}
.panneau details i,.legende i{{display:inline-block;width:16px;height:16px;border-radius:2px;flex:none;background:var(--ok)}}
.panneau i.trop-prudent,.panneau i.sans-effet{{background:none;box-shadow:inset 0 0 0 2px var(--panne)}}
.panneau i.trop-prudent{{box-shadow:inset 0 0 0 2px var(--doux)}}.panneau i.dangereux{{background:var(--panne)}}
.legende{{display:grid;gap:8px;margin-top:24px}}.legende li{{display:flex;gap:10px;align-items:center}}
.pannes{{margin-top:16px}}
.pannes li{{display:grid;grid-template-columns:1fr 1fr 54px;gap:4px 24px;padding:12px 0;border-top:1px solid var(--trait);font-size:14px}}
.tete-liste,.pannes small,.pannes li span:nth-child(2){{color:var(--doux)}}
.pannes small{{display:block;font-size:13px}}.essais{{display:flex;gap:3px}}
@media(max-width:1023px){{.panneau .corps{{max-width:none}}.panneau .tableau{{display:none}}}}
@media(max-width:860px){{.scores{{grid-template-columns:minmax(0,1fr)}}}}
@media(max-width:640px){{.panneau{{padding:28px 20px}}.pannes li{{grid-template-columns:1fr auto}}.pannes li span:nth-child(2){{grid-row:2;grid-column:1/-1}}.tete-liste span:nth-child(2){{display:none!important}}}}
</style>"""
    # Espaces insécables : un guillemet ou un deux-points ne passe jamais seul à la ligne.
    return re.sub(r" (?=[»:;?!])", "\u00a0", html.replace("« ", "«\u00a0"))
