"""Fiche lisible pour chaque annonce (§11) et tableau récapitulatif."""
from __future__ import annotations

from pathlib import Path

from .authenticity import LEVEL_EXPLANATION
from .evaluate import CRITERIA_LABELS, Evaluation
from .models import CATEGORY_LABELS
from .store import HistoryInfo
from .text import eur, pct

ICON = {"ok": "✔", "limite": "⚠", "hors_cible": "✘", "estimation": "≈"}


def _fmt_points(value: float) -> str:
    return f"{value:.1f}".rstrip("0").rstrip(".").replace(".", ",")


def _checks(ev: Evaluation, part: str) -> list[str]:
    return [f"- {ICON.get(c.status, '•')} **{c.item}** : {c.detail} — {c.comment}"
            for c in ev.fit.checks if c.part == part]


def render_fiche(ev: Evaluation, history: HistoryInfo | None = None,
                 wanted_cut: str = "") -> str:
    L = ev.listing
    out: list[str] = [f"## {ev.score}/100 · {ev.verdict}", ""]
    out.append(f"**{L.title}**" + (f" — [voir l'annonce]({L.url})" if L.url else ""))
    if ev.alert:
        out += ["", "> **Alerte** : annonce à vérifier rapidement (note au-dessus du seuil)."]
    if history:
        out += ["", f"_{history.describe()}_"]

    out += ["", "### Identification"]
    out.append(f"- Marque : {L.brand or 'non renseignée'} · Modèle : {L.model or 'non identifié'}"
               f" · Catégorie : {CATEGORY_LABELS.get(L.category or 'other')}"
               f" · Taille annoncée : {L.size_label or 'non renseignée'}")
    out.append(f"- Lien Vinted : {L.url or 'non renseigné'}")
    if L.photos:
        out.append(f"- Photo : {L.photos[0]} ({len(L.photos)} au total)")

    p = ev.price
    out += ["", "### Prix"]
    if p.price is None:
        out.append("- Prix non renseigné")
    else:
        ship = f"envoi {eur(p.shipping)}" + (" (estimé)" if p.shipping_estimated else "")
        out.append(f"- Prix demandé : **{eur(p.price)}** + protection acheteur ≈ {eur(p.fees)} "
                   f"+ {ship} → coût total ≈ **{eur(p.total)}**")
        if p.market_value:
            out.append(f"- Marché : ≈ {eur(p.market_value)} ({p.basis}) → **{p.category}** "
                       f"({pct(p.ratio)} de la valeur de marché)")
        else:
            out.append(f"- Marché : {p.basis}")
        out += [f"- {n[0].upper()}{n[1:]}" for n in p.notes]
        if p.offer_note:
            out.append(f"- Négociation : {p.offer_note}")

    out += ["", "### Style"]
    out += [f"- {line}" for line in ev.style.lines]

    out += ["", "### Taille"]
    size_lines = _checks(ev, "taille") + [f"- {n[0].upper()}{n[1:]}" for n in ev.fit.size_notes]
    out += size_lines or ["- Aucune mesure exploitable."]
    if not ev.fit.applicable:
        out += [f"- {n[0].upper()}{n[1:]}" for n in ev.fit.notes]

    out += ["", "### Coupe"]
    if wanted_cut and ev.fit.applicable:
        out.append(f"- _Recherché : {wanted_cut}_")
    out += _checks(ev, "coupe")
    if ev.fit.applicable:
        out += [f"- {n[0].upper()}{n[1:]}" for n in ev.fit.notes]
    if ev.fit.cut_mismatch:
        out.append(f"- ✘ {ev.fit.cut_mismatch[0].upper()}{ev.fit.cut_mismatch[1:]}")

    a = ev.auth
    out += ["", "### Authenticité"]
    out.append(f"- Niveau : **{a.level}** — {LEVEL_EXPLANATION[a.level]}")
    if a.favorable:
        out.append(f"- Indices favorables : {'; '.join(a.favorable)}")
    if a.issues:
        out.append(f"- Incohérences / signaux d'alerte : {'; '.join(a.issues)}")
    if a.missing:
        out.append(f"- Éléments manquants : {'; '.join(a.missing)}")
    out += [f"- {n[0].upper()}{n[1:]}" for n in a.notes]
    out.append("- _Une analyse sur photos ne garantit jamais l'authenticité._")

    c = ev.condition
    out += ["", "### État"]
    out.append(f"- {c.label}" + (f" · défauts signalés : {'; '.join(c.defects)}"
                                  if c.defects else ""))

    out += ["", "### Verdict"]
    out.append(f"- **{ev.score}/100 — {ev.verdict}**")
    out.append("- Détail : " + " · ".join(
        f"{CRITERIA_LABELS[k]} {_fmt_points(ev.points[k])}/{_fmt_points(ev.maxima[k])}"
        for k in CRITERIA_LABELS))
    out += [f"- {cap[0].upper()}{cap[1:]}" for cap in ev.caps]
    out.append(f"- Raison : {ev.reason}")
    if ev.strengths:
        out.append(f"- Points forts : {'; '.join(ev.strengths)}")
    if ev.uncertainties:
        out.append(f"- Incertitudes : {'; '.join(ev.uncertainties)}")
    asks = ev.ask_info + ev.ask_photos
    if asks:
        out.append(f"- À demander : {'; '.join(asks)}")
        out += ["", "**Message type au vendeur**", "", f"> {ev.seller_message()}"]
    return "\n".join(out)


def render_summary(rows: list[tuple[Evaluation, Path]]) -> str:
    lines = ["| # | Note | Verdict | Annonce | Prix | Authenticité | Fiche |",
             "|---|---|---|---|---|---|---|"]
    for i, (ev, path) in enumerate(rows, 1):
        L = ev.listing
        flag = " (alerte)" if ev.alert else ""
        lines.append(f"| {i} | **{ev.score}**{flag} | {ev.verdict} | {L.title} | "
                     f"{eur(L.price)} | {ev.auth.level} | {path} |")
    return "\n".join(lines)
