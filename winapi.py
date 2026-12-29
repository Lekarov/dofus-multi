"""Accès Windows (ctypes pur, aucune dépendance) : fenêtres, activation, grille."""
import ctypes
import math
import os
import time
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)
WM_HOTKEY = 0x0312
PNJ_HOTKEY_ID = 0x504E
user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
user32.RegisterHotKey.restype = wintypes.BOOL
user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
user32.UnregisterHotKey.restype = wintypes.BOOL
user32.GetClipboardSequenceNumber.restype = wintypes.DWORD


def register_pnj_hotkey(hwnd: int) -> bool:
    return bool(user32.RegisterHotKey(hwnd, PNJ_HOTKEY_ID, 0x0001 | 0x0002 | 0x4000, ord('P')))


def unregister_pnj_hotkey(hwnd: int) -> None:
    user32.UnregisterHotKey(hwnd, PNJ_HOTKEY_ID)


def clipboard_sequence() -> int:
    return int(user32.GetClipboardSequenceNumber())

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

user32.EnumWindows.argtypes = [WNDENUMPROC, wintypes.LPARAM]
user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.IsIconic.argtypes = [wintypes.HWND]
user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
user32.GetForegroundWindow.restype = wintypes.HWND
user32.AttachThreadInput.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.BOOL]
user32.keybd_event.argtypes = [wintypes.BYTE, wintypes.BYTE, wintypes.DWORD, ctypes.c_size_t]
user32.BringWindowToTop.argtypes = [wintypes.HWND]
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.SetActiveWindow.argtypes = [wintypes.HWND]
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                ctypes.c_int, ctypes.c_int, wintypes.UINT]
user32.SystemParametersInfoW.argtypes = [wintypes.UINT, wintypes.UINT, ctypes.c_void_p, wintypes.UINT]

kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                ctypes.POINTER(wintypes.DWORD)]
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.GetCurrentThreadId.restype = wintypes.DWORD

SW_MINIMIZE, SW_RESTORE = 6, 9
SWP_NOZORDER, SWP_NOACTIVATE = 0x0004, 0x0010


def _exe_name(hwnd) -> str:
    # Pas de cache entre rafraîchissements : Windows recycle les HWND (une fenêtre
    # fermée peut voir son HWND réattribué à une autre appli), donc un cache figé
    # finirait par identifier la mauvaise fenêtre comme "dofus.exe". La requête est
    # assez légère (OpenProcess + QueryFullProcessImageNameW) pour être refaite à
    # chaque rafraîchissement sans impact perceptible.
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    h = kernel32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
    name = ""
    if h:
        try:
            buf = ctypes.create_unicode_buffer(520)
            size = wintypes.DWORD(520)
            if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
                name = os.path.basename(buf.value).lower()
        finally:
            kernel32.CloseHandle(h)
    return name


def list_windows(exe: str = "dofus.exe") -> list[tuple[int, str]]:
    """Fenêtres visibles de l'exécutable donné : [(hwnd, titre), ...]."""
    result: list[tuple[int, str]] = []

    def cb(hwnd, _lparam):
        if user32.IsWindowVisible(hwnd):
            n = user32.GetWindowTextLengthW(hwnd)
            if n:
                buf = ctypes.create_unicode_buffer(n + 1)
                user32.GetWindowTextW(hwnd, buf, n + 1)
                if _exe_name(hwnd) == exe:
                    result.append((hwnd, buf.value))
        return True

    user32.EnumWindows(WNDENUMPROC(cb), 0)
    return result


def foreground() -> int:
    return user32.GetForegroundWindow() or 0


