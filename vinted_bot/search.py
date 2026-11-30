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
