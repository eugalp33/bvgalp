"""Petits utilitaires de texte : normalisation, recherche de mots, formats français."""
from __future__ import annotations

import re
import unicodedata


def normalize(text: object) -> str:
    """Minuscules, sans accents, apostrophes typographiques unifiées."""
    if not text:
        return ""
    decomposed = unicodedata.normalize("NFKD", str(text))
    stripped = "".join(c for c in decomposed if not unicodedata.combining(c))
    return stripped.lower().replace("’", "'").replace("‘", "'")


def key(text: object) -> str:
    """Clé de comparaison : « Arc'teryx » → « arcteryx », « C.P. Company » → « cp company »."""
    t = normalize(text)
    t = re.sub(r"['.]", "", t)
    t = re.sub(r"[^a-z0-9]+", " ", t)
    return " ".join(t.split())


def contains_phrase(text_key: str, phrase_key: str) -> bool:
    """Vrai si `phrase_key` apparaît comme mot(s) entier(s) dans `text_key`."""
    if not phrase_key or not text_key:
        return False
    pattern = rf"(?<![a-z0-9]){re.escape(phrase_key)}(?![a-z0-9])"
    return re.search(pattern, text_key) is not None


def eur(amount: float | None) -> str:
    if amount is None:
        return "?"
    s = f"{amount:,.2f}".replace(",", " ").replace(".", ",")
    return f"{s} €"


def cm(value: float) -> str:
    return f"{round(value, 1):g}".replace(".", ",")


def pct(ratio: float | None) -> str:
    return "?" if ratio is None else f"{round(ratio * 100)} %"


def join_fr(items: list[str]) -> str:
    items = [i for i in items if i]
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " et " + items[-1]


def unique(items: list[str]) -> list[str]:
    seen: set[str] = set()
    out = []
    for item in items:
        if item and item not in seen:
            seen.add(item)
            out.append(item)
    return out
