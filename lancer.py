"""Menu du bot Vinted, sans ligne de commande.

Double-cliquer sur « Lancer le bot.bat » (ou sur ce fichier) : un menu s'ouvre et
pose des questions simples.
"""
from __future__ import annotations

import html
import json
import os
import re
import subprocess
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
os.chdir(HERE)
sys.path.insert(0, str(HERE))

ANNONCES = HERE / "annonces"
FICHES = HERE / "fiches"
PROFIL = HERE / "profil.toml"

ETATS = {"1": "Neuf avec étiquette", "2": "Neuf sans étiquette", "3": "Très bon état",
         "4": "Bon état", "5": "Satisfaisant"}
CATEGORIES = {"1": "pantalon", "2": "haut", "3": "veste", "4": "chaussures", "5": "autre"}
PHOTO_STATUS = {"o": "ok", "n": "absent", "x": "incoherent", "?": "douteux"}

MENU = """
════════════════════════════════════════════
               BOT VINTED
════════════════════════════════════════════
  1. Analyser une nouvelle annonce
  2. Vérifier vite les mesures d'une annonce
  3. Réanalyser toutes mes annonces enregistrées
  4. Ouvrir les liens de recherche Vinted
  5. Voir mon profil
  6. Modifier mon profil (Bloc-notes)
  7. Tester sur les annonces d'exemple
  0. Quitter
════════════════════════════════════════════"""


# ─── Petites aides pour poser des questions ──────────────────────────────────

def ask(question: str) -> str:
    return input(f"{question} ").strip()


def ask_number(question: str) -> float | None:
    while True:
        rep = ask(question).replace("€", "").replace(",", ".").strip()
        if not rep:
            return None
        try:
            return float(rep)
        except ValueError:
            print("   → Tape juste un nombre (ex. 45), ou Entrée pour passer.")


def ask_numbers(question: str) -> list[float]:
    return [float(n.replace(",", ".")) for n in re.findall(r"\d+(?:[.,]\d+)?", ask(question))]


def ask_text(question: str) -> str:
    print(question)
    print("   (colle le texte, puis tape  fin  sur une nouvelle ligne et Entrée ;"
          " Entrée tout de suite pour passer)")
    lines: list[str] = []
    empty = 0
    while True:
        line = input()
        if line.strip().lower() == "fin":
            break
        if not line.strip():
            if not lines:
                return ""
            empty += 1
            if empty >= 2:
                break
        else:
            empty = 0
        lines.append(line)
    return "\n".join(lines).strip()


def open_path(path: Path) -> None:
    if os.name == "nt":
        os.startfile(path)  # type: ignore[attr-defined]
    else:
        print(f"   → {path}")


def slug(text: str) -> str:
    from vinted_bot.text import key
    return re.sub(r"\s+", "-", key(text))[:50] or "annonce"


# ─── Actions du menu ─────────────────────────────────────────────────────────

def nouvelle_annonce() -> None:
    from vinted_bot.cli import main as cli
    from vinted_bot.models import Listing

    print("\nRéponds aux questions (Entrée = je ne sais pas / je passe).\n")
    lien = ask("Lien de l'annonce Vinted :")
    titre = ""
    while not titre:
        titre = ask("Titre de l'annonce :")
    marque = ask("Marque :")
    cat = CATEGORIES.get(ask("Catégorie ? 1 pantalon/jean · 2 haut (sweat, pull, t-shirt) · "
                             "3 veste · 4 chaussures · 5 autre :"))
    taille = ask("Taille indiquée (ex. W34, L, 42) :")
    prix = ask_number("Prix demandé en € :")
    etat = ETATS.get(ask("État ? 1 Neuf avec étiquette · 2 Neuf sans étiquette · "
                         "3 Très bon état · 4 Bon état · 5 Satisfaisant :"))
    description = ask_text("\nDescription du vendeur (avec ses mesures s'il en donne) :")

    print("\nFacultatif, pour mieux juger le prix et l'authenticité :")
    comparables = ask_numbers("Prix d'annonces similaires vues sur Vinted (ex. 50 60 55) :")
    prix_neuf = ask_number("Prix neuf en boutique, si tu le connais :")
    evaluations = ask_number("Nombre d'évaluations du vendeur :")
    note = ask_number("Note du vendeur sur 5 :")
    print("Photos — o = vu, ça a l'air bon · n = pas de photo · x = quelque chose cloche · "
          "Entrée = pas regardé")
    auth = {}
    for key, label in (("etiquette", "Étiquette principale (col ou ceinture)"),
                       ("logo", "Logo / imprimé"),
                       ("composition", "Étiquette de composition / lavage")):
        status = PHOTO_STATUS.get(ask(f"   {label} ?").lower()[:1])
        if status:
            auth[key] = status

    data = {
        "lien": lien, "titre": titre, "marque": marque, "categorie": cat or "",
        "taille_annoncee": taille, "prix": prix, "etat": etat or "", "description": description,
        "vendeur": {"evaluations": int(evaluations) if evaluations is not None else None,
                    "note": note},
        "marche": {"prix_neuf": prix_neuf, "comparables": comparables},
        "authenticite": auth,
    }
    listing = Listing.from_dict(data)   # vérifie que tout est lisible avant d'enregistrer
    ANNONCES.mkdir(exist_ok=True)
    path = ANNONCES / f"{slug(f'{marque} {titre}')}-{listing.id[:6]}.json"
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n" + "─" * 60 + "\n")
    cli(["analyser", str(path)])
    print(f"\nAnnonce enregistrée dans le dossier « annonces » ({path.name}).")


