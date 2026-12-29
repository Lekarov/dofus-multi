"""Lecture/écriture de DofusMultiManager.ini (même format que le script AHK).

Section [Keys] : nom_du_perso_en_minuscules=touche
Les autres sections ([Settings]...) sont conservées telles quelles.
"""
import configparser
from pathlib import Path


class Config:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.cp = configparser.ConfigParser(interpolation=None, delimiters=("=",))
        self.load()

    def load(self) -> None:
        self.cp = configparser.ConfigParser(interpolation=None, delimiters=("=",))
        if not self.path.exists():
            return
        for enc in ("utf-8-sig", "cp1252"):
            try:
                with open(self.path, encoding=enc) as f:
                    self.cp.read_file(f)
                return
            except (UnicodeError, configparser.Error):
                self.cp = configparser.ConfigParser(interpolation=None, delimiters=("=",))

    def save(self) -> None:
        with open(self.path, "w", encoding="utf-8") as f:
            self.cp.write(f, space_around_delimiters=False)

    # --- touches par perso ---
    def _section_keys(self, section: str) -> dict[str, str]:
        if not self.cp.has_section(section):
            return {}
        return {n.lower(): k.strip() for n, k in self.cp.items(section) if k.strip()}

    def keys(self) -> dict[str, str]:
        return self._section_keys("Keys")

    def set_key(self, name_lower: str, key: str) -> None:
        if not self.cp.has_section("Keys"):
            self.cp.add_section("Keys")
        self.cp.set("Keys", name_lower, key)

    def remove_key(self, name_lower: str) -> None:
        if self.cp.has_section("Keys"):
            self.cp.remove_option("Keys", name_lower)

    # --- raccourcis d'échange par compte (même mécanique, section séparée pour ne pas
    # entrer en conflit avec les touches de bascule de fenêtre) ---
    def trade_keys(self) -> dict[str, str]:
        return self._section_keys("TradeKeys")

    def replace_trade_keys(self, mapping: dict[str, str]) -> None:
        if self.cp.has_section("TradeKeys"):
            self.cp.remove_section("TradeKeys")
        if mapping:
            self.cp.add_section("TradeKeys")
            for name_lower, key in mapping.items():
                self.cp.set("TradeKeys", name_lower, key)

    # --- dernière fois qu'un perso a été vu en jeu (pour nettoyer les touches orphelines
    # sans jamais supprimer celle d'un compte juste temporairement fermé) ---
    def last_seen(self) -> dict[str, str]:
        if not self.cp.has_section("LastSeen"):
            return {}
        return dict(self.cp.items("LastSeen"))

    def touch_last_seen(self, name_lower: str, iso_date: str) -> None:
        if not self.cp.has_section("LastSeen"):
            self.cp.add_section("LastSeen")
        self.cp.set("LastSeen", name_lower, iso_date)

    def remove_last_seen(self, name_lower: str) -> None:
        if self.cp.has_section("LastSeen"):
            self.cp.remove_option("LastSeen", name_lower)

    # --- réglages généraux ([Settings]) ---
    def get(self, key: str, default: str = "", section: str = "Settings") -> str:
        return self.cp.get(section, key, fallback=default)

    def set(self, key: str, value, section: str = "Settings") -> None:
        if not self.cp.has_section(section):
            self.cp.add_section(section)
        self.cp.set(section, key, str(value))
