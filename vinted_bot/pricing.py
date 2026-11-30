"""Évaluation du prix et de la bonne affaire (§9).

Valeur de marché : médiane d'annonces comparables si on en a au moins deux ;
sinon estimation grossière à partir du prix neuf (décote selon l'état × rareté).
Les frais (protection acheteur + envoi) sont inclus dans le coût total.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from statistics import median

from .models import Listing
from .profile import Config
from .text import eur, normalize, pct

CATEGORY_FRAC = {
    "excellente affaire": 1.0,
    "intéressant": 0.8,
    "correct": 0.6,
    "trop cher": 0.3,
    "mauvaise affaire": 0.1,
}
_ORDER = list(CATEGORY_FRAC)


@dataclass
class PriceResult:
    frac: float
    category: str | None = None
    price: float | None = None
    fees: float | None = None
    shipping: float | None = None
    shipping_estimated: bool = False
    total: float | None = None
    market_value: float | None = None
    basis: str = ""
    ratio: float | None = None
    offer: float | None = None
    offer_note: str = ""
    too_good: bool = False
    notes: list[str] = field(default_factory=list)
    uncertainties: list[str] = field(default_factory=list)


def _worst(a: str | None, b: str) -> str:
    if a is None:
        return b
    return a if _ORDER.index(a) >= _ORDER.index(b) else b


def assess_price(listing: Listing, condition_key: str | None, cfg: Config) -> PriceResult:
    p, f = cfg.settings["prix"], cfg.settings["frais"]
    if listing.price is None:
        return PriceResult(0.5, basis="prix non renseigné",
                           uncertainties=["prix de l'annonce non renseigné"])

    price = listing.price
    fees = round(f["protection_acheteur_fixe"] + f["protection_acheteur_taux"] * price, 2)
    shipping = listing.shipping if listing.shipping is not None else f["envoi_estime"]
    res = PriceResult(0.5, price=price, fees=fees, shipping=shipping,
                      shipping_estimated=listing.shipping is None,
                      total=round(price + fees + shipping, 2))

    mk = listing.market
    comps = sorted(c for c in mk.comparables if c > 0)
    rarity = normalize(mk.rarity or "commune")
    rarity_mult = p["rarete"].get(rarity, 1.0)
    retail = mk.retail_price or mk.current_retail_price
    from_comps = len(comps) >= 2

    if from_comps:
        res.market_value = round(median(comps), 2)
        res.basis = f"médiane de {len(comps)} annonces comparables"
        res.ratio = price / res.market_value   # prix affiché contre prix affichés
    elif retail:
        coef = p["decote"].get(condition_key or "bon_etat", 0.35)
        res.market_value = round(retail * coef * rarity_mult, 2)
        res.basis = (f"estimation : prix neuf {eur(retail)} × {coef:g} (état)"
                     + (f" × {rarity_mult:g} (rareté)" if rarity_mult != 1 else ""))
        res.ratio = res.total / res.market_value   # coût total contre valeur estimée
        res.uncertainties.append("valeur de marché estimée depuis le prix neuf : ajouter des "
                                 "annonces comparables pour fiabiliser")
        if len(comps) == 1:
            res.notes.append(f"une seule annonce comparable ({eur(comps[0])}) : insuffisant")
    else:
        res.basis = "aucune référence de prix (ni prix neuf, ni annonces comparables)"
        res.uncertainties.append("prix non évalué : renseigner le prix neuf ou des annonces "
                                 "comparables")

    if res.ratio is not None:
        s = p["seuils"]
        if res.ratio <= s["excellente_affaire"]:
            res.category = "excellente affaire"
        elif res.ratio <= s["interessant"]:
            res.category = "intéressant"
        elif res.ratio <= s["correct"]:
            res.category = "correct"
        elif res.ratio <= s["trop_cher"]:
            res.category = "trop cher"
        else:
            res.category = "mauvaise affaire"
        res.too_good = res.ratio < s["trop_beau_pour_etre_vrai"]

    new_now = mk.current_retail_price or mk.retail_price
    if new_now and rarity_mult == 1.0 and res.total is not None:
        if res.total > new_now * 1.1:
            res.category = _worst(res.category, "mauvaise affaire")
            res.notes.append(f"coût total supérieur au prix neuf ({eur(new_now)})")
        elif res.total >= new_now:
            res.category = _worst(res.category, "trop cher")
            res.notes.append(f"coût total au niveau du prix neuf ({eur(new_now)})")

    if res.category:
        res.frac = CATEGORY_FRAC[res.category]

    # Marge de négociation (heuristique)
    if res.market_value is None:
        res.offer = round(price * 0.88)
        res.offer_note = (f"offre possible ≈ {eur(res.offer)} (marge habituelle de 10 à 15 %, "
                          "sans référence de marché)")
    elif res.category == "excellente affaire":
        res.offer_note = "prix déjà très bas : négocier peu, au risque de perdre l'article"
    else:
        target = res.market_value * 0.85
        if not from_comps:
            target -= res.total - price   # la valeur estimée inclut les frais
        offer = round(max(price * 0.75, min(price * 0.9, target)))
        if offer >= price:
            res.offer_note = "peu de marge : prix déjà dans le bas du marché"
        else:
            res.offer = offer
            res.offer_note = f"offre suggérée ≈ {eur(offer)} (−{pct(1 - offer / price)})"
    return res
