"""Le format exact d'une page Vinted copiée n'a pas pu être observé : ces tests couvrent
les mises en page plausibles (cellules sur des lignes séparées ou séparées par des
tabulations). À compléter avec une vraie copie dès qu'on en a une."""
from vinted_bot.evaluate import evaluate
from vinted_bot.models import Listing
from vinted_bot.paste import parse_listing_page
from vinted_bot.search import render_search_page, size_hints, tailored_searches

PAGE_LIGNES = """Vinted
Rechercher des articles
Vendre maintenant
Hommes
Vêtements
Accueil
Hommes
Pantalons
Pantalon Gramicci ripstop coupe loose
L · Très bon état · Gramicci
45,00 €
47,95 €
Inclut la Protection acheteurs
Marque
Gramicci
Taille
L
État
Très bon état
Couleur
Kaki
Ajouté
il y a 2 heures
Pantalon ample et droit, porté quelques fois.
Taille : 45 cm à plat
Mesures à plat : cuisse 34 cm, bas 28 cm, longueur 104 cm.
Envoi
à partir de 2,88 €
Acheter
Faire une offre
jean_du_33
64 évaluations
Articles du membre
Jean skinny slim W30
12,00 €
"""

PAGE_TABS = """Jean Evisu baggy mouette
70,00 €
74,20 € inclut la Protection acheteurs
Marque\tEvisu
Taille\tW34 | FR 44
État\tNeuf sans étiquette
Couleur\tBleu
Jean très large, tour de taille 92 cm, cuisse 35 à plat, bas 30, longueur 106.
Envoi à partir de 3,50 €
Faire une offre
"""


def test_parse_lines_layout():
    page = parse_listing_page(PAGE_LIGNES)
    d = page.data
    assert d["titre"] == "Pantalon Gramicci ripstop coupe loose"
    assert d["marque"] == "Gramicci" and d["taille_annoncee"] == "L"
    assert d["etat"] == "Très bon état"
    assert d["prix"] == 45.0 and d["envoi"] == 2.88
    assert "cuisse 34 cm" in d["description"] and "45 cm" in d["description"]
    assert "skinny" not in d["description"]          # les autres annonces sont ignorées
    assert d["vendeur"]["evaluations"] == 64
    assert set(page.found) >= {"titre", "marque", "taille", "prix", "état", "description"}


def test_parse_tabs_layout_and_full_analysis(cfg):
    d = parse_listing_page(PAGE_TABS).data
    assert d["titre"] == "Jean Evisu baggy mouette"
    assert d["prix"] == 70.0 and d["envoi"] == 3.5
    assert d["marque"] == "Evisu" and d["taille_annoncee"].startswith("W34")
    assert d["etat"] == "Neuf sans étiquette"
    ev = evaluate(Listing.from_dict(d), cfg)
    assert ev.listing.category == "pants"
    assert ev.listing.measurements.circumference == {"waist": 92}
    assert ev.fit.cut_frac > 0.8


def test_parse_garbage_does_not_crash():
    assert parse_listing_page("bonjour").data == {}
    assert parse_listing_page("").found == []


def test_size_hints_come_from_profile(cfg):
    hints = size_hints(cfg)
    assert hints["pantalon"].startswith("W34 à W38")
    assert "56 à 62 cm" in hints["haut"]


def test_tailored_searches_put_favourites_first(cfg):
    sections = tailored_searches(cfg)
    tier, _, brands = sections[0]
    assert tier == "coup_de_coeur"
    assert {b for b, _ in brands} == set(cfg.brands.names("coup_de_coeur"))
    html = render_search_page(cfg)
    assert "search_text=evisu+jean+baggy" in html and "order=newest_first" in html