def fast_activate(hwnd: int) -> None:
    """Port de FastActivate : contourne le verrou de premier plan de Windows."""
    my_tid = kernel32.GetCurrentThreadId()
    target_tid = user32.GetWindowThreadProcessId(hwnd, None)
    fore = foreground()
    fore_tid = user32.GetWindowThreadProcessId(fore, None) if fore and fore != hwnd else 0

    if fore_tid and fore_tid != my_tid:
        user32.AttachThreadInput(my_tid, fore_tid, True)
    user32.AttachThreadInput(my_tid, target_tid, True)

    user32.keybd_event(0x12, 0, 0, 0)  # ALT down
    user32.keybd_event(0x12, 0, 2, 0)  # ALT up

    user32.BringWindowToTop(hwnd)
    if user32.IsIconic(hwnd):  # on ne « restaure » que si minimisée (évite de dé-maximiser)
        user32.ShowWindow(hwnd, SW_RESTORE)
    user32.SetForegroundWindow(hwnd)
    user32.SetActiveWindow(hwnd)

    user32.AttachThreadInput(my_tid, target_tid, False)
    if fore_tid and fore_tid != my_tid:
        user32.AttachThreadInput(my_tid, fore_tid, False)

    if foreground() != hwnd:  # dernier recours : minimiser puis restaurer
        user32.ShowWindow(hwnd, SW_MINIMIZE)
        time.sleep(0.015)
        user32.ShowWindow(hwnd, SW_RESTORE)
        user32.SetForegroundWindow(hwnd)
        user32.SetActiveWindow(hwnd)


def tile_windows(hwnds: list[int]) -> None:
    """Range les fenêtres en grille sur la zone de travail de l'écran principal."""
    n = len(hwnds)
    if n == 0:
        return
    rect = wintypes.RECT()
    user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0)  # SPI_GETWORKAREA
    cols = math.ceil(math.sqrt(n))
    rows = math.ceil(n / cols)
    w = (rect.right - rect.left) // cols
    h = (rect.bottom - rect.top) // rows
    for i, hwnd in enumerate(hwnds):
        col, row = i % cols, i // cols
        user32.ShowWindow(hwnd, SW_RESTORE)
        user32.SetWindowPos(hwnd, None, rect.left + col * w, rect.top + row * h, w, h,
                            SWP_NOZORDER | SWP_NOACTIVATE)


# ---------------------------------------------------------------------
# Raccourcis clavier : résolution nom de touche -> VK (le hook contextuel qui les
# enregistre réellement vit dans hooks.py, pas ici — voir InputHooks.set_contextual_hotkeys)
# ---------------------------------------------------------------------
user32.VkKeyScanW.argtypes = [wintypes.WCHAR]
user32.VkKeyScanW.restype = ctypes.c_short
user32.MapVirtualKeyW.argtypes = [wintypes.UINT, wintypes.UINT]
user32.MapVirtualKeyW.restype = wintypes.UINT
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short

_NAMED_VKS = {
    "space": 0x20, "tab": 0x09, "esc": 0x1B, "escape": 0x1B, "enter": 0x0D,
    "insert": 0x2D, "delete": 0x2E, "home": 0x24, "end": 0x23,
    "pageup": 0x21, "pagedown": 0x22, "left": 0x25, "up": 0x26,
    "right": 0x27, "down": 0x28, "scrolllock": 0x91,
}

VK_SHIFT, VK_CONTROL, VK_MENU = 0x10, 0x11, 0x12
MODIFIER_VKS = (VK_CONTROL, VK_MENU, VK_SHIFT)
_MODIFIER_NAMES = {
    "ctrl": VK_CONTROL, "control": VK_CONTROL,
    "alt": VK_MENU,
    "shift": VK_SHIFT,
}


def key_to_vks(key: str) -> list[int]:
    """Nom de touche saisi dans l'appli -> codes VK à enregistrer.

    Un chiffre enregistre la rangée du haut ET le pavé numérique.
    """
    k = key.strip()
    if not k:
        return []
    low = k.lower()
    if len(k) == 1:
        if k.isascii() and k.isdigit():
            return [0x30 + int(k), 0x60 + int(k)]
        if k.isascii() and k.isalpha():
            return [ord(k.upper())]
        r = user32.VkKeyScanW(k)
        return [r & 0xFF] if r != -1 else []
    if low.startswith("f") and low[1:].isdigit() and 1 <= int(low[1:]) <= 24:
        return [0x70 + int(low[1:]) - 1]
    if low.startswith("numpad") and low[6:].isdigit() and len(low) == 7:
        return [0x60 + int(low[6:])]
    if low in _NAMED_VKS:
        return [_NAMED_VKS[low]]
    return []


