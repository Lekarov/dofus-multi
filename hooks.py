"""Hooks globaux souris + clavier (un de chaque, installés seulement si nécessaire).

Souris :
- Clic molette : PASSIF (le clic continue vers le jeu), sert au clic synchronisé.
- Clic gauche/droit : observation PASSIVE (le clic continue normalement vers le jeu),
  utilisée pour le calibrage de l'échange — l'utilisateur doit voir le vrai menu
  contextuel du jeu s'ouvrir pour pouvoir cliquer sur la bonne option ensuite.

Clavier (raccourcis touche-par-perso, F6/F7/F12, ², ScrollLock) : CONTEXTUEL — contrairement
à RegisterHotKey (qui vole la touche sur TOUT Windows, même en train de taper ailleurs),
ce hook ne consomme la touche QUE si une fenêtre Dofus a le focus au moment de l'appui.
Sinon elle est transmise normalement à l'application qui a le focus (jamais de frappe
bouffée dans Discord/le navigateur/etc. juste parce que la lettre est aussi une touche
de perso).

Installés dans le thread GUI, callbacks très courts (le vrai travail part dans des threads).
"""
import ctypes
import traceback
from ctypes import wintypes

from winapi import held_modifiers, kernel32, user32

WH_MOUSE_LL = 14
WM_LBUTTONDOWN, WM_LBUTTONUP, WM_MBUTTONDOWN, WM_RBUTTONDOWN = 0x0201, 0x0202, 0x0207, 0x0204
LLMHF_INJECTED = 0x01

WH_KEYBOARD_LL = 13
WM_KEYDOWN, WM_KEYUP, WM_SYSKEYDOWN, WM_SYSKEYUP = 0x0100, 0x0101, 0x0104, 0x0105
LLKHF_INJECTED = 0x10

HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)

user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD]
user32.SetWindowsHookExW.restype = wintypes.HANDLE
user32.UnhookWindowsHookEx.argtypes = [wintypes.HANDLE]
user32.CallNextHookEx.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
user32.CallNextHookEx.restype = ctypes.c_ssize_t
kernel32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
kernel32.GetModuleHandleW.restype = wintypes.HMODULE


