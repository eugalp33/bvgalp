"""Correspondance avec le style (§1, §4, §5, §6).

Deux composantes : la marque (liste de l'utilisateur, sans hiérarchie stricte ni
esthétique unique) et l'adéquation esthétique de la pièce, qui viendra de
l'analyse des photos / inspirations. Une marque hors liste n'est jamais exclue.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .models import Listing
from .profile import GROUP_LABELS, BrandMatch, Config
from .text import contains_phrase, key as text_key

TIER_FRAC = {"coup_de_coeur": 1.0, "preferee": 0.8, "a_decouvrir": 0.55}
UNKNOWN_FRAC = 0.25
BRAND_SHARE = 0.6


@dataclass
class StyleResult:
    frac: float
    brand: BrandMatch | None
    lines: list[str] = field(default_factory=list)
    strengths: list[str] = field(default_factory=list)
    uncertainties: list[str] = field(default_factory=list)


def assess_style(listing: Listing, cfg: Config) -> StyleResult:
    bm = cfg.brands.match(listing.brand, listing.title)
    res = StyleResult(0.0, bm)

    if bm is None:
        brand_frac = UNKNOWN_FRAC
        res.lines.append(f"{listing.brand or 'Marque non identifiée'} : hors de vos listes "
                         "(non exclue, simplement moins prioritaire)")
    else:
        brand_frac = TIER_FRAC[bm.tier]
        via = " — repérée dans le titre" if bm.via == "titre" else ""
        if bm.tier == "coup_de_coeur":
            res.lines.append(f"{bm.name} fait partie de vos coups de cœur{via}")
            res.strengths.append(f"{bm.name}, un de vos coups de cœur")
        elif bm.tier == "preferee":
            univers = GROUP_LABELS.get(bm.group or "", "")
            res.lines.append(f"{bm.name} fait partie de vos marques ({univers}){via}")
            res.strengths.append(f"{bm.name}, dans vos marques")
        else:
            res.lines.append(f"{bm.name} est dans la liste « à découvrir » ({bm.note}) — "
                             f"suggestion non confirmée{via}")

    if listing.style_score is not None:
        aesthetic = max(0.0, min(1.0, listing.style_score))
        comment = f" : {listing.style_comment}" if listing.style_comment else ""
        res.lines.append(f"Adéquation esthétique évaluée à {round(aesthetic * 10)}/10{comment}")
    else:
        aesthetic = 0.5
        res.uncertainties.append("adéquation esthétique non évaluée : à affiner avec vos photos "
                                 "d'inspiration (§6) ou une analyse des photos de l'annonce")

    text = text_key(f"{listing.title} {listing.description}")
    plus = [w for w in cfg.style.get("mots_cles_plus", []) if contains_phrase(text, text_key(w))]
    minus = [w for w in cfg.style.get("mots_cles_moins", []) if contains_phrase(text, text_key(w))]
    if plus:
        aesthetic = min(1.0, aesthetic + 0.1 * len(plus))
        res.lines.append(f"Mots-clés appréciés : {', '.join(plus)}")
    if minus:
        aesthetic = max(0.0, aesthetic - 0.15 * len(minus))
        res.lines.append(f"Mots-clés à éviter : {', '.join(minus)}")

    res.frac = BRAND_SHARE * brand_frac + (1 - BRAND_SHARE) * aesthetic
    return res