def verifier_mesures() -> None:
    from vinted_bot.cli import main as cli
    texte = ask_text("\nColle la description du vendeur :")
    if not texte:
        return
    taille = ask("Taille indiquée (ex. W34, L) — Entrée pour passer :")
    print()
    cli(["mesures", texte] + (["--taille", taille] if taille else []))


def reanalyser() -> None:
    from vinted_bot.cli import main as cli
    if not ANNONCES.exists() or not any(ANNONCES.glob("*.json")):
        print("\nAucune annonce enregistrée pour l'instant : utilise le choix 1.")
        return
    print()
    cli(["analyser", str(ANNONCES)])
    if os.name == "nt" and ask("\nOuvrir le dossier des fiches ? (o/n)").lower().startswith("o"):
        open_path(FICHES)


def recherches() -> None:
    from vinted_bot.profile import load_config
    from vinted_bot.search import build_searches
    cat = CATEGORIES.get(ask("\nCatégorie ? 1 pantalon · 2 haut · 3 veste · 4 chaussures · "
                             "Entrée = juste les marques :"))
    if cat == "autre":
        cat = None
    scope = {"2": "toutes", "3": "a_decouvrir"}.get(
        ask("Marques ? 1 coups de cœur · 2 toutes mes marques · 3 à découvrir :"),
        "coups_de_coeur")
    groups = build_searches(load_config(), scope, cat)
    items = "".join(
        f"<h2>{html.escape(brand)}</h2><ul>" + "".join(
            f'<li><a href="{html.escape(url)}" target="_blank">{html.escape(q)}</a></li>'
            for q, url in queries) + "</ul>"
        for brand, queries in groups)
    page = (
        "<!doctype html><meta charset='utf-8'><title>Recherches Vinted</title>"
        "<style>body{font-family:system-ui,sans-serif;max-width:640px;margin:2rem auto;"
        "padding:0 1rem}a{color:#007782}li{margin:.3rem 0}</style>"
        "<h1>Recherches Vinted</h1><p>Clique sur une recherche, puis « Sauvegarder la "
        "recherche » dans Vinted pour être prévenu des nouvelles annonces.</p>" + items)
    FICHES.mkdir(exist_ok=True)
    out = FICHES / "recherches.html"
    out.write_text(page, encoding="utf-8")
    print(f"\n{sum(len(q) for _, q in groups)} liens créés.")
    open_path(out)


def profil() -> None:
    from vinted_bot.cli import main as cli
    print()
    cli(["profil"])


def modifier_profil() -> None:
    if os.name == "nt":
        subprocess.Popen(["notepad.exe", str(PROFIL)])
        print("\nLe Bloc-notes s'ouvre. Modifie tes valeurs, enregistre (Ctrl+S) et ferme-le :"
              " le bot les utilisera tout de suite.\nNe touche pas aux mots avant le signe =, "
              "seulement aux valeurs après.")
    else:
        print(f"\nFichier à modifier : {PROFIL}")


def exemples() -> None:
    from vinted_bot.cli import main as cli
    print()
    cli(["analyser", "exemples", "--sans-historique"])


ACTIONS = {"1": nouvelle_annonce, "2": verifier_mesures, "3": reanalyser, "4": recherches,
           "5": profil, "6": modifier_profil, "7": exemples}


def main() -> None:
    while True:
        print(MENU)
        choice = ask("Ton choix (tape un chiffre puis Entrée) :")
        if choice == "0":
            return
        action = ACTIONS.get(choice)
        if action is None:
            print("   → Tape un chiffre du menu.")
            continue
        try:
            action()
        except KeyboardInterrupt:
            print("\n(annulé)")
        except Exception as exc:   # le menu ne doit jamais se fermer sur une erreur
            print(f"\nOups, une erreur : {exc}")
        input("\nAppuie sur Entrée pour revenir au menu...")


if __name__ == "__main__":
    if sys.version_info < (3, 11):
        print("Il faut Python 3.11 ou plus récent (python.org).")
        input("Appuie sur Entrée pour fermer...")
        sys.exit(1)
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        pass
    except Exception:
        traceback.print_exc()
        input("\nUne erreur est survenue : envoie une capture de cette fenêtre. "
              "Entrée pour fermer...")
