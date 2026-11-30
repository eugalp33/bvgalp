from vinted_bot.evaluate import prepare
from vinted_bot.fit import analyse_fit


def _fit(cfg, make, **fields):
    return analyse_fit(prepare(make(**fields)), cfg)


def _status(fit, item):
    return next(c.status for c in fit.checks if c.item == item)


def test_reference_like_pants_fit_perfectly(cfg, make):
    fit = _fit(cfg, make, categorie="pantalon", mesures={
        "tour_complet": {"taille": 91, "cuisse": 66, "genou": 62, "bas": 58},
        "longueurs": {"totale": 100}})
    assert fit.size_frac == 1.0 and fit.cut_frac == 1.0
    assert not fit.uncertainties          # aucune conversion : même méthode que la référence


def test_flat_measure_compared_to_flat_reference_without_conversion(cfg, make):
    fit = _fit(cfg, make, categorie="pantalon", mesures={"a_plat": {"cuisse": 32, "bas": 28}})
    thigh = next(c for c in fit.checks if c.item == "Cuisse")
    assert "convertie" not in thigh.detail
    assert "32 cm à plat vs 32 cm réf." in thigh.detail


def test_conversion_is_flagged(cfg, make):
    fit = _fit(cfg, make, categorie="pantalon", mesures={"a_plat": {"taille": 45}})
    waist = next(c for c in fit.checks if c.item == "Taille / ceinture")
    assert "convertie" in waist.detail
    assert any("conversion" in u for u in fit.uncertainties)


def test_size_and_cut_are_separate(cfg, make):
    fit = _fit(cfg, make, categorie="pantalon", mesures={
        "tour_complet": {"taille": 90}, "a_plat": {"cuisse": 30, "bas": 19},
        "longueurs": {"totale": 101}})
    assert fit.size_frac == 1.0           # la taille va…
    assert fit.cut_frac < 0.3             # … mais la coupe est fuselée
    assert _status(fit, "Fuselage (bas ÷ cuisse)") == "hors_cible"
    assert fit.cut_mismatch


def test_taper_not_computed_across_methods(cfg, make):
    fit = _fit(cfg, make, categorie="pantalon",
               mesures={"a_plat": {"cuisse": 33}, "tour_complet": {"bas": 56}})
    assert all("Fuselage" not in c.item for c in fit.checks)
    assert any("méthodes différentes" in u for u in fit.uncertainties)


def test_waist_too_small_is_hard_fail(cfg, make):
    fit = _fit(cfg, make, categorie="pantalon", mesures={"a_plat": {"taille": 40}})
    assert fit.hard_fail
    assert _status(fit, "Taille / ceinture") == "hors_cible"


def test_label_only_is_capped_and_asks_measures(cfg, make):
    fit = _fit(cfg, make, categorie="pantalon", taille_annoncee="W36 L34")
    assert fit.size_frac <= 0.6
    assert any("tour de taille" in a for a in fit.to_ask)
    assert any("cuisse" in a for a in fit.to_ask)


def test_known_top_reference_same_model(cfg, make):
    base = dict(titre="Sweat C.P. Company Diagonal Raised Fleece Goggle",
                marque="C.P. Company", categorie="haut")
    good = _fit(cfg, make, taille_annoncee="L", **base)
    bad = _fit(cfg, make, taille_annoncee="M", **base)
    generic = _fit(cfg, make, titre="Sweat", marque="Autre", categorie="haut",
                   taille_annoncee="L")
    assert _status(good, "Référence connue") == "ok" and not good.hard_fail
    assert good.size_frac > generic.size_frac > bad.size_frac
    assert bad.hard_fail and "trop serré" in bad.hard_fail


def test_top_reference_not_generalised_to_other_models(cfg, make):
    fit = _fit(cfg, make, titre="Veste C.P. Company nylon", marque="C.P. Company",
               categorie="haut", taille_annoncee="M")
    assert not fit.hard_fail
    assert any("non généralisé" in n for n in fit.size_notes)


def test_top_ease_window(cfg, make):
    regular = _fit(cfg, make, categorie="haut", mesures={"a_plat": {"poitrine": 58}})
    tight = _fit(cfg, make, categorie="haut", mesures={"a_plat": {"poitrine": 51}})
    assert _status(regular, "Aisance") == "ok"
    assert tight.hard_fail                # 102 cm de tour pour 104 cm de poitrine