def parse_hotkey(text: str) -> tuple[frozenset[int], list[int]]:
    """"C" -> (set(), [vk C]). "ctrl+c" / "alt+c" -> ({VK_CONTROL}, [vk C]), etc.
    Modificateur(s) combinables ("ctrl+shift+c"). Touche ou modificateur
    non reconnu -> (frozenset(), []) : considéré invalide par l'appelant."""
    parts = [p for p in (p.strip() for p in text.split("+")) if p]
    if not parts:
        return frozenset(), []
    *mod_names, base = parts
    mods = set()
    for name in mod_names:
        vk = _MODIFIER_NAMES.get(name.lower())
        if vk is None:
            return frozenset(), []
        mods.add(vk)
    return frozenset(mods), key_to_vks(base)


def held_modifiers() -> frozenset[int]:
    """Modificateurs (Ctrl/Alt/Shift) physiquement enfoncés à l'instant de l'appel."""
    return frozenset(vk for vk in MODIFIER_VKS if user32.GetAsyncKeyState(vk) & 0x8000)


def vk_from_scancode(sc: int) -> int:
    """VK de la touche physique de scancode donné (0x29 = ², selon la disposition)."""
    return user32.MapVirtualKeyW(sc, 3)  # MAPVK_VSC_TO_VK_EX


# ---------------------------------------------------------------------
# Souris, curseur, capture d'écran légère (pour le clic synchronisé)
# ---------------------------------------------------------------------
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)


class CURSORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("hCursor", wintypes.HANDLE), ("ptScreenPos", wintypes.POINT)]


user32.GetCursorInfo.argtypes = [ctypes.POINTER(CURSORINFO)]
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
user32.mouse_event.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.DWORD,
                               wintypes.DWORD, ctypes.c_size_t]
user32.WindowFromPoint.argtypes = [wintypes.POINT]
user32.WindowFromPoint.restype = wintypes.HWND
user32.GetAncestor.argtypes = [wintypes.HWND, wintypes.UINT]
user32.GetAncestor.restype = wintypes.HWND
user32.GetDC.argtypes = [wintypes.HWND]
user32.GetDC.restype = wintypes.HDC
user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
gdi32.CreateCompatibleDC.argtypes = [wintypes.HDC]
gdi32.CreateCompatibleDC.restype = wintypes.HDC
gdi32.CreateCompatibleBitmap.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
gdi32.CreateCompatibleBitmap.restype = wintypes.HBITMAP
gdi32.SelectObject.argtypes = [wintypes.HDC, wintypes.HGDIOBJ]
gdi32.SelectObject.restype = wintypes.HGDIOBJ
gdi32.BitBlt.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                         wintypes.HDC, ctypes.c_int, ctypes.c_int, wintypes.DWORD]
gdi32.GetPixel.argtypes = [wintypes.HDC, ctypes.c_int, ctypes.c_int]
gdi32.GetPixel.restype = wintypes.DWORD
gdi32.DeleteObject.argtypes = [wintypes.HGDIOBJ]
gdi32.DeleteDC.argtypes = [wintypes.HDC]


def window_rect(hwnd: int) -> tuple[int, int, int, int]:
    """(x, y, largeur, hauteur) de la fenêtre, bordures comprises (comme WinGetPos)."""
    r = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return r.left, r.top, r.right - r.left, r.bottom - r.top


def root_window_at(x: int, y: int) -> int:
    """Fenêtre de premier niveau sous le point écran (x, y)."""
    h = user32.WindowFromPoint(wintypes.POINT(x, y))
    if not h:
        return 0
    return user32.GetAncestor(h, 2) or h  # GA_ROOT


def move_mouse(x: int, y: int) -> None:
    user32.SetCursorPos(int(x), int(y))


def left_click() -> None:
    user32.mouse_event(0x0002, 0, 0, 0, 0)  # LEFTDOWN
    time.sleep(0.003)
    user32.mouse_event(0x0004, 0, 0, 0, 0)  # LEFTUP


