"""Structures de données : annonce, mesures, vendeur, marché.

Le format d'entrée d'une annonce (JSON) est décrit dans le README. Les clés
françaises sont la référence ; quelques équivalents anglais sont acceptés.
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from typing import Any

from .text import normalize

# Méthodes de mesure — jamais mélangées entre elles.
FLAT, CIRC, LENGTH = "flat", "circumference", "length"
METHOD_LABELS = {FLAT: "à plat", CIRC: "tour complet", LENGTH: ""}

LENGTH_KEYS = frozenset({"total", "inseam", "rise", "shoulders", "sleeve", "body_length"})
WIDTH_KEYS = frozenset({"waist", "hips", "thigh", "knee", "hem", "chest"})

MEASURE_LABELS = {
    "waist": "Taille / ceinture",
    "hips": "Hanches",
    "thigh": "Cuisse",
    "knee": "Genou",
    "hem": "Ouverture du bas",
    "total": "Longueur totale",
    "inseam": "Entrejambe",
    "rise": "Montant",
    "chest": "Poitrine",
    "shoulders": "Épaules",
    "sleeve": "Manches",
    "body_length": "Longueur du corps",
}

MEASURE_ALIASES = {
    **{k: k for k in MEASURE_LABELS},
    "taille": "waist", "ceinture": "waist", "tour_de_taille": "waist",
    "hanches": "hips", "hip": "hips",
    "cuisse": "thigh", "genou": "knee",
    "bas": "hem", "ouverture_bas": "hem", "bas_de_jambe": "hem", "leg_opening": "hem",
    "longueur": "total", "longueur_totale": "total", "totale": "total",
    "outseam": "total",
    "entrejambe": "inseam", "montant": "rise",
    "poitrine": "chest", "aisselle_aisselle": "chest", "aisselle_a_aisselle": "chest",
    "pit_to_pit": "chest",
    "epaules": "shoulders", "manches": "sleeve", "manche": "sleeve",
    "longueur_corps": "body_length", "longueur_dos": "body_length",
}

GROUP_ALIASES = {
    "a_plat": FLAT, "plat": FLAT, "flat": FLAT,
    "tour_complet": CIRC, "circonference": CIRC, "tour": CIRC, "circumference": CIRC,
    "longueurs": LENGTH, "longueur": LENGTH, "length": LENGTH,
}

CATEGORY_LABELS = {
    "pants": "Pantalon / jean",
    "top": "Haut",
    "jacket": "Veste / manteau",
    "shoes": "Chaussures",
    "shorts": "Short",
    "other": "Autre",
}
CATEGORY_ALIASES = {
    **{k: k for k in CATEGORY_LABELS},
    "pantalon": "pants", "pantalons": "pants", "jean": "pants", "jeans": "pants",
    "haut": "top", "hauts": "top", "pull": "top", "sweat": "top", "t-shirt": "top",
    "t_shirt": "top", "maille": "top",
    "veste": "jacket", "vestes": "jacket", "manteau": "jacket",
    "chaussures": "shoes", "sneakers": "shoes",
    "short": "shorts", "autre": "other",
}

AUTH_CHECK_LABELS = {
    "logo": "Logo / imprimé",
    "etiquette": "Étiquette principale",
    "composition": "Étiquette de composition / entretien",
    "code": "Code ou référence produit",
    "coutures": "Coutures et finitions",
    "fermetures": "Fermetures, boutons, rivets",
}
AUTH_CHECK_ALIASES = {
    **{k: k for k in AUTH_CHECK_LABELS},
    "etiquette_principale": "etiquette", "label": "etiquette",
    "etiquette_composition": "composition", "care_label": "composition",
    "code_produit": "code", "reference": "code",
    "finitions": "coutures", "stitching": "coutures",
    "boutons": "fermetures", "hardware": "fermetures",
}
AUTH_STATUS_ALIASES = {
    "ok": "ok", "coherent": "ok", "conforme": "ok",
    "absent": "absent", "manquant": "absent", "missing": "absent",
    "douteux": "douteux", "ambigu": "douteux", "ambiguous": "douteux",
    "incoherent": "incoherent", "inconsistent": "incoherent", "suspect": "incoherent",
}


def _get(d: dict[str, Any], *keys: str, default: Any = None) -> Any:
    for k in keys:
        if k in d and d[k] is not None and d[k] != "":
            return d[k]
    return default


def _norm_key(value: object) -> str:
    return normalize(value).strip().replace(" ", "_").replace("-", "_")


def _float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    return float(str(value).replace(",", "."))


def _int(value: Any) -> int | None:
    return None if value is None or value == "" else int(value)


@dataclass
class Measurements:
    """Mesures d'un vêtement, rangées par méthode : à plat, tour complet, longueurs."""

    flat: dict[str, float] = field(default_factory=dict)
    circumference: dict[str, float] = field(default_factory=dict)
    length: dict[str, float] = field(default_factory=dict)
    inferred: set[str] = field(default_factory=set)   # "flat:waist" : méthode supposée
    from_text: set[str] = field(default_factory=set)  # extraite de la description

    def group(self, method: str) -> dict[str, float]:
        return {FLAT: self.flat, CIRC: self.circumference, LENGTH: self.length}[method]

    def set(self, method: str, key: str, value: float, *, inferred: bool = False,
            from_text: bool = False) -> None:
        if key in LENGTH_KEYS:
            method = LENGTH
        elif method == LENGTH:
            raise ValueError(
                f"« {key} » est une largeur : la ranger dans « a_plat » ou « tour_complet »"
            )
        self.group(method)[key] = float(value)
        tag = f"{method}:{key}"
        if inferred:
            self.inferred.add(tag)
        if from_text:
            self.from_text.add(tag)

    def options(self, key: str) -> list[tuple[str, float]]:
        return [(m, self.group(m)[key]) for m in (FLAT, CIRC, LENGTH) if key in self.group(m)]

    def has(self, key: str) -> bool:
        return bool(self.options(key))

    def items(self):
        for method in (FLAT, CIRC, LENGTH):
            for key, value in self.group(method).items():
                yield method, key, value

    def is_empty(self) -> bool:
        return not any(True for _ in self.items())

    def merge_missing(self, other: "Measurements") -> None:
        """Ajoute les mesures de `other` dont la clé est absente (les mesures explicites priment)."""
        for method, key, value in other.items():
            if not self.has(key):
                tag = f"{method}:{key}"
                self.set(method, key, value, inferred=tag in other.inferred,
                         from_text=tag in other.from_text)

    def rename_length(self, old: str, new: str) -> None:
        if old in self.length and new not in self.length:
            self.length[new] = self.length.pop(old)
            for tags in (self.inferred, self.from_text):
                if f"{LENGTH}:{old}" in tags:
                    tags.discard(f"{LENGTH}:{old}")
                    tags.add(f"{LENGTH}:{new}")

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> "Measurements":
        ms = cls()
        for group_name, values in (data or {}).items():
            method = GROUP_ALIASES.get(_norm_key(group_name))
            if method is None:
                raise ValueError(
                    f"Groupe de mesures inconnu : « {group_name} » "
                    "(attendu : a_plat, tour_complet, longueurs)"
                )
            for name, value in (values or {}).items():
                if value is None or value == "":
                    continue
                k = MEASURE_ALIASES.get(_norm_key(name))
                if k is None:
                    raise ValueError(f"Mesure inconnue : « {name} »")
                ms.set(method, k, _float(value))
        return ms


