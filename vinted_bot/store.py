"""Historique local (SQLite) : annonces déjà vues, évolution des prix, favoris (§12)."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .text import eur

_SCHEMA = """
CREATE TABLE IF NOT EXISTS annonces (
    id TEXT PRIMARY KEY,
    titre TEXT, lien TEXT, marque TEXT, categorie TEXT,
    premiere_vue TEXT, derniere_vue TEXT,
    prix_initial REAL, dernier_prix REAL,
    note INTEGER, verdict TEXT
);
CREATE TABLE IF NOT EXISTS prix (
    id TEXT, date TEXT, prix REAL
);
"""


@dataclass
class HistoryInfo:
    status: str                  # nouvelle | deja_vue | baisse_prix | hausse_prix
    first_seen: str | None = None
    previous_price: float | None = None
    current_price: float | None = None

    def describe(self) -> str:
        if self.status == "nouvelle":
            return "Nouvelle annonce (première analyse)."
        seen = f"déjà analysée le {self.first_seen}"
        if self.status == "baisse_prix":
            return (f"Baisse de prix : {eur(self.previous_price)} → {eur(self.current_price)} "
                    f"({seen}).")
        if self.status == "hausse_prix":
            return (f"Hausse de prix : {eur(self.previous_price)} → {eur(self.current_price)} "
                    f"({seen}).")
        return f"Annonce {seen}, prix inchangé."


class History:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.executescript(_SCHEMA)

    def record(self, ev) -> HistoryInfo:
        listing = ev.listing
        now = datetime.now().strftime("%d/%m/%Y %H:%M")
        row = self.db.execute("SELECT premiere_vue, dernier_prix FROM annonces WHERE id = ?",
                              (listing.id,)).fetchone()
        if row is None:
            info = HistoryInfo("nouvelle", now, None, listing.price)
            self.db.execute(
                "INSERT INTO annonces VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (listing.id, listing.title, listing.url, listing.brand, listing.category,
                 now, now, listing.price, listing.price, ev.score, ev.verdict))
            self.db.execute("INSERT INTO prix VALUES (?, ?, ?)", (listing.id, now, listing.price))
        else:
            first_seen, last_price = row
            status = "deja_vue"
            if listing.price is not None and last_price is not None:
                if listing.price < last_price:
                    status = "baisse_prix"
                elif listing.price > last_price:
                    status = "hausse_prix"
            info = HistoryInfo(status, first_seen, last_price, listing.price)
            self.db.execute(
                "UPDATE annonces SET derniere_vue = ?, dernier_prix = ?, note = ?, verdict = ? "
                "WHERE id = ?", (now, listing.price, ev.score, ev.verdict, listing.id))
            if status != "deja_vue":
                self.db.execute("INSERT INTO prix VALUES (?, ?, ?)",
                                (listing.id, now, listing.price))
        self.db.commit()
        return info

    def best(self, limit: int = 10) -> list[tuple]:
        return self.db.execute(
            "SELECT note, verdict, titre, marque, dernier_prix, lien, derniere_vue FROM annonces "
            "WHERE verdict NOT LIKE 'Écarté%' ORDER BY note DESC LIMIT ?", (limit,)).fetchall()

    def close(self) -> None:
        self.db.close()
