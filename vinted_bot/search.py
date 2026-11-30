"""Génération de recherches Vinted à partir du profil (§7-A).

Le bot ne fait PAS de scraping : il produit des liens de recherche à ouvrir dans
Vinted. Chaque recherche peut y être sauvegardée (« Sauvegarder la recherche »)
pour recevoir les notifications officielles de Vinted à chaque nouvelle annonce.
"""
from __future__ import annotations

from urllib.parse import urlencode

from .profile import Config

CATEGORIES = ("pantalon", "haut", "veste", "chaussures")
SCOPES = ("coups_de_coeur", "toutes", "a_decouvrir")


def search_url(domain: str, query: str, price_max: float | None = None) -> str:
    params: dict[str, object] = {"search_text": query, "order": "newest_first"}
    if price_max:
        params["price_to"] = price_max
        params["currency"] = "EUR"
    return f"https://{domain}/catalog?{urlencode(params)}"


def build_searches(cfg: Config, scope: str = "coups_de_coeur",
                   category: str | None = None) -> list[tuple[str, list[tuple[str, str]]]]:
    brands = cfg.brands
    if scope == "coups_de_coeur":
        names = brands.names("coup_de_coeur")
    elif scope == "toutes":
        names = brands.names("coup_de_coeur") + brands.names("preferee")
    else:
        names = brands.names("a_decouvrir")

    domain = cfg.search.get("domaine", "www.vinted.fr")
    search_names = cfg.search.get("nom_de_recherche", {})
    keywords = cfg.search.get("mots_cles", {})
    budgets = cfg.search.get("prix_max", {})

    out = []
    for name in names:
        base = search_names.get(name, name)
        if category:
            queries = [f"{base} {kw}" for kw in keywords.get(category, [])] or [base]
            budget = budgets.get(category)
        else:
            queries, budget = [base], None
        out.append((name, [(q, search_url(domain, q, budget)) for q in queries]))
    return out


# ─── Recherches sur mesure et tailles à cocher ───────────────────────────────

CATEGORY_TITLES = {"pantalon": "Pantalons et jeans", "haut": "Hauts (sweats, pulls, t-shirts)",
                   "veste": "Vestes", "chaussures": "Chaussures"}
SECTION_TITLES = (("coup_de_coeur", "Tes coups de cœur — à sauvegarder en premier"),
                  ("preferee", "Tes autres marques"),
                  ("a_decouvrir", "À découvrir (suggestions non confirmées)"))


def size_hints(cfg: Config) -> dict[str, str]:
    """Tailles à cocher dans les filtres Vinted, calculées depuis le profil."""
    from .models import CIRC
    from .text import cm

    hints: dict[str, str] = {}
    pt = cfg.settings["tolerances"]["pantalon"]
    waist = cfg.pants_ref.lookup("waist", CIRC)
    if waist:
        lo, hi = waist[0] * pt["taille_ok"][0], waist[0] * pt["taille_ok"][1]
        w_lo, w_hi = round(lo / 2.54), round(hi / 2.54)
        hint = (f"W{w_lo} à W{w_hi} (FR {w_lo + 10} à {w_hi + 10}) : tour de taille de "
                f"{cm(round(lo))} à {cm(round(hi))} cm, porté avec ceinture")
        hem = cfg.pants_ref.lookup("hem", "flat")
        if hem:
            hint += f" ; bas de jambe d'au moins {cm(round(hem[0] * pt['bas_ok'][0]))} cm à plat"
        hints["pantalon"] = hint
    body = cfg.body
    for key, tol_name in (("haut", "haut"), ("veste", "veste")):
        tol = cfg.settings["tolerances"][tol_name]
        p_lo = (body.chest + tol["aisance_ok"][0]) / 2
        p_hi = (body.chest + tol["aisance_ok"][1]) / 2
        size = str(cfg.tops.get("taille_generique_probable", "L")).upper()
        sizes = size if key == "haut" else f"{size} ou XL"
        hints[key] = (f"{sizes} : aisselle à aisselle de {cm(round(p_lo))} à {cm(round(p_hi))} cm "
                      "à plat")
    hints["chaussures"] = "ta pointure n'est pas encore dans le profil : à ajouter"
    return hints