@dataclass
class Seller:
    reviews: int | None = None
    rating: float | None = None
    account_age_days: int | None = None
    bulk_listings: bool = False   # mêmes pièces très demandées en série / toutes tailles
    notes: str = ""

    @classmethod
    def from_dict(cls, d: dict[str, Any] | None) -> "Seller":
        d = d or {}
        return cls(
            reviews=_int(_get(d, "evaluations", "reviews")),
            rating=_float(_get(d, "note", "rating")),
            account_age_days=_int(_get(d, "anciennete_jours", "account_age_days")),
            bulk_listings=bool(_get(d, "annonces_en_serie", "bulk_listings", default=False)),
            notes=str(_get(d, "notes", default="")),
        )


@dataclass
class Market:
    retail_price: float | None = None           # prix neuf d'origine
    current_retail_price: float | None = None   # prix neuf actuel
    comparables: list[float] = field(default_factory=list)  # annonces d'occasion comparables
    rarity: str | None = None                   # commune / recherchee / rare

    @classmethod
    def from_dict(cls, d: dict[str, Any] | None) -> "Market":
        d = d or {}
        return cls(
            retail_price=_float(_get(d, "prix_neuf", "retail_price")),
            current_retail_price=_float(_get(d, "prix_neuf_actuel", "current_retail_price")),
            comparables=[float(x) for x in (_get(d, "comparables", default=[]) or [])],
            rarity=_get(d, "rarete", "rarity"),
        )