def right_click() -> None:
    user32.mouse_event(0x0008, 0, 0, 0, 0)  # RIGHTDOWN
    time.sleep(0.003)
    user32.mouse_event(0x0010, 0, 0, 0, 0)  # RIGHTUP


def click_at(hwnd: int, ratio: tuple[float, float], button: str = "left", settle_s: float = 0.12, *, cancel_event=None) -> bool:
    """Positionne la souris au point (ratio_x, ratio_y) de la fenêtre hwnd et clique.
    Renvoie False si la fenêtre n'a pas une taille exploitable.
    settle_s : temps laissé entre chaque mouvement/le clic, pour les menus du jeu qui
    sont lents à reconnaître le survol (augmenter si un clic semble "tomber dans le vide")."""
    if cancel_event is not None and cancel_event.is_set():
        return False
    left, top, w, h = window_rect(hwnd)
    if w <= 0 or h <= 0:
        return False
    x, y = left + round(w * ratio[0]), top + round(h * ratio[1])
    # Un SetCursorPos qui téléporte directement sur la cible (sans mouvement intermédiaire)
    # n'est parfois pas vu comme un vrai survol par le jeu (ex. un menu/dropdown qui exige
    # un déplacement de souris pour s'activer) : on approche d'abord à quelques pixels,
    # puis on bouge sur la cible exacte juste avant de cliquer, avec une pause généreuse
    # entre chaque étape pour laisser le moteur du jeu le temps de réagir.
    move_mouse(x - 2, y - 2)
    if cancel_event is not None:
        if cancel_event.wait(settle_s): return False
    else:
        time.sleep(settle_s)
    move_mouse(x, y)
    if cancel_event is not None:
        if cancel_event.wait(settle_s): return False
    else:
        time.sleep(settle_s)
    (right_click if button == "right" else left_click)()
    return True


# Position de la barre de tchat en % de la fenêtre (ancrée en bas à gauche, quasi
# invariante par résolution puisque Dofus ne redimensionne pas son HUD proportionnellement).
CHAT_CLICK_RATIO = (0.07, 0.985)


def click_chat_input(hwnd: int) -> None:
    """Clique dans la barre de tchat pour lui donner le focus clavier AVANT de taper/coller.
    Envoyer juste la touche Entrée ne suffit pas toujours à faire gagner le focus réel au
    champ de saisie du jeu : le Ctrl+V qui suit part alors dans le vide, sans la moindre
    erreur ni exception (silencieux, donc particulièrement piégeux à diagnostiquer)."""
    left, top, w, h = window_rect(hwnd)
    if w <= 0 or h <= 0:
        return
    x = left + round(w * CHAT_CLICK_RATIO[0])
    y = top + round(h * CHAT_CLICK_RATIO[1])
    move_mouse(x, y)
    time.sleep(0.03)
    left_click()


def cursor_handle() -> int:
    ci = CURSORINFO()
    ci.cbSize = ctypes.sizeof(CURSORINFO)
    user32.GetCursorInfo(ctypes.byref(ci))
    return ci.hCursor or 0


def snapshot(x: int, y: int, w: int, h: int, cols: int = 6, rows: int = 4) -> list[int]:
    """Grille de pixels de la zone écran donnée (un seul BitBlt), pour détecter un changement."""
    if w <= 0 or h <= 0:
        return []
    screen = user32.GetDC(None)
    if not screen:
        return []
    mem = gdi32.CreateCompatibleDC(screen)
    bmp = gdi32.CreateCompatibleBitmap(screen, w, h) if mem else None
    if not mem or not bmp:
        if bmp:
            gdi32.DeleteObject(bmp)
        if mem:
            gdi32.DeleteDC(mem)
        user32.ReleaseDC(None, screen)
        return []
    old = gdi32.SelectObject(mem, bmp)
    gdi32.BitBlt(mem, 0, 0, w, h, screen, x, y, 0x00CC0020)  # SRCCOPY
    pts = []
    for c in range(cols):
        px = round(w * (c + 0.5) / cols)
        for r in range(rows):
            py = round(h * (r + 0.5) / rows)
            pts.append(gdi32.GetPixel(mem, px, py))
    gdi32.SelectObject(mem, old)
    gdi32.DeleteObject(bmp)
    gdi32.DeleteDC(mem)
    user32.ReleaseDC(None, screen)
    return pts


