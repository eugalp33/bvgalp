from vinted_bot.extract import detect_category, extract_measurements
from vinted_bot.models import CIRC, FLAT, LENGTH


def test_flat_header_applies_to_following_lines():
    ms = extract_measurements("Mesures à plat :\nTaille 45 cm\nCuisse 34 cm\nBas 28 cm\n"
                              "Longueur totale 104 cm\nEntrejambe 78 cm", "pants")
    assert ms.flat == {"waist": 45, "thigh": 34, "hem": 28}
    assert ms.length == {"total": 104, "inseam": 78}
    assert not ms.inferred


def test_explicit_methods_are_never_mixed():
    ms = extract_measurements("Tour de taille 90 cm, cuisse 30 cm à plat, tour de cuisse 64",
                              "pants")
    assert ms.circumference == {"waist": 90}
    assert ms.flat == {"thigh": 30}          # la 2e mesure de cuisse n'écrase pas la 1re


def test_next_measure_does_not_leak_its_method():
    ms = extract_measurements("Cuisse 33 / bas 27 / tour de taille 90 cm", "pants")
    assert ms.flat == {"thigh": 33, "hem": 27}
    assert ms.circumference == {"waist": 90}
    ms = extract_measurements("bas 27 tour de taille 90", "pants")
    assert ms.flat == {"hem": 27}


def test_method_inferred_from_value_is_flagged():
    ms = extract_measurements("Cuisse 35 / Bas de jambe 30 cm", "pants")
    assert ms.flat == {"thigh": 35, "hem": 30}
    assert ms.inferred == {f"{FLAT}:thigh", f"{FLAT}:hem"}


def test_size_label_and_prices_are_not_measurements():
    ms = extract_measurements("Taille L, très bon état. Prix 80 € négociable, bas prix", "pants")
    assert ms.is_empty()


def test_english_and_decimal_measurements():
    ms = extract_measurements("waist 44,5 flat, thigh 31, leg opening 24, inseam 81", "pants")
    assert ms.flat == {"waist": 44.5, "thigh": 31, "hem": 24}
    assert ms.length == {"inseam": 81}


def test_top_measurements_and_percentages():
    ms = extract_measurements("Aisselle à aisselle 60 cm, longueur 72 cm, manches 66cm. "
                              "Manches longues, 100% coton", "top")
    assert ms.flat == {"chest": 60}
    assert ms.length == {"body_length": 72, "sleeve": 66}


def test_large_values_are_circumference():
    ms = extract_measurements("ceinture 88, hanches 104", "pants")
    assert ms.circumference == {"waist": 88, "hips": 104}
    assert f"{CIRC}:waist" in ms.inferred


def test_detect_category():
    assert detect_category("Pantalon cargo Carhartt") == "pants"
    assert detect_category("Carhartt cargo pants") == "pants"
    assert detect_category("Veste en jean Levi's") == "jacket"
    assert detect_category("Denim jacket") == "jacket"
    assert detect_category("Sweat pants Nike") == "pants"
    assert detect_category("Short sleeve tee Stüssy") == "top"
    assert detect_category("Hoodie Human Made") == "top"
    assert detect_category("Lot divers", "baskets Salomon taille 44") == "shoes"
    assert detect_category("Objet mystère") is None


def test_lengths_go_to_length_group_whatever_the_header():
    ms = extract_measurements("Mesures à plat : longueur 104", "pants")
    assert ms.length == {"total": 104}
    assert LENGTH == "length"
