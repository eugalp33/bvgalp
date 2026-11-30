import json
from pathlib import Path

import pytest

from vinted_bot.authenticity import CHECK, LOW, SUSPECT
from vinted_bot.cli import main
from vinted_bot.evaluate import evaluate
from vinted_bot.models import Listing
from vinted_bot.pricing import assess_price
from vinted_bot.store import History

EXAMPLES = Path(__file__).resolve().parent.parent / "exemples"


def _example(name):
    return Listing.from_dict(json.loads((EXAMPLES / name).read_text(encoding="utf-8")))


def test_brand_matching(cfg):
    b = cfg.brands
    assert b.match("Stussy").name == "Stüssy"
    assert b.match("Carhartt WIP").tier == "preferee"
    assert b.match("Arcteryx").name == "Arc'teryx"
    assert b.match("Nike ACG").name == "Nike ACG"
    assert b.match("Nike", "Veste ACG") is None   # marque précise hors liste : pas de devinette
    assert b.match("Autre", "Hoodie Human Made").via == "titre"
    assert b.match("Zara", "pantalon style Arte Antwerp") is None   # pas de « style X »
    assert b.match("Our Legacy").tier == "a_decouvrir"
    assert b.match("Gramicci").tier == "coup_de_coeur"


def test_price_fees_and_categories(cfg, make):
    res = assess_price(make(prix=45, marche={"comparables": [55, 60, 49, 65, 58]}),
                       "tres_bon_etat", cfg)
    assert res.fees == pytest.approx(0.70 + 0.05 * 45)
    assert res.total == pytest.approx(45 + res.fees + 4.0)
    assert res.category == "intéressant"
    cheap = assess_price(make(prix=20, marche={"comparables": [100, 110]}), None, cfg)
    assert cheap.category == "excellente affaire" and cheap.too_good


def test_price_above_new_is_bad_deal(cfg, make):
    res = assess_price(make(prix=140, marche={"prix_neuf": 120, "comparables": [150, 160]}),
                       "tres_bon_etat", cfg)
    assert res.category == "mauvaise affaire"


def test_no_market_reference_is_neutral(cfg, make):
    res = assess_price(make(prix=50), None, cfg)
    assert res.category is None and res.frac == 0.5 and res.uncertainties


@pytest.mark.parametrize("name, level, verdict_start, max_score", [
    ("01_gramicci_pantalon.json", LOW, "Excellente trouvaille", 100),
    ("02_evisu_suspect.json", SUSPECT, "Écarté – risque", 35),
    ("03_human_made_sweat.json", CHECK, "À considérer", 64),
    ("04_cp_company_m.json", CHECK, "Écarté – taille", 45),
    ("05_carhartt_fusele.json", LOW, "Pas recommandé", 49),
])
def test_examples(cfg, name, level, verdict_start, max_score):
    ev = evaluate(_example(name), cfg)
    assert ev.auth.level == level
    assert ev.verdict.startswith(verdict_start)
    assert ev.score <= max_score


def test_suspect_blocks_even_great_style_and_price(cfg):
    ev = evaluate(_example("02_evisu_suspect.json"), cfg)
    assert ev.points["style"] == 24 and ev.points["prix"] == 20
    assert ev.raw_score > 35 and ev.score == 35 and not ev.alert
    assert not ev.ask_info                       # on ne demande pas de mesures : des preuves
    assert any("preuve d'achat" in a for a in ev.ask_photos)


def test_never_certifies_authenticity(cfg):
    for name in sorted(p.name for p in EXAMPLES.glob("*.json")):
        ev = evaluate(_example(name), cfg)
        assert "authentique" not in ev.auth.level.lower()


def test_high_risk_brand_without_label_photos_is_to_check(cfg, make):
    ev = evaluate(make(titre="Hoodie BAPE", marque="BAPE", prix=150), cfg)
    assert ev.auth.level == CHECK
    low = evaluate(make(titre="Pantalon Uniqlo", marque="Uniqlo", prix=15), cfg)
    assert low.auth.level == LOW


def test_history_detects_price_drop(cfg, tmp_path):
    history = History(tmp_path / "h.sqlite")
    listing = _example("01_gramicci_pantalon.json")
    assert history.record(evaluate(listing, cfg)).status == "nouvelle"
    assert history.record(evaluate(listing, cfg)).status == "deja_vue"
    listing.price = 39
    info = history.record(evaluate(listing, cfg))
    assert info.status == "baisse_prix" and info.previous_price == 45
    assert history.best(5)[0][2] == listing.title
    history.close()


def test_cli_analyser(tmp_path, capsys):
    code = main(["analyser", str(EXAMPLES / "01_gramicci_pantalon.json"),
                 "--sortie", str(tmp_path), "--sans-historique"])
    assert code == 0
    assert (tmp_path / "exemple-gramicci.md").exists()
    assert "Excellente trouvaille" in capsys.readouterr().out


def test_cli_reports_bad_input(tmp_path, capsys):
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"titre": "x", "mesures": {"longueurs": {"cuisse": 30}}}))
    assert main(["analyser", str(bad), "--sans-historique", "--sortie", str(tmp_path)]) == 2
    assert "largeur" in capsys.readouterr().err


def test_cli_accepts_folder_and_pattern(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(EXAMPLES.parent)
    assert main(["analyser", "exemples", "--sans-historique", "--sortie", str(tmp_path)]) == 0
    assert main(["analyser", "exemples/0*.json", "--sans-historique",
                 "--sortie", str(tmp_path)]) == 0
    assert len(list(tmp_path.glob("*.md"))) == 5


def test_template_with_title_is_valid(cfg):
    data = json.loads((EXAMPLES.parent / "modele_annonce.json").read_text(encoding="utf-8"))
    data.update(titre="Jean Evisu", lien="https://www.vinted.fr/items/123456-jean-evisu", prix=50)
    listing = Listing.from_dict(data)
    assert listing.id == "123456" and listing.measurements.is_empty()
    assert evaluate(listing, cfg).score > 0
