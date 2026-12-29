"""Invitation de groupe : le perso principal invite tous les autres, puis on passe
sur chaque fenêtre invitée pour accepter. Tout dans un thread à part (jamais de blocage
de l'interface) ; journalisé dans invite_log.txt à côté du script.
"""
import threading
import time
import traceback
from datetime import datetime
from pathlib import Path

import winapi
from imagesearch import find_button

WARMUP_MS = 220          # après activation d'une fenêtre, avant de taper
OPEN_CHAT_MS = 250       # après le clic sur la barre de tchat, avant Ctrl+V (le jeu met un
                         # instant à faire gagner le focus clavier réel au champ de saisie :
                         # plus court, le Ctrl+V peut partir dans le vide sans erreur)
PASTE_MS = 200           # après Ctrl+V, avant Entrée
BETWEEN_MS = 220         # après Entrée, avant l'invitation suivante
AFTER_SEND_MS = 400      # après la dernière invitation, avant les acceptations
ACCEPT_TIMEOUT_MS = 3000 # durée max de recherche du bouton ACCEPTER par fenêtre
ACCEPT_CLICK_OFFSET_X = 38  # décale le clic vers la droite (~1 cm à 96 DPI) : évite le bord de la carte
ACCEPT_POLL_MS = 120     # intervalle entre deux recherches du bouton ACCEPTER


