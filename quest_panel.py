from catalogue_source import catalogue_url
"""Dedicated quest browser, main-tab counterpart to the overlay's Quête mode: search, pick a
quest, read its step-by-step guide (fetched live from catalogue externe) and dispatch any located
objective. Also surfaces "Quêtes suivantes" (relations.json), same logic as the catalogue externe site."""
import json
import os
from PyQt6.QtCore import Qt, QEvent, QSize, QUrl, pyqtSignal
from PyQt6.QtGui import QDesktopServices, QPixmap
from PyQt6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QFrame, QTreeWidget, QTreeWidgetItem, QHeaderView, QCheckBox, QScrollArea)
from npc_catalog import Place, PersonalPlaces, normalize
from icons import svg_icon, ACCENT
from overlay_panel import QUESTS_BASE, ITEM_ICONS_BASE


class QuestPanel(QWidget):
    copyRequested = pyqtSignal(str)
    sendRequested = pyqtSignal(str, bool)

    def __init__(self, npc_catalog, data_dir, parent=None):
        super().__init__(parent)
        self.npc_catalog = npc_catalog
        self.store = PersonalPlaces(data_dir / 'quest-settings.json')
        self.network = QNetworkAccessManager(self)
        self.catalog: list[dict] = []
        self.relations: dict[str, dict] = {}
        self.detail_cache: dict[int, dict] = {}
        self._names: dict[int, str] = {}
        self.results: list[dict] = []
        self._loading = False
        self._relations_loading = False
        self._open = None
        self._icon_cache: dict[int, QPixmap] = {}
        self._icon_pending: dict[int, list] = {}
        layout = QVBoxLayout(self); layout.setContentsMargins(14, 14, 14, 14); layout.setSpacing(12)
        title = QLabel('Quêtes'); title.setObjectName('title'); layout.addWidget(title)

        search_card = QFrame(); search_card.setObjectName('card')
        search_lay = QVBoxLayout(search_card); search_lay.setContentsMargins(12, 10, 12, 10); search_lay.setSpacing(8)
        self.search = QLineEdit(); self.search.setPlaceholderText('Rechercher une quête…')
        self.search.textChanged.connect(self.refresh_results); self.search.installEventFilter(self)
        search_lay.addWidget(self.search)
        filters = QHBoxLayout()
        self.only_favorites = QCheckBox('Favoris uniquement'); self.only_favorites.toggled.connect(self.refresh_results)
        self.all_accounts = QCheckBox('Envoyer à tous les comptes')
        filters.addWidget(self.only_favorites); filters.addWidget(self.all_accounts); filters.addStretch()
        search_lay.addLayout(filters)
        self.count = QLabel(); search_lay.addWidget(self.count)
        self.table = QTreeWidget(); self.table.setHeaderLabels(['', 'Quête', 'Niveau'])
        self.table.headerItem().setIcon(0, svg_icon('star-outline'))
        self.table.setRootIsDecorated(False); self.table.setAlternatingRowColors(True)
        self.table.setStyleSheet('QTreeWidget {background:#171725;alternate-background-color:#222235;color:#f0f1ec;'
                                 'border:none;} QTreeWidget::item {padding:5px;} '
                                 'QTreeWidget::item:selected {background:#b49aff;color:#14141f;}')
        self.table.header().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.setColumnWidth(0, 35); self.table.setColumnWidth(2, 60)
        self.table.itemClicked.connect(self.item_clicked)
        search_lay.addWidget(self.table, 1)
        self.search_card = search_card
        layout.addWidget(search_card, 1)

        # Carte détail : masquée tant qu'aucune quête n'est ouverte, puis prend toute la
        # place laissée par search_card (masquée à ce moment-là) - un vrai guide pas-à-pas
        # mérite l'espace complet de l'onglet, pas une zone de 420px comme dans l'overlay
        # compact.
        detail_card = QFrame(); detail_card.setObjectName('card'); detail_card.setVisible(False)
        detail_lay = QVBoxLayout(detail_card); detail_lay.setContentsMargins(12, 10, 12, 10); detail_lay.setSpacing(8)
        self.back_button = QPushButton('◀ Revenir à la liste')
        self.back_button.clicked.connect(self.close_detail); detail_lay.addWidget(self.back_button)
        self.detail_scroll = QScrollArea(); self.detail_scroll.setWidgetResizable(True)
        self.detail_scroll.setFrameShape(QFrame.Shape.NoFrame)
        detail_lay.addWidget(self.detail_scroll, 1)
        self.detail_card = detail_card
        layout.addWidget(detail_card, 1)

        self.notice = QLabel('Ouvre cet onglet pour charger les quêtes.')
        self.notice.setObjectName('hint'); self.notice.setWordWrap(True); layout.addWidget(self.notice)
        if self.store.warning: self.notify('Réglages Quêtes illisibles : fichier conservé, valeurs par défaut chargées.')

    def notify(self, text): self.notice.setText(text)

    def showEvent(self, event):
        # Chargement différé au premier affichage, voir DungeonPanel.showEvent pour la raison.
        super().showEvent(event)
        if os.getenv('DOFUSMULTI_OFFLINE') != '1':
            self._ensure_catalog(); self._ensure_relations()

    # ---- réseau -------------------------------------------------------
    def _fetch_json(self, url: str, callback):
        request = QNetworkRequest(QUrl(url)); request.setTransferTimeout(15000)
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
        request = QNetworkRequest(QUrl(url)); request.setTransferTimeout(10000)
        reply = self.network.get(request)

        def done():
            try:
                data = bytes(reply.readAll()) if reply.error() == QNetworkReply.NetworkError.NoError else b''
            except (OSError, ValueError):
                data = b''
            callback(data); reply.deleteLater()
        reply.finished.connect(done)

    def _load_icon(self, icon_id, label_widget):
        cached = self._icon_cache.get(icon_id)
        if cached is not None:
            if not cached.isNull(): label_widget.setPixmap(cached)
            return
        if icon_id in self._icon_pending:
            self._icon_pending[icon_id].append(label_widget); return
        self._icon_pending[icon_id] = [label_widget]

        def handle(data: bytes):
            pixmap = QPixmap()
            if data: pixmap.loadFromData(data)
            self._icon_cache[icon_id] = pixmap
            for widget in self._icon_pending.pop(icon_id, []):
                try:
                    if not pixmap.isNull():
                        widget.setPixmap(pixmap.scaled(22, 22, Qt.AspectRatioMode.KeepAspectRatio,
                            Qt.TransformationMode.SmoothTransformation))
                except RuntimeError:
                    pass
        self._fetch_icon(f'{ITEM_ICONS_BASE}/{icon_id}.png', handle)

    def _ensure_catalog(self):
        if self.catalog or self._loading: return
        self._loading = True

        def handle(data, error):
            self._loading = False
            if error or not isinstance(data, dict) or not isinstance(data.get('quests'), list):
                self.notify('Catalogue de quêtes catalogue externe indisponible : ' + (error or 'format inattendu')); return
            self.catalog = data['quests']
            self._names = {q['id']: q.get('name', 'Quête') for q in self.catalog}
            self.notify(f'{len(self.catalog)} quêtes chargées depuis catalogue externe.')
            self.refresh_results()
        self._fetch_json(f'{QUESTS_BASE}/catalog.json', handle)

    def _ensure_relations(self):
        if self.relations or self._relations_loading: return
        self._relations_loading = True

        def handle(data, error):
            self._relations_loading = False
            if error or not isinstance(data, dict) or not isinstance(data.get('quests'), dict): return
            self.relations = data['quests']
            if self._open is not None: self.show_detail(self._open)
        self._fetch_json(f'{QUESTS_BASE}/relations.json', handle)

    # ---- liste ----------------------------------------------------------
    def refresh_results(self):
        if not hasattr(self, 'table') or self._open is not None: return
        words = normalize(self.search.text()).split()
        favorites = self.store.profile['favorites']
        rows = [q for q in self.catalog if not words or all(w in normalize(q.get('name', '')) for w in words)]
        if self.only_favorites.isChecked() and not words:
            rows = [q for q in rows if str(q['id']) in favorites]
        rows.sort(key=lambda q: normalize(q.get('name', '')) if words else self.store.sort_key(str(q['id']), q.get('name', '')))
        self.results = rows
        self.table.blockSignals(True); self.table.clear()
        for q in rows:
            key = str(q['id'])
            item = QTreeWidgetItem(['', q['name'], str(q.get('levelMin', '?'))])
            item.setIcon(0, svg_icon('star-filled', ACCENT) if key in favorites else svg_icon('star-outline'))
            item.setData(0, Qt.ItemDataRole.UserRole, q['id'])
            self.table.addTopLevelItem(item)
        self.table.blockSignals(False)
        if self.catalog: self.count.setText(f'{len(rows)} / {len(self.catalog)} quêtes')

    def item_clicked(self, item, column):
        quest_id = item.data(0, Qt.ItemDataRole.UserRole)
        if column == 0:
            try: self.store.toggle_favorite(str(quest_id))
            except ValueError as e: self.notify(str(e))
            self.refresh_results(); return
        self.open_quest(quest_id)

    # ---- détail -----------------------------------------------------------
    def open_quest(self, quest_id):
        self._open = quest_id
        self.store.record_usage(str(quest_id))
        self.search_card.setVisible(False); self.detail_card.setVisible(True)
        if quest_id in self.detail_cache:
            self.show_detail(quest_id); return
        self.notify('Chargement de la quête…')

        def handle(data, error):
            if error or not isinstance(data, dict):
                self.notify('Détail de quête indisponible : ' + (error or 'format inattendu')); return
            self.detail_cache[quest_id] = data
            if self._open == quest_id: self.show_detail(quest_id)
        self._fetch_json(f'{QUESTS_BASE}/quests/{quest_id}.json', handle)

    def close_detail(self):
        self._open = None
        self.search_card.setVisible(True); self.detail_card.setVisible(False)
        self.refresh_results()

    def show_detail(self, quest_id):
        detail = self.detail_cache.get(quest_id)
        container = QWidget(); column = QVBoxLayout(container)
        column.setContentsMargins(2, 2, 6, 2); column.setSpacing(8)
        head_row = QHBoxLayout()
        header = QLabel(detail.get('name', 'Quête') if detail else 'Quête')
        header.setObjectName('title'); header.setWordWrap(True); head_row.addWidget(header, 1)
        catalog_button = QPushButton('Voir sur catalogue externe'); catalog_button.setIcon(svg_icon('compass')); catalog_button.setIconSize(QSize(14, 14))
        catalog_button.clicked.connect(lambda _=False, qid=quest_id: QDesktopServices.openUrl(
            QUrl(catalogue_url(f'/apps/quetes/index.html?quest={qid}'))))
        head_row.addWidget(catalog_button)
        column.addLayout(head_row)
        if not detail:
            loading = QLabel('Chargement de la quête…'); loading.setObjectName('hint'); column.addWidget(loading)
        else:
            steps = detail.get('steps', [])
            if not steps:
                empty = QLabel('Étapes non documentées pour cette quête.'); empty.setWordWrap(True); column.addWidget(empty)
            for index, step in enumerate(steps):
                column.addWidget(self._build_step_widget(index, step))
            following = self._build_following_widget(quest_id)
            if following: column.addWidget(following)
        column.addStretch(1)
        self.detail_scroll.setWidget(container)

    def _build_step_widget(self, index: int, step: dict) -> QWidget:
        box = QFrame(); box.setObjectName('card')
        lay = QVBoxLayout(box); lay.setContentsMargins(10, 8, 10, 8); lay.setSpacing(4)
        head = QLabel(f"Étape {index + 1} · {step.get('name', 'Étape')}")
        head.setStyleSheet('font-weight:bold;'); head.setWordWrap(True); lay.addWidget(head)
        description = step.get('description')
        if description:
            desc = QLabel(description); desc.setWordWrap(True); desc.setObjectName('hint'); lay.addWidget(desc)
        for objective in step.get('objectives', []):
            lay.addLayout(self._build_objective_row(objective))
        items = [item for reward in step.get('rewards', []) for item in reward.get('items', [])]
        if items:
            text = 'Récompenses : ' + ', '.join(f"{item.get('quantity', '?')} × {item.get('name', '?')}" for item in items)
            rewards = QLabel(text); rewards.setWordWrap(True); rewards.setStyleSheet('color:#cbb8ff;font-size:8pt;')
            lay.addWidget(rewards)
        return box

    def _build_objective_row(self, objective: dict) -> QHBoxLayout:
        row = QHBoxLayout(); row.setSpacing(6)
        icon_id = objective.get('itemIcon')
        if icon_id is not None:
            icon = QLabel(); icon.setFixedSize(22, 22); row.addWidget(icon); self._load_icon(icon_id, icon)
        text = QLabel(objective.get('text') or 'Objectif'); text.setWordWrap(True); row.addWidget(text, 1)
        loc = objective.get('location') or {}
        if loc.get('x') is not None and loc.get('y') is not None:
            place = Place(key='quest-pos', name='', names={}, x=int(loc['x']), y=int(loc['y']), world=int(loc.get('world') or 1))
            command = self.npc_catalog.command(place, 'Trajet', {}, 'fr')
            button = QPushButton(f" {loc['x']}, {loc['y']}")
            button.setIcon(svg_icon('map-pin')); button.setIconSize(QSize(13, 13)); button.setFixedHeight(24)
            button.clicked.connect(lambda _=False, c=command: self._dispatch(c))
            row.addWidget(button)
        return row

    def _build_following_widget(self, quest_id):
        node = self.relations.get(str(quest_id))
        following = node.get('next') if node else None
        if not following: return None
        box = QFrame(); box.setObjectName('card')
        lay = QVBoxLayout(box); lay.setContentsMargins(10, 8, 10, 8); lay.setSpacing(4)
        head = QLabel('Quêtes suivantes'); head.setStyleSheet('font-weight:bold;'); lay.addWidget(head)
        for entry in following:
            tag = ('Alternative' if entry.get('role') == 'alternative'
                   else 'Via un succès' if entry.get('origin') == 'success'
                   else 'Étape du guide' if entry.get('role') == 'step' else '')
            name = self._names.get(entry['id'], f"Quête #{entry['id']}")
            label = f"{name}  ·  {tag}" if tag else name
            btn = QPushButton(label); btn.setFlat(True)
            btn.setStyleSheet('text-align:left;background:transparent;border:none;padding:2px;color:#cbb8ff;')
            btn.clicked.connect(lambda _=False, qid=entry['id']: self.open_quest(qid))
            lay.addWidget(btn)
        return box

    def _dispatch(self, command):
        if command: self.sendRequested.emit(command, self.all_accounts.isChecked())

    def eventFilter(self, obj, event):
        if obj is self.search and event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape:
            self.search.clear(); return True
        return super().eventFilter(obj, event)
