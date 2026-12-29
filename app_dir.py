"""Dossier de l'application : celui du script en développement, celui de l'exécutable
une fois compilé avec PyInstaller (où Path(__file__) ne pointe plus au bon endroit)."""
import sys
from pathlib import Path

if getattr(sys, "frozen", False):
    BASE_DIR = Path(sys.executable).parent
else:
    BASE_DIR = Path(__file__).parent
