"""Analyse de la taille et de la coupe (§2, §3, §7-B).

La compatibilité de TAILLE (le vêtement se porte-t-il ?) et la compatibilité de
COUPE (volume, largeur, tombé conformes à ce qui est recherché ?) sont évaluées
séparément, comme le demande le cahier des charges.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .models import CIRC, FLAT, MEASURE_LABELS, METHOD_LABELS, Listing
from .profile import Config
from .text import cm, contains_phrase, key as text_key, normalize

POINTS = {"ok": 1.0, "limite": 0.5, "hors_cible": 0.0}

ASK = {
    "waist": "le tour de taille (largeur de la ceinture à plat)",
    "thigh": "la largeur de cuisse à plat (juste sous l'entrejambe)",
    "hem": "la largeur du bas de jambe à plat",
    "total": "la longueur totale (du haut de la ceinture jusqu'en bas)",
    "chest": "la largeur d'aisselle à aisselle à plat",
    "sleeve": "la longueur de manche",
    "body_length": "la longueur dos (du col jusqu'en bas)",
}

PANTS_WIDE = ["baggy", "wide", "wide leg", "large", "ample", "loose", "relaxed", "droit",
              "droite", "straight", "carpenter", "parachute", "oversize", "oversized",
              "jambe large", "coupe large", "balloon"]
PANTS_NARROW = ["skinny", "slim", "tapered", "fusele", "carotte", "ajuste", "cigarette",
                "jogger", "joggers", "cropped", "extra slim"]
TOP_AMPLE = ["oversize", "oversized", "boxy", "ample", "loose", "baggy", "drop shoulder",
             "epaules tombantes"]
TOP_TIGHT = ["slim", "slim fit", "ajuste", "fitted", "pres du corps", "muscle fit", "cropped"]
TOP_REGULAR = ["regular", "regular fit", "coupe classique", "classic fit", "coupe droite"]

PANTS_TEXT = {  # (conforme, plus petit, plus grand)
    "waist": ("taille cohérente avec la référence (portée avec ceinture)",
              "plus serré à la taille que la référence",
              "plus large à la taille que la référence : ceinture indispensable"),
    "thigh": ("volume de cuisse proche de la référence",
              "cuisse plus étroite que la référence",
              "cuisse plus ample que la référence"),
    "knee": ("genou proche de la référence",
             "genou plus étroit que la référence",
             "genou plus ample que la référence"),
    "hem": ("bas aussi large que la référence : pas de resserrement",
            "bas plus resserré que la référence",
            "bas plus large que la référence"),
    "total": ("longueur suffisante pour casser sur la chaussure et faire deux revers",
              "plus court que la référence : casse et double revers compromis",
              "plus long que la référence : revers supplémentaires possibles"),
    "inseam": ("entrejambe suffisant pour casser sur la chaussure avec deux revers",
               "entrejambe court : casse et double revers compromis",
               "entrejambe long : revers supplémentaires possibles"),
}
TAPER_TEXT = {
    "ok": "jambe droite : volume conservé jusqu'en bas",
    "limite": "léger fuselage vers la cheville",
    "hors_cible": "coupe fuselée : resserrée à la cheville",
}


@dataclass
class FitCheck:
    part: str        # "taille" ou "coupe"
    item: str
    detail: str
    status: str      # ok | limite | hors_cible | estimation
    comment: str
    direction: int = 0


@dataclass
class FitResult:
    applicable: bool
    size_frac: float
    cut_frac: float
    size_share: float
    checks: list[FitCheck] = field(default_factory=list)
    to_ask: list[str] = field(default_factory=list)
    uncertainties: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)        # coupe
    size_notes: list[str] = field(default_factory=list)   # taille
    hard_fail: str | None = None      # taille impossible à porter
    cut_mismatch: str | None = None   # coupe nettement à l'opposé de la recherche

    @property
    def frac(self) -> float:
        return self.size_frac * self.size_share + self.cut_frac * (1 - self.size_share)


def _status(value: float, ok: list[float], limit: list[float]) -> tuple[str, int]:
    if ok[0] <= value <= ok[1]:
        return "ok", 0
    direction = -1 if value < ok[0] else 1
    if limit[0] <= value <= limit[1]:
        return "limite", direction
    return "hors_cible", direction


def _weighted(items: list[tuple[float, float]]) -> float:
    total = sum(w for w, _ in items)
    return sum(w * f for w, f in items) / total if total else 0.5


def _found(listing: Listing, words: list[str]) -> list[str]:
    text = text_key(f"{listing.title} {listing.description}")
    return [w for w in words if contains_phrase(text, text_key(w))]


def _gap(base: str, status: str) -> str:
    if status == "limite":
        return f"{base} (écart modéré)"
    if status == "hors_cible":
        return f"{base} (écart important)"
    return base


def _measure(value: float, method: str) -> str:
    suffix = METHOD_LABELS.get(method, "")
    return f"{cm(value)} cm" + (f" {suffix}" if suffix else "")


def _pants_label(label: str | None) -> tuple[int | None, int | None]:
    """Étiquette → (tour de taille en pouces, entrejambe en pouces). Ex. « W34 L32 », « FR 44 »."""
    t = normalize(label)
    waist = length = None
    if m := re.search(r"\bw\s?(\d{2})\b", t):
        waist = int(m.group(1))
    if m := re.search(r"\bl\s?(\d{2})\b", t):
        length = int(m.group(1))
    if waist is None and (m := re.search(r"\bfr\s?(\d{2})\b", t)):
        waist = int(m.group(1)) - 10
    if waist is None and (m := re.search(r"\b(\d{2})\s?[/x]\s?(\d{2})\b", t)):
        waist, length = int(m.group(1)), int(m.group(2))
    if waist is None and (m := re.fullmatch(r"\s*(\d{2})\s*", t)) and 24 <= int(m.group(1)) <= 40:
        waist = int(m.group(1))
    return waist, length


def _label_estimate(res: FitResult, item: str, label: str, estimate: float, target: float,
                    ok: list[float], limit: list[float], texts: tuple[str, str, str]) -> float:
    status, d = _status(estimate / target, ok, limit)
    comment = texts[0] if status == "ok" else _gap(texts[1] if d < 0 else texts[2], status)
    res.checks.append(FitCheck(
        "taille", item, f"étiquette « {label} » ≈ {cm(round(estimate))} cm", "estimation",
        f"{comment} — d'après l'étiquette seule, à confirmer par une mesure", d,
    ))
    return {"ok": 0.6, "limite": 0.4, "hors_cible": 0.1}[status]


# ─── Pantalons et jeans ──────────────────────────────────────────────────────

def analyse_pants(listing: Listing, cfg: Config) -> FitResult:
    ref = cfg.pants_ref
    tol = cfg.settings["tolerances"]["pantalon"]
    tc = cfg.settings["taille_coupe"]
    ms = listing.measurements
    res = FitResult(True, 0.0, 0.0, tc["pantalon_part_taille"])
    miss = tc["mesure_manquante"]

    wide, narrow = _found(listing, PANTS_WIDE), _found(listing, PANTS_NARROW)
    miss_cut = miss
    if wide and not narrow:
        miss_cut = 0.55
        res.notes.append(f"la description évoque une coupe ample ({', '.join(wide)})")
    elif narrow and not wide:
        miss_cut = 0.15
        res.notes.append(f"la description évoque une coupe resserrée ({', '.join(narrow)})")

    def measured(key: str):
        opts = ms.options(key)
        if not opts:
            return None
        for method, value in opts:   # priorité à la méthode qui a une référence native
            found = ref.lookup(key, method)
            if found and not found[1]:
                return method, value, found
        method, value = opts[0]
        return method, value, ref.lookup(key, method)

    def check(key: str, tol_name: str, part: str, method: str, value: float, refval: float,
              converted: bool = False, ref_text: str = "réf.") -> str:
        status, d = _status(value / refval, tol[f"{tol_name}_ok"], tol[f"{tol_name}_limite"])
        detail = f"{_measure(value, method)} vs {cm(refval)} cm " + (
            "réf. (convertie)" if converted else ref_text)
        ok_t, low_t, high_t = PANTS_TEXT[key]
        comment = ok_t if status == "ok" else _gap(low_t if d < 0 else high_t, status)
        res.checks.append(FitCheck(part, MEASURE_LABELS[key], detail, status, comment, d))
        if converted:
            other = METHOD_LABELS[CIRC if method == FLAT else FLAT]
            res.uncertainties.append(
                f"{MEASURE_LABELS[key]} : référence disponible seulement en {other} — "
                "comparaison par conversion (×2 / ÷2), moins fiable"
            )
        if f"{method}:{key}" in ms.inferred:
            res.uncertainties.append(
                f"{MEASURE_LABELS[key]} : méthode supposée ({METHOD_LABELS[method]}) d'après la "
                "valeur — à confirmer avec le vendeur"
            )
        return status

    waist_in, length_in = _pants_label(listing.size_label)

    # Taille : ceinture (60 %) + longueur (40 %)
    size_items: list[tuple[float, float]] = []
    w = measured("waist")
    if w and w[2]:
        method, value, (refval, conv) = w
        status = check("waist", "taille", "taille", method, value, refval, conv)
        around = value * 2 if method == FLAT else value
        if around < cfg.body.waist + tol["marge_taille_corps"]:
            status = "hors_cible"
            res.checks[-1].status = status
            res.checks[-1].comment = (f"trop petit : ≈ {cm(around)} cm de tour pour "
                                      f"{cm(cfg.body.waist)} cm de tour de taille")
            res.hard_fail = (f"tour de taille du pantalon ≈ {cm(around)} cm, trop petit pour "
                             f"votre tour de taille ({cm(cfg.body.waist)} cm)")
        size_items.append((0.6, POINTS[status]))
    else:
        res.to_ask.append(ASK["waist"])
        ref_waist = ref.lookup("waist", CIRC)
        if waist_in and ref_waist:
            size_items.append((0.6, _label_estimate(
                res, "Taille (étiquette)", listing.size_label or "", waist_in * 2.54,
                ref_waist[0], tol["taille_ok"], tol["taille_limite"], PANTS_TEXT["waist"])))
        else:
            size_items.append((0.6, miss))

    t, inseam = measured("total"), measured("inseam")
    if t and t[2]:
        method, value, (refval, _) = t
        size_items.append((0.4, POINTS[check("total", "longueur", "taille", method, value,
                                             refval)]))
    elif inseam:
        method, value, found = inseam
        if found:
            status = check("inseam", "entrejambe", "taille", method, value, found[0])
        else:
            status = check("inseam", "entrejambe", "taille", method, value, cfg.body.inseam,
                           ref_text="(votre entrejambe)")
            res.uncertainties.append(
                "entrejambe comparé à votre entrejambe corporel (approximation) : ajoutez "
                "l'entrejambe du pantalon ARTE au profil"
            )
        size_items.append((0.4, POINTS[status]))
        res.to_ask.append(ASK["total"])
    else:
        res.to_ask.append(ASK["total"])
        if length_in:
            target = ref.lengths.get("inseam", cfg.body.inseam)
            size_items.append((0.4, _label_estimate(
                res, "Longueur (étiquette)", listing.size_label or "", length_in * 2.54, target,
                tol["entrejambe_ok"], tol["entrejambe_limite"], PANTS_TEXT["inseam"])))
        else:
            size_items.append((0.4, miss))

    # Coupe : cuisse, bas, genou + fuselage (rapport bas ÷ cuisse, même méthode uniquement)
    cut_items: list[tuple[float, float]] = []
    for key, tol_name, weight in (("thigh", "cuisse", 0.35), ("hem", "bas", 0.30),
                                  ("knee", "genou", 0.15)):
        found = measured(key)
        if found and found[2]:
            method, value, (refval, conv) = found
            cut_items.append((weight, POINTS[check(key, tol_name, "coupe", method, value,
                                                   refval, conv)]))
        else:
            cut_items.append((weight, miss_cut))
            if key in ASK:
                res.to_ask.append(ASK[key])

    thigh, hem = dict(ms.options("thigh")), dict(ms.options("hem"))
    same = [m for m in (FLAT, CIRC) if m in thigh and m in hem]
    if same:
        m = same[0]
        ratio = hem[m] / thigh[m]
        status, d = _status(ratio, [tol["fuselage_ok"], 99], [tol["fuselage_limite"], 99])
        ref_ratio = next((g["hem"] / g["thigh"] for g in (ref.flat, ref.circumference)
                          if "hem" in g and "thigh" in g), None)
        detail = f"{ratio:.2f}".replace(".", ",") + f" ({METHOD_LABELS[m]})"
        if ref_ratio:
            detail += " vs ≈ " + f"{ref_ratio:.2f}".replace(".", ",") + " réf."
        res.checks.append(FitCheck("coupe", "Fuselage (bas ÷ cuisse)", detail, status,
                                   TAPER_TEXT[status], d))
        cut_items.append((0.20, POINTS[status]))
    elif thigh and hem:
        res.uncertainties.append(
            "cuisse et bas mesurés avec des méthodes différentes : fuselage non calculé "
            "(pas de mélange à plat / tour complet)"
        )
    else:
        cut_items.append((0.20, miss_cut))

    narrow_misses = [c for c in res.checks
                     if c.part == "coupe" and c.status == "hors_cible" and c.direction < 0]
    if len(narrow_misses) >= 2:
        res.cut_mismatch = ("coupe nettement plus étroite / fuselée que la référence ("
                            + ", ".join(c.item.lower() for c in narrow_misses) + ")")

    res.size_frac = _weighted(size_items)
    res.cut_frac = _weighted(cut_items)
    return res


# ─── Hauts et vestes ─────────────────────────────────────────────────────────

_LETTER = re.compile(r"(?<![a-z0-9])(xxxl|xxl|3xl|2xl|xl|xxs|xs|s|m|l)(?![a-z0-9])")


def _letter_size(label: str | None) -> str | None:
    m = _LETTER.search(normalize(label))
    return m.group(1).upper() if m else None


def _top_label(listing: Listing, cfg: Config, res: FitResult) -> float:
    size = _letter_size(listing.size_label)
    if size is None:
        res.checks.append(FitCheck("taille", "Étiquette", listing.size_label or "non renseignée",
                                   "estimation", "taille non interprétable : mesures nécessaires"))
        return 0.2

    brand_k = text_key(listing.brand)
    tokens = set(text_key(f"{listing.model or ''} {listing.title}").split())
    for ref in cfg.tops_refs:
        if text_key(ref.brand) != brand_k:
            continue
        ref_tokens = set(text_key(ref.model).split())
        same_model = ref_tokens and len(ref_tokens & tokens) / len(ref_tokens) >= 0.6
        if same_model and ref.size.upper() == size:
            res.checks.append(FitCheck(
                "taille", "Référence connue", f"{ref.brand} {ref.model} en {ref.size}",
                "ok" if ref.good else "hors_cible",
                f"vous connaissez ce modèle dans cette taille : {ref.feedback.lower()}",
                0 if ref.good else -1,
            ))
            if not ref.good:
                res.hard_fail = (f"vous avez déjà porté ce modèle en {ref.size} : "
                                 f"{ref.feedback.lower()}")
            return 0.95 if ref.good else 0.05
        note = (f"repère {ref.brand} {ref.model} en {ref.size} ({ref.feedback.lower()}) : "
                + ("même modèle, autre taille" if same_model
                   else "propre à ce modèle, non généralisé à la marque"))
        if note not in res.size_notes:
            res.size_notes.append(note)

    probable = str(cfg.tops.get("taille_generique_probable", "L")).upper()
    risky = [str(s).upper() for s in cfg.tops.get("tailles_generiques_risquees", [])]
    if size == probable:
        frac, text = 0.6, f"taille probable pour {cm(cfg.body.chest)} cm de poitrine"
    elif size in risky:
        frac, text = 0.35, "taille à risque (limite de votre gabarit)"
    else:
        frac, text = 0.15, "taille éloignée de votre gabarit habituel"
    res.checks.append(FitCheck("taille", "Étiquette", size, "estimation",
                               f"{text} — estimation générique, à confirmer avec le guide des "
                               "tailles de la marque"))
    return frac


def analyse_top(listing: Listing, cfg: Config, kind: str) -> FitResult:
    tol = cfg.settings["tolerances"]["haut" if kind == "top" else "veste"]
    tc = cfg.settings["taille_coupe"]
    miss = tc["mesure_manquante"]
    body = cfg.body
    ms = listing.measurements
    res = FitResult(True, 0.0, 0.0, tc["haut_part_taille"])
    size_items: list[tuple[float, float]] = []
    cut_items: list[tuple[float, float]] = []

    ample, tight, regular = (_found(listing, TOP_AMPLE), _found(listing, TOP_TIGHT),
                             _found(listing, TOP_REGULAR))
    if ample:
        res.notes.append(f"la description évoque une coupe ample ({', '.join(ample)})")
    if tight:
        res.notes.append(f"la description évoque une coupe près du corps ({', '.join(tight)})")

    chest = ms.options("chest")
    if chest:
        method, value = next(((m, v) for m, v in chest if m == FLAT), chest[0])
        garment = value * 2 if method == FLAT else value
        ease = garment - body.chest
        ease_txt = f"{ease:+g}".replace(".", ",")
        detail = f"{_measure(value, method)} → tour ≈ {cm(garment)} cm, aisance {ease_txt} cm"
        if ease >= tol["aisance_ok"][0]:
            size_status = "ok" if ease <= tol["aisance_limite"][1] else "limite"
        elif ease >= tol["aisance_limite"][0]:
            size_status = "limite"
        else:
            size_status = "hors_cible"
        size_comment = {"ok": "passe sans serrer à la poitrine",
                        "limite": "juste à la poitrine" if ease < tol["aisance_ok"][0]
                        else "très large à la poitrine",
                        "hors_cible": "trop petit à la poitrine"}[size_status]
        res.checks.append(FitCheck("taille", "Poitrine", detail, size_status, size_comment))
        if ease < 0:
            res.hard_fail = "poitrine du vêtement plus petite que votre tour de poitrine"
        cut_status, d = _status(ease, tol["aisance_ok"], tol["aisance_limite"])
        cut_comment = ("aisance intermédiaire, conforme à la coupe recherchée" if cut_status == "ok"
                       else _gap("près du corps" if d < 0 else "ample / oversize", cut_status))
        res.checks.append(FitCheck("coupe", "Aisance", f"{ease_txt} cm", cut_status, cut_comment,
                                   d))
        if f"{method}:chest" in ms.inferred:
            res.uncertainties.append("Poitrine : méthode supposée d'après la valeur — à confirmer")
        size_items.append((0.6, POINTS[size_status]))
        cut_items.append((0.6, POINTS[cut_status]))
    else:
        size_items.append((0.6, _top_label(listing, cfg, res)))
        res.to_ask.append(ASK["chest"])
        if regular and not (ample or tight):
            cut_items.append((0.6, 0.6))
        elif ample or tight:
            cut_items.append((0.6, 0.3 if ample else 0.2))
        else:
            cut_items.append((0.6, miss))

    def linear(key: str, tol_name: str, part: str, weight: float, base: float | None,
               texts: tuple[str, str, str], ask: bool) -> None:
        opts = ms.options(key)
        items = size_items if part == "taille" else cut_items
        if not opts:
            items.append((weight, miss))
            if ask:
                res.to_ask.append(ASK[key])
            return
        value = opts[0][1]
        compared = value - base if base is not None else value
        status, d = _status(compared, tol[f"{tol_name}_ok"], tol[f"{tol_name}_limite"])
        detail = f"{cm(value)} cm" + (f" vs {cm(base)} cm (vous)" if base is not None else "")
        comment = texts[0] if status == "ok" else _gap(texts[1] if d < 0 else texts[2], status)
        res.checks.append(FitCheck(part, MEASURE_LABELS[key], detail, status, comment, d))
        items.append((weight, POINTS[status]))

    linear("shoulders", "epaules", "coupe", 0.4, body.shoulders,
           ("épaules bien placées", "épaules étroites", "épaules larges / tombantes"), False)
    linear("sleeve", "manches", "taille", 0.25, body.arm_length,
           ("longueur de manche adaptée à vos bras", "manches courtes pour vos bras",
            "manches longues"), True)
    linear("body_length", "longueur", "taille", 0.15, None,
           ("longueur de corps adaptée à votre taille", "plutôt court", "plutôt long"), True)

    res.size_frac = _weighted(size_items)
    res.cut_frac = _weighted(cut_items)
    return res


# ─── Autres catégories ───────────────────────────────────────────────────────

def analyse_fit(listing: Listing, cfg: Config) -> FitResult:
    if listing.category == "pants":
        return analyse_pants(listing, cfg)
    if listing.category in ("top", "jacket"):
        return analyse_top(listing, cfg, listing.category)
    res = FitResult(False, 0.5, 0.5, 0.5)
    if listing.category == "shoes":
        res.notes.append("pas encore de pointure de référence dans le profil (§13) : "
                         "taille non évaluée")
        res.uncertainties.append("pointure de référence à ajouter au profil")
    else:
        res.notes.append("catégorie sans référence de coupe pour l'instant : taille et coupe "
                         "non évaluées")
    return res
