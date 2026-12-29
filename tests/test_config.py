"""Tests de config.py : lecture/ecriture du .ini, aucune API Windows."""
from config import Config


def test_set_and_get_key(tmp_path):
    cfg = Config(tmp_path / "test.ini")
    cfg.set_key("dof_character", "w")
    assert cfg.keys() == {"dof_character": "w"}


def test_remove_key(tmp_path):
    cfg = Config(tmp_path / "test.ini")
    cfg.set_key("dof_character", "w")
    cfg.remove_key("dof_character")
    assert cfg.keys() == {}


def test_remove_key_missing_section_does_not_raise(tmp_path):
    cfg = Config(tmp_path / "test.ini")
    cfg.remove_key("nobody")  # ne doit pas lever, meme sans section [Keys]


def test_keys_ignores_blank_values(tmp_path):
    cfg = Config(tmp_path / "test.ini")
    cfg.cp.add_section("Keys")
    cfg.cp.set("Keys", "ghost", "")
    cfg.cp.set("Keys", "dof_character", "w")
    assert cfg.keys() == {"dof_character": "w"}


def test_save_and_reload_roundtrip(tmp_path):
    path = tmp_path / "test.ini"
    cfg = Config(path)
    cfg.set_key("dof_character", "w")
    cfg.set("CombatDetect", "1")
    cfg.save()

    reloaded = Config(path)
    assert reloaded.keys() == {"dof_character": "w"}
    assert reloaded.get("CombatDetect") == "1"


def test_settings_get_default_when_missing(tmp_path):
    cfg = Config(tmp_path / "test.ini")
    assert cfg.get("DoesNotExist", default="fallback") == "fallback"


def test_last_seen_roundtrip(tmp_path):
    cfg = Config(tmp_path / "test.ini")
    cfg.touch_last_seen("dof_character", "2026-10-01")
    assert cfg.last_seen() == {"dof_character": "2026-10-01"}


def test_last_seen_removal(tmp_path):
    cfg = Config(tmp_path / "test.ini")
    cfg.touch_last_seen("dof_character", "2026-10-01")
    cfg.remove_last_seen("dof_character")
    assert cfg.last_seen() == {}


def test_last_seen_empty_without_section(tmp_path):
    cfg = Config(tmp_path / "test.ini")
    assert cfg.last_seen() == {}
