"""Pipeline complet d'une annonce et notation sur 100 (§10, §11)."""
from __future__ import annotations

from dataclasses import dataclass, field

from .authenticity import SUSPECT, CHECK, AuthResult, assess_authenticity
from .condition import ConditionResult, assess_condition
from .extract import detect_category, extract_measurements
from .fit import FitResult, analyse_fit
from .models import Listing
from .pricing import PriceResult, assess_price
from .profile import Config
from .style import StyleResult, assess_style
from .text import join_fr, unique

CRITERIA_LABELS = {
    "style": "Style",
    "taille_coupe": "Taille & coupe",
    "prix": "Prix",
    "authenticite": "Authenticité",
    "etat": "État",
}
_CRITERIA_PHRASES = {
    "style": "le style",
    "taille_coupe": "l'ajustement (taille et coupe)",
    "prix": "le prix",
    "authenticite": "l'authenticité",
    "etat": "l'état",
}


@dataclass
class Evaluation:
    listing: Listing
    style: StyleResult
    fit: FitResult
    price: PriceResult
    auth: AuthResult
    condition: ConditionResult
    points: dict[str, float]
    maxima: dict[str, float]
    raw_score: float
    score: int
    verdict: str
    alert: bool
    caps: list[str] = field(default_factory=list)
    strengths: list[str] = field(default_factory=list)
    uncertainties: list[str] = field(default_factory=list)
    ask_info: list[str] = field(default_factory=list)
    ask_photos: list[str] = field(default_factory=list)
    reason: str = ""

    def seller_message(self) -> str:
        if not (self.ask_info or self.ask_photos):
            return ""
        parts = [f"Bonjour ! Votre article « {self.listing.title} » m'intéresse."]
        if self.ask_info:
            parts.append(f"Pourriez-vous m'indiquer {join_fr(self.ask_info)} ?")
        if self.ask_photos:
            also = "aussi " if self.ask_info else ""
            parts.append(f"Pourriez-vous {also}m'envoyer {join_fr(self.ask_photos)} ?")
        parts.append("Merci d'avance !")
        return " ".join(parts)


def prepare(listing: Listing) -> Listing:
    """Complète l'annonce : catégorie détectée et mesures extraites de la description."""
    if listing.category is None:
        listing.category = detect_category(listing.title, listing.description) or "other"
    listing.measurements.merge_missing(
        extract_measurements(listing.description, listing.category))
    if listing.category in ("top", "jacket"):
        listing.measurements.rename_length("total", "body_length")
    return listing


def evaluate(listing: Listing, cfg: Config) -> Evaluation:
    prepare(listing)
    style = assess_style(listing, cfg)
    fit = analyse_fit(listing, cfg)
    cond = assess_condition(listing)
    price = assess_price(listing, cond.key, cfg)
    auth = assess_authenticity(listing, style.brand, price, cfg)

    weights = cfg.settings["notation"]
    maxima = {k: float(weights[k]) for k in CRITERIA_LABELS}
    fracs = {"style": style.frac, "taille_coupe": fit.frac, "prix": price.frac,
             "authenticite": auth.frac, "etat": cond.frac}
    points = {k: fracs[k] * maxima[k] for k in CRITERIA_LABELS}
    raw = sum(points.values())

    caps_cfg = weights["plafonds"]
    score, caps = raw, []
    if auth.level == SUSPECT:
        score = min(score, caps_cfg["suspect"])
        caps.append(f"note plafonnée à {caps_cfg['suspect']} : risque de contrefaçon "
                    "(critère d'exclusion)")
    if fit.hard_fail:
        score = min(score, caps_cfg["taille_incompatible"])
        caps.append(f"note plafonnée à {caps_cfg['taille_incompatible']} : taille incompatible")
    if fit.cut_mismatch:
        score = min(score, caps_cfg["coupe_incompatible"])
        caps.append(f"note plafonnée à {caps_cfg['coupe_incompatible']} : coupe éloignée de la "
                    "recherche")
    score = round(score)

    thresholds = weights["verdicts"]
    if auth.level == SUSPECT:
        verdict = "Écarté – risque de contrefaçon"
    elif fit.hard_fail:
        verdict = "Écarté – taille incompatible"
    elif score >= thresholds["excellente_trouvaille"]:
        verdict = "Excellente trouvaille"
    elif score >= thresholds["recommande"]:
        verdict = "Recommandé"
    elif score >= thresholds["a_considerer"]:
        verdict = "À considérer"
    else:
        verdict = "Pas recommandé"
    if auth.level == CHECK and verdict in ("Excellente trouvaille", "Recommandé"):
        verdict += " – sous réserve de vérifications"

    alert = (auth.level != SUSPECT and not fit.hard_fail
             and score >= cfg.settings["alertes"]["seuil"])

    strengths = list(style.strengths)
    strengths += [c.comment for c in fit.checks if c.status == "ok"][:3]
    if price.category in ("excellente affaire", "intéressant"):
        strengths.append(f"prix : {price.category} ({price.basis})")
    strengths += auth.favorable[:2]
    if cond.frac >= 0.8:
        strengths.append(f"état : {cond.label.lower()}")

    uncertainties = list(fit.uncertainties) + list(price.uncertainties) + list(style.uncertainties)
    if auth.level != "Risque faible":
        uncertainties.append(f"authenticité : {auth.level.lower()}")

    if auth.level == SUSPECT:
        reason = "Risque de contrefaçon : " + "; ".join(auth.issues[:3]) + "."
    elif fit.hard_fail:
        reason = f"Taille incompatible : {fit.hard_fail}."
    elif fit.cut_mismatch:
        reason = f"{fit.cut_mismatch[0].upper()}{fit.cut_mismatch[1:]}."
    else:
        ratios = {k: points[k] / maxima[k] for k in CRITERIA_LABELS if maxima[k]}
        good = [_CRITERIA_PHRASES[k] for k, r in sorted(ratios.items(), key=lambda kv: -kv[1])
                if r >= 0.75][:2]
        weak = [_CRITERIA_PHRASES[k] for k, r in sorted(ratios.items(), key=lambda kv: kv[1])
                if r < 0.5][:2]
        bits = []
        if good:
            bits.append(f"porté par {join_fr(good)}")
        if weak:
            bits.append(f"freiné par {join_fr(weak)}")
        reason = (", ".join(bits) or "aucun critère ne se détache").capitalize() + "."

    # Une annonce écartée n'appelle pas de questions sur les mesures : seulement des preuves
    # d'authenticité quand le risque est en cause, rien quand la taille est incompatible.
    ask_info = unique(fit.to_ask + cond.ask_info)
    ask_photos = unique(auth.ask_photos + cond.ask_photos)
    if auth.level == SUSPECT:
        ask_info, ask_photos = [], unique(auth.ask_photos)
    elif fit.hard_fail:
        ask_info, ask_photos = [], []

    return Evaluation(
        listing=listing, style=style, fit=fit, price=price, auth=auth, condition=cond,
        points=points, maxima=maxima, raw_score=raw, score=score, verdict=verdict, alert=alert,
        caps=caps, strengths=unique(strengths), uncertainties=unique(uncertainties),
        ask_info=ask_info, ask_photos=ask_photos, reason=reason,
    )
