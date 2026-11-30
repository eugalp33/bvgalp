"""Chargement du profil (profil.toml) et des réglages (reglages.toml)."""
from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .models import FLAT, LENGTH
from .text import cm, contains_phrase, key as text_key

PROJECT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_PROFILE = PROJECT_DIR / "profil.toml"
DEFAULT_SETTINGS = PROJECT_DIR / "reglages.toml"

TIER_LABELS = {
    "coup_de_coeur": "coup de cœur",
    "preferee": "marque préférée",
    "a_decouvrir": "à découvrir (suggestion non confirmée)",
}
GROUP_LABELS = {
    "streetwear": "streetwear, skate et underground",
    "premium": "mode premium, créateurs et silhouettes",
    "outdoor": "sneakers, outdoor et technique",
    "basiques": "basiques et polyvalent",
}
# Valeurs de champ « marque » qui ne désignent pas une vraie marque : on cherche alors dans le titre.
GENERIC_BRANDS = {"", "autre", "other", "sans marque", "no brand", "vintage", "inconnu",
                  "inconnue", "unbranded", "fait main", "aucune"}

_PANTS_WIDTH = {"taille": "waist", "cuisse": "thigh", "genou": "knee", "bas": "hem",
                "hanches": "hips"}
_PANTS_LENGTH = {"totale": "total", "entrejambe": "inseam", "montant": "rise"}


@dataclass(frozen=True)
class Body:
    height: float
    weight: float | None
    chest: float
    waist: float
    hips: float
    inseam: float
    thigh: float
    shoulders: float
    arm_length: float


@dataclass
class PantsReference:
    name: str
    size_label: str
    url: str
    worn: str
    wanted_cut: str
    circumference: dict[str, float]
    flat: dict[str, float]
    lengths: dict[str, float]

    def lookup(self, key: str, method: str) -> tuple[float, bool] | None:
        """Valeur de référence pour (mesure, méthode) et si elle a dû être convertie."""
        if method == LENGTH:
            value = self.lengths.get(key)
            return (value, False) if value is not None else None
        if method == FLAT:
            same, other, factor = self.flat, self.circumference, 0.5
        else:
            same, other, factor = self.circumference, self.flat, 2.0
        if key in same:
            return same[key], False
        if key in other:
            return other[key] * factor, True
        return None


@dataclass(frozen=True)
class TopReference:
    brand: str
    model: str
    size: str
    feedback: str
    good: bool


@dataclass(frozen=True)
class BrandMatch:
    name: str
    tier: str
    group: str | None
    note: str
    via: str   # "marque" ou "titre"


@dataclass
class BrandBook:
    entries: dict[str, tuple[str, str | None, str]]   # nom → (niveau, univers, note)
    aliases: list[tuple[str, str]]                     # (clé d'alias, nom), plus longues d'abord
    high_risk: set[str]

    @classmethod
    def from_profile(cls, marques: dict[str, Any], high_risk_names: list[str]) -> "BrandBook":
        entries: dict[str, tuple[str, str | None, str]] = {}
        for group in GROUP_LABELS:
            for name in marques.get(group, []):
                entries.setdefault(name, ("preferee", group, ""))
        for name in marques.get("coups_de_coeur", []):
            _, group, note = entries.get(name, (None, None, ""))
            entries[name] = ("coup_de_coeur", group, note)
        for name, note in (marques.get("a_decouvrir") or {}).items():
            entries.setdefault(name, ("a_decouvrir", None, note))

        by_key = {text_key(name): name for name in entries}
        alias_map = dict(by_key)
        for name, aliases in (marques.get("alias") or {}).items():
            canonical = by_key.get(text_key(name))
            if canonical is None:
                continue
            for alias in aliases:
                alias_map[text_key(alias)] = canonical
        ordered = sorted(alias_map.items(), key=lambda kv: -len(kv[0]))
        risky = {text_key(n) for n in high_risk_names}
        return cls(entries, ordered, risky)

    def _make(self, name: str, via: str) -> BrandMatch:
        tier, group, note = self.entries[name]
        return BrandMatch(name, tier, group, note, via)

    def match(self, brand: str | None, title: str = "") -> BrandMatch | None:
        brand_k = text_key(brand)
        if brand_k and brand_k not in GENERIC_BRANDS:
            for alias, name in self.aliases:
                if brand_k == alias or contains_phrase(brand_k, alias):
                    return self._make(name, "marque")
            return None  # marque précise mais hors liste : ne pas « deviner » via le titre
        title_k = text_key(title)
        for alias, name in self.aliases:
            if contains_phrase(title_k, alias):
                return self._make(name, "titre")
        return None

    def is_high_risk(self, brand: str | None, match: BrandMatch | None) -> bool:
        keys = {text_key(brand)}
        if match:
            keys.add(text_key(match.name))
        return bool(keys & self.high_risk)

    def names(self, tier: str) -> list[str]:
        return [n for n, (t, _, _) in self.entries.items() if t == tier]