class InviteGroup:
    def __init__(self, script_dir: Path, clip_set, clip_get):
        self.accept_image = script_dir / "accept_button.png"
        self.log_path = script_dir / "invite_log.txt"
        self.clip_set = clip_set  # (str) -> bool, exécuté sur le thread GUI
        self.clip_get = clip_get  # () -> str, exécuté sur le thread GUI
        self.busy = False
        self.between_ms = BETWEEN_MS  # réglable depuis l'appli (Paramètres)
        # Position calibrée du bouton ACCEPTER (ratio % de la fenêtre), réglable depuis
        # l'appli : prioritaire sur la recherche d'image si renseignée (plus fiable aux
        # changements d'interface/résolution — voir la même bascule côté échange).
        self.accept_ratio: tuple[float, float] | None = None
        self.accept_delay_ms = 400  # attente avant le clic calibré, le temps que le popup apparaisse

    def start(self, chars, on_toast) -> bool:
        """chars : liste triée des personnages (le premier = principal).
        on_toast(msg, ms) : affichage d'un message, appelable depuis ce thread."""
        if self.busy:
            on_toast("Invitation déjà en cours...", 2000)
            return False
        self.busy = True
        threading.Thread(target=self._run, args=(list(chars), on_toast),
                         daemon=True).start()
        return True

    def _log(self, msg: str) -> None:
        try:
            with open(self.log_path, "a", encoding="utf-8") as f:
                f.write(f"{datetime.now():%H:%M:%S}  {msg}\n")
        except OSError:
            pass

    def _run(self, chars, on_toast) -> None:
        saved_clip = self.clip_get()
        try:
            self._run_inner(chars, on_toast)
        except Exception:
            traceback.print_exc()
            on_toast("⚠ Erreur pendant l'invitation (voir crash.log).", 6000)
        finally:
            self.clip_set(saved_clip)
            self.busy = False

    def _run_inner(self, chars, on_toast) -> None:
        try:
            self.log_path.unlink(missing_ok=True)
        except OSError:
            pass

        if not chars:
            on_toast("Aucune fenêtre Dofus détectée.", 3000)
            return
        main = chars[0]
        targets = chars[1:]
        if not targets:
            on_toast("Pas d'autre personnage à inviter.", 3000)
            return

        can_accept = self.accept_image.exists()
        self._log("Ordre détecté : " + " > ".join(c.name for c in chars))
        self._log(f"Compte principal : {main.name} | à inviter : {len(targets)}")
        self._log("Image ACCEPTER : " + (str(self.accept_image) if can_accept
                                         else f"INTROUVABLE -> {self.accept_image}"))

        invited, invited_list, failed_invite = 0, [], []

        # ---- PHASE 1 : le compte principal envoie toutes les invitations ----
        self._log("=== PHASE 1 : invitations ===")
        if not self._activate_and_wait(main.hwnd, WARMUP_MS):
            self._log("ECHEC : activation du compte principal")
            on_toast("Impossible d'activer la fenêtre du compte principal.", 4000)
            return

        for t in targets:
            if not winapi.is_window(t.hwnd):
                self._log(f"{t.name} : ignoré, fenêtre fermée entre-temps")
                failed_invite.append(t.name)
                continue
            if winapi.foreground() != main.hwnd:
                if not self._activate_and_wait(main.hwnd, WARMUP_MS):
                    self._log(f"{t.name} : ECHEC activation du compte principal")
                    failed_invite.append(t.name)
                    continue
            if not self._send_chat_command(main.hwnd, f"/invite {t.name}"):
                self._log(f"{t.name} : ECHEC presse-papier non prêt")
                failed_invite.append(t.name)
                continue
            invited += 1
            invited_list.append(t)
            self._log(f"{t.name} : /invite envoyé")
            time.sleep(self.between_ms / 1000)

        time.sleep(AFTER_SEND_MS / 1000)

        # ---- PHASE 2 : on passe sur chaque compte invité pour accepter ----
        accepted, failed_accept = 0, []
        if not can_accept:
            self._log("=== PHASE 2 ignorée : accept_button.png introuvable ===")
        else:
            self._log("=== PHASE 2 : acceptations ===")
            for t in invited_list:
                if not self._activate_and_wait(t.hwnd, 150):
                    self._log(f"{t.name} : ECHEC activation de la fenêtre")
                    failed_accept.append(t.name)
                    continue
                if self.wait_and_click_accept(t.hwnd, ACCEPT_TIMEOUT_MS):
                    accepted += 1
                    self._log(f"{t.name} : clic ACCEPTER")
                    time.sleep(0.15)
                else:
                    self._log(f"{t.name} : ECHEC bouton ACCEPTER non trouvé ({ACCEPT_TIMEOUT_MS} ms)")
                    failed_accept.append(t.name)

        self._activate_and_wait(main.hwnd, 100)

        msg = f"Invités : {invited}/{len(targets)}"
        msg += f"  —  Acceptés : {accepted}/{invited}" if can_accept \
            else f"  —  acceptation non faite : image introuvable ici :\n{self.accept_image}"
        if failed_invite:
            msg += "\nInvitation ratée : " + ", ".join(failed_invite)
        if failed_accept:
            msg += "\nACCEPTER non cliqué : " + ", ".join(failed_accept)
        self._log("RESULTAT : " + msg.replace("\n", " | "))
        on_toast(msg, 10000)

    def wait_and_click_accept(self, hwnd: int, timeout_ms: int,
                              poll_ms: int = ACCEPT_POLL_MS,
                              offset_x: int = ACCEPT_CLICK_OFFSET_X) -> bool:
        """Clique sur le bouton ACCEPTER de hwnd. Si une position calibrée est connue
        (self.accept_ratio), clique directement là après un court délai — sinon (pas
        encore calibré) replie sur la recherche d'image jusqu'à timeout_ms, comme avant."""
        if self.accept_ratio is not None:
            time.sleep(self.accept_delay_ms / 1000)
            return winapi.click_at(hwnd, self.accept_ratio, "left")

        deadline = time.monotonic() + timeout_ms / 1000
        while time.monotonic() < deadline:
            candidate = find_button(self.accept_image, hwnd, threshold=0.85)
            if candidate:
                shifted = (candidate[0] + offset_x, candidate[1], candidate[2])
                if self._away_from_edges(shifted, hwnd):
                    bx, by, _scale = shifted
                    winapi.move_mouse(bx, by)
                    time.sleep(0.05)
                    winapi.left_click()
                    return True
            time.sleep(poll_ms / 1000)
        return False

    @staticmethod
    def _away_from_edges(found, hwnd, margin_ratio: float = 0.12) -> bool:
        """Rejette un match trop proche du bord de la fenêtre : sur Dofus, un clic
        près du bord fait défiler/changer de carte au lieu de confirmer l'invitation."""
        bx, by, _scale = found
        left, top, w, h = winapi.window_rect(hwnd)
        mx, my = w * margin_ratio, h * margin_ratio
        return (left + mx) <= bx <= (left + w - mx) and (top + my) <= by <= (top + h - my)

    @staticmethod
    def _activate_and_wait(hwnd: int, settle_ms: int) -> bool:
        return winapi.activate_and_wait(hwnd, settle_ms, retries=3, timeout_s=0.6)

    def _send_chat_command(self, hwnd: int, cmd: str) -> bool:
        if not self.clip_set(cmd):
            return False
        for _ in range(20):  # équivalent de ClipWait : vérifie que le collage est bien prêt
            if self.clip_get() == cmd:
                break
            time.sleep(0.05)
        else:
            return False
        # Un clic direct sur la barre de tchat est nécessaire pour lui donner le focus
        # clavier de façon fiable : la touche Entrée seule ne suffit pas toujours (le
        # Ctrl+V part alors dans le vide, sans la moindre erreur).
        winapi.click_chat_input(hwnd)
        time.sleep(OPEN_CHAT_MS / 1000)
        winapi.send_paste()
        time.sleep(PASTE_MS / 1000)
        winapi.send_enter()
        return True