def snapshot_changed(before: list[int], after: list[int], threshold: int = 2) -> bool:
    diff = 0
    for a, b in zip(before, after):
        if a != b:
            diff += 1
            if diff >= threshold:
                return True
    return False



# ---------------------------------------------------------------------
# Zone client + capture d'une fenêtre (PrintWindow) pour la détection du tour
# ---------------------------------------------------------------------
user32.IsWindow.argtypes = [wintypes.HWND]
user32.IsWindow.restype = wintypes.BOOL
user32.PrintWindow.argtypes = [wintypes.HWND, wintypes.HDC, wintypes.UINT]
user32.PrintWindow.restype = wintypes.BOOL
user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]


def client_rect(hwnd: int) -> tuple[int, int, int, int]:
    """(x, y, largeur, hauteur) de la zone cliente, x/y en coordonnées écran."""
    r = wintypes.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(r))
    pt = wintypes.POINT(0, 0)
    user32.ClientToScreen(hwnd, ctypes.byref(pt))
    return pt.x, pt.y, r.right, r.bottom


# ---------------------------------------------------------------------
# Presse-papier + envoi de texte dans le chat (pour l'invitation de groupe)
# ---------------------------------------------------------------------
user32.OpenClipboard.argtypes = [wintypes.HWND]
user32.CloseClipboard.argtypes = []
user32.EmptyClipboard.argtypes = []
user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
user32.SetClipboardData.restype = wintypes.HANDLE
user32.GetClipboardData.argtypes = [wintypes.UINT]
user32.GetClipboardData.restype = wintypes.HANDLE
kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002


def set_clipboard_text(text: str) -> bool:
    for _ in range(5):
        if user32.OpenClipboard(None):
            break
        time.sleep(0.05)
    else:
        return False
    try:
        user32.EmptyClipboard()
        data = text.encode("utf-16-le") + b"\x00\x00"  # terminateur nul (2 octets en UTF-16)
        h = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
        if not h:
            return False
        ptr = kernel32.GlobalLock(h)
        ctypes.memmove(ptr, data, len(data))
        kernel32.GlobalUnlock(h)
        return bool(user32.SetClipboardData(CF_UNICODETEXT, h))
    finally:
        user32.CloseClipboard()


def get_clipboard_text() -> str:
    for _ in range(5):
        if user32.OpenClipboard(None):
            break
        time.sleep(0.05)
    else:
        return ""
    try:
        h = user32.GetClipboardData(CF_UNICODETEXT)
        if not h:
            return ""
        ptr = kernel32.GlobalLock(h)
        if not ptr:
            return ""
        try:
            return ctypes.wstring_at(ptr)
        finally:
            kernel32.GlobalUnlock(h)
    finally:
        user32.CloseClipboard()


# ---------------------------------------------------------------------
# Envoi de touches via SendInput, AVEC scan code (contrairement à keybd_event
# utilisé plus haut pour le raccourci ALT de FastActivate). De nombreux jeux
# Unity, dont Dofus, ignorent une touche simulée sans scan code : c'est ce que
# fait AHK en interne (mode SendInput), donc on reproduit exactement ça ici.
# ---------------------------------------------------------------------
ULONG_PTR = ctypes.c_size_t
KEYEVENTF_SCANCODE = 0x0008
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004
INPUT_KEYBOARD = 1
MAPVK_VK_TO_VSC = 0


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wintypes.DWORD), ("wParamL", wintypes.WORD), ("wParamH", wintypes.WORD)]


class _INPUTunion(ctypes.Union):
    # Les 3 membres doivent être présents pour que ctypes calcule la même taille
    # que la vraie structure Windows (40 octets en 64 bits) : ne garder que "ki"
    # donne une structure trop petite, et SendInput rejette alors silencieusement
    # l'appel entier (aucune touche envoyée, aucune erreur visible).
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTunion)]


