"""Logique pure (aucune dépendance Windows) : lecture des titres et ordre des persos.

Port de ParseCharacterInfo / ExtractNameOrder / SortHwndsByNameOrder du script AHK.
"""
import re
from dataclasses import dataclass

CLASS_COLORS = {
    "Iop": "E74C3C", "Cra": "2ECC71", "Eniripsa": "F368E0", "Enutrof": "F1C40F",
    "Sram": "8E44AD", "Xelor": "3498DB", "Ecaflip": "E67E22", "Eliotrope": "1ABC9C",
    "Huppermage": "9B59B6", "Osamodas": "16A085", "Sadida": "27AE60", "Sacrieur": "C0392B",
    "Feca": "2980B9", "Pandawa": "D35400", "Roublard": "7F8C8D", "Zobal": "E84393",
    "Steamer": "95A5A6", "Forgelance": "D63031", "Ouginak": "6D4C41",
}
DEFAULT_CHIP_COLOR = "44415C"

ORDER_WORDS = {
    "un": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6, "sept": 7,
    "huit": 8, "neuf": 9, "dix": 10, "onze": 11, "douze": 12,
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
}


@dataclass(frozen=True)
class Character:
    hwnd: int
    title: str
    name: str
    cls: str

    @property
    def key(self) -> str:
        """Identifiant stable du perso (nom en minuscules), utilisé dans le .ini."""
        return self.name.lower()


def parse_character_info(title: str) -> tuple[str, str]:
    """Renvoie (nom, classe) à partir du titre de la fenêtre."""
    t = re.sub(r"dofus", "", title, flags=re.I)
    t = re.sub(r"\brelease\b", "", t, flags=re.I)
    t = re.sub(r"\d+(\.\d+)*", "", t)
    t = re.sub(r"\s+", " ", t).strip()

    found = ""
    for cls in CLASS_COLORS:
        if re.search(rf"\b{cls}\b", t, flags=re.I):
            found = cls
            t = re.sub(rf"\b{cls}\b", "", t, flags=re.I)
            break

    # Les "-" du titre ne sont des séparateurs de champs QUE lorsqu'ils sont isolés
    # (entourés d'espaces, ex. "Chirashi-Saumon - Iop - Release") : un "-" collé entre
    # deux lettres fait partie du pseudo lui-même (ex. "Chirashi-Saumon") et doit être
    # conservé, sinon la commande /invite ou /travel envoyée au jeu ne matche plus personne.
    t = re.sub(r"[|:_]+", " ", t)
    t = re.sub(r"(?:(?<=\s)|^)[-–]+(?=\s|$)", " ", t)
    name = re.sub(r"\s+", " ", t).strip()
    # Si rien de substantiel ne survit (ex. titre "Dofus" ou "Dofus 3.6.12.16 - Release"
    # pendant l'écran de chargement, avant que le perso soit affiché), ne PAS retomber sur
    # le titre brut complet : ça produirait un faux "personnage" nommé "Dofus". sort_characters
    # ignore les entrées au nom vide.
    return name, found


def _digit_order(title: str) -> int:
    t = re.sub(r"dofus", "", title, flags=re.I)
    t = re.sub(r"\brelease\b", "", t, flags=re.I)
    t = re.sub(r"\b\d+\.\d+(\.\d+)*\b", "", t).strip()
    m = re.search(r"(\d{1,2})\s*$", t)
    return int(m.group(1)) if m else 0


def name_order(name: str, raw_title: str = "") -> int:
    """Demoone -> 1, Demotwo -> 2 ... Inconnu -> 9999 (fin de liste)."""
    low = name.lower()
    best, best_len = 0, 0
    for word, val in ORDER_WORDS.items():
        if len(word) > best_len and low.endswith(word):
            best, best_len = val, len(word)
    if best:
        return best
    if raw_title:
        d = _digit_order(raw_title)
        if d:
            return d
    return 9999


def sort_characters(windows: list[tuple[int, str]]) -> list[Character]:
    """windows = [(hwnd, titre), ...] -> personnages triés (tri stable).
    Une fenêtre encore à l'écran de chargement (pas de nom de perso extractible) est
    ignorée plutôt que de produire un faux personnage."""
    chars = []
    for hwnd, title in windows:
        name, cls = parse_character_info(title)
        if not name:
            continue
        chars.append(Character(hwnd, title, name, cls))
    return sorted(chars, key=lambda c: (name_order(c.name, c.title), c.name.lower()))
