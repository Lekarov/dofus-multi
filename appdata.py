"""Dossier de configuration persistante : %APPDATA%/<org>/DofusMulti/.

<org> = "DofMulti" par défaut (nom de l’outil DofMulti). Pour une installation locale qui
doit se ranger sous un autre éditeur (ex. Maintainer, comme les autres outils maison —
voir Export TAC/app/config.py), dépose un fichier texte "appdata_org.local.txt" à côté du
script/exe avec le nom voulu dedans : il n'est JAMAIS versionné (voir .gitignore), donc ne
part jamais sur GitHub, et prend le dessus sur la valeur par défaut.
"""
import os
from pathlib import Path

from app_dir import BASE_DIR

DEFAULT_ORG = "DofMulti"

_override_file = BASE_DIR / "appdata_org.local.txt"
ORG = _override_file.read_text(encoding="utf-8").strip() if _override_file.exists() else DEFAULT_ORG
ORG = ORG or DEFAULT_ORG

APP_DATA_DIR = (Path(os.environ["DOFUSMULTI_DATA_DIR"]) if os.getenv("DOFUSMULTI_DATA_DIR")
                else Path(os.getenv("APPDATA", str(Path.home()))) / ORG / "DofusMulti")
APP_DATA_DIR.mkdir(parents=True, exist_ok=True)

CONFIG_PATH = APP_DATA_DIR / "DofusMultiManager.ini"


def migrate_legacy_config(legacy_path: Path) -> None:
    """Reprend l'ancien DofusMultiManager.ini (à côté de l'exe, avant la bascule vers
    AppData) si l'emplacement AppData est encore vide — pour ne pas perdre les touches,
    calibrages, etc. déjà enregistrés."""
    if CONFIG_PATH.exists() or not legacy_path.exists() or legacy_path == CONFIG_PATH:
        return
    try:
        CONFIG_PATH.write_bytes(legacy_path.read_bytes())
    except OSError:
        pass
