"""Dedicated dungeon directory, main-tab counterpart to the overlay's Donjon mode. Fetches
catalogue externe's published dungeon data live (same source/merge as overlay_panel._ensure_dungeon_catalog)
and dispatches through the same /travel pipeline as PNJ."""
import json
import os
from PyQt6.QtCore import Qt, QEvent, QUrl, pyqtSignal
from PyQt6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QFrame, QTreeWidget, QTreeWidgetItem, QHeaderView, QCheckBox)
from npc_catalog import Place, PersonalPlaces, normalize
from icons import svg_icon, ACCENT
from overlay_panel import DUNGEONS_BASE, DUNGEON_WORLD


class DungeonPanel(QWidget):
    copyRequested = pyqtSignal(str)
    sendRequested = pyqtSignal(str, bool)

    def __init__(self, npc_catalog, data_dir, parent=None):
        super().__init__(parent)
        self.npc_catalog = npc_catalog
        self.store = PersonalPlaces(data_dir / 'dungeon-settings.json')
        self.network = QNetworkAccessManager(self)
        self.catalog: list[dict] = []
        self.results: list[dict] = []
        self.selected = None
        self._loading = False
        layout = QVBoxLayout(self); layout.setContentsMargins(14, 14, 14, 14); layout.setSpacing(12)
        title = QLabel('Donjons'); title.setObjectName('title'); layout.addWidget(title)

        search_card = QFrame(); search_card.setObjectName('card')
        search_lay = QVBoxLayout(search_card); search_lay.setContentsMargins(12, 10, 12, 10); search_lay.setSpacing(8)
        self.search = QLineEdit(); self.search.setPlaceholderText('Rechercher un donjon…')
        self.search.textChanged.connect(self.refresh_results); self.search.returnPressed.connect(self.copy_selected)
        self.search.installEventFilter(self); search_lay.addWidget(self.search)
        filters = QHBoxLayout()
        self.only_favorites = QCheckBox('Favoris uniquement'); self.only_favorites.toggled.connect(self.refresh_results)
        filters.addWidget(self.only_favorites); filters.addStretch(); search_lay.addLayout(filters)
        self.count = QLabel(); search_lay.addWidget(self.count)
        self.table = QTreeWidget(); self.table.setHeaderLabels(['', 'Donjon', 'Niveau'])
        self.table.headerItem().setIcon(0, svg_icon('star-outline'))
        self.table.setRootIsDecorated(False); self.table.setAlternatingRowColors(True)
        self.table.setStyleSheet('QTreeWidget {background:#171725;alternate-background-color:#222235;color:#f0f1ec;'
                                 'border:none;} QTreeWidget::item {padding:5px;} '
                                 'QTreeWidget::item:selected {background:#b49aff;color:#14141f;}')
        self.table.header().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.setColumnWidth(0, 35); self.table.setColumnWidth(2, 70)
        self.table.currentItemChanged.connect(self.selection_changed)
        self.table.itemClicked.connect(self.item_clicked); self.table.itemDoubleClicked.connect(lambda *_: self.copy_selected())
        search_lay.addWidget(self.table, 1)
        layout.addWidget(search_card, 1)

        detail_card = QFrame(); detail_card.setObjectName('card')
        detail_lay = QVBoxLayout(detail_card); detail_lay.setContentsMargins(12, 10, 12, 10); detail_lay.setSpacing(8)
        self.command = QLineEdit(); self.command.setReadOnly(True); detail_lay.addWidget(self.command)
        actions = QHBoxLayout(); actions.setSpacing(8)
        self.copy_button = QPushButton('Copier'); self.copy_button.clicked.connect(self.copy_selected); actions.addWidget(self.copy_button)
        self.send_button = QPushButton('Compte principal'); self.send_button.setObjectName('primary')
        self.send_button.clicked.connect(lambda: self.send_selected(False)); actions.addWidget(self.send_button)
        self.send_all_button = QPushButton('Tous les comptes'); self.send_all_button.clicked.connect(lambda: self.send_selected(True)); actions.addWidget(self.send_all_button)
        detail_lay.addLayout(actions)
        layout.addWidget(detail_card)

        self.notice = QLabel('Ouvre cet onglet pour charger les donjons.')
        self.notice.setObjectName('hint'); self.notice.setWordWrap(True); layout.addWidget(self.notice)
        if self.store.warning: self.notify('Réglages Donjons illisibles : fichier conservé, valeurs par défaut chargées.')

    def notify(self, text): self.notice.setText(text)

    def showEvent(self, event):
        # Chargement différé au premier affichage : pas de fetch réseau tant que l'onglet
        # n'a jamais été ouvert (évite un appel HTTP à chaque lancement de l'app, et les
        # callbacks réseau en vol pendant les tests qui construisent la fenêtre sans l'afficher).
        super().showEvent(event)
        if os.getenv('DOFUSMULTI_OFFLINE') != '1':
            self._ensure_catalog()

    # ---- chargement -------------------------------------------------------
    def _fetch_json(self, url: str, callback):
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

    def _ensure_catalog(self):
        if self.catalog or self._loading: return
        self._loading = True

        def handle_details(dungeons, details, error):
            self._loading = False
            if error or not isinstance(details, dict) or not isinstance(details.get('dungeons'), dict):
                self.notify('Détails des donjons catalogue externe indisponibles : ' + (error or 'format inattendu')); return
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
            self.catalog = catalog
            self.notify(f'{len(self.catalog)} donjons du Monde des Douze chargés depuis catalogue externe.')
            self.refresh_results()

        def handle_dungeons(data, error):
            if error or not isinstance(data, list):
                self._loading = False
                self.notify('Catalogue de donjons catalogue externe indisponible : ' + (error or 'format inattendu')); return
            self._fetch_json(f'{DUNGEONS_BASE}/guide-details.json',
                              lambda details, err2: handle_details(data, details, err2))
        self._fetch_json(f'{DUNGEONS_BASE}/dungeons.json', handle_dungeons)

    # ---- liste --------------------------------------------------------
    def refresh_results(self):
        if not hasattr(self, 'table'): return
        previous = self.selected
        self.table.blockSignals(True); self.table.clear()
        words = normalize(self.search.text()).split()
        favorites = self.store.profile['favorites']
        rows = [d for d in self.catalog if not words or all(w in normalize(d['name']) for w in words)]
        if self.only_favorites.isChecked() and not words:
            rows = [d for d in rows if str(d['id']) in favorites]
        rows.sort(key=lambda d: normalize(d['name']) if words else self.store.sort_key(str(d['id']), d['name']))
        self.results = rows
        for d in rows:
            key = str(d['id'])
            item = QTreeWidgetItem(['', d['name'], str(d['level'])])
            item.setIcon(0, svg_icon('star-filled', ACCENT) if key in favorites else svg_icon('star-outline'))
            item.setData(0, Qt.ItemDataRole.UserRole, key)
            self.table.addTopLevelItem(item)
        self.table.blockSignals(False)
        if self.catalog: self.count.setText(f'{len(rows)} / {len(self.catalog)} donjons')
        index = next((i for i, d in enumerate(rows) if str(d['id']) == previous), 0)
        if rows: self.table.setCurrentItem(self.table.topLevelItem(index))
        self.selection_changed(self.table.currentItem())

    def selection_changed(self, item, *_):
        self.selected = item.data(0, Qt.ItemDataRole.UserRole) if item else None
        self.command.setText(self.command_for(self.selected))
        for button in (self.copy_button, self.send_button, self.send_all_button): button.setEnabled(self.selected is not None)

    def _dungeon(self, key):
        return next((d for d in self.catalog if str(d['id']) == key), None)

    def command_for(self, key):
        d = self._dungeon(key)
        if not d: return ''
        place = Place(key=f"dungeon-{d['id']}", name=d['name'], names={'fr': d['name']}, x=d['x'], y=d['y'], world=d['world'])
        return self.npc_catalog.command(place, 'Trajet', {}, 'fr')

    def item_clicked(self, item, column):
        if column != 0: return
        try: self.store.toggle_favorite(item.data(0, Qt.ItemDataRole.UserRole))
        except ValueError as e: self.notify(str(e))
        self.refresh_results()

    def copy_key(self, key):
        command = self.command_for(key)
        if command: self.copyRequested.emit(command); self.notify('Copié : ' + command)

    def copy_selected(self): self.copy_key(self.selected)

    def send_selected(self, all_accounts):
        command = self.command_for(self.selected)
        if command: self.sendRequested.emit(command, all_accounts)

    def eventFilter(self, obj, event):
        if obj is self.search and event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape:
            self.search.clear(); return True
        return super().eventFilter(obj, event)