@dataclass
class Config:
    body: Body
    pants_ref: PantsReference
    tops_refs: list[TopReference]
    tops: dict[str, Any]
    brands: BrandBook
    style: dict[str, Any]
    search: dict[str, Any]
    settings: dict[str, Any]


def _read(path: Path) -> dict[str, Any]:
    with open(path, "rb") as fh:
        return tomllib.load(fh)


def _map(values: dict[str, Any], mapping: dict[str, str]) -> dict[str, float]:
    out = {}
    for k, v in values.items():
        if k not in mapping:
            raise ValueError(
                f"Mesure de référence inconnue : « {k} » (attendu : {', '.join(mapping)})"
            )
        if v:
            out[mapping[k]] = float(v)
    return out


def load_config(profile_path: Path | None = None, settings_path: Path | None = None) -> Config:
    prof = _read(profile_path or DEFAULT_PROFILE)
    sett = _read(settings_path or DEFAULT_SETTINGS)

    c = prof["corps"]
    body = Body(
        height=c["taille"], weight=c.get("poids"), chest=c["poitrine"],
        waist=c["tour_de_taille"], hips=c["hanches"], inseam=c["entrejambe"],
        thigh=c["cuisse"], shoulders=c["epaules"], arm_length=c["longueur_bras"],
    )
    pr = prof["pantalon_reference"]
    pants = PantsReference(
        name=pr.get("nom", ""),
        size_label=str(pr.get("taille_etiquette", "")),
        url=pr.get("lien", ""),
        worn=pr.get("porte", ""),
        wanted_cut=pr.get("coupe_recherchee", ""),
        circumference=_map(pr.get("tour_complet", {}), _PANTS_WIDTH),
        flat=_map(pr.get("a_plat", {}), _PANTS_WIDTH),
        lengths=_map(pr.get("longueurs", {}), _PANTS_LENGTH),
    )
    hauts = prof.get("hauts", {})
    tops_refs = [
        TopReference(r["marque"], r["modele"], str(r["taille"]), r.get("retour", ""),
                     bool(r.get("ok", True)))
        for r in hauts.get("references", [])
    ]
    brands = BrandBook.from_profile(
        prof.get("marques", {}),
        sett.get("authenticite", {}).get("marques_tres_contrefaites", []),
    )
    return Config(body, pants, tops_refs, hauts, brands, prof.get("style", {}),
                  prof.get("recherche", {}), sett)


def profile_warnings(cfg: Config) -> list[str]:
    """Points du profil qui méritent une vérification (incohérences probables, trous)."""
    warnings = []
    b = cfg.body
    if b.hips < b.waist + 6:
        warnings.append(
            f"Tour de hanches ({cm(b.hips)} cm) très proche du tour de taille ({cm(b.waist)} cm) : "
            "à remesurer au point le plus large des fesses, pieds joints."
        )
    lengths = cfg.pants_ref.lengths
    total = lengths.get("total")
    if total and "inseam" not in lengths and total < b.inseam + 20:
        warnings.append(
            f"Longueur totale de référence ({cm(total)} cm) courte par rapport à votre entrejambe "
            f"({cm(b.inseam)} cm) pour un pantalon qui casse sur la chaussure avec deux revers : "
            "vérifier qu'elle est mesurée du haut de la ceinture jusqu'en bas, revers dépliés."
        )
    if "inseam" not in lengths:
        warnings.append(
            "Entrejambe du pantalon ARTE non renseigné : beaucoup d'annonces ne donnent que "
            "l'entrejambe, le bot compare alors à votre entrejambe corporel (approximation)."
        )
    if not cfg.pants_ref.url:
        warnings.append("Lien de la fiche produit ARTE non renseigné dans profil.toml.")
    for ref in cfg.tops_refs:
        if cfg.brands.match(ref.brand) is None:
            warnings.append(
                f"{ref.brand} : vous avez une pièce de référence mais la marque n'est dans "
                "aucune de vos listes. L'ajouter ?"
            )
            break
    warnings.append("Pas encore de pointure de référence pour les chaussures (§13).")
    return warnings