user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
user32.SendInput.restype = wintypes.UINT
kernel32.GetLastError.restype = wintypes.DWORD


def _key_input(vk: int, key_up: bool) -> INPUT:
    scan = user32.MapVirtualKeyW(vk, MAPVK_VK_TO_VSC)
    flags = KEYEVENTF_SCANCODE | (KEYEVENTF_KEYUP if key_up else 0)
    inp = INPUT()
    inp.type = INPUT_KEYBOARD
    inp.u.ki = KEYBDINPUT(vk, scan, flags, 0, 0)
    return inp


def _send(*inputs: INPUT) -> None:
    arr = (INPUT * len(inputs))(*inputs)
    sent = user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))
    if sent != len(inputs):
        raise OSError(f"SendInput a échoué (envoyé {sent}/{len(inputs)}, erreur Windows {kernel32.GetLastError()})")


def send_vk(vk: int) -> None:
    _send(_key_input(vk, False))
    time.sleep(0.02)
    _send(_key_input(vk, True))


def send_char(ch: str) -> None:
    r = user32.VkKeyScanW(ch)
    vk, shift = r & 0xFF, (r >> 8) & 1
    seq = []
    if shift:
        seq.append(_key_input(0x10, False))  # SHIFT down
    seq.append(_key_input(vk, False))
    seq.append(_key_input(vk, True))
    if shift:
        seq.append(_key_input(0x10, True))  # SHIFT up
    _send(*seq)


def send_paste() -> None:
    _send(_key_input(0x11, False))  # CTRL down
    _send(_key_input(0x56, False))  # V down
    _send(_key_input(0x56, True))   # V up
    _send(_key_input(0x11, True))   # CTRL up


def send_enter() -> None:
    send_vk(0x0D)


# ---------------------------------------------------------------------
# Notification de changement du presse-papier (pour le collage auto. des /travel)
# ---------------------------------------------------------------------
user32.AddClipboardFormatListener.argtypes = [wintypes.HWND]
user32.RemoveClipboardFormatListener.argtypes = [wintypes.HWND]
WM_CLIPBOARDUPDATE = 0x031D


def add_clipboard_listener(hwnd: int) -> bool:
    return bool(user32.AddClipboardFormatListener(hwnd))


def remove_clipboard_listener(hwnd: int) -> None:
    user32.RemoveClipboardFormatListener(hwnd)


# ---------------------------------------------------------------------
# Fermeture d'une fenêtre (pour « Fermer tous les comptes »)
# ---------------------------------------------------------------------
PROCESS_TERMINATE = 0x0001
kernel32.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
kernel32.TerminateProcess.restype = wintypes.BOOL


def close_window(hwnd: int) -> None:
    """Fin de tâche immédiate (équivalent du gestionnaire des tâches) : plus rapide et
    plus fiable qu'une fermeture propre, qui peut rester bloquée sur une boîte de
    confirmation en jeu."""
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if not pid.value:
        return
    h = kernel32.OpenProcess(PROCESS_TERMINATE, False, pid.value)
    if not h:
        return
    try:
        kernel32.TerminateProcess(h, 0)
    finally:
        kernel32.CloseHandle(h)


def is_window(hwnd: int) -> bool:
    return bool(hwnd) and bool(user32.IsWindow(hwnd))


def activate_and_wait(hwnd: int, settle_ms: int = 150, retries: int = 3, timeout_s: float = 0.6, *, cancel_event=None) -> bool:
    """Active une fenêtre et attend qu'elle passe au premier plan, avec plusieurs essais.
    Renvoie False proprement si la fenêtre a été fermée entre-temps (jamais d'exception)."""
    if not is_window(hwnd):
        return False
    for _ in range(max(1, retries)):
        if cancel_event is not None and cancel_event.is_set(): return False
        fast_activate(hwnd)
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            if foreground() == hwnd:
                if cancel_event is not None:
                    return not cancel_event.wait(settle_ms / 1000)
                time.sleep(settle_ms / 1000)
                return True
            if not is_window(hwnd):
                return False
            if cancel_event is not None:
                if cancel_event.wait(0.02): return False
            else:
                time.sleep(0.02)
    return False


