"""Menu du bot Vinted, sans ligne de commande.

Double-cliquer sur « Lancer le bot.bat » (ou sur ce fichier) : un menu s'ouvre et
pose des questions simples.
"""
from __future__ import annotations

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
════════════════════════════════════════════════════
                    BOT VINTED
════════════════════════════════════════════════════
  1. Analyser une annonce (copier-coller la page)
  2. Mes recherches Vinted sur mesure
  3. Vérifier vite les mesures d'une description
  4. Analyser une annonce en répondant à des questions
  5. Réanalyser toutes mes annonces enregistrées
  6. Voir mon profil
  7. Modifier mon profil (Bloc-notes)
  8. Tester sur les annonces d'exemple
  0. Quitter
════════════════════════════════════════════════════"""


# ─── Petites aides ───────────────────────────────────────────────────────────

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
    """Texte collé à la main : se termine par une ligne « fin »."""
    print(question)
    print("   (colle avec un clic droit, puis tape  fin  sur une nouvelle ligne et Entrée)")
    lines: list[str] = []
    while True:
        line = input()
        if line.strip().lower() == "fin":
            break
        lines.append(line)
    return "\n".join(lines).strip()


def read_clipboard() -> str:
    """Contenu du presse-papier (ce que la personne vient de copier)."""
    try:
        import tkinter
        root = tkinter.Tk()
        root.withdraw()
        try:
            return root.clipboard_get()
        finally:
            root.destroy()
    except Exception:
        pass
    if os.name == "nt":
        try:
            out = subprocess.run(
                ["powershell", "-NoProfile", "-Command",
                 "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-Clipboard -Raw"],
                capture_output=True, timeout=15)
            return out.stdout.decode("utf-8", errors="replace")
        except Exception:
            pass
    if sys.platform == "darwin":
        try:
            return subprocess.run(["pbpaste"], capture_output=True, timeout=15).stdout.decode(
                "utf-8", errors="replace")
        except Exception:
            pass
    return ""


def copied_text(what: str, min_length: int) -> str:
    """Lit le presse-papier ; si ça échoue, propose de coller à la main."""
    text = read_clipboard()
    if len(text.strip()) >= min_length:
        return text
    print(f"\nJe ne trouve pas {what} dans le presse-papier.")
    return ask_text("Colle-le ici à la place :")


def open_path(path: Path) -> None:
    if os.name == "nt":
        os.startfile(path)  # type: ignore[attr-defined]
    else:
        print(f"   → {path}")


def slug(text: str) -> str:
    from vinted_bot.text import key
    return re.sub(r"\s+", "-", key(text))[:50] or "annonce"


def extra_questions(data: dict) -> None:
    """Infos facultatives qui affinent le prix et l'authenticité."""
    if not data.get("lien"):
        data["lien"] = ask("Lien de l'annonce (Entrée pour passer) :")
    comparables = ask_numbers("Prix d'annonces similaires vues sur Vinted (ex. 50 60 55) :")
    prix_neuf = ask_number("Prix neuf en boutique, si tu le connais :")
    data["marche"] = {"prix_neuf": prix_neuf, "comparables": comparables}
    note = ask_number("Note du vendeur sur 5 :")
    if note is not None:
        data.setdefault("vendeur", {})["note"] = note
    print("Photos — o = vu, ça a l'air bon · n = pas de photo · x = quelque chose cloche · "
          "Entrée = pas regardé")
    auth = {}
    for key, label in (("etiquette", "Étiquette principale (col ou ceinture)"),
                       ("logo", "Logo / imprimé"),
                       ("composition", "Étiquette de composition / lavage")):
        status = PHOTO_STATUS.get(ask(f"   {label} ?").lower()[:1])
        if status:
            auth[key] = status
    data["authenticite"] = auth


def save_and_analyse(data: dict, raw_text: str = "") -> None:
    from vinted_bot.cli import main as cli
    from vinted_bot.models import Listing

    listing = Listing.from_dict(data)   # vérifie que tout est lisible avant d'enregistrer
    ANNONCES.mkdir(exist_ok=True)
    brand, title = data.get("marque") or "", data["titre"]
    name = f"{slug(brand + ' ' + title)}-{listing.id[:6]}"
    path = ANNONCES / f"{name}.json"
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    if raw_text:
        brut = ANNONCES / "brut"
        brut.mkdir(exist_ok=True)
        (brut / f"{name}.txt").write_text(raw_text, encoding="utf-8")
    print("\n" + "─" * 60 + "\n")
    cli(["analyser", str(path)])
    print(f"\nAnnonce enregistrée dans le dossier « annonces » ({path.name}).")


# ─── Actions du menu ─────────────────────────────────────────────────────────

