"""DofMulti (Python).

Itération 1 : fenêtres, ordre des pseudos, touche par perso, ² (suivant), cadenas, grille.
Itération 2 : clic molette synchronisé (F12).
"""
import faulthandler
import re
import sys
import threading
import time
import traceback
from ctypes import wintypes
from dataclasses import dataclass, replace
from datetime import date, timedelta

import appdata
from app_dir import BASE_DIR

from PyQt6.QtCore import Q_ARG, Q_RETURN_ARG, Qt, QMetaObject, QSize, QTimer, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit,
                             QMessageBox, QPushButton, QScrollArea, QSpinBox, QTabWidget,
                             QTextEdit, QVBoxLayout, QWidget, QDialog)

from icons import svg_icon, ACCENT as ICON_ACCENT, TEXT as ICON_TEXT

import winapi
from character_selector import AppearanceStore, AppearanceDialog, CharacterSelector
from characters import CLASS_COLORS, DEFAULT_CHIP_COLOR, Character, sort_characters
from config import Config
from npc_catalog import is_travel_command
from npc_panel import NpcPanel
from dungeon_panel import DungeonPanel
from quest_panel import QuestPanel
from harvest_panel import HarvestPanel
from overlay_panel import TravelOverlay
from pathlib import Path
from hooks import InputHooks, PressReleaseAction
from invite import InviteGroup


@dataclass(frozen=True)
class TradeStep:
    key: str            # suffixe des clés .ini (TradeOpenRClickX/Y, etc.)
    button: str          # "left" ou "right" : bouton attendu pour cette étape
    instruction: str      # affiché pendant le calibrage


# Séquence exacte d'un échange avec le meneur :
# 1. (vue mule) clic droit sur le portrait du meneur dans le panneau de groupe,
# 2. (vue mule) clic gauche sur "Proposer un échange" dans ce menu,
# 3. (vue PRINCIPAL — changement de fenêtre pendant le calibrage !) clic gauche sur le
#    bouton ACCEPTER du popup de demande d'échange,
# 4. (vue mule, fenêtre d'échange ouverte) clic droit dans sa propre zone d'objets,
# 5. clic gauche sur "Transférer tous les objets" dans le menu qui apparaît,
# 6. clic gauche sur "Valider l'échange".
# Chaque position est mémorisée en % de LA FENÊTRE OÙ LE CLIC A EU LIEU -> valable pour
# n'importe quel perso ensuite (y compris l'étape 3, exécutée sur main_char.hwnd).
TRADE_STEPS = [
    TradeStep("OpenRClick", "right", "Clic DROIT sur le portrait du meneur dans le panneau de groupe"),
    TradeStep("Propose", "left", 'Clic GAUCHE sur "Proposer un échange" dans le menu'),
    TradeStep("Accept", "left", "Clic GAUCHE sur le bouton ACCEPTER — ATTENTION, bascule sur la fenêtre du PRINCIPAL pour ce clic"),
    TradeStep("SelectCategory", "left", "Clic GAUCHE sur la catégorie d'objets (ex. Ressources) dans ton inventaire"),
    TradeStep("OpenTransferMenu", "left", "Clic GAUCHE dans l'angle du menu (pour ouvrir les options de transfert)"),
    TradeStep("TransferAll", "left", 'Clic GAUCHE sur "Transférer tous les objets"'),
    TradeStep("Validate", "left", 'Clic GAUCHE sur "Valider l\'échange"'),
]
MAX_ROWS = 8
STALE_KEY_DAYS = 30  # une touche dont le perso n'a pas été vu depuis ce délai est nettoyée
TRAVEL_RE = re.compile(r"^/travel\s+-?\d+\s*[,\s]\s*-?\d+$", re.IGNORECASE)
CYCLE_SCANCODE = 0x29  # touche ² (SC029)
VK_SCROLL, VK_F6, VK_F7, VK_F12 = 0x91, 0x75, 0x76, 0x7B
CYCLE_HOLD_MS = 500
VK_ESCAPE = 0x1B
appdata.migrate_legacy_config(BASE_DIR / "DofusMultiManager.ini")
CONFIG_PATH = appdata.CONFIG_PATH
LOG_PATH = BASE_DIR / "crash.log"
ICON_PATH = BASE_DIR / "assets" / "icon.ico"

VERSION = '1.20.1'
SELECTOR_DEFAULT_KEY = "é"
SELECTOR_HOLD_MS = 250  # défaut ; appui plus court = touche normale renvoyée au jeu (sort)
# Touches physiques AZERTY de la rangée du haut, indépendantes de la disposition du thread.
SELECTOR_PHYSICAL_KEYS = {"&": 0x02, "é": 0x03}

TAB_NAMES = ("Overlay", "Parametres", "Guide", "PNJ", "Donjons", "Quetes", "Metiers")  # clés .ini sans accents
DEFAULT_TAB_SIZES = {0: (400, 440), 1: (420, 680), 2: (440, 600), 3: (760, 760), 4: (720, 680),
                      5: (760, 760), 6: (780, 800)}

STYLE = """
QWidget { background:#14141F; color:#F1F1F7; font-family:'Segoe UI'; font-size:9pt; }
QLabel { background:transparent; }
QLabel#title { font-size:14pt; font-weight:bold; }
QLabel#section { color:#9D7BFF; font-weight:bold; font-size:9pt; margin-top:16px; margin-bottom:2px; }
QLabel#hint { color:#9494AC; font-size:8pt; }
QFrame#card { background:#1A1A29; border:1px solid #2A2A42; border-radius:12px; }
QLineEdit, QSpinBox { background:#24243A; border:1px solid #35335A; border-radius:6px; padding:5px 7px; }
QLineEdit:focus, QSpinBox:focus { border:1px solid #9D7BFF; }
QPushButton { background:#2E2D4C; border:1px solid #3A3966; border-radius:8px; padding:7px 13px; }
QPushButton:hover { background:#3E3C68; border-color:#4C4A82; }
QPushButton:pressed { background:#28273F; }
QPushButton:disabled { background:#232233; color:#5E5E72; border-color:#2A2A42; }
QPushButton#primary { background:#9D7BFF; border:1px solid #9D7BFF; color:#15121F; font-weight:600; }
QPushButton#primary:hover { background:#B49AFF; border-color:#B49AFF; }
QPushButton#primary:pressed { background:#8766E6; }
QPushButton#danger { background:#3A2430; border:1px solid #5A2E3C; color:#F3A6B8; }
QPushButton#danger:hover { background:#4A2A38; border-color:#79384C; }
QCheckBox { spacing:8px; background:transparent; }
CharRow, TradeKeyRow { background:transparent; }
QScrollArea { border:none; }
QScrollBar:vertical { background:#14141F; width:9px; }
QScrollBar::handle:vertical { background:#35335A; border-radius:4px; min-height:24px; }
QScrollBar::handle:vertical:hover { background:#45437A; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; }
QTabWidget::pane { border:none; }
QTabBar { background:#14141F; }
QTabBar::tab { background:transparent; color:#8E8EA6; padding:9px 16px; border-bottom:2px solid transparent; margin-right:2px; }
QTabBar::tab:selected { color:#F1F1F7; border-bottom:2px solid #9D7BFF; }
QTabBar::tab:hover { color:#F1F1F7; }
QTextEdit { background:#1C1C2B; border:none; }
"""

ICON_SIZE = QSize(16, 16)


def _icon_btn(icon_name: str, text: str) -> QPushButton:
    """QPushButton with a line-art SVG icon instead of a leading emoji glyph."""
    btn = QPushButton(text)
    btn.setIcon(svg_icon(icon_name))
    btn.setIconSize(ICON_SIZE)
    return btn

GUIDE_HTML = """
<style>
body { color:#F1F1F7; font-family:'Segoe UI'; font-size:9.5pt; }
h3 { color:#9D7BFF; margin-bottom:2px; }
p { margin-top:2px; margin-bottom:10px; color:#D7D7E6; }
b { color:#F1F1F7; }
</style>
<h3>Personnage principal</h3>
<p>Clique sur l'étoile à côté d'un perso pour le définir comme <b>principal</b> (il passe en
première position). C'est lui qui choisit le challenge en combat, qui reçoit les
<b>/travel</b> auto-collés, et reste le compte meneur (première position).</p>

<h3>Touche par perso</h3>
<p>Tape une touche (lettre, chiffre, F1-F24) dans la case à côté d'un perso puis
<b>Enregistrer les touches</b> : appuyer dessus n'importe où bascule directement sur ce
perso. Pour un chiffre, préfère <b>numpadX</b> (pavé numérique) à un chiffre seul :
un chiffre de la rangée du haut est aussi utilisé par Dofus pour lancer les sorts, et le
raccourci global interceptera la touche avant qu'elle n'atteigne le jeu.</p>
<p>La touche d'un perso non revu depuis <b>30 jours</b> est nettoyée automatiquement du
fichier de config au prochain <b>Enregistrer les touches</b> (jamais celle d'un compte
juste temporairement fermé : la date de dernière détection fait foi).</p>

<h3>Rafraîchir / Choisir / réorganiser</h3>
<p><b>Rafraîchir</b> relit immédiatement la liste des fenêtres Dofus ouvertes.
<b>Choisir / réorganiser</b> ouvre le sélecteur de personnages (aussi en maintenant
<b>é</b> un court instant en jeu (250 ms), délai réglable dans Paramètres ; un appui bref reste ton raccourci de sort). Clique
sur une vignette pour y aller, ou glisse-la à la souris pour changer l'ordre des comptes :
le premier devient le meneur.</p>

<h3>Inviter le groupe</h3>
<p>Le principal invite tous les autres comptes détectés, avec un <b>délai réglable</b>
entre deux invitations (Paramètres → INVITATION DE GROUPE, par défaut 220 ms — augmente-le
si une invitation se perd, réduis-le pour aller plus vite). Le bot passe ensuite sur chaque
fenêtre invitée pour cliquer sur ACCEPTER, à une <b>position calibrée</b> (Calibrer le
bouton ACCEPTER, un seul clic sur un vrai popup d'invitation reçu) après un <b>délai
réglable</b> (par défaut 400 ms, le temps que le popup apparaisse). Tant que ce n'est pas
calibré, l'app retombe sur l'ancienne recherche d'image (<b>accept_button.png</b>), moins
fiable. Journalisé dans <b>invite_log.txt</b>.</p>

<h3>Coller auto. les /travel</h3>
<p>Quand tu copies un texte du type <b>/travel x,y</b>, il est automatiquement collé et
envoyé dans le tchat du <b>principal uniquement</b> (si tes persos sont groupés, les
suiveurs bougent avec lui grâce au jeu lui-même).</p>

<h3>Clic molette synchronisé (F12)</h3>
<p>Clique avec la <b>molette</b> (bouton du milieu) sur un élément d'une fenêtre : un
<b>clic gauche</b> est reproduit au même endroit (en %) sur toutes les autres fenêtres.
Donne d'abord la même taille à toutes les fenêtres, sinon
le clic peut tomber au mauvais endroit sur une fenêtre à l'interface décalée.</p>

<h3>Coller sur tous les comptes (F7)</h3>
<p>Colle le contenu actuel du presse-papier et valide (Entrée) sur <b>toutes</b> les
fenêtres d'un coup. Ne clique pas à ta place : il faut que le bon champ soit déjà focus
sur chaque fenêtre au préalable (par ex. via un clic molette synchronisé juste avant).
Exemple pour le havre-sac : clic molette sur l'icône du menu, clic molette sur le champ
de recherche du zaap, copie le nom du zaap, puis F7.</p>

<h3>Fermer tous les panneaux (F6)</h3>
<p>Envoie la touche <b>Échap</b> sur tous les comptes d'un coup — ferme inventaire,
havre-sac, menus ouverts... partout en même temps. Pas de risque de conflit avec le
tchat (Échap n'est jamais tapé comme texte), contrairement à une touche lettre/chiffre.
Revient ensuite automatiquement sur la fenêtre du <b>personnage principal</b>.
Si un <b>échange avec le principal</b> est en cours, F6 l'annule entièrement (toute la
file de mules, pas seulement celle en cours) au lieu de laisser les clics automatiques
continuer après la fermeture de la popup.</p>

<h3>Sélecteur de personnages (maintenir &amp;)</h3>
<p>Maintiens &amp; (ou la touche configurée dans Paramètres) pour afficher les sessions au-dessus du jeu actif ; relâche pour fermer.
Clique sur une vignette pour activer sa fenêtre. Les flèches puis Entrée permettent aussi de choisir ;
Échap ou le relâchement ferme le sélecteur. Clique sur le nom de classe pour choisir son emblème ; un clic sur une classe enregistre le choix.
Le choix est conservé pour chaque personnage après déconnexion et redémarrage.</p>
<h3>Touche ² / ScrollLock</h3>
<p><b>²</b> : appui bref pour la fenêtre suivante ; maintien de 500 ms pour revenir au meneur (premier compte). <b>ScrollLock</b> verrouille/
déverrouille tous les raccourcis touche-par-perso (pratique pour éviter un changement de
fenêtre accidentel en tapant dans le tchat).</p>

<h3>Échanger avec le principal</h3>
<p>Transfère automatiquement tout l'inventaire d'une mule vers le principal, une mule à la
fois. Nécessite un <b>calibrage en 6 clics</b> (Paramètres → ÉCHANGE AVEC LE PRINCIPAL),
fait <b>une seule fois</b>, pendant lequel tu effectues un vrai échange avec le principal
depuis une mule : clic droit sur son portrait dans le groupe → clic gauche sur "Proposer un
échange" → <b>bascule sur la fenêtre du principal</b> et clic gauche sur le bouton ACCEPTER
du popup → reviens sur la mule : clic gauche sur la catégorie d'objets (ex. Ressources) →
clic gauche dans l'angle du menu (pour l'ouvrir) → clic gauche sur "Transférer tous les
objets" → clic gauche sur "Valider l'échange". Chaque position est mémorisée en % DE LA
FENÊTRE OÙ TU CLIQUES (donc même l'étape ACCEPTER, sur le principal), valable pour
n'importe quel perso ensuite — un simple pointage suffit, pas de recherche d'image.</p>
<p>Le bouton <b>"Échanger avec le principal"</b> (onglet Accueil) reproduit cette séquence pour
la <b>mule suivante</b> de la file (saute le principal) : ouvre la proposition côté mule,
bascule sur le principal et clique ACCEPTER à la position calibrée après un <b>délai
réglable</b> (par défaut 700 ms, le temps que le popup apparaisse), puis revient sur la
mule pour choisir la catégorie, ouvrir le menu de transfert (avec un <b>délai réglable</b>,
par défaut 1s, le temps que le menu s'affiche avant de cliquer dedans), transférer tout,
attendre un second <b>délai réglable</b> (par défaut 2,5s, le temps que le transfert soit
pris en compte côté serveur) puis valider son côté.
L'app bascule ensuite automatiquement sur le <b>principal et clique Valider pour lui
aussi</b> (même position que côté mule, puisque le bouton Valider est toujours en bas à
droite de sa propre fenêtre, peu importe qui regarde) — un seul clic sur le bouton enchaîne
alors <b>toutes les mules de la file à la suite</b>, sans reclic manuel ; si une étape
échoue chez une mule, la file s'arrête et garde cette mule en tête pour qu'un reclic la
retente au lieu de perdre sa place.</p>
<p><b>Attention</b> : ça déplace de vrais objets/kamas — vérifie le calibrage sur un échange test avant de
t'y fier en boucle, et garde un œil sur le message affiché après chaque mule.</p>

<h3>Raccourcis d'échange</h3>
<p>Deux raccourcis complémentaires au bouton "toutes les mules" ci-dessus, pour échanger
avec une seule mule précise sans passer par la file :</p>
<p><b>Échange unique avec la fenêtre active</b> : une seule touche (Paramètres →
RACCOURCIS D'ÉCHANGE). Appuyée pendant qu'une mule a le focus, elle échange juste cette
mule-là avec le principal.</p>
<p><b>Raccourcis par compte</b> : un ou plusieurs raccourcis, chacun lié à un compte précis
choisi dans une liste déroulante — déclenche l'échange avec CE compte, depuis n'importe
quelle fenêtre (pas besoin qu'elle ait le focus). "Ajouter un raccourci d'échange" crée
une ligne, choisis le compte et la touche, puis "Enregistrer". Une ligne disparaît quand
son compte n'est pas connecté, mais le raccourci reste en mémoire pour son retour. Impossible
d'assigner deux fois le même compte, et pas plus de lignes que de comptes connectés.</p>
<p>Les deux raccourcis ci-dessus acceptent une touche seule (lettre, chiffre, F1-F24) ou une
combinaison avec Ctrl/Alt/Shift (ex. <code>Ctrl+C</code>, <code>Alt+C</code>) : clique dans
la case puis appuie directement sur la combinaison voulue, elle s'affiche toute seule
(pas besoin de la taper au clavier lettre par lettre). Retour arrière efface la case.</p>
"""


