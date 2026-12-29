"""Floating, transparent, auto-sizing travel overlay: PNJ, quest and dungeon modes.

PNJ reuses the existing catalog and favorite store (NpcPanel) so settings are never
duplicated. Quest mode has no local catalog: it fetches the published quest data
live (https://catalog.example.invalid) and works for any quest, not a hardcoded
one. Clicking a position dispatches a real /travel command through the same
sendRequested -> MainWindow.send_npc_route pipeline already used by NpcPanel.
"""
from __future__ import annotations
from catalogue_source import catalogue_url

import json
from pathlib import Path

from PyQt6.QtCore import QSize, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices, QPixmap
from PyQt6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from PyQt6.QtWidgets import (QButtonGroup, QCheckBox, QFrame, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QPushButton, QScrollArea, QVBoxLayout, QWidget)

from npc_catalog import Place, PersonalPlaces, is_travel_command, normalize
from icons import svg_icon, ACCENT

QUESTS_BASE = catalogue_url('/apps/quetes/data')
ITEM_ICONS_BASE = catalogue_url('/apps/quetes/assets/icons')
DUNGEONS_BASE = catalogue_url('/apps/donjons/data')
DUNGEON_WORLD = 1  # Monde des Douze uniquement pour l'instant, à la demande de l'utilisateur
ICON_SIZE = 22
MODES = ('pnj', 'quete', 'donjon')
MODE_LABELS = {'pnj': 'PNJ', 'quete': 'Quête', 'donjon': 'Donjon'}
PLACEHOLDERS = {'pnj': 'PNJ, zone ou [x,y]…', 'quete': 'Nom de la quête…',
                'donjon': 'Nom du donjon…'}
ROW_HEIGHT = 27
MAX_VISIBLE_ROWS = 7
RESULT_LIMIT = 60
DETAIL_MAX_HEIGHT = 400
RESIZE_MARGIN = 10
MIN_WIDTH, MIN_HEIGHT = 260, 120
GRIP_SIZE = 18
GRIP_INSET = 6  # keeps the grip clear of the card's rounded corner


class _ResizeGrip(QWidget):
    """Small always-visible corner handle: the invisible edge-drag zone alone (see
    TravelOverlay._resize_edge_at) sits entirely inside the transparent outer margin around
    the rounded card, with no visual cue - unusable in practice even though technically
    clickable. This widget gives the user something real to see and grab."""

    def __init__(self, overlay: 'TravelOverlay'):
        super().__init__(overlay)
        self._overlay = overlay
        self._origin_global = None
        self._origin_size = None
        self.resize(GRIP_SIZE, GRIP_SIZE)
        self.setCursor(Qt.CursorShape.SizeFDiagCursor)
        self.setStyleSheet(
            'background:transparent;'
            f'border-style:solid;border-width:0 0 {GRIP_SIZE}px {GRIP_SIZE}px;'
            'border-color:transparent transparent rgba(180,154,255,210) transparent;'
            'border-bottom-right-radius:10px;')
        self.setToolTip('Glisser pour redimensionner')

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._origin_global = event.globalPosition().toPoint()
            self._origin_size = self._overlay.size()
            event.accept()

    def mouseMoveEvent(self, event):
        if self._origin_global is not None and event.buttons() & Qt.MouseButton.LeftButton:
            delta = event.globalPosition().toPoint() - self._origin_global
            width = max(MIN_WIDTH, self._origin_size.width() + delta.x())
            height = max(MIN_HEIGHT, self._origin_size.height() + delta.y())
            self._overlay._enable_manual_sizing()
            self._overlay.resize(width, height)
            event.accept()

    def mouseReleaseEvent(self, event):
        self._origin_global = None
        self._origin_size = None
        super().mouseReleaseEvent(event)


