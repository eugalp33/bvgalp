"""Ligne de commande : python -m vinted_bot <commande> …"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tomllib
from pathlib import Path

from .evaluate import evaluate, prepare
from .extract import detect_category
from .fit import analyse_fit
from .models import CATEGORY_ALIASES, CATEGORY_LABELS, MEASURE_LABELS, METHOD_LABELS, Listing
from .profile import (DEFAULT_PROFILE, DEFAULT_SETTINGS, PROJECT_DIR, TIER_LABELS, Config,
                      load_config, profile_warnings)
from .report import ICON, render_fiche, render_summary
from .search import CATEGORIES, SCOPES, build_searches, render_search_page
from .store import History
from .text import cm, eur, normalize

DEFAULT_DB = PROJECT_DIR / "data" / "historique.sqlite"


def _expand(paths: list[Path]) -> list[Path]:
    """Dossier → ses fichiers .json ; motif (*.json) développé ici car PowerShell ne le fait pas."""
    out: list[Path] = []
    for path in paths:
        if path.is_dir():
            out += sorted(path.glob("*.json"))
        elif any(c in str(path) for c in "*?[") and not path.exists():
            matches = sorted(Path().glob(str(path)))
            if not matches:
                raise FileNotFoundError(f"aucun fichier ne correspond à « {path} »")
            out += matches
        else:
            out.append(path)
    if not out:
        raise FileNotFoundError("aucun fichier d'annonce (.json) trouvé")
    return out


def _load_listings(paths: list[Path]) -> list[Listing]:
    listings = []
    for path in _expand(paths):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ValueError(f"{path.name} : JSON invalide (ligne {exc.lineno}) — "
                             "vérifier les virgules et les guillemets") from exc
        for item in data if isinstance(data, list) else [data]:
            listings.append(Listing.from_dict(item))
    return listings


def cmd_analyser(args: argparse.Namespace, cfg: Config) -> int:
    listings = _load_listings(args.fichiers)
    history = None if args.sans_historique else History(args.base)
    args.sortie.mkdir(parents=True, exist_ok=True)
    rows = []
    for listing in listings:
        ev = evaluate(listing, cfg)
        info = history.record(ev) if history else None
        if args.nouvelles_seulement and info and info.status == "deja_vue":
            continue
        fiche = render_fiche(ev, info, cfg.pants_ref.wanted_cut if listing.category == "pants"
                             else cfg.tops.get("coupe_recherchee", ""))
        safe_id = re.sub(r"[^A-Za-z0-9_-]+", "_", listing.id)
        path = args.sortie / f"{safe_id}.md"
        path.write_text(fiche + "\n", encoding="utf-8")
        rows.append((ev, path, fiche))
    if history:
        history.close()

    rows.sort(key=lambda r: -r[0].score)
    if not rows:
        print("Aucune nouvelle annonce à afficher.")
    elif len(rows) == 1:
        print(rows[0][2])
        print(f"\n(Fiche enregistrée : {rows[0][1]})")
    else:
        print(render_summary([(ev, path) for ev, path, _ in rows]))
    alerts = [ev for ev, _, _ in rows if ev.alert]
    if alerts and len(rows) > 1:
        print(f"\n{len(alerts)} annonce(s) méritent une vérification rapide.")
    return 0


def cmd_recherches(args: argparse.Namespace, cfg: Config) -> int:
    if args.page:
        out = PROJECT_DIR / "fiches" / "mes-recherches-vinted.html"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(render_search_page(cfg), encoding="utf-8")
        print(f"Page de recherches sur mesure : {out}")
        return 0
    scope_label = {"coups_de_coeur": "coups de cœur", "toutes": "toutes vos marques",
                   "a_decouvrir": "marques à découvrir"}[args.marques]
    title = f"# Recherches Vinted — {scope_label}"
    if args.categorie:
        title += f" · {args.categorie}"
    print(title)
    print("\nAstuce : ouvrez un lien puis « Sauvegarder la recherche » dans Vinted pour recevoir "
          "les notifications officielles des nouvelles annonces.\n")
    for brand, queries in build_searches(cfg, args.marques, args.categorie):
        print(f"## {brand}")
        for query, url in queries:
            print(f"- {query} : {url}")
        print()
    return 0


def cmd_mesures(args: argparse.Namespace, cfg: Config) -> int:
    category = (CATEGORY_ALIASES.get(normalize(args.categorie).strip()) if args.categorie
                else detect_category(args.texte, args.texte)) or "pants"
    listing = prepare(Listing(title="texte collé", description=args.texte, category=category,
                              size_label=args.taille))
    print(f"Catégorie : {CATEGORY_LABELS[category]}\n\nMesures extraites :")
    if listing.measurements.is_empty():
        print("- aucune")
    for method, key, value in listing.measurements.items():
        tag = f"{method}:{key}"
        how = METHOD_LABELS[method]
        flag = " (méthode supposée d'après la valeur)" if tag in listing.measurements.inferred else ""
        print(f"- {MEASURE_LABELS[key]} : {cm(value)} cm {how}{flag}".rstrip())
    fit = analyse_fit(listing, cfg)
    if fit.checks:
        print("\nComparaison avec vos références :")
        for c in fit.checks:
            print(f"- {ICON.get(c.status, '•')} [{c.part}] {c.item} : {c.detail} — {c.comment}")
    if fit.uncertainties:
        print("\nIncertitudes :")
        for u in fit.uncertainties:
            print(f"- {u}")
    if fit.to_ask:
        print("\nÀ demander au vendeur :")
        for a in fit.to_ask:
            print(f"- {a}")
    return 0


def cmd_profil(args: argparse.Namespace, cfg: Config) -> int:
    b = cfg.body
    print("# Profil\n")
    print(f"Corps : {cm(b.height)} cm, poitrine {cm(b.chest)}, taille {cm(b.waist)}, hanches "
          f"{cm(b.hips)}, entrejambe {cm(b.inseam)}, cuisse {cm(b.thigh)}, épaules "
          f"{cm(b.shoulders)}, bras {cm(b.arm_length)}")
    r = cfg.pants_ref
    print(f"\nPantalon de référence : {r.name} (taille {r.size_label})")
    for label, group in (("tour complet", r.circumference), ("à plat", r.flat),
                         ("longueurs", r.lengths)):
        values = ", ".join(f"{MEASURE_LABELS[k].lower()} {cm(v)}" for k, v in group.items())
        print(f"- {label} : {values or '—'}")
    print("\nHauts de référence :")
    for t in cfg.tops_refs:
        print(f"- {t.brand} {t.model} en {t.size} : {t.feedback}")
    print("\nMarques :")
    for tier, label in TIER_LABELS.items():
        print(f"- {label} : {', '.join(cfg.brands.names(tier))}")
    warnings = profile_warnings(cfg)
    if warnings:
        print("\n## Points à vérifier dans le profil\n")
        for w in warnings:
            print(f"- {w}")
    return 0


def cmd_meilleures(args: argparse.Namespace, cfg: Config) -> int:
    if not args.base.exists():
        print("Aucun historique pour l'instant : lancez d'abord « analyser ».")
        return 0
    history = History(args.base)
    rows = history.best(args.n)
    history.close()
    print("| Note | Verdict | Annonce | Marque | Prix | Vue le | Lien |\n|---|---|---|---|---|---|---|")
    for note, verdict, titre, marque, prix, lien, vue in rows:
        print(f"| {note} | {verdict} | {titre} | {marque or ''} | {eur(prix)} | {vue} | "
              f"{lien or ''} |")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="vinted_bot",
        description="Bot personnel Vinted : analyse, notation et recherche d'annonces.")
    parser.add_argument("--profil", type=Path, default=DEFAULT_PROFILE)
    parser.add_argument("--reglages", type=Path, default=DEFAULT_SETTINGS)
    sub = parser.add_subparsers(dest="commande", required=True)

    a = sub.add_parser("analyser", help="analyser et noter des annonces (fichiers JSON)")
    a.add_argument("fichiers", nargs="+", type=Path,
                   help="fichiers .json ou dossier qui les contient")
    a.add_argument("--sortie", type=Path, default=PROJECT_DIR / "fiches",
                   help="dossier des fiches Markdown")
    a.add_argument("--base", type=Path, default=DEFAULT_DB, help="historique SQLite")
    a.add_argument("--sans-historique", action="store_true",
                   help="ne pas enregistrer dans l'historique")
    a.add_argument("--nouvelles-seulement", action="store_true",
                   help="masquer les annonces déjà vues sans changement de prix")
    a.set_defaults(func=cmd_analyser)

    r = sub.add_parser("recherches", help="liens de recherche Vinted générés depuis le profil")
    r.add_argument("--categorie", choices=CATEGORIES)
    r.add_argument("--marques", choices=SCOPES, default="coups_de_coeur")
    r.add_argument("--page", action="store_true",
                   help="page HTML des recherches sur mesure (profil.toml → recherche.ciblees)")
    r.set_defaults(func=cmd_recherches)

    m = sub.add_parser("mesures", help="extraire les mesures d'une description et les comparer")
    m.add_argument("texte", help="description du vendeur (entre guillemets)")
    m.add_argument("--categorie", help="pantalon, haut, veste… (détectée sinon)")
    m.add_argument("--taille", help="taille annoncée (ex. W34 L32, L)")
    m.set_defaults(func=cmd_mesures)

    p = sub.add_parser("profil", help="résumé du profil et points à vérifier")
    p.set_defaults(func=cmd_profil)

    b = sub.add_parser("meilleures", help="meilleures trouvailles de l'historique")
    b.add_argument("-n", type=int, default=10)
    b.add_argument("--base", type=Path, default=DEFAULT_DB)
    b.set_defaults(func=cmd_meilleures)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        cfg = load_config(args.profil, args.reglages)
        return args.func(args, cfg)
    except (ValueError, KeyError, FileNotFoundError, json.JSONDecodeError,
            tomllib.TOMLDecodeError) as exc:
        print(f"Erreur : {exc}", file=sys.stderr)
        return 2
    except BrokenPipeError:   # sortie coupée (ex. « | head ») : pas une erreur
        sys.stdout = open(os.devnull, "w")
        return 0