@dataclass
class Listing:
    title: str
    id: str = ""
    url: str | None = None
    brand: str | None = None
    model: str | None = None
    category: str | None = None
    size_label: str | None = None
    price: float | None = None
    shipping: float | None = None
    condition: str | None = None
    description: str = ""
    photos: list[str] = field(default_factory=list)
    generic_photos: bool = False
    measurements: Measurements = field(default_factory=Measurements)
    seller: Seller = field(default_factory=Seller)
    market: Market = field(default_factory=Market)
    authenticity: dict[str, str] = field(default_factory=dict)
    defects: list[str] = field(default_factory=list)
    style_score: float | None = None   # 0–1, fourni par une analyse photo / manuelle
    style_comment: str = ""

    def __post_init__(self) -> None:
        if not self.id:
            basis = self.url or f"{self.title}|{self.brand}|{self.size_label}"
            self.id = hashlib.sha1(basis.encode("utf-8")).hexdigest()[:12]

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Listing":
        title = _get(d, "titre", "title")
        if not title:
            raise ValueError("Annonce sans titre (champ « titre »)")

        category = None
        raw_cat = _get(d, "categorie", "category")
        if raw_cat:
            category = CATEGORY_ALIASES.get(normalize(raw_cat).strip())
            if category is None:
                raise ValueError(
                    f"Catégorie inconnue : « {raw_cat} » "
                    "(pantalon, haut, veste, chaussures, short, autre)"
                )

        auth: dict[str, str] = {}
        for k, v in (_get(d, "authenticite", "authenticity", default={}) or {}).items():
            if v is None or v == "":
                continue
            check = AUTH_CHECK_ALIASES.get(_norm_key(k))
            status = AUTH_STATUS_ALIASES.get(_norm_key(v))
            if check is None:
                raise ValueError(
                    f"Contrôle d'authenticité inconnu : « {k} » ({', '.join(AUTH_CHECK_LABELS)})"
                )
            if status is None:
                raise ValueError(
                    f"Statut inconnu pour « {k} » : « {v} » (ok, absent, douteux, incoherent)"
                )
            auth[check] = status

        style = _get(d, "style", default={}) or {}
        score = _float(style.get("note", style.get("score")))
        if score is not None:
            score = score / 100 if score > 10 else score / 10 if score > 1 else score

        size = _get(d, "taille_annoncee", "size")
        url = _get(d, "lien", "url")
        item_id = _get(d, "id", default="")
        if not item_id and url and (m := re.search(r"/items/(\d+)", str(url))):
            item_id = m.group(1)   # même annonce Vinted → même identifiant dans l'historique
        return cls(
            id=str(item_id),
            title=str(title),
            url=url,
            brand=_get(d, "marque", "brand"),
            model=_get(d, "modele", "model"),
            category=category,
            size_label=None if size is None else str(size),
            price=_float(_get(d, "prix", "price")),
            shipping=_float(_get(d, "envoi", "shipping")),
            condition=_get(d, "etat", "condition"),
            description=str(_get(d, "description", default="")),
            photos=list(_get(d, "photos", default=[]) or []),
            generic_photos=bool(_get(d, "photos_generiques", "generic_photos", default=False)),
            measurements=Measurements.from_dict(_get(d, "mesures", "measurements", default={})),
            seller=Seller.from_dict(_get(d, "vendeur", "seller", default={})),
            market=Market.from_dict(_get(d, "marche", "market", default={})),
            authenticity=auth,
            defects=list(_get(d, "defauts", "defects", default=[]) or []),
            style_score=score,
            style_comment=str(style.get("commentaire", style.get("comment", "")) or ""),
        )