def analyser_page() -> None:
    from vinted_bot.extract import detect_category
    from vinted_bot.paste import parse_listing_page
    from vinted_bot.text import eur

    print("\n  1. Sur ton PC, ouvre l'annonce Vinted dans ton navigateur.")
    print("  2. Clique dans la page, fais Ctrl+A (tout sélectionner) puis Ctrl+C (copier).")
    input("  3. Reviens ici et appuie sur Entrée... ")
    raw = copied_text("la page de l'annonce", 40)
    if not raw:
        return
    data = parse_listing_page(raw).data

    fields = [("titre", "Titre"), ("marque", "Marque"), ("taille_annoncee", "Taille"),
              ("prix", "Prix"), ("etat", "État")]

    def show() -> None:
        print("\nVoici ce que j'ai lu :")
        for key, label in fields:
            value = data.get(key)
            shown = eur(value) if key == "prix" and value is not None else value
            print(f"   {label:<8}: {shown if shown not in (None, '') else '— pas trouvé'}")
        if data.get("envoi") is not None:
            print(f"   {'Envoi':<8}: {eur(data['envoi'])}")
        desc = (data.get("description") or "").replace("\n", " ")
        print(f"   {'Descr.':<8}: {desc[:110] + '…' if len(desc) > 110 else desc or '— pas trouvée'}")

    show()
    if ask("\nC'est bon ? (Entrée = oui · c = corriger)").lower().startswith("c"):
        print("Pour chaque ligne : Entrée garde la valeur, sinon tape la bonne.")
        for key, label in fields:
            current = data.get(key)
            new = ask(f"   {label} [{current if current not in (None, '') else '—'}] :")
            if new:
                data[key] = new
        if ask("Corriger la description ? (o/N)").lower().startswith("o"):
            data["description"] = ask_text("Nouvelle description :")

    while not data.get("titre"):
        data["titre"] = ask("Titre de l'annonce (obligatoire) :")
    if data.get("prix") in (None, ""):
        data["prix"] = ask_number("Prix demandé en € :")
    if not data.get("etat"):
        data["etat"] = ETATS.get(ask("État ? 1 Neuf avec étiquette · 2 Neuf sans étiquette · "
                                     "3 Très bon état · 4 Bon état · 5 Satisfaisant :"), "")
    elif data["etat"] in ETATS:
        data["etat"] = ETATS[data["etat"]]
    if detect_category(data["titre"], data.get("description", "")) is None:
        data["categorie"] = CATEGORIES.get(ask(
            "Catégorie ? 1 pantalon/jean · 2 haut · 3 veste · 4 chaussures · 5 autre :"), "")

    if ask("Ajouter des infos en plus (prix d'autres annonces, photos d'étiquettes) ? (o/N)"
           ).lower().startswith("o"):
        extra_questions(data)
    save_and_analyse(data, raw)


def nouvelle_annonce_questions() -> None:
    print("\nRéponds aux questions (Entrée = je ne sais pas / je passe).\n")
    data: dict = {"lien": ask("Lien de l'annonce Vinted :")}
    data["titre"] = ""
    while not data["titre"]:
        data["titre"] = ask("Titre de l'annonce :")
    data["marque"] = ask("Marque :")
    data["categorie"] = CATEGORIES.get(ask(
        "Catégorie ? 1 pantalon/jean · 2 haut (sweat, pull, t-shirt) · 3 veste · "
        "4 chaussures · 5 autre :"), "")
    data["taille_annoncee"] = ask("Taille indiquée (ex. W34, L, 42) :")
    data["prix"] = ask_number("Prix demandé en € :")
    data["etat"] = ETATS.get(ask("État ? 1 Neuf avec étiquette · 2 Neuf sans étiquette · "
                                 "3 Très bon état · 4 Bon état · 5 Satisfaisant :"), "")
    if ask("Ajouter la description du vendeur ? (o/N)").lower().startswith("o"):
        print("Copie la description sur Vinted (Ctrl+C), puis appuie sur Entrée.")
        input()
        data["description"] = copied_text("de description", 5)
    evaluations = ask_number("Nombre d'évaluations du vendeur :")
    if evaluations is not None:
        data["vendeur"] = {"evaluations": int(evaluations)}
    print("\nFacultatif :")
    extra_questions(data)
    save_and_analyse(data)


def verifier_mesures() -> None:
    from vinted_bot.cli import main as cli
    input("\nCopie la description du vendeur (Ctrl+C), puis appuie sur Entrée ici... ")
    texte = copied_text("de description", 5)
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
    from vinted_bot.search import render_search_page
    FICHES.mkdir(exist_ok=True)
    out = FICHES / "mes-recherches-vinted.html"
    out.write_text(render_search_page(load_config()), encoding="utf-8")
    print("\nTa page de recherches s'ouvre dans ton navigateur.")
    print("Clique sur une recherche, coche ta taille, puis « Sauvegarder la recherche » :")
    print("Vinted te notifiera tout seul des nouvelles annonces.")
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


ACTIONS = {"1": analyser_page, "2": recherches, "3": verifier_mesures,
           "4": nouvelle_annonce_questions, "5": reanalyser, "6": profil,
           "7": modifier_profil, "8": exemples}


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
