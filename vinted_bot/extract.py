"""Extraction de la catégorie et des mesures depuis le texte d'une annonce (§7-A).

Les vendeurs écrivent leurs mesures de mille façons (« cuisse 33 cm à plat »,
« Tour de taille : 88 », « pit to pit 58 »…). Ce module les retrouve et, surtout,
détermine si chaque largeur est donnée À PLAT ou en TOUR COMPLET, sans jamais
mélanger les deux. Quand la méthode n'est pas écrite, elle est déduite de la
valeur et marquée comme « supposée ».
"""
from __future__ import annotations

import re

from .models import CIRC, FLAT, LENGTH, LENGTH_KEYS, Measurements
from .text import normalize


def _word(pattern: str) -> str:
    return rf"(?<![a-z])(?:{pattern})(?![a-z])"


# (clé, motif, strict) par ordre de priorité : les libellés les plus précis d'abord.
# « strict » : le nombre doit suivre immédiatement le libellé (mots ambigus comme « taille »,
# qui désigne aussi la taille de l'étiquette).
_LABELS = [
    ("sleeve", r"longueurs? (?:de |des )?manches?|manches?|sleeves?", False),
    ("inseam", r"longueur interieure|entre[- ]?jambes?|inseam|inside leg", False),
    ("total", r"longueur (?:totale|exterieure)|outseam", False),
    ("rise", r"hauteur (?:de )?fourche|fourche|montant|rise", False),
    ("shoulders", r"largeur (?:des |d')?epaules?|epaules?|shoulders?", False),
    ("chest", r"aisselle a aisselle|aisselles?|dessous de bras|sous[- ]bras|pit to pit|p2p|ptp"
              r"|poitrine|chest|torse", False),
    ("waist", r"tour de taille|largeur (?:de |a la )?taille|taille a plat|ceinture|waistband"
              r"|waist", False),
    ("hips", r"hanches?|bassin|hips?", False),
    ("thigh", r"cuisses?|thighs?", False),
    ("knee", r"genoux?|knees?", False),
    ("hem", r"bas de (?:la )?jambe|ouverture (?:du |de |en )?bas|largeur (?:du |de |en )?bas"
            r"|leg opening|ourlet|chevilles?|hem", False),
    ("waist", r"taille", True),
    ("hem", r"bas", True),
    ("chest_generic", r"largeur", True),
    ("generic_length", r"longueur|length", False),
]
_COMPILED = [(k, re.compile(_word(p)), strict) for k, p, strict in _LABELS]
_ANY_LABEL = re.compile("|".join(_word(p) for _, p, strict in _LABELS if not strict))

_NUMBER = re.compile(
    r"(?P<between>[^\d\n;]{0,25}?)(?P<num>\d{2,3}(?:[.,]\d{1,2})?)(?!\d)"
    r"(?P<unit>\s*(?:cm|mm|€|eur\w*|%|kg|ans?\b|ml|g\b|po\b|in\b|\"|inch\w*))?"
)
_STRICT_BETWEEN = re.compile(r"[\s:=\-–().]*(?:a plat)?[\s:=\-–().]*")

# Au-delà de ces valeurs, une largeur sans méthode précisée est supposée en tour complet.
_FLAT_MAX = {"waist": 60, "hips": 70, "thigh": 45, "knee": 40, "hem": 38, "chest": 80}

_VALID = {
    (FLAT, "waist"): (25, 75), (CIRC, "waist"): (55, 150),
    (FLAT, "hips"): (30, 85), (CIRC, "hips"): (60, 170),
    (FLAT, "thigh"): (15, 55), (CIRC, "thigh"): (35, 110),
    (FLAT, "knee"): (12, 45), (CIRC, "knee"): (28, 90),
    (FLAT, "hem"): (10, 45), (CIRC, "hem"): (22, 90),
    (FLAT, "chest"): (35, 90), (CIRC, "chest"): (70, 180),
    (LENGTH, "total"): (60, 135), (LENGTH, "inseam"): (45, 110), (LENGTH, "rise"): (15, 50),
    (LENGTH, "sleeve"): (15, 95), (LENGTH, "shoulders"): (30, 75),
    (LENGTH, "body_length"): (40, 110),
}


def _resolve(key: str, category: str | None) -> str | None:
    upper_body = category in ("top", "jacket")
    if key == "generic_length":
        return "body_length" if upper_body else "total"
    if key == "chest_generic":
        return "chest" if upper_body else None
    return key