class HotkeyEdit(QLineEdit):
    """Case de saisie de raccourci : capture directement la touche (et les modificateurs
    Ctrl/Alt/Shift tenus en même temps) à l'appui, plutôt que de taper le nom en texte —
    sinon "Ctrl+5" tapé au clavier produit juste "5" (Ctrl+chiffre n'insère pas de texte
    dans un champ normal)."""

    _NAMED = {
        Qt.Key.Key_Escape: "esc", Qt.Key.Key_Space: "space", Qt.Key.Key_Tab: "tab",
        Qt.Key.Key_Return: "enter", Qt.Key.Key_Enter: "enter", Qt.Key.Key_Insert: "insert",
        Qt.Key.Key_Home: "home", Qt.Key.Key_End: "end",
        Qt.Key.Key_PageUp: "pageup", Qt.Key.Key_PageDown: "pagedown",
        Qt.Key.Key_Left: "left", Qt.Key.Key_Up: "up", Qt.Key.Key_Right: "right", Qt.Key.Key_Down: "down",
        Qt.Key.Key_ScrollLock: "scrolllock", Qt.Key.Key_Ampersand: "&", Qt.Key.Key_Eacute: "é",
    }
    _IGNORED = (Qt.Key.Key_Control, Qt.Key.Key_Alt, Qt.Key.Key_Shift, Qt.Key.Key_Meta,
               Qt.Key.Key_AltGr, Qt.Key.Key_CapsLock)

    def __init__(self, initial: str = ""):
        super().__init__(initial)
        self.setReadOnly(True)
        self.setPlaceholderText("clique puis appuie sur une touche")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)

    def _key_name(self, key: int) -> str:
        if Qt.Key.Key_F1 <= key <= Qt.Key.Key_F24:
            return f"F{key - Qt.Key.Key_F1 + 1}"
        if Qt.Key.Key_0 <= key <= Qt.Key.Key_9:
            return chr(key)
        if Qt.Key.Key_A <= key <= Qt.Key.Key_Z:
            return chr(key)
        return self._NAMED.get(key, "")

    def keyPressEvent(self, event) -> None:
        key = event.key()
        if key in (Qt.Key.Key_Backspace, Qt.Key.Key_Delete):
            self.clear()
            return
        if key in self._IGNORED:
            return  # modificateur seul tenu : on attend la vraie touche
        name = self._key_name(key)
        if not name:
            return
        mods = event.modifiers()
        parts = []
        if mods & Qt.KeyboardModifier.ControlModifier:
            parts.append("Ctrl")
        if mods & Qt.KeyboardModifier.AltModifier:
            parts.append("Alt")
        if mods & Qt.KeyboardModifier.ShiftModifier:
            parts.append("Shift")
        parts.append(name)
        self.setText("+".join(parts))


class CharRow(QWidget):
    pin_clicked = pyqtSignal(str)
    customize_clicked = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 3, 0, 3)
        lay.setSpacing(8)
        self.btn_pin = QPushButton()
        self.btn_pin.setIcon(svg_icon("star-outline"))
        self.btn_pin.setIconSize(QSize(14, 14))
        self.btn_pin.setFixedWidth(28)
        self.btn_pin.setToolTip("Définir comme personnage principal")
        self.btn_pin.clicked.connect(lambda: self.pin_clicked.emit(self._char_key))
        self.dot = QLabel("●")
        self.dot.setStyleSheet("color:#4ADE80;")
        self.name = QLabel()
        self.name.setMinimumWidth(150)
        self.key = HotkeyEdit()
        self.key.setFixedWidth(60)
        self.key.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.chip = QPushButton()
        self.chip.clicked.connect(lambda: self.customize_clicked.emit(self._char_key))
        self.chip.setToolTip("Choisir l’emblème de classe de ce personnage")
        self.chip.setFixedWidth(110)
        self._char_key = ""
        for w in (self.btn_pin, self.dot, self.name, self.key, self.chip):
            lay.addWidget(w)
        lay.addStretch()
        self.setVisible(False)

    def show_char(self, c: Character, key: str, is_main: bool) -> None:
        self._char_key = c.key
        self.name.setText(c.name)
        self.key.setText(key)
        color = CLASS_COLORS.get(c.cls, DEFAULT_CHIP_COLOR)
        self.chip.setText(c.cls or "?")
        self.chip.setStyleSheet(f"background:#{color}; border-radius:4px; padding:2px; color:white;")
        self.btn_pin.setIcon(svg_icon("star-filled", ICON_ACCENT) if is_main else svg_icon("star-outline"))
        self.setVisible(True)


class TradeKeyRow(QWidget):
    """Une ligne [compte][touche][retirer] dans la liste des raccourcis d'échange.
    N'affiche que des comptes actuellement connectés (voir _rebuild_trade_rows) ;
    le mapping lui-même reste en mémoire/.ini même quand le compte est déconnecté."""
    remove_clicked = pyqtSignal(object)

    def __init__(self):
        super().__init__()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.combo = QComboBox()
        self.combo.setMinimumWidth(140)
        self.key = HotkeyEdit()
        self.key.setFixedWidth(60)
        self.btn_remove = QPushButton()
        self.btn_remove.setIcon(svg_icon("close"))
        self.btn_remove.setIconSize(QSize(14, 14))
        self.btn_remove.setFixedWidth(28)
        self.btn_remove.setToolTip("Retirer ce raccourci")
        self.btn_remove.clicked.connect(lambda: self.remove_clicked.emit(self))
        for w in (self.combo, self.key, self.btn_remove):
            lay.addWidget(w)
        lay.addStretch()
        self.setVisible(False)

    def char_key(self) -> str:
        return self.combo.currentData() or ""


def _int(text: str, default: int) -> int:
    try:
        return int(text)
    except ValueError:
        return default