def tailored_searches(cfg: Config) -> list[tuple[str, str, list[tuple[str, list[tuple[str, str, str]]]]]]:
    """[(niveau, titre de section, [(marque, [(recherche, lien, catégorie)])])]"""
    domain = cfg.search.get("domaine", "www.vinted.fr")
    budgets = cfg.search.get("prix_max", {})
    by_brand: dict[str, list[tuple[str, str, str]]] = {}
    for category, brands in cfg.search.get("ciblees", {}).items():
        for brand, queries in brands.items():
            for q in queries:
                by_brand.setdefault(brand, []).append(
                    (q, search_url(domain, q, budgets.get(category)), category))
    sections = []
    for tier, title in SECTION_TITLES:
        names = [n for n in cfg.brands.names(tier) if n in by_brand]
        if names:
            sections.append((tier, title, [(n, by_brand[n]) for n in names]))
    known = {n for _, _, brands in sections for n, _ in brands}
    others = [(n, qs) for n, qs in by_brand.items() if n not in known]
    if others:
        sections.append(("autre", "Autres recherches", others))
    return sections


def render_search_page(cfg: Config) -> str:
    import html

    hints = size_hints(cfg)
    esc = html.escape
    sections = tailored_searches(cfg)
    total = sum(len(qs) for _, _, brands in sections for _, qs in brands)
    hint_rows = "".join(
        f"<li><strong>{esc(CATEGORY_TITLES[c])}</strong> — {esc(h)}</li>"
        for c, h in hints.items())
    body = []
    for tier, title, brands in sections:
        cards = []
        for brand, queries in brands:
            links = "".join(
                f'<a class="q" href="{esc(url)}" target="_blank" rel="noopener">'
                f'{esc(q)}<span class="tag">{esc(CATEGORY_TITLES[c].split(" ")[0])}</span></a>'
                for q, url, c in queries)
            cards.append(f'<div class="card"><h3>{esc(brand)}</h3><div class="links">{links}'
                         "</div></div>")
        body.append(f'<section class="{tier}"><h2>{esc(title)}</h2>{"".join(cards)}</section>')
    return f"""<!doctype html>
<html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Mes recherches Vinted</title>
<style>
:root {{ --bg:#f6f7f7; --card:#fff; --text:#1c1c1c; --muted:#5f6b6d; --accent:#007782;
        --accent-bg:#e5f3f4; --line:#dde3e4; }}
@media (prefers-color-scheme: dark) {{
  :root {{ --bg:#121616; --card:#1b2122; --text:#eef2f2; --muted:#9aa8aa; --accent:#3cc0cc;
          --accent-bg:#173336; --line:#2b3537; }} }}
* {{ box-sizing:border-box; }}
body {{ margin:0; background:var(--bg); color:var(--text);
       font:16px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif; }}
main {{ max-width:820px; margin:0 auto; padding:24px 16px 64px; }}
h1 {{ margin:0 0 4px; font-size:28px; }}
.sub {{ color:var(--muted); margin:0 0 20px; }}
.box {{ background:var(--card); border:1px solid var(--line); border-radius:12px;
       padding:16px 20px; margin-bottom:16px; }}
.box h2 {{ margin:0 0 8px; font-size:18px; }}
.box ol, .box ul {{ margin:0; padding-left:20px; }}
.box li {{ margin:4px 0; }}
section h2 {{ font-size:20px; margin:32px 0 12px; }}
.card {{ background:var(--card); border:1px solid var(--line); border-radius:12px;
        padding:12px 16px; margin-bottom:10px; }}
.card h3 {{ margin:0 0 8px; font-size:16px; }}
.links {{ display:flex; flex-wrap:wrap; gap:8px; }}
a.q {{ display:inline-flex; align-items:center; gap:8px; padding:6px 12px;
      border-radius:999px; background:var(--accent-bg); color:var(--accent);
      text-decoration:none; font-weight:600; font-size:14px; }}
a.q:hover {{ outline:2px solid var(--accent); }}
a.q:visited {{ opacity:.6; }}
.tag {{ font-weight:400; font-size:12px; color:var(--muted); }}
.a_decouvrir .card {{ border-style:dashed; }}
</style></head>
<body><main>
<h1>Mes recherches Vinted</h1>
<p class="sub">{total} recherches faites pour toi, à partir de ton profil.</p>
<div class="box"><h2>À faire une seule fois</h2><ol>
<li>Clique sur une recherche : elle s'ouvre dans Vinted, triée par nouveautés.</li>
<li>Dans les filtres de Vinted, coche <strong>ta taille</strong> (voir ci-dessous).</li>
<li>Clique sur <strong>« Sauvegarder la recherche »</strong>.</li>
<li>Dans l'appli Vinted sur ton téléphone, active les notifications des recherches
sauvegardées : Vinted te préviendra tout seul à chaque nouvelle annonce.</li>
</ol><p class="sub" style="margin:8px 0 0">Commence par tes coups de cœur. Une annonce
t'intéresse ? Sur ton PC, ouvre-la, fais Ctrl+A puis Ctrl+C, et choisis « 1 » dans le bot.</p>
</div>
<div class="box"><h2>Tes tailles à cocher</h2><ul>{hint_rows}</ul></div>
{"".join(body)}
</main></body></html>
"""
