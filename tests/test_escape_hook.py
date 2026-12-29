"""Feed synthetic callback structs, without installing any Windows hook."""
import ctypes
from types import SimpleNamespace
import threading
import pytest
import hooks
import winapi

def test_hold_shortcut_repeats_remapping_and_release_outside_game(monkeypatch):
    hook = hooks.InputHooks(lambda *a: None)
    monkeypatch.setattr(hook,'_update_kb',lambda:None)
    monkeypatch.setattr(hooks,'held_modifiers',lambda:frozenset())
    monkeypatch.setattr(hooks.user32,'CallNextHookEx',lambda *a:73)
    calls=[]; focused=[True]
    action=hooks.PressReleaseAction(lambda:calls.append('press'),lambda:calls.append('release'))
    hook.set_contextual_hotkeys({0xDC:[(frozenset(),action)]},lambda:focused[0])
    def feed(message,flags=0):
        data=hooks.KBDLLHOOKSTRUCT(vkCode=0xDC,flags=flags)
        return hook._kb_cb(0,message,ctypes.addressof(data))
    assert feed(hooks.WM_KEYDOWN,hooks.LLKHF_INJECTED)==73
    assert feed(hooks.WM_KEYDOWN)==1
    assert feed(hooks.WM_KEYDOWN)==1
    focused[0]=False
    hook.set_contextual_hotkeys({},lambda:False)
    assert feed(hooks.WM_KEYDOWN)==1
    assert feed(hooks.WM_KEYUP)==1
    assert calls==['press','release']
    assert feed(hooks.WM_KEYDOWN)==73
    hook.set_contextual_hotkeys({0xDC:[(frozenset(),action)]},lambda:False)
    assert feed(hooks.WM_KEYDOWN)==73
    assert feed(hooks.WM_KEYUP)==73
    assert calls==['press','release']

def test_physical_escape_observed_repeated_and_never_swallowed(monkeypatch):
    hook = hooks.InputHooks.__new__(hooks.InputHooks)
    calls = []
    hook._escape_observer = lambda: calls.append('cancel')
    hook._kb_actions = {}
    hook._kb_held = set()
    hook._kb_is_ours = lambda: False  # works even after focus moves outside Dofus
    monkeypatch.setattr(hooks.user32, 'CallNextHookEx', lambda *args: 73)
    for message in [hooks.WM_KEYDOWN, hooks.WM_KEYDOWN, hooks.WM_SYSKEYDOWN, hooks.WM_KEYUP]:
        data = hooks.KBDLLHOOKSTRUCT(vkCode=0x1B, flags=0)
        assert hook._kb_cb(0, message, ctypes.addressof(data)) == 73
    assert calls == ['cancel'] * 3
    for vk, flags in [(0x1B, hooks.LLKHF_INJECTED), (0x41, 0)]:
        data = hooks.KBDLLHOOKSTRUCT(vkCode=vk, flags=flags)
        assert hook._kb_cb(0, hooks.WM_KEYDOWN, ctypes.addressof(data)) == 73
    assert len(calls) == 3

@pytest.mark.parametrize('cancel_at_wait', [1, 2])
def test_cancel_during_cursor_settle_prevents_click(monkeypatch, cancel_at_wait):
    calls = []
    class Cancel:
        count = 0
        def is_set(self): return False
        def wait(self, seconds):
            self.count += 1
            return self.count == cancel_at_wait
    monkeypatch.setattr(winapi, 'window_rect', lambda hwnd: (0, 0, 800, 600))
    monkeypatch.setattr(winapi, 'move_mouse', lambda *args: None)
    monkeypatch.setattr(winapi, 'left_click', lambda: calls.append('click'))
    assert not winapi.click_at(1, (.5, .5), cancel_event=Cancel())
    assert not calls

def test_activation_can_be_cancelled_without_waiting_for_timeout(monkeypatch):
    event = threading.Event()
    activated = []
    monkeypatch.setattr(winapi, 'is_window', lambda hwnd: True)
    monkeypatch.setattr(winapi, 'foreground', lambda: 0)
    def activate(hwnd):
        activated.append(hwnd)
        event.set()
    monkeypatch.setattr(winapi, 'fast_activate', activate)
    assert not winapi.activate_and_wait(1, 10000, retries=3, timeout_s=20, cancel_event=event)
    assert activated == [1]
