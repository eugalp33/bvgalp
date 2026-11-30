"""Authenticité et risque de contrefaçon (§8).

Règle de sécurité : le bot ne certifie JAMAIS qu'un article est authentique.
Il évalue un niveau de risque (« Risque faible », « À vérifier », « Suspect »).
« Suspect » fonctionne comme un critère d'exclusion, pas comme une petite perte
de points.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .models import AUTH_CHECK_LABELS, Listing
from .pricing import PriceResult
from .profile import BrandMatch, Config
from .text import pct

LOW, CHECK, SUSPECT = "Risque faible", "À vérifier", "Suspect"
LEVEL_FRAC = {LOW: 1.0, CHECK: 0.45, SUSPECT: 0.0}
LEVEL_EXPLANATION = {
    LOW: "éléments visibles cohérents avec le modèle — ce n'est pas une garantie d'authenticité",
    CHECK: "photos ou informations importantes manquantes, ou détails ambigus",
    SUSPECT: "plusieurs incohérences ou indices : éviter l'achat ou exiger des preuves",
}
KEY_CHECKS = ("logo", "etiquette", "composition")
ASK_PHOTO = {
    "logo": "un gros plan du logo / de l'imprimé",
    "etiquette": "une photo nette de l'étiquette principale (col ou ceinture)",
    "composition": "une photo de l'étiquette de composition / entretien (recto verso)",
    "code": "une photo de l'étiquette interne avec le code produit",
    "coutures": "un gros plan des coutures et finitions",
    "fermetures": "un gros plan des fermetures / boutons",
}


@dataclass
class AuthResult:
    level: str
    frac: float
    high_risk_brand: bool
    favorable: list[str] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    ask_photos: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def assess_authenticity(listing: Listing, brand: BrandMatch | None, price: PriceResult,
                        cfg: Config) -> AuthResult:
    s = cfg.settings["authenticite"]
    high = cfg.brands.is_high_risk(listing.brand, brand)
    checks = listing.authenticity
    strong: list[str] = []
    weak: list[str] = []
    res = AuthResult(LOW, 1.0, high)

    for check, label in AUTH_CHECK_LABELS.items():
        status = checks.get(check)
        if status == "ok":
            res.favorable.append(f"{label} : conforme aux détails connus du modèle")
        elif status == "douteux":
            weak.append(f"{label} : détail ambigu")
        elif status == "incoherent":
            strong.append(f"{label} : incohérence relevée")
        elif status == "absent" or (status is None and high and check in KEY_CHECKS):
            if check in KEY_CHECKS:
                res.missing.append(f"{label} : pas de photo / information")
            res.ask_photos.append(ASK_PHOTO[check])

    seller = listing.seller
    if seller.bulk_listings:
        strong.append("vendeur proposant en série des pièces très demandées, dans plusieurs "
                      "tailles : schéma typique de revendeur de contrefaçons")
    if seller.reviews is not None:
        if seller.reviews < s["vendeur_min_evaluations"]:
            weak.append(f"vendeur avec très peu d'évaluations ({seller.reviews})")
        elif seller.reviews >= 20 and (seller.rating or 0) >= 4.7:
            res.favorable.append(f"vendeur établi ({seller.reviews} évaluations, "
                                 f"{seller.rating:.1f}/5)".replace(".", ","))
    if seller.rating is not None and seller.reviews and seller.rating < s["vendeur_note_min"]:
        weak.append(f"note vendeur basse ({seller.rating:.1f}/5)".replace(".", ","))
    if (seller.account_age_days is not None
            and seller.account_age_days < s["vendeur_anciennete_min_jours"]):
        weak.append(f"compte vendeur très récent ({seller.account_age_days} jours)")

    if listing.generic_photos:
        (strong if high else weak).append("photos génériques ou reprises d'un site / d'une autre "
                                          "annonce")
    if listing.photos and len(listing.photos) < 3:
        res.missing.append(f"seulement {len(listing.photos)} photo(s)")
        res.ask_photos.append("des photos supplémentaires (portées et de détail)")
    if price.too_good:
        (strong if high else weak).append(
            f"prix anormalement bas ({pct(price.ratio)} de la valeur de marché)")

    key_incoherent = any(checks.get(k) == "incoherent" for k in KEY_CHECKS)
    missing_key = any(checks.get(k) in (None, "absent") for k in KEY_CHECKS)
    if key_incoherent or len(strong) >= 2 or (strong and (weak or (high and missing_key))):
        res.level = SUSPECT
    elif strong or weak or (high and missing_key):
        res.level = CHECK
    else:
        res.level = LOW
        if not checks:
            res.notes.append("marque peu ciblée par la contrefaçon ; photos non examinées en "
                             "détail")
    if high:
        res.notes.append("marque très contrefaite : vérification des étiquettes indispensable")
        if res.level != LOW and res.ask_photos:
            res.ask_photos.append("une preuve d'achat si disponible")

    res.issues = strong + weak
    res.frac = LEVEL_FRAC[res.level]
    return res
