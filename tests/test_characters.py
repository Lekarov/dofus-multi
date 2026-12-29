"""Tests de characters.py : logique pure (aucune API Windows), donc testable sans Dofus."""
from characters import Character, name_order, parse_character_info, sort_characters


def test_parse_character_info_keeps_hyphen_in_pseudo():
    # Regression : un tiret COLLE au pseudo (ex. "Chirashi-Saumon") faisait planter
    # /invite et /travel car il etait confondu avec un separateur de champ du titre.
    name, cls = parse_character_info("Chirashi-Saumon - Iop - 3.6.12.16 - Release")
    assert name == "Chirashi-Saumon"
    assert cls == "Iop"


def test_parse_character_info_simple_name():
    name, cls = parse_character_info("DofCharacter - Cra - 3.6.12.16 - Release")
    assert name == "DofCharacter"
    assert cls == "Cra"


def test_parse_character_info_unknown_class():
    name, cls = parse_character_info("Gugus - 3.6.12.16 - Release")
    assert name == "Gugus"
    assert cls == ""


def test_parse_character_info_loading_screen_has_no_name():
    # Regression : avant que le perso soit affiche, le titre est juste "Dofus" ou
    # "Dofus 3.6.12.16 - Release" -> ne doit PAS retomber sur le titre brut complet
    # (produirait un faux personnage nomme "Dofus").
    assert parse_character_info("Dofus") == ("", "")
    assert parse_character_info("Dofus 3.6.12.16 - Release") == ("", "")


def test_sort_characters_skips_loading_screen_windows():
    windows = [(1, "Dofus"), (2, "DofCharacter - Cra - Release")]
    chars = sort_characters(windows)
    assert [c.name for c in chars] == ["DofCharacter"]


def test_name_order_french_suffix():
    assert name_order("Demoone") == 1
    assert name_order("Demotwo") == 2
    assert name_order("Haristrois") == 3


def test_name_order_english_suffix():
    assert name_order("Harisone") == 1
    assert name_order("Haristwo") == 2


def test_name_order_unknown_falls_back_to_digit_in_title():
    # Le chiffre ne vaut que s'il est le dernier token du titre (convention de l'ancien
    # script AHK, ex. "Gugus 5") : avec un suffixe derriere (ex. "... - Release"), aucun
    # chiffre n'est trouve en fin de chaine et name_order retombe sur 9999 (voir
    # test_name_order_digit_not_at_end_of_title_is_ignored).
    assert name_order("Gugus", raw_title="Gugus - Iop - 5") == 5


def test_name_order_digit_not_at_end_of_title_is_ignored():
    assert name_order("Gugus", raw_title="Gugus - Iop - 5 - Release") == 9999


def test_name_order_truly_unknown_goes_last():
    assert name_order("Gugus") == 9999


def test_character_key_is_lowercase_name():
    c = Character(hwnd=1, title="Chirashi-Saumon - Iop - Release", name="Chirashi-Saumon", cls="Iop")
    assert c.key == "chirashi-saumon"


def test_sort_characters_orders_by_name_suffix_then_alpha():
    windows = [
        (3, "Haristrois - Iop - Release"),
        (1, "Demoone - Cra - Release"),
        (2, "Demotwo - Eniripsa - Release"),
        (4, "Gugus - Sram - Release"),  # pas de suffixe reconnu -> va en dernier
    ]
    chars = sort_characters(windows)
    assert [c.name for c in chars] == ["Demoone", "Demotwo", "Haristrois", "Gugus"]


def test_sort_characters_is_stable_for_ties():
    # Deux persos sans suffixe reconnu : l'ordre alphabetique doit departager.
    windows = [(1, "Zoro - Release"), (2, "Abel - Release")]
    chars = sort_characters(windows)
    assert [c.name for c in chars] == ["Abel", "Zoro"]