def _context(text: str, start: int, end: int) -> str:
    before = text[max(0, start - 14):start]
    cut = max(before.rfind(c) for c in "\n;,:/|•·0123456789")
    if cut >= 0:
        before = before[cut + 1:]
    # le contexte suivant s'arrête au séparateur ou à la mesure suivante
    after = re.split(r"[\n;,/|•·]|\d", text[end:end + 16])[0]
    after = _ANY_LABEL.split(after)[0]
    return before + text[start:end] + after


def _method(key: str, ctx: str, value: float, global_flat: bool) -> tuple[str, bool]:
    if key in LENGTH_KEYS:
        return LENGTH, False
    if re.search(r"plat|flat|largeur|width", ctx):
        return FLAT, False
    if re.search(r"tour|circonf|circumference|complet", ctx):
        return CIRC, False
    looks_flat = value <= _FLAT_MAX[key]
    if global_flat and looks_flat:
        return FLAT, False
    return (FLAT if looks_flat else CIRC), True


def extract_measurements(text: str, category: str | None = None) -> Measurements:
    t = normalize(text)
    out = Measurements()
    if not t.strip():
        return out
    global_flat = re.search(_word(r"a plat|flat"), t) is not None
    consumed: list[tuple[int, int]] = []
    for key, rx, strict in _COMPILED:
        target = _resolve(key, category)
        if target is None:
            continue
        for label in rx.finditer(t):
            if any(label.start() < e and s < label.end() for s, e in consumed):
                continue
            nm = _NUMBER.match(t, label.end())
            if nm is None:
                continue
            between = nm.group("between")
            if strict and not _STRICT_BETWEEN.fullmatch(between):
                continue
            if not strict and _ANY_LABEL.search(between):
                continue
            unit = (nm.group("unit") or "").strip()
            if unit and unit != "cm":
                continue
            if out.has(target):
                continue
            value = float(nm.group("num").replace(",", "."))
            method, inferred = _method(target, _context(t, label.start(), nm.end()), value,
                                       global_flat)
            lo, hi = _VALID.get((method, target), (0, 1000))
            if not lo <= value <= hi:
                continue
            out.set(method, target, value, inferred=inferred, from_text=True)
            consumed.append((label.start(), nm.end()))
    return out


# (catégorie, mots forts = noms de vêtements, mots faibles = indices)
_CATEGORY_RULES = [
    ("shorts", r"shorts?(?![ -]sleeves?)|bermudas?", None),
    ("pants", r"pantalons?|jeans?|trousers|pants?|sweatpants|trackpants|joggings?|joggers?"
              r"|chinos?", r"cargos?|baggy|carpenter|denim|ripstop"),
    ("top", r"pulls?|pull-over|pullover|sweats?|sweatshirts?|hoodies?|t-shirts?|tshirts?"
            r"|tee-shirts?|tees?|chemises?|shirts?|polos?|cardigans?|crewnecks?|longsleeves?"
            r"|mailles?|knit|knitwear|jumpers?|sweaters?|gilets?", r"fleece|polaire"),
    ("jacket", r"vestes?|jackets?|blousons?|manteaux?|coats?|parkas?|doudounes?|puffers?"
               r"|anoraks?|coupe-vent|windbreakers?|overshirts?|surchemises?|bombers?|trench",
     None),
    ("shoes", r"sneakers?|baskets?|chaussures?|shoes?|boots?|bottes?|bottines?|trainers?"
              r"|derbys?|derbies|mocassins?|sandales?|mules?|runners?", None),
]
_CATEGORY_COMPILED = [
    (cat, re.compile(_word(strong)), re.compile(_word(weak)) if weak else None)
    for cat, strong, weak in _CATEGORY_RULES
]


def detect_category(title: str, description: str = "") -> str | None:
    """Catégorie d'après le premier nom de vêtement du titre, puis de la description."""
    for raw in (title, description):
        text = normalize(raw).replace("sweat pants", "sweatpants").replace("track pants",
                                                                            "trackpants")
        for strength in (1, 2):
            best: tuple[int, str] | None = None
            for cat, strong, weak in _CATEGORY_COMPILED:
                rx = strong if strength == 1 else weak
                if rx is None:
                    continue
                m = rx.search(text)
                if m and (best is None or m.start() < best[0]):
                    best = (m.start(), cat)
            if best:
                return best[1]
    return None
