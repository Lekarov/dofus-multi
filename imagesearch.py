"""Recherche d'un bouton/popup DANS une fenêtre (remplace ImageSearch de AHK).

Capture le contenu propre de la fenêtre via PrintWindow (comme combat.py pour le
bouton FIN DE TOUR) — pas une capture de l'écran physique. C'est essentiel : plusieurs
fenêtres Dofus se superposent généralement au même endroit, donc une capture d'écran à
des coordonnées données renverrait toujours le contenu de la fenêtre au premier plan,
peu importe quel hwnd on croit cibler. PrintWindow lit le contenu réel de CHAQUE
fenêtre, même cachée derrière une autre.

Recherche à plusieurs échelles avec OpenCV (rapide, contrairement à une recherche
pixel par pixel en pur Python). cv2/numpy sont assez lourds (~100 Mo en mémoire) et ne
servent qu'à l'invitation de groupe et à la détection de popups : ils ne sont donc
importés qu'au premier appel réel, pas au démarrage de l'appli.
"""
import ctypes
from pathlib import Path

import winapi
from winapi import gdi32, user32

cv2 = None
np = None


def _ensure_deps() -> None:
    global cv2, np
    if cv2 is None:
        import cv2 as _cv2
        import numpy as _np
        cv2, np = _cv2, _np


def capture_window_bgr(hwnd: int):
    """Capture le contenu propre de hwnd (PrintWindow, marche même en arrière-plan).
    Renvoie (tableau numpy BGR, x_écran, y_écran) ou (None, 0, 0)."""
    _ensure_deps()
    x, y, w, h = winapi.window_rect(hwnd)
    if w <= 0 or h <= 0:
        return None, 0, 0
    screen = user32.GetDC(None)
    if not screen:
        return None, 0, 0
    mem = gdi32.CreateCompatibleDC(screen)
    bmp = gdi32.CreateCompatibleBitmap(screen, w, h) if mem else None
    if not mem or not bmp:
        if bmp:
            gdi32.DeleteObject(bmp)
        if mem:
            gdi32.DeleteDC(mem)
        user32.ReleaseDC(None, screen)
        return None, 0, 0
    old = gdi32.SelectObject(mem, bmp)
    try:
        if not user32.PrintWindow(hwnd, mem, 3):  # PW_CLIENTONLY | PW_RENDERFULLCONTENT
            return None, 0, 0
        bih = _BIH()
        bih.biSize = ctypes.sizeof(bih)
        bih.biWidth, bih.biHeight, bih.biPlanes, bih.biBitCount = w, -h, 1, 32  # top-down
        buf = (ctypes.c_ubyte * (w * h * 4))()
        gdi32.GetDIBits(mem, bmp, 0, h, buf, ctypes.byref(bih), 0)
        arr = np.frombuffer(buf, dtype=np.uint8).reshape(h, w, 4)
        return arr[:, :, :3].copy(), x, y  # BGRA -> BGR
    finally:
        gdi32.SelectObject(mem, old)
        gdi32.DeleteObject(bmp)
        gdi32.DeleteDC(mem)
        user32.ReleaseDC(None, screen)


class _BIH(ctypes.Structure):
    _fields_ = [("biSize", ctypes.c_uint32), ("biWidth", ctypes.c_long), ("biHeight", ctypes.c_long),
                ("biPlanes", ctypes.c_uint16), ("biBitCount", ctypes.c_uint16), ("biCompression", ctypes.c_uint32),
                ("biSizeImage", ctypes.c_uint32), ("biXPelsPerMeter", ctypes.c_long),
                ("biYPelsPerMeter", ctypes.c_long), ("biClrUsed", ctypes.c_uint32),
                ("biClrImportant", ctypes.c_uint32)]


gdi32.GetDIBits.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32,
                            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32]

_template_cache: dict = {}
# Dernière échelle qui a matché pour (image, hwnd) : un même bouton est cherché plusieurs
# fois de suite au même zoom (ex. poll toutes les 120ms pendant l'attente du clic
# ACCEPTER), donc tester cette échelle en premier évite de rebalayer les 6 à chaque tick.
_scale_cache: dict[tuple[str, int], float] = {}


def _load_template(path: Path):
    key = str(path)
    if key not in _template_cache:
        img = cv2.imread(key, cv2.IMREAD_COLOR)  # ignore l'alpha, comme AHK (taille seulement)
        _template_cache[key] = img
    return _template_cache[key]


def find_button(image_path: Path, hwnd: int, scales=(1.0, 1.25, 1.5, 0.75, 2.0, 0.5), threshold: float = 0.78):
    """Cherche image_path dans le contenu propre de la fenêtre hwnd (même cachée).
    Renvoie (cx, cy, scale) en coordonnées écran (utilisables pour un clic), ou None."""
    _ensure_deps()
    tpl = _load_template(image_path)
    if tpl is None:
        return None
    hay, ox, oy = capture_window_bgr(hwnd)
    if hay is None:
        return None
    h, w = hay.shape[:2]
    th, tw = tpl.shape[:2]

    cache_key = (str(image_path), hwnd)
    ordered_scales = list(scales)
    cached = _scale_cache.get(cache_key)
    if cached in ordered_scales:
        ordered_scales.remove(cached)
        ordered_scales.insert(0, cached)

    for scale in ordered_scales:
        sw, sh = round(tw * scale), round(th * scale)
        if sw < 8 or sh < 4 or sw > w or sh > h:
            continue
        resized = cv2.resize(tpl, (sw, sh), interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR)
        res = cv2.matchTemplate(hay, resized, cv2.TM_CCOEFF_NORMED)
        _, max_val, _, max_loc = cv2.minMaxLoc(res)
        if max_val >= threshold:
            _scale_cache[cache_key] = scale
            return (ox + max_loc[0] + sw // 2, oy + max_loc[1] + sh // 2, scale)
    _scale_cache.pop(cache_key, None)  # plus aucune échelle ne matche : on ne reste pas sur un cache périmé
    return None
