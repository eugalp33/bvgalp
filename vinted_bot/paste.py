"""Lecture d'une page d'annonce Vinted copiée en entier par l'utilisateur (Ctrl+A, Ctrl+C).

Aucune connexion à Vinted : on lit seulement le texte que la personne a copié depuis
son navigateur. La mise en page de Vinted peut changer, donc chaque champ trouvé est
présenté pour confirmation et ce qui manque est demandé.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from .text import normalize

_PRICE = re.compile(r"(?<![\d,.])(\d+(?:[\s.]\d{3})*(?:,\d{1,2})?)\s*€")
_ATTR = re.compile(
    r"^(marque|taille|[ée]tat|couleur|mati[èe]res?|ajout[ée]|emplacement)"
    r"\s*(?:[:\t]\s*|\s+|$)(.*)$", re.I)
_ATTR_FIELDS = {"marque": "marque", "taille": "taille_annoncee", "etat": "etat"}
_OTHER_ATTRS = {"couleur", "matiere", "ajoute", "emplacement"}
_CONDITIONS = {"neuf avec etiquette": "Neuf avec étiquette",
               "neuf sans etiquette": "Neuf sans étiquette",
               "tres bon etat": "Très bon état", "bon etat": "Bon état",
               "satisfaisant": "Satisfaisant"}
_STOP = re.compile(
    r"^(?:envoi|acheter|faire une offre|envoyer un message|poser une question|"
    r"protection acheteurs|articles? (?:du|de ce) membre|articles? similaires|voir tout|"
    r"a propos|evaluations?|signaler|partager|ajouter aux favoris|favoris|suivre|"
    r"derniere connexion|vu(?:e)? pour la derniere|membre)")
_NOISE = re.compile(r"^(?:accueil|hommes?|femmes?|enfants?|vetements|chaussures|accessoires|"
                    r"maison|divertissement|animaux|createurs|vendre|s'inscrire|se connecter|"
                    r"vendre maintenant|rechercher|menu)$")


def _price(text: str) -> float:
    return float(re.sub(r"[\s.]", "", text).replace(",", "."))


def _condition(value: str) -> str | None:
    n = normalize(value)
    for key, label in _CONDITIONS.items():   # « très bon » avant « bon »
        if key in n:
            return label
    return None


@dataclass
class ParsedPage:
    data: dict[str, Any]
    found: list[str] = field(default_factory=list)


def parse_listing_page(text: str) -> ParsedPage:
    lines = [ln.strip() for ln in text.replace("\r", "").split("\n")]
    lines = [ln for ln in lines if ln]
    norm = [normalize(ln) for ln in lines]
    data: dict[str, Any] = {}
    attr_end = -1

    # Caractéristiques : « Marque  Gramicci », « Marque : Gramicci » ou « Marque » puis valeur
    for i, line in enumerate(lines):
        m = _ATTR.match(line)
        if not m:
            continue
        label = normalize(m.group(1)).rstrip("s")
        value, idx = m.group(2).strip(), i
        if not value and i + 1 < len(lines) and not _ATTR.match(lines[i + 1]):
            value, idx = lines[i + 1], i + 1
        if not value:
            continue
        key = _ATTR_FIELDS.get(label)
        if key and key not in data:
            data[key] = value.split("·")[0].strip()
            attr_end = max(attr_end, idx)
        elif not key and attr_end >= 0 and idx - attr_end <= 3:
            attr_end = max(attr_end, idx)   # couleur, ajouté… prolongent le bloc
    if "etat" in data:
        data["etat"] = _condition(data["etat"]) or data["etat"]

    # Prix : celui juste avant le prix « inclut la Protection acheteurs »
    prices = [(i, _price(m.group(1))) for i, ln in enumerate(lines)
              if (m := _PRICE.search(ln))]
    item_idx = None
    protect = next((i for i, n in enumerate(norm) if "inclut" in n and "protection" in n), None)
    if protect is not None:
        protect_price_idx = protect if _PRICE.search(lines[protect]) else protect - 1
        before = [(i, p) for i, p in prices if i < protect_price_idx]
        if before:
            item_idx, data["prix"] = before[-1]
    if item_idx is None:
        for i, p in prices:
            if not re.search(r"envoi|protection|a partir|livraison", norm[i]):
                item_idx, data["prix"] = i, p
                break

    # Envoi : « Envoi à partir de 2,88 € »
    for i, n in enumerate(norm):
        if n.startswith("envoi") or "frais de port" in n or n.startswith("livraison"):
            for j in (i, i + 1):
                if j < len(lines) and (m := _PRICE.search(lines[j])) and _price(m.group(1)) < 30:
                    data["envoi"] = _price(m.group(1))
                    break
            if "envoi" in data:
                break

    # Titre (et résumé « L · Très bon état · Gramicci ») au-dessus du prix
    if item_idx is not None:
        for j in range(item_idx - 1, max(-1, item_idx - 8), -1):
            line, n = lines[j], norm[j]
            if "·" in line:
                for part in (p.strip() for p in line.split("·")):
                    cond = _condition(part)
                    if cond and "etat" not in data:
                        data["etat"] = cond
                    elif not cond and len(part) <= 10 and "taille_annoncee" not in data:
                        data["taille_annoncee"] = part
                continue
            if (_PRICE.search(line) or _ATTR.match(line) or _NOISE.match(n)
                    or not 3 <= len(line) <= 140):
                continue
            data["titre"] = line
            break

    # Description : après le bloc de caractéristiques, jusqu'aux boutons / au vendeur
    desc: list[str] = []
    start = attr_end + 1 if attr_end >= 0 else (item_idx + 1 if item_idx is not None else None)
    if start is not None:
        for line, n in zip(lines[start:], norm[start:]):
            if _STOP.match(n) or _PRICE.search(line) or len(desc) >= 40:
                break
            m = _ATTR.match(line)
            if m and (not m.group(2) or normalize(m.group(1)).rstrip("s") in _OTHER_ATTRS):
                continue   # caractéristique (couleur, ajouté…) et non une mesure du vendeur
            desc.append(line)
    if desc:
        data["description"] = "\n".join(desc)

    if m := re.search(r"(\d+)\s*(?:evaluations?|avis)\b", " ".join(norm)):
        data["vendeur"] = {"evaluations": int(m.group(1))}

    labels = {"titre": "titre", "marque": "marque", "taille_annoncee": "taille",
              "prix": "prix", "etat": "état", "envoi": "envoi", "description": "description"}
    return ParsedPage(data, [label for k, label in labels.items() if data.get(k)])
