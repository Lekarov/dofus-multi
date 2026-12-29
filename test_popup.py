"""Test isolé de la détection du popup de montée de niveau.

Vérifie TOUTES les fenêtres Dofus détectées, comme le fait l'appli réelle —
en lisant le contenu propre de chaque fenêtre (même cachée derrière une autre).

Usage :
    python test_popup.py

Fais en sorte que le popup de montée de niveau soit affiché sur un des comptes
(peu importe que sa fenêtre soit au premier plan ou pas), puis lance ce script.
"""
import time
from pathlib import Path

import imagesearch
import winapi
from characters import sort_characters

POPUP_IMAGE = Path(__file__).parent / "popup_levelup.png"

if not POPUP_IMAGE.exists():
    print(f"ECHEC : {POPUP_IMAGE} n'existe pas dans ce dossier.")
    raise SystemExit(1)

print(f"Image utilisée : {POPUP_IMAGE}")
print("Assure-toi que le popup de montée de niveau est affiché sur un des comptes.")
for i in (3, 2, 1):
    print(i, "...")
    time.sleep(1)

chars = sort_characters(winapi.list_windows())
if not chars:
    print("ECHEC : aucune fenêtre Dofus détectée.")
    raise SystemExit(1)

print(f"{len(chars)} compte(s) détecté(s) : {', '.join(c.name for c in chars)}")

any_found = False
for c in chars:
    found = imagesearch.find_button(POPUP_IMAGE, c.hwnd, scales=(1.0, 0.85, 1.15, 0.7, 1.4))
    if found:
        print(f"{c.name} : TROUVÉ en {found[0]},{found[1]} (échelle {found[2]})")
        any_found = True
    else:
        print(f"{c.name} : pas trouvé")

if not any_found:
    print()
    print("Rien trouvé nulle part. Enregistrement d'une capture de chaque fenêtre pour comparaison...")
    imagesearch._ensure_deps()
    for c in chars:
        hay, _ox, _oy = imagesearch.capture_window_bgr(c.hwnd)
        if hay is not None:
            out = Path(__file__).parent / f"test_popup_capture_{c.key}.png"
            imagesearch.cv2.imwrite(str(out), hay)
            print(f"{c.name} -> {out}")
    print("Compare une de ces captures à popup_levelup.png : cadrage, zoom du jeu ?")