class MainWindow(QWidget):
    # émis depuis des threads de travail -> traités dans le thread GUI
    sig_toast = pyqtSignal(str, int)
    sig_trade_calib_status = pyqtSignal(str)
    sig_trade_status = pyqtSignal(str)
    sig_stop_trade_observer = pyqtSignal()
    sig_invite_accept_calib_status = pyqtSignal(str)
    sig_stop_invite_accept_observer = pyqtSignal()
    sig_route_done = pyqtSignal(str, bool)

    def __init__(self):
        super().__init__()
        self.setWindowTitle("DofMulti")
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
        self.setStyleSheet(STYLE)
        if ICON_PATH.exists():
            self.setWindowIcon(QIcon(str(ICON_PATH)))

        self.cfg = Config(CONFIG_PATH)
        resources = BASE_DIR if (BASE_DIR / 'assets/classes/manifest.json').exists() else Path(getattr(sys, '_MEIPASS', BASE_DIR))
        self.appearances = AppearanceStore(self.cfg, resources)
        # 1.18 : é (touche physique 2/é AZERTY) remplace & comme touche par défaut.
        self.selector_key = self.cfg.get('CharacterSelectorHoldKey', '') or SELECTOR_DEFAULT_KEY
        if self.selector_key == '&':
            self.selector_key = SELECTOR_DEFAULT_KEY
        self._selector_return_key = ''
        self._selector_held = False
        self._selector_hold_timer = QTimer(self)
        self._selector_hold_timer.setSingleShot(True)
        self._selector_hold_timer.timeout.connect(self._selector_hold_elapsed)
        self.char_order = [k for k in self.cfg.get('CharacterOrder', '').split(',') if k]
        self.selector_opacity = max(55,min(100,_int(self.cfg.get('CharacterSelectorOpacity','88'),88)))
        self.selector_hold_ms = max(150,min(3000,_int(self.cfg.get('CharacterSelectorHoldMs',str(SELECTOR_HOLD_MS)),SELECTOR_HOLD_MS)))
        # ---- taille de fenêtre mémorisée par onglet (chacun a des besoins très différents :
        # l'overlay reste compact, Paramètres/Guide ont bien plus de contenu) ----
        self._tab_sizes: dict[int, tuple[int, int]] = {}
        for i, tab_name in enumerate(TAB_NAMES):
            dw, dh = DEFAULT_TAB_SIZES.get(i, (400, 440))
            w = max(280, _int(self.cfg.get(f"TabWidth{tab_name}", str(dw)), dw))
            h = max(200, _int(self.cfg.get(f"TabHeight{tab_name}", str(dh)), dh))
            self._tab_sizes[i] = (w, h)
        self._tab_sizes_on_disk = dict(self._tab_sizes)  # pour ne réécrire que ce qui a changé
        self._current_tab = 0
        self.resize(*self._tab_sizes[0])
        self.chars: list[Character] = []
        self.locked = True
        self._sig: list = []
        self._sync_lock = threading.Lock()

        # ---- réglages ----
        g = self.cfg.get
        self.sync_click = g("SyncClick", "1") == "1"
        self.harvest_all = g("HarvestAllAccounts", "0") == "1"
        self.harvest_active = False
        self.click_delay = max(0, _int(g("ClickDelayMs", "15"), 15))
        # ---- calibrage de l'échange (voir TRADE_STEPS pour le nombre de points) ----
        self.trade_ratios: dict[str, tuple[float, float]] = {}
        for step in TRADE_STEPS:
            try:
                self.trade_ratios[step.key] = (
                    float(g(f"Trade{step.key}X")), float(g(f"Trade{step.key}Y")))
            except ValueError:
                pass
        self.trade_calib_step = 0  # 0 = pas en calibrage, sinon index 1..len(TRADE_STEPS)
        self._trade_calib_busy = False
        self._trade_busy = False
        self._trade_cancel_requested = False
        self._trade_cancel_event = threading.Event()
        self.trade_transfer_delay_ms = max(0, _int(g("TradeTransferDelayMs", "2500"), 2500))
        self.trade_menu_delay_ms = max(0, _int(g("TradeMenuDelayMs", "1000"), 1000))
        self.trade_leader_delay_ms = max(0, _int(g("TradeLeaderDelayMs", "1000"), 1000))
        self.trade_accept_delay_ms = max(0, _int(g("TradeAcceptDelayMs", "700"), 700))
        self._trade_queue: list[Character] = []

        # ---- raccourcis d'échange : un pour la fenêtre active (mode "unique"), et un
        # par compte (déclenche l'échange avec CE compte précis, quel que soit le focus) ----
        self.trade_single_key = g("TradeSingleKey", "")
        self.trade_keys: dict[str, str] = self.cfg.trade_keys()

        self.inviter = InviteGroup(BASE_DIR, self._clip_set, self._clip_get)
        self.invite_between_ms = max(0, _int(g("InviteBetweenMs", str(self.inviter.between_ms)), self.inviter.between_ms))
        self.inviter.between_ms = self.invite_between_ms
        # ---- calibrage du bouton ACCEPTER d'invitation (position fixe, plus de
        # recherche d'image — même raison que l'échange : plus fiable) ----
        self.invite_accept_delay_ms = max(0, _int(g("InviteAcceptDelayMs", "400"), 400))
        try:
            self.invite_accept_ratio = (float(g("InviteAcceptX")), float(g("InviteAcceptY")))
        except ValueError:
            self.invite_accept_ratio = None
        self.inviter.accept_delay_ms = self.invite_accept_delay_ms
        self.inviter.accept_ratio = self.invite_accept_ratio
        self._invite_accept_calib_busy = False
        self.travel_paste = g("TravelAutoPaste", "1") == "1"
        self._travel_busy = False
        self._paste_all_busy = False
        self._escape_all_busy = False
        self._npc_route_busy = False
        self._npc_skip_clipboard_sequence = None

        # ---- interface en onglets : "Accueil" (l'essentiel, affiché par défaut) reste
        # minimal et toujours visible en jeu ; "Paramètres" regroupe tous les réglages
        # avancés (activables/désactivables indépendamment, chacun dans sa case à cocher) ;
        # "Guide" explique le fonctionnement de chaque fonction. ----
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        tabs = QTabWidget()
        outer.addWidget(tabs)

        def _scrollable(inner_layout_parent: QVBoxLayout) -> QWidget:
            """Enveloppe une page d'onglet dans une zone défilable (ne dépasse jamais l'écran)."""
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            scroll.setWidget(inner_layout_parent)
            return scroll

        # ====================================================================
        # Onglet OVERLAY (par défaut) : uniquement ce qui sert en jeu au quotidien
        # ====================================================================
        overlay_content = QWidget()
        root = QVBoxLayout(overlay_content)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(14)
        title = QLabel("DofMulti")
        title.setObjectName("title")
        root.addWidget(title)

        # ---- carte "comptes" : liste + actions qui s'appliquent spécifiquement à elle,
        # regroupées visuellement pour la distinguer du bloc d'actions globales ci-dessous ----
        accounts_card = QFrame()
        accounts_card.setObjectName("card")
        card_lay = QVBoxLayout(accounts_card)
        card_lay.setContentsMargins(14, 12, 14, 12)
        card_lay.setSpacing(6)
        sec = QLabel("COMPTES DÉTECTÉS")
        sec.setObjectName("section")
        sec.setStyleSheet("margin-top:0;")
        card_lay.addWidget(sec)
        hint = QLabel("Tape une touche dans la case, puis clique sur Enregistrer.")
        hint.setObjectName("hint")
        card_lay.addWidget(hint)

        self.main_char_key = g("MainChar", "")
        self.rows = [CharRow() for _ in range(MAX_ROWS)]
        for r in self.rows:
            r.pin_clicked.connect(self.set_main_char)
            r.customize_clicked.connect(self.customize_character)
            card_lay.addWidget(r)

        line = QHBoxLayout()
        btn_save = _icon_btn("save", "  Enregistrer les touches")
        btn_save.setObjectName("primary")
        btn_save.clicked.connect(self.save_keys)
        self.btn_lock = QPushButton()
        self.btn_lock.setIcon(svg_icon("lock-closed" if self.locked else "lock-open"))
        self.btn_lock.setIconSize(ICON_SIZE)
        self.btn_lock.clicked.connect(self.toggle_lock)
        line.addWidget(btn_save, 1)
        line.addWidget(self.btn_lock)
        card_lay.addLayout(line)
        root.addWidget(accounts_card)

        # ---- actions globales : regroupées mais hors carte (pas liées à un seul compte) ----
        actions = QVBoxLayout()
        actions.setSpacing(8)
        line2 = QHBoxLayout()
        line2.setSpacing(8)
        btn_refresh = _icon_btn("refresh", "  Rafraîchir")
        btn_refresh.clicked.connect(lambda: self.refresh(force=True))
        # Remplace l'ancien « Réorganiser » (mosaïque des fenêtres) : sélecteur de
        # sessions, où l'ordre se change en glissant les vignettes.
        self.btn_character_selector = _icon_btn("grid", "  Choisir / réorganiser")
        self.btn_character_selector.setToolTip("Sélecteur de personnages (maintenir é en jeu). Glisse une vignette pour changer l'ordre.")
        self.btn_character_selector.clicked.connect(self.toggle_character_selector)
        line2.addWidget(btn_refresh)
        line2.addWidget(self.btn_character_selector)
        actions.addLayout(line2)

        line3 = QHBoxLayout()
        line3.setSpacing(8)
        btn_invite = _icon_btn("users", "  Inviter le groupe")
        btn_invite.clicked.connect(self.invite_group)
        btn_close_all = _icon_btn("x-circle", "  Fermer tous les comptes")
        btn_close_all.setObjectName("danger")
        btn_close_all.clicked.connect(self.close_all_accounts)
        line3.addWidget(btn_invite)
        line3.addWidget(btn_close_all)
        actions.addLayout(line3)

        btn_paste_all = _icon_btn("clipboard", "  Coller le presse-papier sur tous les comptes   (F7)")
        btn_paste_all.clicked.connect(self.paste_everywhere)
        actions.addWidget(btn_paste_all)

        btn_escape_all = _icon_btn("door-exit", "  Fermer tous les panneaux (Échap partout)   (F6)")
        btn_escape_all.clicked.connect(self.escape_everywhere)
        actions.addWidget(btn_escape_all)

        btn_trade = _icon_btn("swap", "  Échanger avec le principal (toutes les mules)")
        btn_trade.clicked.connect(self.trade_with_main)
        actions.addWidget(btn_trade)
        self.lbl_trade = QLabel(self._trade_status_text())
        self.lbl_trade.setObjectName("hint")
        self.lbl_trade.setWordWrap(True)
        actions.addWidget(self.lbl_trade)
        root.addLayout(actions)

        btn_travel_overlay = _icon_btn("compass", "  Overlay voyage (PNJ / Quêtes / Donjons)")
        btn_travel_overlay.setObjectName("primary")
        btn_travel_overlay.clicked.connect(self.toggle_travel_overlay)
        root.addWidget(btn_travel_overlay)
        root.addStretch()
        tabs.addTab(_scrollable(overlay_content), svg_icon("home"), "  Accueil")

        # ====================================================================
        # Onglet PARAMÈTRES : tous les réglages avancés, chacun indépendamment
        # activable/désactivable via sa propre case à cocher
        # ====================================================================
        params_content = QWidget()
        root = QVBoxLayout(params_content)
        root.setContentsMargins(14, 12, 14, 14)
        root.setSpacing(7)

        def _card() -> tuple[QFrame, QVBoxLayout]:
            """Même carte que celle de l'onglet Accueil : regroupe visuellement une section
            de réglages au lieu d'un mur de widgets plats à la suite."""
            frame = QFrame(); frame.setObjectName("card")
            lay = QVBoxLayout(frame)
            lay.setContentsMargins(14, 12, 14, 12)
            lay.setSpacing(6)
            root.addWidget(frame)
            return frame, lay

        _, card_lay = _card()
        selector_title = QLabel('SÉLECTEUR DE PERSONNAGES')
        selector_title.setObjectName('section'); card_lay.addWidget(selector_title)
        selector_hint = QLabel("Maintiens é (délai réglable ci-dessous) pour afficher les sessions sur la fenêtre Dofus active ; un appui bref reste un raccourci de sort normal. Relâche pour fermer. Clique sur une vignette pour changer de fenêtre ; sans relâcher la touche, glisse une vignette à la souris pour changer l'ordre (le premier devient le meneur). Clique sur leur classe dans Accueil ou dans le sélecteur pour la personnaliser ; le choix reste mémorisé par personnage.")
        selector_hint.setWordWrap(True); selector_hint.setObjectName('hint'); card_lay.addWidget(selector_hint)
        selector_line = QHBoxLayout()
        selector_line.addWidget(QLabel('Touche à maintenir :'))
        self.selector_key_edit = HotkeyEdit(self.selector_key)
        selector_line.addWidget(self.selector_key_edit, 1)
        selector_save = QPushButton('Enregistrer')
        selector_save.clicked.connect(self.save_selector_key)
        selector_line.addWidget(selector_save); card_lay.addLayout(selector_line)
        opacity_line = QHBoxLayout()
        opacity_line.addWidget(QLabel('Opacité du fond :'))
        self.selector_opacity_edit = QSpinBox()
        self.selector_opacity_edit.setRange(55,100); self.selector_opacity_edit.setSuffix(' %')
        self.selector_opacity_edit.setValue(self.selector_opacity)
        self.selector_opacity_edit.valueChanged.connect(self.save_selector_opacity)
        opacity_line.addWidget(self.selector_opacity_edit); opacity_line.addStretch()
        card_lay.addLayout(opacity_line)
        hold_line = QHBoxLayout()
        hold_line.addWidget(QLabel("Maintien avant affichage :"))
        self.selector_hold_edit = QSpinBox()
        self.selector_hold_edit.setRange(150,3000); self.selector_hold_edit.setSingleStep(50)
        self.selector_hold_edit.setSuffix(' ms'); self.selector_hold_edit.setValue(self.selector_hold_ms)
        self.selector_hold_edit.setToolTip("Un appui plus court que ce délai reste un raccourci de sort normal.")
        self.selector_hold_edit.valueChanged.connect(self.save_selector_hold)
        hold_line.addWidget(self.selector_hold_edit); hold_line.addStretch()
        card_lay.addLayout(hold_line)

        self.cb_travel = QCheckBox("Coller auto. les /travel copiés dans le chat du principal")
        self.cb_travel.setChecked(self.travel_paste)
        self.cb_travel.toggled.connect(self.set_travel_paste)
        root.addWidget(self.cb_travel)

        _, card_lay = _card()
        sec2 = QLabel("SYNCHRONISATION")
        sec2.setObjectName("section"); sec2.setStyleSheet("margin-top:0;")
        card_lay.addWidget(sec2)
        self.cb_click = QCheckBox("Clic molette synchronisé   (F12)")
        self.cb_click.setChecked(self.sync_click)
        self.cb_click.toggled.connect(self.set_sync_click)
        card_lay.addWidget(self.cb_click)
        self.cb_harvest = QCheckBox("Récolte : agir sur tous les personnages en mode récolte")
        self.cb_harvest.setChecked(self.harvest_all)
        self.cb_harvest.toggled.connect(self.set_harvest_all)
        card_lay.addWidget(self.cb_harvest)
        delay_line = QHBoxLayout()
        delay_line.addWidget(QLabel("Plafond d'attente (ms) :"))
        self.spin_delay = QSpinBox()
        self.spin_delay.setRange(0, 1000)
        self.spin_delay.setValue(self.click_delay)
        self.spin_delay.valueChanged.connect(self.set_click_delay)
        delay_line.addWidget(self.spin_delay)
        delay_line.addStretch()
        card_lay.addLayout(delay_line)

        _, card_lay = _card()
        sec_invite = QLabel("INVITATION DE GROUPE")
        sec_invite.setObjectName("section"); sec_invite.setStyleSheet("margin-top:0;")
        card_lay.addWidget(sec_invite)
        invite_delay_line = QHBoxLayout()
        invite_delay_line.addWidget(QLabel("Délai entre deux invitations (ms) :"))
        self.spin_invite_delay = QSpinBox()
        self.spin_invite_delay.setRange(0, 5000)
        self.spin_invite_delay.setSingleStep(50)
        self.spin_invite_delay.setValue(self.invite_between_ms)
        self.spin_invite_delay.valueChanged.connect(self.set_invite_between_delay)
        invite_delay_line.addWidget(self.spin_invite_delay)
        invite_delay_line.addStretch()
        card_lay.addLayout(invite_delay_line)
        btn_invite_accept_calib = _icon_btn("target", "  Calibrer le bouton ACCEPTER (invitation)")
        btn_invite_accept_calib.clicked.connect(self.start_invite_accept_calibration)
        card_lay.addWidget(btn_invite_accept_calib)
        self.lbl_invite_accept_calib = QLabel(self._invite_accept_calib_text())
        self.lbl_invite_accept_calib.setObjectName("hint")
        self.lbl_invite_accept_calib.setWordWrap(True)
        card_lay.addWidget(self.lbl_invite_accept_calib)
        invite_accept_delay_line = QHBoxLayout()
        invite_accept_delay_line.addWidget(QLabel("Attente avant de cliquer ACCEPTER (ms) :"))
        self.spin_invite_accept_delay = QSpinBox()
        self.spin_invite_accept_delay.setRange(0, 10000)
        self.spin_invite_accept_delay.setSingleStep(100)
        self.spin_invite_accept_delay.setValue(self.invite_accept_delay_ms)
        self.spin_invite_accept_delay.valueChanged.connect(self.set_invite_accept_delay)
        invite_accept_delay_line.addWidget(self.spin_invite_accept_delay)
        invite_accept_delay_line.addStretch()
        card_lay.addLayout(invite_accept_delay_line)

        _, card_lay = _card()
        sec_trade = QLabel("ÉCHANGE AVEC LE PRINCIPAL")
        sec_trade.setObjectName("section"); sec_trade.setStyleSheet("margin-top:0;")
        card_lay.addWidget(sec_trade)
        btn_trade_calib = _icon_btn("target", f"  Calibrer l'échange ({len(TRADE_STEPS)} clics)")
        btn_trade_calib.clicked.connect(self.start_trade_calibration)
        card_lay.addWidget(btn_trade_calib)
        self.lbl_trade_calib = QLabel(self._trade_calib_text())
        self.lbl_trade_calib.setObjectName("hint")
        self.lbl_trade_calib.setWordWrap(True)
        card_lay.addWidget(self.lbl_trade_calib)
        trade_accept_delay_line = QHBoxLayout()
        trade_accept_delay_line.addWidget(QLabel("Attente avant de cliquer ACCEPTER (ms) :"))
        self.spin_trade_accept_delay = QSpinBox()
        self.spin_trade_accept_delay.setRange(0, 10000)
        self.spin_trade_accept_delay.setSingleStep(100)
        self.spin_trade_accept_delay.setValue(self.trade_accept_delay_ms)
        self.spin_trade_accept_delay.valueChanged.connect(self.set_trade_accept_delay)
        trade_accept_delay_line.addWidget(self.spin_trade_accept_delay)
        trade_accept_delay_line.addStretch()
        card_lay.addLayout(trade_accept_delay_line)
        trade_delay_line = QHBoxLayout()
        trade_delay_line.addWidget(QLabel("Attente après transfert avant Valider (ms) :"))
        self.spin_trade_delay = QSpinBox()
        self.spin_trade_delay.setRange(0, 15000)
        self.spin_trade_delay.setSingleStep(250)
        self.spin_trade_delay.setValue(self.trade_transfer_delay_ms)
        self.spin_trade_delay.valueChanged.connect(self.set_trade_transfer_delay)
        trade_delay_line.addWidget(self.spin_trade_delay)
        trade_delay_line.addStretch()
        card_lay.addLayout(trade_delay_line)
        trade_menu_delay_line = QHBoxLayout()
        trade_menu_delay_line.addWidget(QLabel("Attente après ouverture du menu (ms) :"))
        self.spin_trade_menu_delay = QSpinBox()
        self.spin_trade_menu_delay.setRange(0, 5000)
        self.spin_trade_menu_delay.setSingleStep(100)
        self.spin_trade_menu_delay.setValue(self.trade_menu_delay_ms)
        self.spin_trade_menu_delay.valueChanged.connect(self.set_trade_menu_delay)
        trade_menu_delay_line.addWidget(self.spin_trade_menu_delay)
        trade_menu_delay_line.addStretch()
        card_lay.addLayout(trade_menu_delay_line)
        trade_leader_delay_line = QHBoxLayout()
        trade_leader_delay_line.addWidget(QLabel("Attente avant de valider côté meneur (ms) :"))
        self.spin_trade_leader_delay = QSpinBox()
        self.spin_trade_leader_delay.setRange(0, 10000)
        self.spin_trade_leader_delay.setSingleStep(250)
        self.spin_trade_leader_delay.setValue(self.trade_leader_delay_ms)
        self.spin_trade_leader_delay.valueChanged.connect(self.set_trade_leader_delay)
        trade_leader_delay_line.addWidget(self.spin_trade_leader_delay)
        trade_leader_delay_line.addStretch()
        card_lay.addLayout(trade_leader_delay_line)

        _, card_lay = _card()
        sec_trade_keys = QLabel("RACCOURCIS D'ÉCHANGE")
        sec_trade_keys.setObjectName("section"); sec_trade_keys.setStyleSheet("margin-top:0;")
        card_lay.addWidget(sec_trade_keys)
        single_line = QHBoxLayout()
        single_line.addWidget(QLabel("Échange unique avec la fenêtre active :"))
        self.trade_single_key_edit = HotkeyEdit(self.trade_single_key)
        self.trade_single_key_edit.setFixedWidth(60)
        single_line.addWidget(self.trade_single_key_edit)
        single_line.addStretch()
        card_lay.addLayout(single_line)
        h_single = QLabel("Appuie sur cette touche avec une mule au premier plan : échange "
                          "juste cette mule avec le principal, sans toucher à la file ci-dessus. "
                          "Une lettre/chiffre/touche F seul, ou une combinaison (ex. Ctrl+C, Alt+C).")
        h_single.setObjectName("hint")
        h_single.setWordWrap(True)
        card_lay.addWidget(h_single)

        self.trade_key_rows = [TradeKeyRow() for _ in range(MAX_ROWS)]
        for row in self.trade_key_rows:
            row.remove_clicked.connect(self._remove_trade_row)
            row.combo.currentIndexChanged.connect(self._refresh_trade_combo_options)
            card_lay.addWidget(row)
        h_rows = QLabel("Raccourcis par compte : marchent depuis n'importe quelle fenêtre du "
                        "jeu, quel que soit le focus, et déclenchent l'échange avec LE compte "
                        "choisi. Touche seule ou combinaison (Ctrl+C, Alt+C...). Un raccourci "
                        "par compte connecté au maximum (pas de doublon possible). Une ligne "
                        "disparaît si son compte n'est pas connecté, mais le raccourci reste "
                        "en mémoire pour son retour.")
        h_rows.setObjectName("hint")
        h_rows.setWordWrap(True)
        card_lay.addWidget(h_rows)
        btn_add_trade_row = _icon_btn("plus", "  Ajouter un raccourci d'échange")
        btn_add_trade_row.clicked.connect(self.add_trade_row)
        card_lay.addWidget(btn_add_trade_row)
        btn_save_trade_keys = _icon_btn("save", "  Enregistrer les raccourcis d'échange")
        btn_save_trade_keys.clicked.connect(self.save_trade_keys)
        card_lay.addWidget(btn_save_trade_keys)

        info = QLabel("² : appui bref = suivant, maintien = meneur   |   ScrollLock : cadenas")
        info.setObjectName("hint")
        root.addWidget(info)
        version_lbl = QLabel(f"DofMulti v{VERSION} — outil de Maintainer")
        version_lbl.setObjectName("hint")
        root.addWidget(version_lbl)
        self.status = QLabel("")
        self.status.setObjectName("hint")
        self.status.setWordWrap(True)
        root.addWidget(self.status)
        root.addStretch()
        tabs.addTab(_scrollable(params_content), svg_icon("settings"), "  Paramètres")

        # ====================================================================
        # Onglet GUIDE : explique le fonctionnement de chaque fonction
        # ====================================================================
        guide = QTextEdit()
        guide.setReadOnly(True)
        guide.setHtml(GUIDE_HTML)
        tabs.addTab(guide, svg_icon("book"), "  Guide")

        resources = BASE_DIR if (BASE_DIR / "data/npc-catalog.json").exists() else Path(getattr(sys, "_MEIPASS", BASE_DIR))
        self.npc_panel = NpcPanel(resources, appdata.APP_DATA_DIR, self)
        self.npc_panel.copyRequested.connect(self.copy_npc_text)
        self.npc_panel.sendRequested.connect(self.send_npc_route)
        self.npc_panel.opacityChanged.connect(lambda value: self.setWindowOpacity(value if self.tabs.currentIndex() == 3 else 1.0))
        tabs.addTab(self.npc_panel, svg_icon("map-pin"), "  PNJ")

        self.dungeon_panel = DungeonPanel(self.npc_panel.catalog, appdata.APP_DATA_DIR, self)
        self.dungeon_panel.copyRequested.connect(self.copy_npc_text)
        self.dungeon_panel.sendRequested.connect(self.send_npc_route)
        tabs.addTab(self.dungeon_panel, svg_icon("skull"), "  Donjons")

        self.quest_panel = QuestPanel(self.npc_panel.catalog, appdata.APP_DATA_DIR, self)
        self.quest_panel.sendRequested.connect(self.send_npc_route)
        tabs.addTab(self.quest_panel, svg_icon("quest"), "  Quêtes")

        # parent=None (not self) : un enfant Qt.WindowType.Tool d'une fenêtre owner se fait
        # minimiser avec elle sous Windows (comportement owned-window), ce qui cachait
        # l'overlay dès que la fenêtre principale était réduite. Fenêtre indépendante à la
        # place : reste au premier plan même quand DofusMulti est minimisé.
        self.travel_overlay = TravelOverlay(self.npc_panel, appdata.APP_DATA_DIR, None)
        self.travel_overlay.sendRequested.connect(self.send_npc_route)

        self.harvest_panel = HarvestPanel(resources, appdata.APP_DATA_DIR, self.harvest_all, self)
        self.harvest_panel.commandRequested.connect(self.send_harvest_route)
        self.harvest_panel.modeChanged.connect(self.set_harvest_mode)
        self.harvest_panel.allAccountsChanged.connect(self.set_harvest_all)
        self.sig_route_done.connect(self.harvest_panel.complete)
        tabs.addTab(_scrollable(self.harvest_panel), svg_icon("pickaxe"), "  Métiers")

        tabs.setCurrentIndex(0)
        tabs.currentChanged.connect(self._on_tab_changed)
        self.tabs = tabs

        self.character_selector = CharacterSelector(self.appearances)
        self.character_selector.set_shortcut(self.selector_key)
        self.character_selector.set_background_opacity(self.selector_opacity)
        self.character_selector.selected.connect(self.select_character)
        self.character_selector.dismissed.connect(self.restore_selector_session)
        self.character_selector.customize.connect(lambda key:self.customize_character(key,True))
        self.character_selector.reordered.connect(self.save_character_order)

        self.sig_toast.connect(self.toast)
        self.sig_trade_calib_status.connect(self.lbl_trade_calib.setText)
        self.sig_trade_status.connect(self.lbl_trade.setText)
        self.sig_stop_trade_observer.connect(lambda: self.hooks.observe_clicks(None))
        self.sig_invite_accept_calib_status.connect(self.lbl_invite_accept_calib.setText)
        self.sig_stop_invite_accept_observer.connect(lambda: self.hooks.observe_clicks(None))

        # ---- raccourcis globaux et hooks : CONTEXTUELS (voir hooks.py), n'agissent que
        # si une fenêtre Dofus a le focus, sinon la touche part normalement ailleurs ----
        self._static_hotkey_actions: dict[int, object] = {
            VK_SCROLL: self.toggle_lock,
            VK_F12: lambda: self.set_sync_click(not self.sync_click),
            VK_F7: self.paste_everywhere,
            VK_F6: self.escape_everywhere,
        }
        self._cycle_timer = QTimer(self)
        self._cycle_timer.setSingleShot(True)
        self._cycle_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._cycle_timer.timeout.connect(self._cycle_to_leader)
        cycle_vk = winapi.vk_from_scancode(CYCLE_SCANCODE)
        if cycle_vk:
            self._static_hotkey_actions[cycle_vk] = PressReleaseAction(self._cycle_pressed, self._cycle_released)
        else:
            self.toast("Touche ² indisponible (résolution du scancode a échoué).", 4000)

        self.hooks = InputHooks(self._on_middle_click)
        self.hooks.observe_escape(self.cancel_trade)
        self.hooks.set_middle_click(self.sync_click)
        winapi.add_clipboard_listener(int(self.winId()))

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(2000)
        # la première détection part juste après l'affichage de la fenêtre, pas avant :
        # la fenêtre apparaît donc immédiatement au lieu d'attendre l'énumération des fenêtres
        QTimer.singleShot(0, lambda: self.refresh(force=True))
        self.register_hotkeys()
        self._npc_hotkey_registered = winapi.register_pnj_hotkey(int(self.winId()))
        if not self._npc_hotkey_registered:
            self.npc_panel.notify("Ctrl+Alt+P est déjà utilisé ailleurs. L’onglet PNJ reste accessible.")

    # ---- utilitaires ----
    def toast(self, msg: str, ms: int = 2000) -> None:
        self.status.setText(msg)
        if hasattr(self, "npc_panel"):
            self.npc_panel.notify(msg)
        if hasattr(self, "harvest_panel"):
            self.harvest_panel.notify(msg)
        if not hasattr(self, "_toast_timer"):
            self._toast_timer = QTimer(self)
            self._toast_timer.setSingleShot(True)
            self._toast_timer.timeout.connect(self.status.clear)
        self._toast_timer.start(ms)

    # ---- fenêtres ----
    def refresh(self, force: bool = False) -> None:
        items = winapi.list_windows()
        sig = sorted(items)
        if sig == self._sig and not force:
            return  # rien n'a changé : on ne touche pas aux cases en cours de saisie
        self._sig = sig
        chars = sort_characters(items)
        if self.char_order:
            rank = {k: i for i, k in enumerate(self.char_order)}
            chars.sort(key=lambda c: rank.get(c.key, len(rank)))  # tri stable : inconnus en fin
        if self.main_char_key:
            pinned = [c for c in chars if c.key == self.main_char_key]
            if pinned:
                chars = pinned + [c for c in chars if c.key != self.main_char_key]
        self.chars = chars
        today = date.today().isoformat()
        for c in chars:
            self.cfg.touch_last_seen(c.key, today)  # en mémoire seulement, flush à la fermeture/sauvegarde
        keys = self.cfg.keys()
        for i, row in enumerate(self.rows):
            if i < len(self.chars):
                c = self.chars[i]
                row.show_char(replace(c, cls=self.appearances.class_for(c)), keys.get(c.key, ""), c.key == self.main_char_key)
                row.chip.setIcon(self.appearances.icon(self.appearances.class_for(c)))
            else:
                row.setVisible(False)
        self._rebuild_trade_rows()

    def set_main_char(self, key: str) -> None:
        self.main_char_key = "" if self.main_char_key == key else key
        self.cfg.set("MainChar", self.main_char_key)
        self.cfg.save()
        self.refresh(force=True)
        if self.main_char_key:
            self.toast("Personnage principal défini.")
        else:
            self.toast("Ordre automatique restauré.")

    # ---- sélecteur visuel et apparence persistante ----
    def _selector_binding(self, key):
        # Physical &/1 or é/2 key on French AZERTY; independent of VkKeyScan's thread layout.
        if key in SELECTOR_PHYSICAL_KEYS:
            vk = winapi.vk_from_scancode(SELECTOR_PHYSICAL_KEYS[key])
            return frozenset(), [vk] if vk else []
        return winapi.parse_hotkey(key)

    def _selector_pressed(self):
        # Rien ne s'affiche avant SELECTOR_HOLD_MS : un appui bref est rejoué tel quel
        # au relâchement pour que le raccourci de sort du jeu fonctionne toujours.
        self._selector_held = True
        self._selector_hold_timer.start(self.selector_hold_ms)

    def _selector_hold_elapsed(self):
        self._show_held_selector()

    def _show_held_selector(self):
        if self._selector_held and self._dofus_has_focus():
            if not self.character_selector.isVisible():
                self.toggle_character_selector()

    def _selector_released(self):
        self._selector_held = False
        if self._selector_hold_timer.isActive():
            self._selector_hold_timer.stop()
            QTimer.singleShot(0,self._replay_selector_tap)  # hors du hook clavier
            return
        QTimer.singleShot(0,self._hide_released_selector)

    def _replay_selector_tap(self):
        """Renvoie l'appui bref au jeu (touche injectée : ignorée par notre hook)."""
        _, vks = self._selector_binding(self.selector_key)
        if vks:
            try:
                winapi.send_vk(vks[0])
            except OSError:
                traceback.print_exc()

    def save_character_order(self, keys):
        keys = [k for k in keys if k]
        if not keys:
            return
        self.char_order = keys + [k for k in self.char_order if k not in keys]
        self.cfg.set('CharacterOrder', ','.join(self.char_order))
        if self.main_char_key:
            self.main_char_key = keys[0]  # le meneur affiché reste le premier
            self.cfg.set('MainChar', self.main_char_key)
        self.cfg.save()
        pending = {r._char_key:r.key.text() for r in self.rows if r._char_key}
        self.refresh(force=True)
        for row in self.rows:
            if row._char_key in pending:
                row.key.setText(pending[row._char_key])

    def _hide_released_selector(self):
        if not self._selector_held and self.character_selector.isVisible():
            self.character_selector.dismiss()

    def _selector_key_conflict(self, key):
        mods, vks = self._selector_binding(key)
        if not vks:
            return 'Touche invalide.'
        if (key not in SELECTOR_PHYSICAL_KEYS and not mods and any(vk in [0x1B,0x09,0x0D,0x20,0x25,0x26,0x27,0x28,*range(0x31,0x3A)] for vk in vks)):
            return 'Cette touche est réservée à la navigation du sélecteur.'
        pmods,pvks = winapi.parse_hotkey('Ctrl+Alt+P')
        if mods == pmods and set(vks).intersection(pvks):
            return 'Ctrl+Alt+P est déjà utilisé par les PNJ.'
        for vk in vks:
            if not mods and vk in self._static_hotkey_actions:
                return 'Ce raccourci est déjà utilisé par une action de DofusMulti.'
        if key in SELECTOR_PHYSICAL_KEYS:
            return ''  # explicit physical &/é takes priority over old top-row "1" mappings
        mappings = list(self.cfg.keys().values()) + list(self.trade_keys.values()) + [self.trade_single_key]
        for other in mappings:
            omods, ovks = self._selector_binding(other)
            if mods == omods and set(vks).intersection(ovks):
                return 'Ce raccourci est déjà attribué à un personnage ou à un échange.'
        return ''

    def save_selector_key(self):
        key = self.selector_key_edit.text().strip()
        error = self._selector_key_conflict(key) if key else ''
        if error:
            self.toast(error + ' Choisis une autre touche.',4000)
            return
        self.selector_key = key
        self.cfg.set('CharacterSelectorHoldKey',key); self.cfg.save()
        self.character_selector.set_shortcut(key)
        self.register_hotkeys()
        self.toast('Raccourci du sélecteur enregistré.' if key else 'Raccourci désactivé ; le bouton Accueil reste disponible.')

    def toggle_character_selector(self):
        if self.character_selector.isVisible():
            self.character_selector.dismiss()
            return
        if self._npc_route_busy:
            self.toast('Attends la fin du trajet avant de changer de personnage.',3000)
            return
        active = winapi.foreground()
        self.refresh()
        chars = [c for c in self.chars if winapi.is_window(c.hwnd)]
        self._selector_return_key = next((c.key for c in chars if c.hwnd==active),'')
        self.character_selector.open_for(chars,active)

    def save_selector_hold(self, value):
        self.selector_hold_ms = value
        self.cfg.set('CharacterSelectorHoldMs',value); self.cfg.save()

    def save_selector_opacity(self, value):
        self.selector_opacity = value
        self.cfg.set('CharacterSelectorOpacity',value); self.cfg.save()
        self.character_selector.set_background_opacity(value)

    def restore_selector_session(self):
        if self._selector_return_key:
            self.select_character(self._selector_return_key)

    def select_character(self, key):
        if self._npc_route_busy:
            self.toast('Attends la fin du trajet avant de changer de personnage.',3000)
            return
        # Resolve the current handle at click time, never reuse a stale tile's HWND.
        self.refresh()
        char = next((c for c in self.chars if c.key==key and winapi.is_window(c.hwnd)),None)
        if char is None:
            self.toast('Ce personnage est déconnecté. Réouvre le sélecteur.',3000)
            return
        winapi.fast_activate(char.hwnd)

    def customize_character(self, key, reopen=False):
        char = next((c for c in self.chars if c.key==key),None)
        if char is None:
            return
        dialog = AppearanceDialog(char,self.appearances,self)
        dialog.adjustSize()
        if reopen:
            dialog.move(self.character_selector.geometry().center()-dialog.rect().center())
        if dialog.exec() != QDialog.DialogCode.Accepted:
            if reopen and self._selector_held:
                self.character_selector.open_for(self.chars,0)
            return
        self.appearances.save(key,dialog.selected_class)
        pending = {r._char_key:r.key.text() for r in self.rows if r._char_key}
        self.refresh(force=True)
        for row in self.rows:
            if row._char_key in pending:
                row.key.setText(pending[row._char_key])
        self.toast('Classe enregistrée pour '+char.name+'.')
        if reopen and self._selector_held:
            self.character_selector.open_for(self.chars,0)

    # ---- raccourcis d'échange par compte ----
    def _trade_candidates(self) -> list[Character]:
        """Comptes connectés éligibles comme cible d'échange (tous sauf le principal)."""
        if not self.chars:
            return []
        main_key = self.chars[0].key
        return [c for c in self.chars if c.key != main_key]

    def _fill_trade_combo(self, combo: QComboBox, chars: list[Character], selected_key: str = "") -> None:
        combo.blockSignals(True)
        combo.clear()
        for c in chars:
            combo.addItem(c.name, c.key)
        if selected_key:
            idx = combo.findData(selected_key)
            if idx >= 0:
                combo.setCurrentIndex(idx)
        combo.blockSignals(False)

    def _refresh_trade_combo_options(self) -> None:
        """Exclut de chaque liste déroulante les comptes déjà choisis par une AUTRE ligne
        visible, pour qu'il soit impossible d'assigner deux fois le même compte."""
        candidates = self._trade_candidates()
        visible_rows = [r for r in self.trade_key_rows if r.isVisible()]
        for row in visible_rows:
            own = row.char_key()
            others = {r.char_key() for r in visible_rows if r is not row}
            options = [c for c in candidates if c.key not in others]
            self._fill_trade_combo(row.combo, options, selected_key=own)

    def _rebuild_trade_rows(self) -> None:
        """Une ligne par raccourci déjà enregistré pour un compte actuellement connecté ;
        les autres restent cachées (elles réapparaîtront si ce compte se reconnecte)."""
        candidates = self._trade_candidates()
        connected = {c.key for c in candidates}
        shown_keys = [k for k in self.trade_keys if k in connected]
        for i, row in enumerate(self.trade_key_rows):
            if i < len(shown_keys):
                row.key.setText(self.trade_keys.get(shown_keys[i], ""))
                row.setVisible(True)
            else:
                row.setVisible(False)
        self._refresh_trade_combo_options()

    def add_trade_row(self) -> None:
        candidates = self._trade_candidates()
        assigned = {r.char_key() for r in self.trade_key_rows if r.isVisible()}
        if not [c for c in candidates if c.key not in assigned]:
            self.toast("Un raccourci par compte connecté — déjà tous assignés.", 3000)
            return
        row = next((r for r in self.trade_key_rows if not r.isVisible()), None)
        if row is None:
            self.toast("Limite de raccourcis d'échange atteinte.", 3000)
            return
        row.key.clear()
        row.setVisible(True)
        self._refresh_trade_combo_options()

    def _remove_trade_row(self, row: TradeKeyRow) -> None:
        row.setVisible(False)
        row.key.clear()
        self._refresh_trade_combo_options()
        self.toast("Raccourci retiré — clique Enregistrer pour confirmer.", 3000)

    def save_trade_keys(self) -> None:
        self.trade_single_key = self.trade_single_key_edit.text().strip()
        self.cfg.set("TradeSingleKey", self.trade_single_key)
        new_map: dict[str, str] = {}
        for row in self.trade_key_rows:
            if not row.isVisible():
                continue
            char_key, key = row.char_key(), row.key.text().strip()
            if char_key and key:
                new_map[char_key] = key
        self.trade_keys = new_map
        self.cfg.replace_trade_keys(new_map)
        self._prune_stale_keys()
        self.cfg.save()
        self.register_hotkeys()
        self.toast("Raccourcis d'échange enregistrés !")

    def trade_single_fire(self) -> None:
        if self._npc_route_busy:
            return
        """Déclenché par la touche "échange unique" : échange la fenêtre Dofus
        actuellement au premier plan (si c'est une mule connue) avec le principal."""
        if not self.chars:
            return
        main_key = self.chars[0].key
        fg = winapi.foreground()
        char = next((c for c in self.chars if c.hwnd == fg), None)
        if not char:
            self.toast("Mets le focus sur la fenêtre d'une mule pour l'échange unique.", 3000)
            return
        if char.key == main_key:
            self.toast("C'est la fenêtre du principal — choisis une mule.", 3000)
            return
        self.trade_with_specific(char.key)

    def trade_with_specific(self, char_key: str) -> None:
        if self._npc_route_busy:
            return
        """Échange immédiat avec UN compte précis (raccourci par compte), sans toucher
        à la file de l'échange "toutes les mules"."""
        if self._trade_busy or self._escape_all_busy:
            self.toast("Échange déjà en cours...", 2000)
            return
        if len(self.trade_ratios) < len(TRADE_STEPS):
            self.toast("⚠ Calibre d'abord l'échange (onglet Paramètres).", 4000)
            return
        chars = list(self.chars)
        if len(chars) < 2:
            self.toast("Pas de mule à échanger.", 3000)
            return
        main_char = chars[0]
        target = next((c for c in chars if c.key == char_key and c.key != main_char.key), None)
        if not target:
            self.toast("Ce compte n'est pas connecté.", 3000)
            return
        self._trade_cancel_event.clear()
        self._trade_cancel_requested = False
        self._trade_busy = True
        self.sig_trade_status.emit(f"Échange en cours avec {target.name}...")
        threading.Thread(target=self._trade_single_worker, args=(target, main_char), daemon=True).start()

    def _trade_single_worker(self, mule: Character, main_char: Character) -> None:
        try:
            self._trade_one(mule, main_char)
        finally:
            if self._trade_cancel_requested:
                self._trade_queue.clear()
            self._trade_busy = False
            self._trade_cancel_requested = False
            self.sig_trade_status.emit(self._trade_status_text())

    # ---- touches par perso ----
    def save_keys(self) -> None:
        for i, c in enumerate(self.chars[:MAX_ROWS]):
            key = self.rows[i].key.text().strip()
            if key:
                self.cfg.set_key(c.key, key)
            else:
                self.cfg.remove_key(c.key)
        removed = self._prune_stale_keys()
        self.cfg.save()
        self.register_hotkeys()
        msg = "Touches enregistrées !"
        if removed:
            msg += f"  ({removed} touche(s) orpheline(s) nettoyée(s), inactives depuis {STALE_KEY_DAYS}j+)"
        self.toast(msg)

    def _prune_stale_keys(self) -> int:
        """Supprime les touches de [Keys] et [TradeKeys] dont le perso n'a pas été revu
        depuis STALE_KEY_DAYS (jamais celles d'un compte juste temporairement fermé : on
        se base sur la dernière fois où ce perso a été détecté, pas sur sa présence à
        l'instant T)."""
        visible = {c.key for c in self.chars}
        last_seen = self.cfg.last_seen()
        cutoff = date.today() - timedelta(days=STALE_KEY_DAYS)

        def is_stale(name_lower: str) -> bool:
            if name_lower in visible:
                return False
            seen = last_seen.get(name_lower)
            try:
                return seen is None or date.fromisoformat(seen) < cutoff
            except ValueError:
                return True

        removed = 0
        for name_lower in list(self.cfg.keys()):
            if is_stale(name_lower):
                self.cfg.remove_key(name_lower)
                self.cfg.remove_last_seen(name_lower)
                removed += 1

        stale_trade = [k for k in self.trade_keys if is_stale(k)]
        if stale_trade:
            for name_lower in stale_trade:
                del self.trade_keys[name_lower]
            self.cfg.replace_trade_keys(self.trade_keys)
            removed += len(stale_trade)
        return removed

    def _dofus_has_focus(self) -> bool:
        """Utilisé par le hook clavier contextuel : les raccourcis ne doivent agir que
        lorsqu'une fenêtre Dofus est au premier plan, jamais voler une frappe ailleurs."""
        fg = winapi.foreground()
        return any(c.hwnd == fg for c in self.chars)

    def register_hotkeys(self) -> None:
        actions: dict[int, list[tuple[frozenset, object]]] = {}
        for vk, action in self._static_hotkey_actions.items():
            actions.setdefault(vk, []).append((frozenset(), action))
        if not self.locked:
            for name, key in self.cfg.keys().items():
                mods, vks = winapi.parse_hotkey(key)
                if not vks:
                    self.toast(f"Touche invalide pour {name} : {key}", 4000)
                    continue
                for vk in vks:
                    actions.setdefault(vk, []).append((mods, (lambda n=name: self._switch_to(n))))
            if self.trade_single_key:
                mods, vks = winapi.parse_hotkey(self.trade_single_key)
                if not vks:
                    self.toast(f"Touche invalide pour l'échange unique : {self.trade_single_key}", 4000)
                else:
                    for vk in vks:
                        actions.setdefault(vk, []).append((mods, self.trade_single_fire))
            for name, key in self.trade_keys.items():
                mods, vks = winapi.parse_hotkey(key)
                if not vks:
                    self.toast(f"Touche invalide pour l'échange avec {name} : {key}", 4000)
                    continue
                for vk in vks:
                    actions.setdefault(vk, []).append((mods, (lambda n=name: self.trade_with_specific(n))))
        mods, vks = self._selector_binding(self.selector_key)
        if vks and not self._selector_key_conflict(self.selector_key):
            for vk in vks:
                existing = actions.setdefault(vk, [])
                # Keep Numpad1 and modified combinations intact; only the held
                # physical key's exact combination belongs to the selector.
                actions[vk] = [(m,a) for m,a in existing if m != mods]
                actions[vk].insert(0,(mods,PressReleaseAction(self._selector_pressed,self._selector_released)))
        elif self.selector_key:
            self.toast('Raccourci du sélecteur en conflit : choisis une autre touche dans Paramètres.',4000)
        self.hooks.set_contextual_hotkeys(actions, self._dofus_has_focus)

    def nativeEvent(self, event_type, message):
        if bytes(event_type) == b"windows_generic_MSG":
            msg = wintypes.MSG.from_address(int(message))
            if msg.message == winapi.WM_HOTKEY and msg.wParam == winapi.PNJ_HOTKEY_ID:
                self.toggle_pnj_window()
                return True, 0
            if msg.message == winapi.WM_CLIPBOARDUPDATE:
                self._on_clipboard_update()
                return True, 0
        return False, 0

    def toggle_lock(self) -> None:
        self.locked = not self.locked
        self.register_hotkeys()
        self.btn_lock.setIcon(svg_icon("lock-closed" if self.locked else "lock-open"))
        self.toast("Raccourcis verrouillés" if self.locked else "Raccourcis actifs")

    # ---- clic molette synchronisé ----
    def set_sync_click(self, on: bool) -> None:
        self.sync_click = on
        self.cb_click.blockSignals(True)
        self.cb_click.setChecked(on)
        self.cb_click.blockSignals(False)
        self.hooks.set_middle_click(on or self.harvest_active)
        self.cfg.set("SyncClick", "1" if on else "0")
        self.cfg.save()
        self.toast("Clic molette synchronisé : " + ("ON" if on else "OFF"))

    def set_click_delay(self, value: int) -> None:
        self.click_delay = value
        self.cfg.set("ClickDelayMs", value)
        self.cfg.save()

    def set_invite_between_delay(self, value: int) -> None:
        self.invite_between_ms = value
        self.inviter.between_ms = value
        self.cfg.set("InviteBetweenMs", value)
        self.cfg.save()

    def set_invite_accept_delay(self, value: int) -> None:
        self.invite_accept_delay_ms = value
        self.inviter.accept_delay_ms = value
        self.cfg.set("InviteAcceptDelayMs", value)
        self.cfg.save()

    # ---- calibrage du bouton ACCEPTER d'invitation (un seul point, pas une recherche
    # d'image — même raison que l'échange : plus fiable aux changements d'interface) ----
    def _invite_accept_calib_text(self) -> str:
        if self.invite_accept_ratio:
            return "✓ Position ACCEPTER (invitation) calibrée."
        return ("⚠ Non calibré — clique sur le bouton ci-dessus, puis clique sur ACCEPTER "
                "d'une vraie invitation de groupe reçue.")

    def start_invite_accept_calibration(self) -> None:
        self._invite_accept_calib_busy = False
        self.hooks.observe_clicks(self._on_invite_accept_calib_click)
        self.sig_invite_accept_calib_status.emit(
            "⚠ Calibrage en cours : clique sur le bouton ACCEPTER d'une invitation reçue.")
        self.toast("Calibrage ACCEPTER (invitation) : clique sur le bouton ACCEPTER d'une "
                  "vraie invitation reçue.", 8000)

    def _on_invite_accept_calib_click(self, button: str, x: int, y: int) -> None:
        if self._invite_accept_calib_busy or button != "left":
            return
        self._invite_accept_calib_busy = True
        threading.Thread(target=self._invite_accept_calib_worker, args=(x, y), daemon=True).start()

    def _invite_accept_calib_worker(self, mx: int, my: int) -> None:
        try:
            hwnd = winapi.root_window_at(mx, my)
            if hwnd not in [c.hwnd for c in self.chars]:
                self.sig_toast.emit("Calibrage annulé : clique bien dans une fenêtre Dofus.", 5000)
                return
            left, top, w, h = winapi.window_rect(hwnd)
            if w <= 0 or h <= 0:
                self.sig_toast.emit("Calibrage annulé : fenêtre invalide, réessaie.", 5000)
                return
            rx, ry = (mx - left) / w, (my - top) / h
            self.invite_accept_ratio = (rx, ry)
            self.inviter.accept_ratio = self.invite_accept_ratio
            self.cfg.set("InviteAcceptX", f"{rx:.6f}")
            self.cfg.set("InviteAcceptY", f"{ry:.6f}")
            self.cfg.save()
            self.sig_toast.emit("✓ Position ACCEPTER (invitation) calibrée.", 4000)
        finally:
            self._invite_accept_calib_busy = False
            self.sig_stop_invite_accept_observer.emit()
            self.sig_invite_accept_calib_status.emit(self._invite_accept_calib_text())

    def _on_middle_click(self, x: int, y: int) -> None:
        if self._npc_route_busy:
            return
        """Appelé par le hook souris : le vrai clic molette continue vers le jeu.
        Le travail (activations, clics, attentes) se fait dans un thread à part."""
        if not self.sync_click and not self.harvest_active:
            return
        if not self._sync_lock.acquire(blocking=False):
            return  # une synchro est déjà en cours
        threading.Thread(target=self._sync_click_worker, args=(x, y), daemon=True).start()

    def _sync_click_worker(self, mx: int, my: int) -> None:
        try:
            chars = list(self.chars)
            hwnds = [c.hwnd for c in chars]
            src = winapi.root_window_at(mx, my)
            if src not in hwnds:
                return
            if self.harvest_active and not self.harvest_all:
                hwnds = hwnds[:1]
            left, top, _w, _h = winapi.window_rect(src)
            rel_x, rel_y = mx - left, my - top

            # compte principal : déjà actif, souris déjà au bon endroit
            if src in hwnds:
                self._click_at_current(src)
            for h in hwnds:
                if h != src:
                    self._click_on_window(h, rel_x, rel_y)
            if chars and winapi.is_window(chars[0].hwnd):
                winapi.fast_activate(chars[0].hwnd)
            else:
                winapi.fast_activate(src)
        except Exception:
            traceback.print_exc()
        finally:
            self._sync_lock.release()

    def _wait_click_effect(self, rect, before_cursor, before_snap) -> None:
        """Attend que le clic ait un effet visible (curseur qui change, ou pixels qui
        changent), au plus `click_delay` ms."""
        t0 = time.perf_counter()
        while True:
            time.sleep(0.003)
            if winapi.cursor_handle() != before_cursor:
                return
            if winapi.snapshot_changed(before_snap, winapi.snapshot(*rect)):
                return
            if (time.perf_counter() - t0) * 1000 >= self.click_delay:
                return

    def _click_at_current(self, hwnd: int) -> None:
        rect = winapi.window_rect(hwnd)
        before_cursor = winapi.cursor_handle()
        before_snap = winapi.snapshot(*rect)
        winapi.left_click()
        self._wait_click_effect(rect, before_cursor, before_snap)

    def _click_on_window(self, hwnd: int, rel_x: int, rel_y: int) -> None:
        if not winapi.is_window(hwnd):
            return
        self._activate_maybe_dismiss(hwnd)
        time.sleep(0.010)
        left, top, w, h = winapi.window_rect(hwnd)  # après activation (fenêtre restaurée)
        winapi.move_mouse(left + rel_x, top + rel_y)
        time.sleep(0.005)
        rect = (left, top, w, h)
        before_cursor = winapi.cursor_handle()
        before_snap = winapi.snapshot(*rect)
        winapi.left_click()
        self._wait_click_effect(rect, before_cursor, before_snap)

    # ---- presse-papier thread-safe (exécuté sur le thread GUI, appelé depuis un autre thread) ----
    @pyqtSlot(str, result=bool)
    def _clip_set_slot(self, text: str) -> bool:
        return winapi.set_clipboard_text(text)

    @pyqtSlot(result=str)
    def _clip_get_slot(self) -> str:
        return winapi.get_clipboard_text()

    def _clip_set(self, text: str) -> bool:
        return bool(QMetaObject.invokeMethod(self, "_clip_set_slot", Qt.ConnectionType.BlockingQueuedConnection,
                                             Q_RETURN_ARG(bool), Q_ARG(str, text)))

    def _clip_get(self) -> str:
        return QMetaObject.invokeMethod(self, "_clip_get_slot", Qt.ConnectionType.BlockingQueuedConnection,
                                        Q_RETURN_ARG(str)) or ""

    # ---- invitation de groupe ----
    def invite_group(self) -> None:
        if self._npc_route_busy:
            return
        chars = list(self.chars)
        if len(chars) < 2:
            self.toast("Pas d'autre personnage à inviter." if chars else
                       "Aucune fenêtre Dofus détectée.", 3000)
            return
        self.inviter.start(chars,
                           lambda msg, ms: self.sig_toast.emit(msg, ms))

    # ==== échange avec le principal : calibrage par clics (5 étapes), puis exécution ====
    def _trade_calib_text(self) -> str:
        done = sum(1 for s in TRADE_STEPS if s.key in self.trade_ratios)
        if done == len(TRADE_STEPS):
            return f"✓ Échange calibré ({done}/{len(TRADE_STEPS)})."
        if self.trade_calib_step:
            step = TRADE_STEPS[self.trade_calib_step - 1]
            return f"⚠ Calibrage en cours ({self.trade_calib_step}/{len(TRADE_STEPS)}) : {step.instruction}."
        return (f"⚠ Non calibré ({done}/{len(TRADE_STEPS)}) — clique sur le bouton ci-dessus, "
                "effectue un vrai échange avec le principal depuis une mule en suivant les instructions.")

    def _trade_status_text(self) -> str:
        if len(self.trade_ratios) < len(TRADE_STEPS):
            return "Calibre d'abord l'échange dans Paramètres."
        if not self._trade_queue:
            return "Prêt — clique pour échanger avec toutes les mules."
        return f"File : {len(self._trade_queue)} mule(s) restante(s). Clique pour (re)lancer la file."

    def start_trade_calibration(self) -> None:
        self.trade_ratios = {}
        self.trade_calib_step = 1
        self._trade_calib_busy = False
        self.hooks.observe_clicks(self._on_trade_calib_click)
        self.sig_trade_calib_status.emit(self._trade_calib_text())
        self.toast(f"Calibrage échange 1/{len(TRADE_STEPS)} : {TRADE_STEPS[0].instruction}.", 8000)

    def _on_trade_calib_click(self, button: str, x: int, y: int) -> None:
        """Hook souris (thread GUI) : le clic n'est PAS bloqué (il doit atteindre le jeu
        normalement), le travail de calibrage part dans un thread à part."""
        if self._trade_calib_busy or not self.trade_calib_step:
            return
        self._trade_calib_busy = True
        threading.Thread(target=self._trade_calib_worker, args=(button, x, y), daemon=True).start()

    def _end_trade_calibration(self, msg: str = "") -> None:
        self.trade_calib_step = 0
        self.sig_stop_trade_observer.emit()
        self.sig_trade_calib_status.emit(self._trade_calib_text())
        if msg:
            self.sig_toast.emit(msg, 6000)

    def _trade_calib_worker(self, button: str, mx: int, my: int) -> None:
        try:
            step = TRADE_STEPS[self.trade_calib_step - 1]
            if button != step.button:
                self.sig_toast.emit(
                    f"⚠ Ce clic ne compte pas : il fallait un clic {step.button} pour cette étape "
                    f"({step.instruction}).", 5000)
                return
            hwnd = winapi.root_window_at(mx, my)
            if hwnd not in [c.hwnd for c in self.chars]:
                self._end_trade_calibration("Calibrage annulé : clique bien dans une fenêtre Dofus.")
                return
            left, top, w, h = winapi.window_rect(hwnd)
            if w <= 0 or h <= 0:
                self._end_trade_calibration("Calibrage annulé : fenêtre invalide, réessaie.")
                return
            rx, ry = (mx - left) / w, (my - top) / h
            self.trade_ratios[step.key] = (rx, ry)

            if self.trade_calib_step >= len(TRADE_STEPS):
                self._save_trade_ratios()
                self._end_trade_calibration(f"Calibrage de l'échange terminé ✓ ({len(TRADE_STEPS)}/{len(TRADE_STEPS)}).")
                return

            self.trade_calib_step += 1
            next_step = TRADE_STEPS[self.trade_calib_step - 1]
            self.sig_trade_calib_status.emit(self._trade_calib_text())
            self.sig_toast.emit(
                f"Étape {self.trade_calib_step}/{len(TRADE_STEPS)} : {next_step.instruction}.", 8000)
        except Exception:
            traceback.print_exc()
            self._end_trade_calibration("Calibrage annulé (erreur, voir crash.log).")
        finally:
            self._trade_calib_busy = False

    def _save_trade_ratios(self) -> None:
        for step in TRADE_STEPS:
            r = self.trade_ratios.get(step.key)
            if r:
                self.cfg.set(f"Trade{step.key}X", f"{r[0]:.6f}")
                self.cfg.set(f"Trade{step.key}Y", f"{r[1]:.6f}")
        self.cfg.save()

    def set_trade_transfer_delay(self, value: int) -> None:
        self.trade_transfer_delay_ms = value
        self.cfg.set("TradeTransferDelayMs", value)
        self.cfg.save()

    def set_trade_menu_delay(self, value: int) -> None:
        self.trade_menu_delay_ms = value
        self.cfg.set("TradeMenuDelayMs", value)
        self.cfg.save()

    def set_trade_leader_delay(self, value: int) -> None:
        self.trade_leader_delay_ms = value
        self.cfg.set("TradeLeaderDelayMs", value)
        self.cfg.save()

    def set_trade_accept_delay(self, value: int) -> None:
        self.trade_accept_delay_ms = value
        self.cfg.set("TradeAcceptDelayMs", value)
        self.cfg.save()

    def trade_with_main(self) -> None:
        if self._npc_route_busy:
            return
        if self._trade_busy or self._escape_all_busy:
            self.toast("Échange déjà en cours...", 2000)
            return
        if len(self.trade_ratios) < len(TRADE_STEPS):
            self.toast("⚠ Calibre d'abord l'échange (onglet Paramètres).", 4000)
            return
        chars = list(self.chars)
        if len(chars) < 2:
            self.toast("Pas de mule à échanger.", 3000)
            return
        main_char = chars[0]
        if not self._trade_queue:
            self._trade_queue = chars[1:]
        self._trade_cancel_event.clear()
        self._trade_cancel_requested = False
        self._trade_busy = True
        threading.Thread(target=self._trade_queue_worker, args=(main_char,), daemon=True).start()

    def _trade_click_step(self, hwnd: int, key: str) -> bool:
        if self._trade_cancel_requested:
            return False
        step = next(s for s in TRADE_STEPS if s.key == key)
        if not winapi.click_at(hwnd, self.trade_ratios[key], step.button, cancel_event=self._trade_cancel_event):
            if self._trade_cancel_requested:
                return False
            self.sig_toast.emit(f"⚠ Échange interrompu à l'étape \"{step.instruction}\".", 5000)
            return False
        return True

    def cancel_trade(self) -> None:
        """Cancel all queued trades; physical Escape itself remains untouched."""
        if not self._trade_busy:
            return
        first_request = not self._trade_cancel_requested
        self._trade_cancel_requested = True
        self._trade_cancel_event.set()
        if first_request:
            self.sig_trade_status.emit('Échange annulé · arrêt de toute la file')
            self.sig_toast.emit('Échange annulé (Échap).', 3000)

    def _trade_wait(self, seconds: float) -> bool:
        return not self._trade_cancel_requested and not self._trade_cancel_event.wait(seconds)

    def _trade_activate(self, hwnd: int, settle_ms: int) -> bool:
        if self._trade_cancel_requested:
            return False
        return self._activate_and_wait(hwnd, settle_ms, cancel_event=self._trade_cancel_event)

    def _trade_queue_worker(self, main_char: Character) -> None:
        """Enchaîne l'échange sur toutes les mules de la file, sans reclic manuel : on
        continue tant qu'une mule reste et que l'échange précédent a réussi. Un Échap
        (bouton/F6 "Fermer tous les panneaux") pendant l'échange l'annule entièrement
        au lieu de juste perturber les clics en cours — voir escape_everywhere."""
        try:
            while self._trade_queue:
                if self._trade_cancel_requested:
                    self._trade_queue.clear()
                    self.sig_toast.emit("Échange annulé (Échap).", 3000)
                    return
                mule = self._trade_queue.pop(0)
                self.sig_trade_status.emit(f"Échange en cours avec {mule.name}...")
                ok = self._trade_one(mule, main_char)
                if not ok:
                    if self._trade_cancel_requested:
                        self._trade_queue.clear()
                        self.sig_toast.emit("Échange annulé (Échap).", 3000)
                    else:
                        self._trade_queue.insert(0, mule)  # remise en tête pour un futur reclic
                    return
                if self._trade_queue:
                    if not self._trade_wait(self.trade_leader_delay_ms / 1000): return
            if self._trade_cancel_requested: return
            self.sig_toast.emit("✓ Échange terminé avec toutes les mules.", 6000)
        finally:
            if self._trade_cancel_requested:
                self._trade_queue.clear()
            self._trade_busy = False
            self._trade_cancel_requested = False
            self.sig_trade_status.emit(self._trade_status_text())

    def _trade_one(self, mule: Character, main_char: Character) -> bool:
        try:
            if not winapi.is_window(mule.hwnd) or not winapi.is_window(main_char.hwnd):
                self.sig_toast.emit(f"⚠ {mule.name} ou {main_char.name} : fenêtre introuvable.", 4000)
                return False

            # ---- côté mule : ouvre le portrait du meneur, propose l'échange ----
            if not self._trade_activate(mule.hwnd, 150):
                if self._trade_cancel_requested: return False
                self.sig_toast.emit(f"⚠ {mule.name} : impossible d'activer la fenêtre.", 4000)
                return False
            if not self._trade_click_step(mule.hwnd, "OpenRClick"):
                return False
            if not self._trade_wait(0.25): return False
            if not self._trade_click_step(mule.hwnd, "Propose"):
                return False

            # ---- côté meneur : clique ACCEPTER à la position calibrée (plus de
            # recherche d'image — trop fragile aux changements d'interface/résolution) ----
            if not self._trade_activate(main_char.hwnd, 200):
                if self._trade_cancel_requested: return False
                self.sig_toast.emit(f"⚠ Impossible d'activer la fenêtre de {main_char.name}.", 4000)
                return False
            if not self._trade_wait(self.trade_accept_delay_ms / 1000): return False
            if not self._trade_click_step(main_char.hwnd, "Accept"):
                return False
            if not self._trade_wait(0.4): return False

            # ---- retour côté mule : choisit la catégorie, transfère tout, valide ----
            if not self._trade_activate(mule.hwnd, 150):
                if self._trade_cancel_requested: return False
                self.sig_toast.emit(f"⚠ {mule.name} : impossible de réactiver la fenêtre.", 4000)
                return False
            if not self._trade_click_step(mule.hwnd, "SelectCategory"):
                return False
            if not self._trade_wait(0.6): return False
            if not self._trade_click_step(mule.hwnd, "OpenTransferMenu"):
                return False
            # laisse le temps au menu "Transférer tous les objets" de s'afficher avant de
            # cliquer dedans (réglable : trop court, le clic suivant tombe dans le vide)
            if not self._trade_wait(self.trade_menu_delay_ms / 1000): return False
            if not self._trade_click_step(mule.hwnd, "TransferAll"):
                return False
            # laisse le temps au transfert de se faire avant de valider (réglable, un
            # transfert avec beaucoup d'objets peut prendre un instant côté serveur)
            if not self._trade_wait(self.trade_transfer_delay_ms / 1000): return False
            if not self._trade_click_step(mule.hwnd, "Validate"):
                return False

            # ---- côté meneur : Valider est toujours au même endroit (bas-droite de SA
            # propre fenêtre d'échange), peu importe qui regarde -- même ratio calibré ----
            if not self._trade_activate(main_char.hwnd, 200):
                if self._trade_cancel_requested: return False
                self.sig_toast.emit(
                    f"⚠ {mule.name} a transféré et validé son côté, mais impossible de "
                    f"réactiver {main_char.name} pour valider — fais-le toi-même.", 6000)
                return False
            if not self._trade_wait(self.trade_leader_delay_ms / 1000): return False
            if not self._trade_click_step(main_char.hwnd, "Validate"):
                if self._trade_cancel_requested: return False
                self.sig_toast.emit(
                    f"⚠ {mule.name} a transféré et validé son côté, mais le clic Valider "
                    f"a échoué chez {main_char.name} — fais-le toi-même.", 6000)
                return False

            if self._trade_cancel_requested: return False
            self.sig_toast.emit(f"✓ Échange terminé avec {mule.name}.", 4000)
            return True
        except Exception:
            traceback.print_exc()
            self.sig_toast.emit(f"⚠ Erreur pendant l'échange avec {mule.name} (voir crash.log).", 6000)
            return False

    # ---- taille de fenêtre mémorisée par onglet ----
    def resizeEvent(self, event) -> None:
        self._tab_sizes[self._current_tab] = (event.size().width(), event.size().height())
        super().resizeEvent(event)

    def _on_tab_changed(self, index: int) -> None:
        self._save_tab_size_if_changed(self._current_tab)  # persiste l'onglet qu'on quitte
        self._current_tab = index
        w, h = self._tab_sizes.get(index, DEFAULT_TAB_SIZES.get(index, (400, 440)))
        if index in (3, 4, 5):
            screen = self.screen().availableGeometry()
            w, h = min(w, screen.width() - 30), min(h, screen.height() - 60)
        self.resize(w, h)
        self.setWindowOpacity(self.npc_panel.store.data['opacity'] / 100 if index == 3 else 1.0)

    def _save_tab_size_if_changed(self, index: int) -> None:
        """N'écrit sur disque que si la taille a réellement changé depuis la dernière
        sauvegarde — sinon chaque switch d'onglet réécrirait le .ini pour rien."""
        size = self._tab_sizes.get(index)
        if size is None or self._tab_sizes_on_disk.get(index) == size:
            return
        tab_name = TAB_NAMES[index]
        self.cfg.set(f"TabWidth{tab_name}", size[0])
        self.cfg.set(f"TabHeight{tab_name}", size[1])
        self.cfg.save()
        self._tab_sizes_on_disk[index] = size

    def closeEvent(self, event) -> None:
        if self.harvest_panel.worker and self.harvest_panel.worker.isRunning():
            self.toast("Attends la fin du calcul de boucle avant de fermer.", 3000)
            event.ignore()
            return
        if self._npc_route_busy:
            self.toast("Attends la fin de l’envoi du trajet avant de fermer.", 3000)
            event.ignore()
            return
        self.harvest_panel.stop()
        self.harvest_panel.overlay.close()  # indépendante elle aussi
        self.character_selector.close()
        self.travel_overlay.close()  # fenêtre indépendante (voir son instanciation) : la fermer
        # explicitement sinon elle resterait ouverte, seule, sans fenêtre dans la taskbar pour quitter.
        self._cycle_timer.stop()
        winapi.unregister_pnj_hotkey(int(self.winId()))
        self.hooks.close()
        winapi.remove_clipboard_listener(int(self.winId()))
        for i in range(len(TAB_NAMES)):
            self._save_tab_size_if_changed(i)
        super().closeEvent(event)

    # ---- destinations PNJ intégrées ----
    def set_harvest_all(self, on: bool) -> None:
        self.harvest_all = bool(on)
        self.cfg.set("HarvestAllAccounts", "1" if on else "0")
        self.cfg.save()
        for checkbox in (self.cb_harvest, self.harvest_panel.all_accounts):
            checkbox.blockSignals(True)
            checkbox.setChecked(on)
            checkbox.blockSignals(False)

    def set_harvest_mode(self, active: bool) -> None:
        self.harvest_active = active
        if hasattr(self, "hooks"):
            self.hooks.set_middle_click(self.sync_click or active)

    def send_harvest_route(self, command: str) -> None:
        if not self.harvest_active or not self.send_npc_route(command, self.harvest_all):
            self.harvest_panel.complete(command, False)

    def toggle_travel_overlay(self) -> None:
        if self.travel_overlay.isVisible():
            self.travel_overlay.hide()
        else:
            self.travel_overlay.show()
            self.travel_overlay.raise_()
            self.travel_overlay.search.setFocus()

    def toggle_pnj_window(self) -> None:
        if self.isVisible() and self.tabs.currentIndex() == 3:
            self.hide()
        else:
            self.tabs.setCurrentIndex(3)
            self.showNormal()
            self.raise_()
            self.activateWindow()
            self.npc_panel.search.setFocus()

    @pyqtSlot(str, result=bool)
    def _npc_clip_set_slot(self, text: str) -> bool:
        ok = winapi.set_clipboard_text(text)
        if ok:
            self._npc_skip_clipboard_sequence = winapi.clipboard_sequence()
        return ok

    def _npc_clip_set(self, text: str) -> bool:
        return bool(QMetaObject.invokeMethod(self, "_npc_clip_set_slot", Qt.ConnectionType.BlockingQueuedConnection,
                                             Q_RETURN_ARG(bool), Q_ARG(str, text)))

    def copy_npc_text(self, text: str) -> None:
        if self._npc_clip_set_slot(text):
            self.toast("Copié : " + text, 3000)
        else:
            self.toast("Presse-papiers occupé : réessaie.", 3000)

    def send_npc_route(self, command: str, all_accounts: bool = False) -> bool:
        if not is_travel_command(command):
            self.toast("Choisis un trajet /travel pour l’envoyer au jeu.", 3000)
            return False
        if self._npc_route_busy or self._travel_busy or self._paste_all_busy or self._escape_all_busy or self._trade_busy or self.inviter.busy or self._sync_lock.locked():
            self.toast("Une action est déjà en cours. Attends sa fin.", 3000)
            return False
        chars = list(self.chars)
        if not chars:
            self.toast("Aucun compte Dofus détecté.", 3000)
            return False
        self._npc_route_busy = self._travel_busy = True
        threading.Thread(target=self._npc_route_worker, args=(chars if all_accounts else chars[:1], command), daemon=True).start()
        return True

    def _npc_route_worker(self, chars, command: str) -> None:
        previous = None
        sent = 0
        try:
            previous = self._clip_get()
            if not self._npc_clip_set(command):
                self.sig_toast.emit("Presse-papiers occupé : trajet non envoyé.", 3000)
                return
            for char in chars:
                if not winapi.is_window(char.hwnd) or not self._activate_and_wait(char.hwnd, 200):
                    continue
                if self._clip_get() != command:
                    self.sig_toast.emit("Trajet interrompu : le presse-papiers a changé.", 3000)
                    break
                winapi.click_chat_input(char.hwnd)
                time.sleep(0.2)
                if self._clip_get() != command:
                    self.sig_toast.emit("Trajet interrompu : le presse-papiers a changé.", 3000)
                    break
                winapi.send_paste()
                time.sleep(0.15)
                winapi.send_enter()
                sent += 1
                time.sleep(0.2)
            if chars:
                winapi.fast_activate(chars[0].hwnd)
            self.sig_toast.emit(f"Trajet envoyé à {sent}/{len(chars)} compte(s) : {command}", 4000)
        except Exception:
            traceback.print_exc()
            self.sig_toast.emit("Le trajet n’a pas pu être envoyé.", 3000)
        finally:
            try:
                if previous is not None and self._clip_get() == command:
                    self._npc_clip_set(previous)
            finally:
                self._npc_route_busy = self._travel_busy = False
                self.sig_route_done.emit(command, sent == len(chars) and bool(chars))

    # ---- collage auto. des /travel copiés ----
    def set_travel_paste(self, on: bool) -> None:
        self.travel_paste = on
        self.cfg.set("TravelAutoPaste", "1" if on else "0")
        self.cfg.save()

    def _on_clipboard_update(self) -> None:
        if winapi.clipboard_sequence() == self._npc_skip_clipboard_sequence:
            return
        if not self.travel_paste or self.inviter.busy or self._travel_busy:
            return
        text = winapi.get_clipboard_text()  # déjà sur le thread GUI ici : appel direct
        if not text or not (TRAVEL_RE.match(text.strip()) or is_travel_command(text)):
            return
        chars = list(self.chars)
        if not chars:
            return
        self._travel_busy = True
        threading.Thread(target=self._travel_worker, args=(chars[0], text.strip()), daemon=True).start()

    def _travel_worker(self, main_char, cmd: str) -> None:
        try:
            if not self._activate_and_wait(main_char.hwnd, 200):
                self.sig_toast.emit("⚠ Impossible d'activer la fenêtre du compte principal.", 3000)
                return
            # Un clic direct sur la barre de tchat est nécessaire pour lui donner le focus
            # clavier de façon fiable : Entrée seule ne suffit pas toujours (le Ctrl+V
            # part alors dans le vide, sans la moindre erreur).
            winapi.click_chat_input(main_char.hwnd)
            time.sleep(0.25)
            winapi.send_paste()
            time.sleep(0.2)
            winapi.send_enter()
            self.sig_toast.emit(f"Déplacement envoyé : {cmd}", 2000)
        except Exception:
            traceback.print_exc()
        finally:
            self._travel_busy = False

    # ---- collage du presse-papier sur tous les comptes (ex. nom d'un zaap de havre-sac) ----
    def paste_everywhere(self) -> None:
        if self._npc_route_busy:
            return
        if self._paste_all_busy:
            self.toast("Collage déjà en cours...", 2000)
            return
        chars = list(self.chars)
        if not chars:
            return
        text = winapi.get_clipboard_text()
        if not text:
            self.toast("⚠ Presse-papier vide.", 3000)
            return
        self._paste_all_busy = True
        threading.Thread(target=self._paste_everywhere_worker, args=(chars, text), daemon=True).start()

    def _paste_everywhere_worker(self, chars, text: str) -> None:
        sent = 0
        try:
            for c in chars:
                if not winapi.is_window(c.hwnd):
                    continue
                # Pas de clic ici : on suppose que le bon champ a déjà été focus sur chaque
                # fenêtre au préalable (ex. via le clic molette synchronisé sur la barre de
                # recherche du zaap) — le focus d'un champ de saisie du jeu est propre à
                # chaque fenêtre et survit au changement de premier plan entre elles.
                if not self._activate_and_wait(c.hwnd, 150):
                    continue
                winapi.send_paste()
                time.sleep(0.2)
                winapi.send_enter()
                sent += 1
                time.sleep(0.15)
            self.sig_toast.emit(f"Collé sur {sent}/{len(chars)} compte(s) : {text}", 3000)
        except Exception:
            traceback.print_exc()
        finally:
            self._paste_all_busy = False

    # ---- Échap sur tous les comptes (ferme inventaire/havre-sac/menus partout) ----
    def escape_everywhere(self) -> None:
        # Request cancellation even when an Escape broadcast is already running.
        self.cancel_trade()
        if self._npc_route_busy:
            return
        if self._escape_all_busy:
            return
        chars = list(self.chars)
        if not chars:
            return
        self._escape_all_busy = True
        threading.Thread(target=self._escape_everywhere_worker, args=(chars,), daemon=True).start()

    def _escape_everywhere_worker(self, chars) -> None:
        sent = 0
        try:
            for c in chars:
                if not winapi.is_window(c.hwnd):
                    continue
                if not self._activate_and_wait(c.hwnd, 100):
                    continue
                winapi.send_vk(VK_ESCAPE)
                sent += 1
                time.sleep(0.1)
            main = chars[0]
            if winapi.is_window(main.hwnd):
                self._activate_and_wait(main.hwnd, 100)
            self.sig_toast.emit(f"Échap envoyé sur {sent}/{len(chars)} compte(s).", 2000)
        except Exception:
            traceback.print_exc()
        finally:
            self._escape_all_busy = False

    @staticmethod
    def _activate_and_wait(hwnd: int, settle_ms: int, *, cancel_event=None) -> bool:
        return winapi.activate_and_wait(hwnd, settle_ms, retries=3, timeout_s=0.6, cancel_event=cancel_event)

    # ---- fermer tous les comptes ----
    def close_all_accounts(self) -> None:
        if self._npc_route_busy:
            return
        chars = list(self.chars)
        if not chars:
            self.toast("Aucune fenêtre Dofus détectée.", 3000)
            return
        reply = QMessageBox.question(
            self, "Fermer tous les comptes",
            f"Fermer les {len(chars)} fenêtres Dofus détectées ?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if reply != QMessageBox.StandardButton.Yes:
            return
        for c in chars:
            winapi.close_window(c.hwnd)
        self.toast(f"Fermeture de {len(chars)} compte(s) demandée.", 3000)

    # ---- actions des raccourcis ----
    def _switch_to(self, name_lower: str) -> None:
        if self._npc_route_busy:
            return
        for c in self.chars:
            if c.key == name_lower and winapi.is_window(c.hwnd):
                self._activate_maybe_dismiss(c.hwnd)
                return

    def _cycle_pressed(self) -> None:
        self._cycle_timer.start(CYCLE_HOLD_MS)

    def _cycle_released(self) -> None:
        if self._cycle_timer.isActive():
            self._cycle_timer.stop()
            if winapi.foreground() in [c.hwnd for c in self.chars]:
                self._cycle()

    def _cycle_to_leader(self) -> None:
        if self._npc_route_busy or not self.chars:
            return
        leader = self.chars[0]
        if (winapi.is_window(leader.hwnd)
                and winapi.foreground() in [c.hwnd for c in self.chars]):
            self._activate_maybe_dismiss(leader.hwnd)

    def _cycle(self) -> None:
        if self._npc_route_busy:
            return
        chars = [c for c in self.chars if winapi.is_window(c.hwnd)]
        if not chars:
            return
        active = winapi.foreground()
        idx = next((i for i, c in enumerate(chars) if c.hwnd == active), -1)
        self._activate_maybe_dismiss(chars[(idx + 1) % len(chars)].hwnd)

    def _activate_maybe_dismiss(self, hwnd: int) -> None:
        winapi.fast_activate(hwnd)


def main() -> None:
    if "--self-test" in sys.argv:
        # Installation check: no real keyboard/mouse hooks or game-window actions.
        import json
        import os
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        os.environ["DOFUSMULTI_OFFLINE"] = "1"
        app = QApplication([])
        resources = BASE_DIR if (BASE_DIR / "data/npc-catalog.json").exists() else Path(getattr(sys, "_MEIPASS", BASE_DIR))
        panel = NpcPanel(resources, appdata.APP_DATA_DIR)
        destination = next(p for p in panel.catalog.search("meriana") if (p.x, p.y) == (-6, -3))
        command = panel.catalog.command(destination)
        assert command == "/travel -6,-3"
        for filename in ("accept_button.png",):
            assert (BASE_DIR / filename).exists(), filename
        harvest = HarvestPanel(resources, appdata.APP_DATA_DIR)
        from harvest_planner import plan_circuit
        circuit = plan_circuit(harvest.catalog, ["Bois d'Orme"])
        assert len({s["region"] for s in circuit.stops}) > 1
        suggested=harvest.suggested.plans(harvest.catalog,["Frostiz"])
        assert len(suggested[0].stops)==34 and suggested[0].length==76
        # Exercise the same asynchronous selection/planning flow in the frozen app.
        from PyQt6.QtTest import QTest
        harvest.resize(800, 850)
        harvest.show()
        app.processEvents()
        job = next(harvest.jobs.item(i) for i in range(harvest.jobs.count()) if harvest.jobs.item(i).text() == 'Paysan')
        rect = harvest.jobs.visualItemRect(job)
        from PyQt6.QtCore import QPoint
        QTest.mouseClick(harvest.jobs.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(rect.left()+85, rect.center().y()))
        assert job.checkState() == Qt.CheckState.Checked
        resource = next(harvest.resources.item(i) for i in range(harvest.resources.count()) if harvest.resources.item(i).text() == 'Ble')
        rect = harvest.resources.visualItemRect(resource)
        QTest.mouseClick(harvest.resources.viewport(), Qt.MouseButton.LeftButton, pos=QPoint(rect.left()+85, rect.center().y()))
        assert resource.checkState() == Qt.CheckState.Checked
        harvest.route_mode.setCurrentIndex(0)
        harvest.calculate.click()
        for _ in range(200):
            QTest.qWait(25)
            if harvest.calculate.isEnabled(): break
        assert harvest.plan and harvest.start_button.isEnabled()
        assert harvest.route_mode.currentData() == 'automatic'
        sent = []
        harvest.commandRequested.connect(sent.append)
        harvest.start_button.click()
        assert sent == [harvest.plan.command_at(0)] and sent[0].startswith("/travel ")
        harvest.complete(sent[0], True)
        assert harvest.index == 0 and harvest.overlay.next_button.isEnabled()
        harvest.stop()
        harvest.close()
        from types import SimpleNamespace
        cancel_probe = SimpleNamespace(_trade_busy=True, _trade_cancel_requested=False,
            _trade_cancel_event=threading.Event(), sig_trade_status=SimpleNamespace(emit=lambda *args: None),
            sig_toast=SimpleNamespace(emit=lambda *args: None))
        MainWindow.cancel_trade(cancel_probe)
        MainWindow.cancel_trade(cancel_probe)
        assert cancel_probe._trade_cancel_event.is_set()
        assert not MainWindow._trade_wait(cancel_probe, 30)
        assert all((resources / "data/harvest-icons" / r['icon']).exists() for r in harvest.catalog.resources)
        # Frozen selector checks: synthetic characters, isolated config, no native input.
        selector_store = AppearanceStore(Config(appdata.APP_DATA_DIR/'selector-self-test.ini'), resources)
        assert len(selector_store.classes) == 19
        for cls in selector_store.classes:
            assert not selector_store.icon(cls).isNull()
        selector_store.save('demo','Cra')
        assert selector_store.class_for(SimpleNamespace(key='demo',cls='Iop')) == 'Cra'
        picker = CharacterSelector(selector_store)
        picked = []; picker.selected.connect(picked.append)
        picker.open_for([SimpleNamespace(key='demo',name='Démonstration',cls='Iop',hwnd=123)],123)
        app.processEvents()
        QTest.keyClick(picker.tiles[0],Qt.Key.Key_Return)
        assert picked == ['demo'] and not picker.isVisible()
        picker.close()
        report = {"selectorClassAssetsLoaded": True, "selectorKeyboardSelection": True, "tradeCancellationWakesWait": True, "harvestMouseSelection": True, "harvestAutomaticFallback": True, "harvestStartDispatch": True,
                  "suggestedRoutesLoaded": True, "suggestedProfiles": len(harvest.suggested.data['profiles']),
                  "harvestPanelLoaded": True, "harvestMaps": len(harvest.catalog.maps), "harvestResources": len(harvest.catalog.resources), "harvestStart": circuit.command_at(0),
                  "version": VERSION, "npcs": panel.catalog.npc_count,
                  "route": command, "qtPanelLoaded": True, "gameInput": False}
        output = os.environ.get("DOFUSMULTI_CHECK_REPORT")
        if output:
            Path(output).write_text(json.dumps(report, indent=2), encoding="utf-8")
        panel.close()
        return
    # Journal des plantages : crash.log (vide = pas de plantage)
    log = open(LOG_PATH, "w", encoding="utf-8")
    faulthandler.enable(file=log)

    def excepthook(t, v, tb):
        traceback.print_exception(t, v, tb, file=log)
        log.flush()
        traceback.print_exception(t, v, tb)

    sys.excepthook = excepthook

    app = QApplication(sys.argv)
    win = MainWindow()
    if "--metiers" in sys.argv:
        win.tabs.setCurrentIndex(TAB_NAMES.index("Metiers"))
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
