"""État du vêtement (§10, §11)."""
from __future__ import annotations

from dataclasses import dataclass, field

from .models import Listing
from .text import normalize

# (clé, libellé Vinted, fraction des points, écritures reconnues) — du plus précis au moins précis
CONDITIONS = [
    ("neuf_avec_etiquette", "Neuf avec étiquette", 1.0, ("neuf avec etiquette", "new with tags")),
    ("neuf_sans_etiquette", "Neuf sans étiquette", 0.9, ("neuf sans etiquette",
                                                          "new without tags")),
    ("tres_bon_etat", "Très bon état", 0.8, ("tres bon etat", "very good")),
    ("bon_etat", "Bon état", 0.6, ("bon etat", "good")),
    ("satisfaisant", "Satisfaisant", 0.3, ("satisfaisant", "satisfactory", "fair")),
]
DEFECT_PENALTY = 0.1
WEAR_ZONES = {
    "pants": "entrejambe, bas de jambe, ceinture",
    "shorts": "entrejambe, ceinture",
    "top": "poignets, col, bas du vêtement",
    "jacket": "poignets, col, fermetures",
    "shoes": "semelles, talons, intérieur",
}


@dataclass
class ConditionResult:
    key: str | None
    label: str
    frac: float
    defects: list[str] = field(default_factory=list)
    ask_info: list[str] = field(default_factory=list)
    ask_photos: list[str] = field(default_factory=list)


def assess_condition(listing: Listing) -> ConditionResult:
    text = normalize(listing.condition)
    for key, label, frac, patterns in CONDITIONS:
        if text and any(p in text for p in patterns):
            res = ConditionResult(key, label, frac)
            break
    else:
        res = ConditionResult(None, "non précisé", 0.5)
        res.ask_info.append("l'état exact et d'éventuels défauts")

    res.defects = list(listing.defects)
    res.frac = max(0.0, res.frac - DEFECT_PENALTY * len(res.defects))
    if res.key in ("bon_etat", "satisfaisant") and not res.defects:
        zones = WEAR_ZONES.get(listing.category or "", "zones les plus portées")
        res.ask_photos.append(f"des photos des zones d'usure ({zones})")
    return res