class TravelOverlay(QWidget):
    """Compact floating window; npc_panel only needs .catalog/.store."""
    sendRequested = pyqtSignal(str, bool)

    def __init__(self, npc_panel, data_dir: Path, parent=None):
        super().__init__(parent, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.npc_catalog, self.npc_store = npc_panel.catalog, npc_panel.store
        self.quest_store = PersonalPlaces(Path(data_dir) / 'quest-overlay-settings.json')
        self.dungeon_store = PersonalPlaces(Path(data_dir) / 'dungeon-overlay-settings.json')
        self.network = QNetworkAccessManager(self)
        self.quest_catalog: list[dict] = []
        self.quest_detail: dict[int, dict] = {}
        self.quest_relations: dict[str, dict] = {}
        self._quest_names: dict[int, str] = {}
        self._quest_loading = False
        self._relations_loading = False
        self._quest_open = None
        self.dungeon_catalog: list[dict] = []
        self._dungeon_loading = False
        self._icon_cache: dict[int, QPixmap] = {}
        self._icon_pending: dict[int, list] = {}
        self.mode = 'pnj'
        self._drag_anchor = None
        self._resize_edge = None
        self._resize_origin = None
        self._user_resized = False
        self.setMinimumSize(MIN_WIDTH, MIN_HEIGHT)
        self.setMouseTracking(True)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 14, 14, 14)
        card = QFrame(self)
        card.setObjectName('overlayCard')
        card.setStyleSheet(
            '#overlayCard {background:rgba(23,23,37,228);border:1px solid rgba(180,154,255,130);border-radius:14px;} '
            'QLabel {color:#f0f1ec;background:transparent;} '
            'QCheckBox {color:#f0f1ec;background:transparent;} '
            'QLineEdit {background:rgba(40,40,62,220);color:#f0f1ec;border:1px solid rgba(180,154,255,90);border-radius:6px;padding:4px;} '
            'QPushButton {background:rgba(53,51,90,220);color:#f0f1ec;border:none;border-radius:6px;padding:4px 8px;} '
            'QPushButton:hover {background:rgba(69,67,122,235);} '
            'QPushButton:checked {background:#b49aff;color:#14141f;font-weight:bold;} '
            'QPushButton:disabled {color:#6f6f82;} '
            'QListWidget {background:transparent;border:none;} '
            'QListWidget::item {border:none;} '
            'QScrollArea {background:transparent;border:none;} '
            '#questStep {background:rgba(40,40,62,165);border-radius:8px;}')
        outer.addWidget(card)
        root = QVBoxLayout(card)
        root.setContentsMargins(12, 10, 12, 10)
        root.setSpacing(6)

        header = QHBoxLayout()
        self.title = QLabel('Overlay voyage')
        self.title.setStyleSheet('font-weight:bold;font-size:12px;')
        header.addWidget(self.title)
        header.addStretch()
        self.all_accounts = QCheckBox('Tous')
        self.all_accounts.setToolTip('Envoyer la commande à tous les comptes plutôt qu’au principal.')
        header.addWidget(self.all_accounts)
        close = QPushButton()
        close.setIcon(svg_icon('close'))
        close.setIconSize(QSize(13, 13))
        close.setFixedSize(22, 22)
        close.clicked.connect(self.hide)
        header.addWidget(close)
        root.addLayout(header)

        modes = QHBoxLayout()
        self.mode_group = QButtonGroup(self)
        self.mode_group.setExclusive(True)
        self.mode_buttons = {}
        for key in MODES:
            btn = QPushButton(MODE_LABELS[key])
            btn.setCheckable(True)
            btn.clicked.connect(lambda _=False, k=key: self.set_mode(k))
            self.mode_group.addButton(btn)
            modes.addWidget(btn)
            self.mode_buttons[key] = btn
        root.addLayout(modes)

        self.search = QLineEdit()
        self.search.textChanged.connect(self._debounced_refresh)
        self.search.installEventFilter(self)
        root.addWidget(self.search)

        self.favorites_only = QCheckBox('★ Favoris uniquement')
        self.favorites_only.toggled.connect(self.refresh_results)
        root.addWidget(self.favorites_only)

        self.list = QListWidget()
        self.list.setFrameShape(QFrame.Shape.NoFrame)
        root.addWidget(self.list)

        self.detail_scroll = QScrollArea()
        self.detail_scroll.setWidgetResizable(True)
        self.detail_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.detail_scroll.setMaximumHeight(DETAIL_MAX_HEIGHT)
        self.detail_scroll.setVisible(False)
        root.addWidget(self.detail_scroll)

        self.hint = QLabel('')
        self.hint.setStyleSheet('color:#9494ac;font-size:8pt;')
        self.hint.setWordWrap(True)
        root.addWidget(self.hint)

        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(120)
        self._debounce.timeout.connect(self.refresh_results)

        self._grip = _ResizeGrip(self)
        self._grip.raise_()

        self.resize(320, 140)
        self._position_grip()
        self.set_mode('pnj')
        if self.npc_store.warning or self.quest_store.warning or self.dungeon_store.warning:
            self.hint.setText('Réglages existants illisibles conservés en sauvegarde ; valeurs par défaut utilisées.')

    # ---- mode switching -------------------------------------------------
    def set_mode(self, mode: str):
        self.mode = mode
        for key, btn in self.mode_buttons.items():
            btn.setChecked(key == mode)
        self.search.blockSignals(True)
        self.search.clear()
        self.search.setPlaceholderText(PLACEHOLDERS[mode])
        self.search.blockSignals(False)
        self._quest_open = None
        if mode == 'quete':
            self._ensure_quest_catalog()
            self._ensure_quest_relations()
        elif mode == 'donjon':
            self._ensure_dungeon_catalog()
        self.refresh_results()

    def _debounced_refresh(self):
        self._debounce.start()

    # ---- network ----------------------------------------------------------
    def _fetch_json(self, url: str, callback):
        """Thin async GET -> parsed JSON; kept separate so tests can stub it without real HTTP."""
        request = QNetworkRequest(QUrl(url))
        request.setTransferTimeout(15000)
        reply = self.network.get(request)

        def done():
            try:
                if reply.error() != QNetworkReply.NetworkError.NoError:
                    raise ValueError(reply.errorString())
                callback(json.loads(bytes(reply.readAll())), None)
            except (ValueError, TypeError, OSError) as e:
                callback(None, str(e))
            finally:
                reply.deleteLater()
        reply.finished.connect(done)

    def _fetch_icon(self, url: str, callback):
        """Thin async GET -> raw bytes; kept separate so tests can stub it without real HTTP."""
        request = QNetworkRequest(QUrl(url))
        request.setTransferTimeout(10000)
        reply = self.network.get(request)

        def done():
            try:
                data = bytes(reply.readAll()) if reply.error() == QNetworkReply.NetworkError.NoError else b''
            except (OSError, ValueError):
                data = b''
            callback(data)
            reply.deleteLater()
        reply.finished.connect(done)

    def _load_icon(self, icon_id, label_widget):
        """Paint `label_widget` with the cached/fetched item icon; silently does nothing on failure."""
        cached = self._icon_cache.get(icon_id)
        if cached is not None:
            if not cached.isNull():
                label_widget.setPixmap(cached)
            return
        if icon_id in self._icon_pending:
            self._icon_pending[icon_id].append(label_widget)
            return
        self._icon_pending[icon_id] = [label_widget]

        def handle(data: bytes):
            pixmap = QPixmap()
            if data:
                pixmap.loadFromData(data)
            self._icon_cache[icon_id] = pixmap
            for widget in self._icon_pending.pop(icon_id, []):
                try:
                    if not pixmap.isNull():
                        widget.setPixmap(pixmap.scaled(ICON_SIZE, ICON_SIZE,
                            Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
                except RuntimeError:
                    pass  # row rebuilt (search/mode switch) before the fetch completed
        self._fetch_icon(f'{ITEM_ICONS_BASE}/{icon_id}.png', handle)

    def _ensure_quest_catalog(self):
        if self.quest_catalog or self._quest_loading:
            return
        self._quest_loading = True
        self.hint.setText('Chargement du catalogue de quêtes…')

        def handle(data, error):
            self._quest_loading = False
            if error or not isinstance(data, dict) or not isinstance(data.get('quests'), list):
                self.hint.setText('Catalogue de quêtes indisponible : ' + (error or 'format inattendu'))
                return
            self.quest_catalog = data['quests']
            self._quest_names = {q['id']: q.get('name', 'Quête') for q in self.quest_catalog}
            self.hint.setText(f'{len(self.quest_catalog)} quêtes chargées depuis le catalogue externe.')
            if self.mode == 'quete':
                self.refresh_results()
        self._fetch_json(f'{QUESTS_BASE}/catalog.json', handle)

    def _ensure_quest_relations(self):
        """Prérequis / quêtes suivantes (même logique que la fiche quête du catalogue externe,
        voir apps/quetes/quetes.js#relationPanels) : chargé à part de catalog.json, qui ne
        contient pas ces liens — seulement 1 requête par session, mis en cache ensuite."""
        if self.quest_relations or self._relations_loading:
            return
        self._relations_loading = True

        def handle(data, error):
            self._relations_loading = False
            if error or not isinstance(data, dict) or not isinstance(data.get('quests'), dict):
                return  # section "Quêtes suivantes" restera simplement absente des fiches
            self.quest_relations = data['quests']
            if self.mode == 'quete' and self._quest_open is not None:
                self._show_quest_detail(self._quest_open)
        self._fetch_json(f'{QUESTS_BASE}/relations.json', handle)

    def _ensure_dungeon_catalog(self):
        """dungeons.json (nom/niveau) + guide-details.json (position d'entrée réelle, cette
        dernière absente de dungeons.json) : deux requêtes chaînées, fusionnées et filtrées au
        Monde des Douze (DUNGEON_WORLD) pour l'instant, à la demande de l'utilisateur."""
        if self.dungeon_catalog or self._dungeon_loading:
            return
        self._dungeon_loading = True
        self.hint.setText('Chargement des donjons…')

        def handle_details(dungeons, details, error):
            self._dungeon_loading = False
            if error or not isinstance(details, dict) or not isinstance(details.get('dungeons'), dict):
                self.hint.setText('Détails des donjons indisponibles : ' + (error or 'format inattendu'))
                return
            info = details['dungeons']
            catalog = []
            for d in dungeons:
                entry = info.get(str(d.get('id')))
                entrance = entry.get('entrance') if entry else None
                if (not entrance or entrance.get('world') != DUNGEON_WORLD
                        or entrance.get('x') is None or entrance.get('y') is None):
                    continue
                catalog.append({'id': d['id'], 'name': d.get('n', 'Donjon'), 'level': d.get('lvl', '?'),
                                 'x': entrance['x'], 'y': entrance['y'], 'world': entrance['world']})
            self.dungeon_catalog = catalog
            self.hint.setText(f'{len(self.dungeon_catalog)} donjons du Monde des Douze chargés depuis le catalogue externe.')
            if self.mode == 'donjon':
                self.refresh_results()

        def handle_dungeons(data, error):
            if error or not isinstance(data, list):
                self._dungeon_loading = False
                self.hint.setText('Catalogue de donjons indisponible : ' + (error or 'format inattendu'))
                return
            self._fetch_json(f'{DUNGEONS_BASE}/guide-details.json',
                              lambda details, err2: handle_details(data, details, err2))
        self._fetch_json(f'{DUNGEONS_BASE}/dungeons.json', handle_dungeons)

    def _dungeon_travel_command(self, d: dict) -> str:
        place = Place(key=f"dungeon-{d['id']}", name=d['name'], names={'fr': d['name']},
                       x=d['x'], y=d['y'], world=d['world'])
        return self.npc_catalog.command(place, 'Trajet', self.npc_store.data, 'fr')

    def _select_quest(self, quest_id):
        self._quest_open = quest_id
        self.quest_store.record_usage(str(quest_id))
        if quest_id in self.quest_detail:
            self._show_quest_detail(quest_id)
            return
        self.hint.setText('Chargement de la quête…')

        def handle(data, error):
            if error or not isinstance(data, dict):
                self.hint.setText('Détail de quête indisponible : ' + (error or 'format inattendu'))
                return
            self.quest_detail[quest_id] = data
            if self._quest_open == quest_id:
                self._show_quest_detail(quest_id)
        self._fetch_json(f'{QUESTS_BASE}/quests/{quest_id}.json', handle)

    # ---- listing ------------------------------------------------------
    def refresh_results(self):
        if self.mode != 'quete' or self._quest_open is None:
            self._set_detail_mode(False)
            self.list.clear()
        if self.mode == 'pnj':
            self._refresh_pnj()
        elif self.mode == 'donjon':
            self._refresh_donjon()
        elif self._quest_open is not None:
            self._show_quest_detail(self._quest_open)
            return
        else:
            self._refresh_quest_list()
        self._fit_list()

    def _set_detail_mode(self, on: bool):
        self.list.setVisible(not on)
        self.detail_scroll.setVisible(on)

    def _refresh_pnj(self):
        results = self.npc_catalog.search(self.search.text(), '', self.npc_store.data, 'fr')
        favorites = self.npc_store.profile['favorites']
        searching = bool(self.search.text().strip())
        if self.favorites_only.isChecked() and not searching:
            results = [p for p in results if p.key in favorites]
        if not searching:
            results = sorted(results, key=lambda p: self.npc_store.sort_key(p.key, p.names.get('fr', p.name)))
        results = results[:RESULT_LIMIT]
        for p in results:
            command = self.npc_catalog.command(p, 'Trajet', self.npc_store.data, 'fr')
            label = f"{p.names.get('fr', p.name)} {p.position}"
            self._add_row(label, p.key in favorites,
                          lambda _=False, k=p.key: self._toggle_favorite(self.npc_store, k),
                          lambda _=False, c=command, k=p.key: self._dispatch(c, self.npc_store, k))
        if not results:
            self._add_empty_row('Aucun favori dans ce mode.' if self.favorites_only.isChecked() and not searching else 'Aucun PNJ trouvé.')

    def _refresh_donjon(self):
        if self._dungeon_loading:
            self._add_empty_row('Chargement en cours…')
            return
        if not self.dungeon_catalog:
            self._add_empty_row('Catalogue de donjons indisponible.')
            return
        words = normalize(self.search.text()).split()
        rows = [d for d in self.dungeon_catalog if not words or all(w in normalize(d['name']) for w in words)]
        favorites = self.dungeon_store.profile['favorites']
        if self.favorites_only.isChecked() and not words:
            rows = [d for d in rows if str(d['id']) in favorites]
        if words:
            rows.sort(key=lambda d: normalize(d['name']))
        else:
            rows.sort(key=lambda d: self.dungeon_store.sort_key(str(d['id']), d['name']))
        for d in rows[:RESULT_LIMIT]:
            key = str(d['id'])
            label = f"{d['name']} (niv. {d['level']})"
            command = self._dungeon_travel_command(d)
            self._add_row(label, key in favorites,
                          lambda _=False, k=key: self._toggle_favorite(self.dungeon_store, k),
                          lambda _=False, c=command, k=key: self._dispatch(c, self.dungeon_store, k))
        if not rows:
            self._add_empty_row('Aucun favori dans ce mode.' if self.favorites_only.isChecked() and not words else 'Aucun donjon trouvé.')

    def _refresh_quest_list(self):
        if self._quest_loading:
            self._add_empty_row('Chargement en cours…')
            return
        if not self.quest_catalog:
            self._add_empty_row('Catalogue de quêtes indisponible.')
            return
        words = normalize(self.search.text()).split()
        rows = [q for q in self.quest_catalog if not words or all(w in normalize(q.get('name', '')) for w in words)]
        favorites = self.quest_store.profile['favorites']
        if self.favorites_only.isChecked() and not words:
            rows = [q for q in rows if str(q['id']) in favorites]
        if words:
            rows.sort(key=lambda q: normalize(q.get('name', '')))
        else:
            rows.sort(key=lambda q: self.quest_store.sort_key(str(q['id']), q.get('name', '')))
        for q in rows[:RESULT_LIMIT]:
            key = str(q['id'])
            label = f"{q['name']} (niv. {q.get('levelMin', '?')})"
            self._add_row(label, key in favorites,
                          lambda _=False, k=key: self._toggle_favorite(self.quest_store, k),
                          lambda _=False, qid=q['id']: self._select_quest(qid))
        if not rows:
            self._add_empty_row('Aucun favori dans ce mode.' if self.favorites_only.isChecked() and not words else 'Aucune quête trouvée.')

    def _show_quest_detail(self, quest_id):
        detail = self.quest_detail.get(quest_id)
        self._set_detail_mode(True)
        container = QWidget()
        column = QVBoxLayout(container)
        column.setContentsMargins(2, 2, 6, 2)
        column.setSpacing(8)

        head_row = QHBoxLayout()
        back = QPushButton(f"◀ {detail.get('name', 'Quête') if detail else 'Quête'}")
        back.setFlat(True)
        back.setStyleSheet('text-align:left;font-weight:bold;background:transparent;border:none;padding:2px;')
        back.clicked.connect(self._back_to_quest_list)
        head_row.addWidget(back, 1)
        catalog_button = QPushButton(); catalog_button.setIcon(svg_icon('compass')); catalog_button.setIconSize(QSize(14, 14))
        catalog_button.setFixedSize(26, 26); catalog_button.setToolTip('Voir la quête sur le catalogue')
        catalog_button.clicked.connect(lambda _=False, qid=quest_id: QDesktopServices.openUrl(
            QUrl(catalogue_url(f'/apps/quetes/index.html?quest={qid}'))))
        head_row.addWidget(catalog_button)
        column.addLayout(head_row)

        if not detail:
            loading = QLabel('Chargement de la quête…')
            loading.setStyleSheet('color:#9494ac;')
            column.addWidget(loading)
        else:
            steps = detail.get('steps', [])
            if not steps:
                empty = QLabel('Étapes non documentées pour cette quête.')
                empty.setWordWrap(True)
                column.addWidget(empty)
            for index, step in enumerate(steps):
                column.addWidget(self._build_step_widget(index, step))
            following = self._build_following_widget(quest_id)
            if following:
                column.addWidget(following)
        column.addStretch(1)
        self.detail_scroll.setWidget(container)
        self._fit_detail()

    def _build_following_widget(self, quest_id) -> QWidget | None:
        """"Quêtes suivantes" : quêtes dont cette quête est un prérequis (relations.json
        `next`), même logique/étiquettes que la fiche quête du catalogue. Absent tant
        que relations.json n'est pas chargé, ou si cette quête n'en débloque aucune."""
        node = self.quest_relations.get(str(quest_id))
        following = node.get('next') if node else None
        if not following:
            return None
        box = QFrame()
        box.setObjectName('questStep')
        lay = QVBoxLayout(box)
        lay.setContentsMargins(8, 6, 8, 6)
        lay.setSpacing(4)
        header = QLabel('Quêtes suivantes')
        header.setStyleSheet('font-weight:bold;')
        lay.addWidget(header)
        for entry in following:
            tag = ('Alternative' if entry.get('role') == 'alternative'
                   else 'Via un succès' if entry.get('origin') == 'success'
                   else 'Étape du guide' if entry.get('role') == 'step' else '')
            name = self._quest_names.get(entry['id'], f"Quête #{entry['id']}")
            label = f"{name}  ·  {tag}" if tag else name
            btn = QPushButton(label)
            btn.setFlat(True)
            btn.setStyleSheet('text-align:left;background:transparent;border:none;padding:2px;color:#cbb8ff;')
            btn.clicked.connect(lambda _=False, qid=entry['id']: self._select_quest(qid))
            lay.addWidget(btn)
        return box

    def _build_step_widget(self, index: int, step: dict) -> QWidget:
        box = QFrame()
        box.setObjectName('questStep')
        lay = QVBoxLayout(box)
        lay.setContentsMargins(8, 6, 8, 6)
        lay.setSpacing(4)

        header = QLabel(f"Étape {index + 1} · {step.get('name', 'Étape')}")
        header.setStyleSheet('font-weight:bold;')
        header.setWordWrap(True)
        lay.addWidget(header)

        description = step.get('description')
        if description:
            desc = QLabel(description)
            desc.setWordWrap(True)
            desc.setStyleSheet('color:#c7c7d9;')
            lay.addWidget(desc)

        for objective in step.get('objectives', []):
            lay.addLayout(self._build_objective_row(objective))

        items = [item for reward in step.get('rewards', []) for item in reward.get('items', [])]
        if items:
            text = 'Récompenses : ' + ', '.join(
                f"{item.get('quantity', '?')} × {item.get('name', '?')}" for item in items)
            rewards = QLabel(text)
            rewards.setWordWrap(True)
            rewards.setStyleSheet('color:#cbb8ff;font-size:8pt;')
            lay.addWidget(rewards)
        return box

    def _build_objective_row(self, objective: dict) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(6)
        icon_id = objective.get('itemIcon')
        if icon_id is not None:
            icon = QLabel()
            icon.setFixedSize(ICON_SIZE, ICON_SIZE)
            row.addWidget(icon)
            self._load_icon(icon_id, icon)
        text = QLabel(objective.get('text') or 'Objectif')
        text.setWordWrap(True)
        row.addWidget(text, 1)
        loc = objective.get('location') or {}
        if loc.get('x') is not None and loc.get('y') is not None:
            command = self._quest_travel_command(loc)
            button = QPushButton(f" {loc['x']}, {loc['y']}")
            button.setIcon(svg_icon('map-pin'))
            button.setIconSize(QSize(13, 13))
            button.setFixedHeight(22)
            button.clicked.connect(lambda _=False, c=command: self._dispatch(c))
            row.addWidget(button)
        return row

    def _back_to_quest_list(self):
        self._quest_open = None
        self.refresh_results()

    def _quest_travel_command(self, loc: dict) -> str:
        place = Place(key='quest-pos', name='', names={}, x=int(loc['x']), y=int(loc['y']), world=int(loc.get('world') or 1))
        return self.npc_catalog.command(place, 'Trajet', self.npc_store.data, 'fr')

    # ---- favorites ------------------------------------------------------
    def _toggle_favorite(self, store: PersonalPlaces, key: str):
        try:
            store.toggle_favorite(key)
        except ValueError as e:
            self.hint.setText(str(e))
        self.refresh_results()

    # ---- rows & dispatch ------------------------------------------------
    def _add_row(self, label: str, favorited: bool, on_toggle, on_activate, show_star=True, icon_id=None):
        item = QListWidgetItem(self.list)
        item.setSizeHint(QSize(10, ROW_HEIGHT))
        row = QWidget()
        layout = QHBoxLayout(row)
        layout.setContentsMargins(4, 0, 4, 0)
        layout.setSpacing(6)
        if show_star:
            star = QPushButton()
            star.setIcon(svg_icon('star-filled', ACCENT) if favorited else svg_icon('star-outline'))
            star.setIconSize(QSize(14, 14))
            star.setFlat(True)
            star.setFixedSize(22, 22)
            star.clicked.connect(on_toggle)
            layout.addWidget(star)
        if icon_id is not None:
            icon = QLabel()
            icon.setFixedSize(ICON_SIZE, ICON_SIZE)
            layout.addWidget(icon)
            self._load_icon(icon_id, icon)
        text = QPushButton(label)
        text.setFlat(True)
        text.setStyleSheet('text-align:left;background:transparent;border:none;padding:2px;')
        text.clicked.connect(on_activate)
        layout.addWidget(text, 1)
        self.list.setItemWidget(item, row)

    def _add_empty_row(self, text: str):
        item = QListWidgetItem(text)
        item.setFlags(Qt.ItemFlag.NoItemFlags)
        self.list.addItem(item)

    def _dispatch(self, command: str, store: PersonalPlaces | None = None, key: str | None = None):
        if not command or not is_travel_command(command):
            self.hint.setText('Position inconnue pour cet élément.')
            return
        self.sendRequested.emit(command, self.all_accounts.isChecked())
        if store is not None and key is not None:
            store.record_usage(key)
        self.hint.setText('Envoyé : ' + command)

    # ---- sizing & window behaviour ---------------------------------------
    def _fit_list(self):
        if self._user_resized:
            return  # manual size wins; the list already fills the window (see _enable_manual_sizing)
        rows = self.list.count()
        visible = max(1, min(rows, MAX_VISIBLE_ROWS))
        self.list.setFixedHeight(visible * ROW_HEIGHT + 4)
        QTimer.singleShot(0, self.adjustSize)

    def _fit_detail(self):
        if self._user_resized:
            return
        # Bounded, not fixed: adjustSize() shrinks to the real content height below
        # DETAIL_MAX_HEIGHT, and the QScrollArea itself takes over (scrollbar) beyond it -
        # "adapte la taille" without letting one huge quest blow up the floating window.
        QTimer.singleShot(0, self.adjustSize)

    def _enable_manual_sizing(self):
        """Called once the user actually drags an edge/corner: stop adjustSize() from
        fighting the chosen size, and let the list/detail area fill whatever room is left
        instead of forcing their own fixed/bounded height."""
        if self._user_resized:
            return
        self._user_resized = True
        self.list.setMinimumHeight(0)
        self.list.setMaximumHeight(16777215)
        self.detail_scroll.setMaximumHeight(16777215)

    def _resize_edge_at(self, pos):
        """pos: QPoint local to this widget. Only the bottom/right edges are draggable -
        matches the look (a floating card, not a bordered window) while staying discoverable
        via the cursor change on hover."""
        right = pos.x() >= self.width() - RESIZE_MARGIN
        bottom = pos.y() >= self.height() - RESIZE_MARGIN
        if right and bottom:
            return 'br'
        if right:
            return 'r'
        if bottom:
            return 'b'
        return None

    _EDGE_CURSORS = {
        'br': Qt.CursorShape.SizeFDiagCursor,
        'r': Qt.CursorShape.SizeHorCursor,
        'b': Qt.CursorShape.SizeVerCursor,
    }

    def eventFilter(self, obj, event):
        if obj is self.search and event.type() == event.Type.KeyPress and event.key() == Qt.Key.Key_Escape:
            self.search.clear()
            return True
        return super().eventFilter(obj, event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            edge = self._resize_edge_at(event.position().toPoint())
            if edge:
                self._resize_edge = edge
                self._resize_origin = (event.globalPosition().toPoint(), self.size())
            else:
                self._drag_anchor = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self._resize_edge and event.buttons() & Qt.MouseButton.LeftButton:
            origin_pos, origin_size = self._resize_origin
            delta = event.globalPosition().toPoint() - origin_pos
            width = origin_size.width() + (delta.x() if self._resize_edge in ('r', 'br') else 0)
            height = origin_size.height() + (delta.y() if self._resize_edge in ('b', 'br') else 0)
            self._enable_manual_sizing()
            self.resize(max(MIN_WIDTH, width), max(MIN_HEIGHT, height))
        elif self._drag_anchor is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_anchor)
        else:
            edge = self._resize_edge_at(event.position().toPoint())
            self.setCursor(self._EDGE_CURSORS.get(edge, Qt.CursorShape.ArrowCursor))
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_anchor = None
        self._resize_edge = None
        self._resize_origin = None
        super().mouseReleaseEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._position_grip()

    def _position_grip(self):
        if not hasattr(self, '_grip'):
            return
        self._grip.move(self.width() - GRIP_SIZE - GRIP_INSET, self.height() - GRIP_SIZE - GRIP_INSET)
        self._grip.raise_()