class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("pt", wintypes.POINT), ("mouseData", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class KBDLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("vkCode", wintypes.DWORD), ("scanCode", wintypes.DWORD), ("flags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class PressReleaseAction:
    """A contextual shortcut with one press and one release per physical hold."""
    def __init__(self, on_press, on_release):
        self.on_press = on_press
        self.on_release = on_release

    def __call__(self):
        self.on_press()


class InputHooks:
    def __init__(self, on_middle_click):
        self._on_mclick = on_middle_click  # (x, y) écran
        self._want_mclick = False
        self._click_observer = None        # (button:"left"|"right", x, y) écran, PASSIF
        self._hook = None
        # référence gardée vivante (sinon le callback est ramassé par le GC -> plantage)
        self._proc = HOOKPROC(self._cb)

        # {vk_de_base: [(modificateurs_requis: frozenset[vk], callable), ...]} : plusieurs
        # raccourcis peuvent partager la même touche de base si leurs modificateurs
        # (Ctrl/Alt/Shift) diffèrent (ex. "C" et "Ctrl+C" coexistent).
        self._kb_actions: dict[int, list[tuple[frozenset, object]]] = {}
        self._kb_is_ours = None                    # () -> bool, ou None
        self._kb_held: set[int] = set()             # vk actuellement enfoncés ET consommés par nous
        self._kb_releases = {}
        self._kb_hook = None
        self._escape_observer = None  # passive physical Escape; never swallows it
        self._kb_proc = HOOKPROC(self._kb_cb)

    def set_middle_click(self, on: bool) -> None:
        self._want_mclick = on
        self._update()

    def observe_clicks(self, callback) -> None:
        """callback(button, x, y) appelé sur chaque clic gauche/droit, SANS le bloquer
        (le clic continue normalement vers le jeu). None pour arrêter."""
        self._click_observer = callback
        self._update()

    def set_contextual_hotkeys(self, actions: dict, is_ours) -> None:
        """actions = {vk: [(modificateurs_requis, callable_sans_argument), ...]}. Pour
        chaque touche de base enfoncée, l'action dont les modificateurs (Ctrl/Alt/Shift)
        correspondent EXACTEMENT à ceux tenus au même instant est appelée — et seulement
        si is_ours() est vrai, sinon la touche part normalement vers l'application qui a
        le focus. Remplace l'ensemble précédent (appelle avec {} pour tout désactiver)."""
        self._kb_actions = dict(actions)
        self._kb_is_ours = is_ours
        # Keep consumed keys until keyup, even when mappings change.
        self._update_kb()

    def close(self) -> None:
        self._kb_releases.clear()
        self._kb_held.clear()
        self._want_mclick = False
        self._click_observer = None
        self._update()
        self._escape_observer = None
        self.set_contextual_hotkeys({}, None)

    def observe_escape(self, callback) -> None:
        """Observe physical Escape without stealing it from the foreground app."""
        self._escape_observer = callback
        self._update_kb()

    def _update(self) -> None:
        need = self._want_mclick or self._click_observer is not None
        if need and not self._hook:
            self._hook = user32.SetWindowsHookExW(
                WH_MOUSE_LL, self._proc, kernel32.GetModuleHandleW(None), 0) or None
        elif not need and self._hook:
            user32.UnhookWindowsHookEx(self._hook)
            self._hook = None

    def _update_kb(self) -> None:
        need = bool(self._kb_actions) or bool(self._kb_held) or self._escape_observer is not None
        if need and not self._kb_hook:
            self._kb_hook = user32.SetWindowsHookExW(
                WH_KEYBOARD_LL, self._kb_proc, kernel32.GetModuleHandleW(None), 0) or None
        elif not need and self._kb_hook:
            user32.UnhookWindowsHookEx(self._kb_hook)
            self._kb_hook = None
            self._kb_held.clear()

    def _cb(self, n, w, l):
        block = False
        try:
            if n >= 0:
                info = ctypes.cast(l, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
                if not info.flags & LLMHF_INJECTED:
                    if w == WM_MBUTTONDOWN and self._want_mclick:
                        self._on_mclick(info.pt.x, info.pt.y)
                    elif w == WM_LBUTTONDOWN and self._click_observer is not None:
                        self._click_observer("left", info.pt.x, info.pt.y)
                    elif w == WM_RBUTTONDOWN and self._click_observer is not None:
                        self._click_observer("right", info.pt.x, info.pt.y)
        except Exception:
            traceback.print_exc()
        if block:
            return 1
        return user32.CallNextHookEx(None, n, w, l)

    def _kb_cb(self, n, w, l):
        try:
            if n >= 0:
                info = ctypes.cast(l, ctypes.POINTER(KBDLLHOOKSTRUCT)).contents
                if not info.flags & LLKHF_INJECTED:
                    vk = info.vkCode
                    if (vk == 0x1B and w in (WM_KEYDOWN, WM_SYSKEYDOWN)
                            and self._escape_observer is not None):
                        self._escape_observer()
                        # Even repeats/modifier combinations remain native Escape.
                        return user32.CallNextHookEx(None, n, w, l)
                    if w in (WM_KEYDOWN, WM_SYSKEYDOWN) and (vk in self._kb_actions or vk in self._kb_held):
                        if vk in self._kb_held:
                            return 1  # auto-répétition pendant l'appui prolongé : ignorée
                        if self._kb_is_ours and self._kb_is_ours():
                            held = held_modifiers()
                            match = next((a for mods, a in self._kb_actions[vk] if mods == held), None)
                            if match is not None:
                                self._kb_held.add(vk)
                                if isinstance(match, PressReleaseAction):
                                    self._kb_releases[vk] = match.on_release
                                try:
                                    match()
                                except Exception:
                                    traceback.print_exc()
                                return 1  # consommée : ne part NULLE PART ailleurs
                            # touche de base mappée mais pas avec CETTE combinaison de
                            # modificateurs (ex. "C" mappé seul, mais Ctrl+C enfoncé) :
                            # part normalement, comme si rien n'était mappé.
                        # pas une fenêtre Dofus au premier plan : la touche part normalement
                        # vers l'application qui a le focus (jamais de frappe bouffée ailleurs)
                    elif w in (WM_KEYUP, WM_SYSKEYUP) and vk in self._kb_held:
                        self._kb_held.discard(vk)
                        release = self._kb_releases.pop(vk, None)
                        if release is not None:
                            release()
                        self._update_kb()
                        return 1  # symétrique du keydown consommé
        except Exception:
            traceback.print_exc()
        return user32.CallNextHookEx(None, n, w, l)
