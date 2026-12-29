"""Integrated NPC pane; own UI and settings, shared destination model."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
from urllib.parse import quote

from PyQt6.QtCore import Qt, QEvent, QSize, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QPixmap, QIcon, QPainter, QColor
from PyQt6.QtNetwork import QNetworkAccessManager, QNetworkRequest, QNetworkReply
from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSizePolicy,
                             QComboBox, QFrame, QTreeWidget, QTreeWidgetItem, QHeaderView, QCheckBox,
                             QInputDialog, QMessageBox, QDialog, QFormLayout, QSpinBox,
                             QDialogButtonBox, QMenu, QSlider)

from npc_catalog import Catalog, PersonalPlaces, Place, MODES, LANGUAGES, is_travel_command, MAX_FAVORITES
from icons import svg_icon, ACCENT

THEMES = {
    'DofusMulti': ('#171725', '#28283e', '#b49aff'), 'Standard': ('#27291f', '#393c2c', '#c9d27b'),
    'Bonta': ('#192731', '#293e4c', '#88cced'), 'Brâkmar': ('#2a1c1c', '#432929', '#f19b85'),
    'Tribute': ('#26221d', '#3b3327', '#e2c07d'), 'Gold and Steel': ('#222529', '#373b41', '#ddbf78'),
    'Belladone': ('#251d30', '#39294b', '#c29ae8'), 'Unicorn': ('#2b222b', '#413342', '#edb8dc'),
    'Emerald Mine': ('#1a2a25', '#294337', '#97d9b1'), 'Sufokia': ('#192b30', '#28444b', '#8cd8e8'),
    'Pandala': ('#27291e', '#3c402b', '#c8d191'), 'Wabbit': ('#2c251d', '#443929', '#f0c184')}
COLORS = ['#9D7BFF','#69BEFF','#EF8B6C','#79C99A','#E9C46A','#DF94CA','#87D8D0','#B5BD68',
          '#C792EA','#F78C6C','#89DDFF','#FFCB6B','#C3E88D','#F07178','#A9B7C6','#FFFFFF']
ICON_NAMES = ['Violet','Bleu','Corail','Vert','Doré','Rose','Turquoise','Olive',
              'Mauve','Orange','Cyan','Jaune','Vert clair','Rouge','Gris','Blanc']


def place_icon(color):
    pixmap=QPixmap(24,24);pixmap.fill(Qt.GlobalColor.transparent)
    painter=QPainter(pixmap);painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QColor('#d5d5df'));painter.setBrush(QColor(color));painter.drawEllipse(3,3,18,18);painter.end()
    return QIcon(pixmap)


class NpcPanel(QWidget):
    copyRequested = pyqtSignal(str)
    sendRequested = pyqtSignal(str, bool)
    opacityChanged = pyqtSignal(float)

    def __init__(self, bundle: Path, data_dir: Path, parent=None):
        super().__init__(parent)
        self.setObjectName('npcPanel')
        self.bundle, self.data_dir = Path(bundle), Path(data_dir)
        self.store = PersonalPlaces(self.data_dir/'npc-settings.json')
        try:
            self.catalog = Catalog.load(self.data_dir/'npc-catalog.json' if (self.data_dir/'npc-catalog.json').exists() else self.bundle/'data/npc-catalog.json')
        except (ValueError, OSError, KeyError, TypeError):
            self.catalog = Catalog.load(self.bundle/'data/npc-catalog.json')
            self.store.warning = 'Cache PNJ illisible : catalogue inclus utilisé. Les fichiers personnels sont conservés.'
        self.results, self.limit = [], 80
        self.selected = None
        self._painting = False
        self._portrait_npc = None
        self.network = QNetworkAccessManager(self)
        self._portrait_missing = set()
        self._portrait_busy = set()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(12)
        top = QHBoxLayout()
        title = QLabel('PNJ & positions');title.setObjectName('title')
        top.addWidget(title);top.addStretch()
        settings = QPushButton('  Options');settings.setIcon(svg_icon('settings'));settings.setIconSize(QSize(14,14))
        settings.clicked.connect(self.options);top.addWidget(settings)
        layout.addLayout(top)

        # ---- carte "recherche" : profil, favoris, recherche, filtres et résultats ----
        search_card = QFrame();search_card.setObjectName('card')
        search_lay = QVBoxLayout(search_card);search_lay.setContentsMargins(12,10,12,10);search_lay.setSpacing(8)
        profiles = QHBoxLayout();profiles.addWidget(QLabel('Profil'))
        self.profiles = QComboBox();self.profiles.currentIndexChanged.connect(self.change_profile);profiles.addWidget(self.profiles, 1)
        self.profile_menu = QPushButton('⋯');self.profile_menu.setFixedWidth(32);self.profile_menu.clicked.connect(self.profiles_menu);profiles.addWidget(self.profile_menu)
        add = QPushButton('  Lieu');add.setIcon(svg_icon('plus'));add.setIconSize(QSize(13,13));add.clicked.connect(lambda:self.edit_place());profiles.addWidget(add)
        search_lay.addLayout(profiles)
        self.favorite_layout = QHBoxLayout();search_lay.addLayout(self.favorite_layout)
        self.search = QLineEdit();self.search.setPlaceholderText('PNJ, zone ou coordonnées : otomai, -55,15…')
        self.search.setClearButtonEnabled(True);self.search.installEventFilter(self)
        self.search.returnPressed.connect(self.copy_selected)
        self.debounce = QTimer(self);self.debounce.setSingleShot(True);self.debounce.setInterval(100);self.debounce.timeout.connect(self.refresh_results)
        self.search.textChanged.connect(lambda:self.debounce.start());search_lay.addWidget(self.search)
        filters = QHBoxLayout()
        self.region = QComboBox();self.region.addItem('Toutes les régions', '')
        for region in sorted({p.region for p in self.catalog.places if p.region}):self.region.addItem(region, region)
        self.region.currentIndexChanged.connect(self.refresh_results);filters.addWidget(self.region, 1)
        self.mode = QComboBox();self.mode.addItems(MODES)
        if self.store.data['mode'] in MODES:self.mode.setCurrentText(self.store.data['mode'])
        self.mode.currentTextChanged.connect(self.mode_changed);filters.addWidget(self.mode)
        self.only_favorites = QCheckBox('Favoris');self.only_favorites.toggled.connect(self.refresh_results);filters.addWidget(self.only_favorites)
        search_lay.addLayout(filters)
        self.count = QLabel();search_lay.addWidget(self.count)
        self.table = QTreeWidget();self.table.setColumnCount(4);self.table.setHeaderLabels(['', 'PNJ / lieu', 'Position', 'Zone'])
        self.table.headerItem().setIcon(0, svg_icon('star-outline'))
        self.table.setRootIsDecorated(False);self.table.setAlternatingRowColors(True);self.table.setSelectionMode(QTreeWidget.SelectionMode.SingleSelection)
        self.table.header().setSectionResizeMode(0,QHeaderView.ResizeMode.Fixed);self.table.setColumnWidth(0,30)
        self.table.header().setSectionResizeMode(1,QHeaderView.ResizeMode.Stretch)
        self.table.header().setSectionResizeMode(2,QHeaderView.ResizeMode.ResizeToContents)
        self.table.header().setSectionResizeMode(3,QHeaderView.ResizeMode.Stretch)
        self.table.currentItemChanged.connect(self.selection_changed);self.table.itemClicked.connect(self.item_clicked)
        self.table.itemActivated.connect(lambda *_:self.copy_selected());self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self.context_menu);search_lay.addWidget(self.table, 1)
        self.more = QPushButton('Afficher 80 résultats de plus');self.more.clicked.connect(self.show_more);search_lay.addWidget(self.more)
        layout.addWidget(search_card, 1)

        # ---- carte "destination sélectionnée" : détail + envoi, séparée de la recherche ----
        detail_card = QFrame();detail_card.setObjectName('card')
        detail_lay = QVBoxLayout(detail_card);detail_lay.setContentsMargins(12,10,12,10);detail_lay.setSpacing(8)
        heading = QHBoxLayout();self.portrait = QLabel('●');self.portrait.setFixedSize(72,72);self.portrait.setAlignment(Qt.AlignmentFlag.AlignCenter);heading.addWidget(self.portrait)
        self.selected_label = QLabel('Choisis une destination.');self.selected_label.setWordWrap(True);heading.addWidget(self.selected_label,1)
        self.star = QPushButton();self.star.setIcon(svg_icon('star-outline'));self.star.clicked.connect(self.toggle_selected_favorite);heading.addWidget(self.star);detail_lay.addLayout(heading)
        self.command = QLineEdit();self.command.setReadOnly(True);self.command.setPlaceholderText('La commande apparaîtra ici.');detail_lay.addWidget(self.command)
        actions = QHBoxLayout();actions.setSpacing(8)
        self.copy_button = QPushButton('Copier');self.copy_button.clicked.connect(self.copy_selected);actions.addWidget(self.copy_button)
        self.send_button = QPushButton('Envoyer au principal');self.send_button.setObjectName('primary');self.send_button.clicked.connect(lambda:self.send_selected(False));actions.addWidget(self.send_button)
        self.send_all_button = QPushButton('Tous les comptes');self.send_all_button.clicked.connect(lambda:self.send_selected(True));actions.addWidget(self.send_all_button)
        detail_lay.addLayout(actions)
        layout.addWidget(detail_card)

        self.notice = QLabel('Entrée : copier · Tab dans la recherche : mode suivant · 1–6 : favoris si recherche vide')
        self.notice.setObjectName('hint');self.notice.setWordWrap(True);layout.addWidget(self.notice)
        self.source = QLabel(f'Données DofusDB {self.catalog.version} · {self.catalog.npc_count:,} PNJ · hors connexion disponible'.replace(',', ' '))
        self.source.setObjectName('hint');self.source.setWordWrap(True);layout.addWidget(self.source)
        self.refresh_profiles();self.refresh_favorites();self.apply_theme();self.refresh_results()
        if self.store.warning:self.notify(self.store.warning)

    def notify(self, text):self.notice.setText(text)
    def language(self):return self.store.data.get('language','fr')

    def refresh_profiles(self):
        self.profiles.blockSignals(True);self.profiles.clear()
        for p in self.store.data['profiles']:self.profiles.addItem(p['name'],p['id'])
        self.profiles.setCurrentIndex(self.profiles.findData(self.store.data['profile']));self.profiles.blockSignals(False)

    def change_profile(self):
        value=self.profiles.currentData()
        if not value:return
        self.store.data['profile']=value;self.store.save();self.refresh_favorites();self.refresh_results()

    def profiles_menu(self):
        menu=QMenu(self);new=menu.addAction('Nouveau profil');rename=menu.addAction('Renommer ce profil');delete=menu.addAction('Supprimer ce profil')
        action=menu.exec(self.profile_menu.mapToGlobal(self.profile_menu.rect().bottomLeft()))
        try:
            if action==new:
                name,ok=QInputDialog.getText(self,'Nouveau profil','Nom du profil :')
                if ok:self.store.add_profile(name)
            elif action==rename:
                name,ok=QInputDialog.getText(self,'Renommer le profil','Nom :',text=self.store.profile['name'])
                if ok and name.strip():self.store.profile['name']=name.strip()[:60];self.store.save()
            elif action==delete:
                if QMessageBox.question(self,'Supprimer le profil','Supprimer ce profil et ses favoris ? Les lieux restent disponibles.')==QMessageBox.StandardButton.Yes:self.store.remove_profile()
            self.refresh_profiles();self.refresh_favorites();self.refresh_results()
        except ValueError as e:self.notify(str(e))

    def refresh_favorites(self):
        while self.favorite_layout.count():
            item=self.favorite_layout.takeAt(0)
            if item.widget():item.widget().deleteLater()
        for i,key in enumerate(self.store.profile['favorites']):
            p=self.catalog.resolve(key,self.store.data)
            button=QPushButton(f'{i+1} · {p.name[:18] if p else "Indisponible"}');button.setToolTip(p.name if p else key)
            button.setMinimumWidth(0);button.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
            if p and p.custom:button.setIcon(place_icon(p.color))
            button.setEnabled(p is not None);button.clicked.connect(lambda checked=False,k=key:self.copy_place(self.catalog.resolve(k,self.store.data)))
            self.favorite_layout.addWidget(button)
        if not self.store.profile['favorites']:
            label=QLabel(f'☆ Épingle jusqu’à {MAX_FAVORITES} destinations par profil.');self.favorite_layout.addWidget(label)

    def refresh_results(self):
        if not hasattr(self,'table'):return
        self.limit=80
        self.results=self.catalog.search(self.search.text(),self.region.currentData() or '',self.store.data,self.language())
        # "Favoris" ne restreint que la vue par défaut : une recherche tapée doit pouvoir
        # trouver n'importe quel PNJ, pas seulement les favoris.
        if self.only_favorites.isChecked() and not self.search.text().strip():
            self.results=[p for p in self.results if p.key in self.store.profile['favorites']]
        self.paint_results()

    def paint_results(self):
        previous=self.selected.key if self.selected else None
        self._painting=True;self.table.clear()
        selected_item=None
        for p in self.results[:self.limit]:
            item=QTreeWidgetItem(['',p.names.get(self.language(),p.name),p.position,p.zone or ('Lieu personnel' if p.custom else '—')])
            item.setIcon(0, svg_icon('star-filled', ACCENT) if p.key in self.store.profile['favorites'] else svg_icon('star-outline'))
            if p.custom:item.setIcon(1,place_icon(p.color))
            item.setData(0,Qt.ItemDataRole.UserRole,p.key);item.setToolTip(1,f'{p.name}\n{p.region}\nMonde : {p.world}')
            self.table.addTopLevelItem(item)
            if p.key==previous:selected_item=item
        self._painting=False
        self.count.setText(f'{len(self.results):,} résultats · {min(self.limit,len(self.results))} affichés'.replace(',',' '))
        self.more.setVisible(len(self.results)>self.limit)
        if self.table.topLevelItemCount():self.table.setCurrentItem(selected_item or self.table.topLevelItem(0))
        else:self.selected=None;self.show_selected()

    def show_more(self):self.limit+=80;self.paint_results()

    def selection_changed(self,item,*_):
        if self._painting:return
        self.selected=self.catalog.resolve(item.data(0,Qt.ItemDataRole.UserRole),self.store.data) if item else None
        if item and not self.selected:self.selected=next((p for p in self.results if p.key==item.data(0,Qt.ItemDataRole.UserRole)),None)
        self.show_selected()

    def show_selected(self):
        if not hasattr(self,'command'):return
        p=self.selected
        if p:
            self.selected_label.setText(f'{p.names.get(self.language(),p.name)}\n{p.position} · {p.zone or p.region or "Lieu personnalisé" if p.custom else p.zone or p.region or "Zone non renseignée"}')
            self.star.setIcon(svg_icon('star-filled', ACCENT) if p.key in self.store.profile['favorites'] else svg_icon('star-outline'))
        else:self.selected_label.setText('Aucune destination.');self.star.setIcon(svg_icon('star-outline'))
        self.star.setEnabled(p is not None)
        self.update_command();self.show_portrait(p)

    def update_command(self):
        text=self.catalog.command(self.selected,self.mode.currentText(),self.store.data,self.language()) if self.selected else ''
        self.command.setText(text);self.copy_button.setEnabled(bool(text))
        send=bool(text and is_travel_command(text));self.send_button.setEnabled(send);self.send_all_button.setEnabled(send)

    def mode_changed(self,mode):self.store.data['mode']=mode;self.store.save();self.update_command()
    def toggle_selected_favorite(self):
        if self.selected:self.toggle_favorite(self.selected.key)
    def toggle_favorite(self,key):
        try:self.store.toggle_favorite(key);self.refresh_favorites();self.refresh_results()
        except ValueError as e:self.notify(str(e))
    def item_clicked(self,item,column):
        if column==0:self.toggle_favorite(item.data(0,Qt.ItemDataRole.UserRole))
    def copy_place(self,p):
        if not p:return
        text=self.catalog.command(p,self.mode.currentText(),self.store.data,self.language())
        if text:self.copyRequested.emit(text);self.notify('Copié : '+text)
        else:self.notify('Aucune position connue pour ce PNJ. Choisis le mode Nom ou corrige sa position.')
    def copy_selected(self):self.copy_place(self.selected)
    def send_selected(self,all_accounts):
        if is_travel_command(self.command.text()):self.sendRequested.emit(self.command.text(),all_accounts)

    def eventFilter(self,obj,event):
        if obj is self.search and event.type()==QEvent.Type.KeyPress and event.modifiers()==Qt.KeyboardModifier.NoModifier:
            key=event.key()
            if key==Qt.Key.Key_Escape:self.search.clear();return True
            if key==Qt.Key.Key_Tab:self.mode.setCurrentIndex((self.mode.currentIndex()+1)%len(MODES));return True
            if key in (Qt.Key.Key_Down,Qt.Key.Key_Up):
                n=self.table.topLevelItemCount()
                if n:
                    index=self.table.indexOfTopLevelItem(self.table.currentItem());index=max(0,min(n-1,index+(1 if key==Qt.Key.Key_Down else -1)))
                    self.table.setCurrentItem(self.table.topLevelItem(index));self.table.scrollToItem(self.table.currentItem())
                return True
            if not self.search.text() and Qt.Key.Key_1<=key<=Qt.Key.Key_6:
                index=key-Qt.Key.Key_1;favorites=self.store.profile['favorites']
                if index<len(favorites):self.copy_place(self.catalog.resolve(favorites[index],self.store.data));return True
        return super().eventFilter(obj,event)

    def context_menu(self,point):
        item=self.table.itemAt(point)
        if not item:return
        self.table.setCurrentItem(item);p=self.selected
        if not p:return
        menu=QMenu(self);star=menu.addAction('Retirer des favoris' if p.key in self.store.profile['favorites'] else 'Ajouter aux favoris')
        edit=menu.addAction('Modifier le lieu' if p.custom else 'Corriger la position');reset=menu.addAction('Rétablir les données du catalogue') if p.key in self.store.data['fixes'] else None
        delete=menu.addAction('Supprimer ce lieu personnel') if p.custom else None
        action=menu.exec(self.table.viewport().mapToGlobal(point))
        if action==star:self.toggle_favorite(p.key)
        elif action==edit:self.edit_place(p)
        elif reset is not None and action==reset:self.store.data['fixes'].pop(p.key,None);self.store.save();self.refresh_results()
        elif delete is not None and action==delete:
            if QMessageBox.question(self,'Supprimer le lieu',f'Supprimer « {p.name} » et ses favoris ?')==QMessageBox.StandardButton.Yes:self.store.remove_custom(p.key);self.refresh_favorites();self.refresh_results()

    def edit_place(self,place=None):
        dialog=QDialog(self);dialog.setWindowTitle('Position du PNJ' if place and not place.custom else 'Lieu personnel')
        form=QFormLayout(dialog);name=QLineEdit(place.name if place else '');name.setEnabled(not place or place.custom);form.addRow('Nom',name)
        x,y=QSpinBox(),QSpinBox()
        for spin in [x,y]:spin.setRange(-9999,9999)
        x.setValue(place.x if place and place.x is not None else 0);y.setValue(place.y if place and place.y is not None else 0)
        form.addRow('X',x);form.addRow('Y',y)
        world=QSpinBox();world.setRange(-1,100);world.setValue(place.world if place else 1);form.addRow('Monde (1 : Douze, 2 : Incarnam)',world)
        colors=QComboBox()
        for label,color in zip(ICON_NAMES,COLORS):colors.addItem(place_icon(color),label,color)
        if place:colors.setCurrentIndex(max(0,colors.findData(place.color)))
        if not place or place.custom:form.addRow('Icône',colors)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel);buttons.accepted.connect(dialog.accept);buttons.rejected.connect(dialog.reject);form.addRow(buttons)
        if dialog.exec()!=QDialog.DialogCode.Accepted:return
        try:
            if place and not place.custom:
                self.store.data['fixes'][place.key]={'x':x.value(),'y':y.value(),'world':world.value()};self.store.save()
            else:self.store.put_custom(name.text(),x.value(),y.value(),world.value(),colors.currentData(),place.key if place else None)
            self.refresh_favorites();self.refresh_results();self.notify('Position enregistrée localement.')
        except ValueError as e:self.notify(str(e))

    def options(self):
        dialog=QDialog(self);dialog.setWindowTitle('Options PNJ');form=QFormLayout(dialog)
        language=QComboBox()
        for code,label in zip(LANGUAGES,['Français','English','Deutsch','Español','Português']):language.addItem(label,code)
        language.setCurrentIndex(max(0,language.findData(self.language())));form.addRow('Langue des noms',language)
        theme=QComboBox();theme.addItems(THEMES);theme.setCurrentText(self.store.data['theme']);form.addRow('Thème de l’onglet',theme)
        opacity=QSpinBox();opacity.setRange(30,100);opacity.setSuffix(' %');opacity.setValue(self.store.data['opacity']);form.addRow('Opacité de la fenêtre en mode PNJ',opacity)
        reload=QPushButton('Recharger les données locales PNJ Dofus');reload.clicked.connect(self.reload_local_catalog);form.addRow(reload)
        hint=QLabel('Les données incluses fonctionnent sans PNJ Dofus. Ce bouton reprend son catalogue local s’il a été actualisé.');hint.setWordWrap(True);form.addRow(hint)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel);buttons.accepted.connect(dialog.accept);buttons.rejected.connect(dialog.reject);form.addRow(buttons)
        if dialog.exec()==QDialog.DialogCode.Accepted:
            self.store.data.update(language=language.currentData(),theme=theme.currentText(),opacity=opacity.value());self.store.save()
            self.apply_theme();self.opacityChanged.emit(opacity.value()/100);self.refresh_favorites();self.refresh_results()

    def reload_local_catalog(self):
        source=Path(os.getenv('LOCALAPPDATA',''))/'fr.huzounet.pnj/catalog.json'
        try:
            catalog=Catalog.load(source);target=self.data_dir/'npc-catalog.json';target.parent.mkdir(parents=True,exist_ok=True)
            temp=target.with_suffix('.tmp');shutil.copy2(source,temp);temp.replace(target);self.catalog=catalog
            self.region.blockSignals(True);self.region.clear();self.region.addItem('Toutes les régions','')
            for region in sorted({p.region for p in catalog.places if p.region}):self.region.addItem(region,region)
            self.region.blockSignals(False);self.refresh_favorites();self.refresh_results();self.source.setText(f'DofusDB {catalog.version} · {catalog.npc_count} PNJ · catalogue local rechargé')
            self.notify('Catalogue rechargé. Les favoris et corrections sont conservés.')
        except (OSError,ValueError,KeyError) as e:self.notify(f'Catalogue local indisponible ; les données actuelles sont conservées. {e}')

    def apply_theme(self):
        # Ne recolore que la liste (fond/alternance/sélection) et le portrait : les boutons,
        # champs et onglets restent sur le style global de l'app (celui de l'onglet Overlay),
        # sinon ce panneau avait son propre look de boutons plats incohérent avec le reste.
        bg,panel,accent=THEMES.get(self.store.data['theme'],THEMES['DofusMulti'])
        self._theme_accent=accent
        self.setStyleSheet(f'QWidget#npcPanel{{background:{bg};}} '
                           f'QWidget#npcPanel QTreeWidget{{background:{panel};color:#f0f1ec;'
                           f'alternate-background-color:{bg};border:none;}} '
                           f'QWidget#npcPanel QTreeWidget::item{{padding:5px;}} '
                           f'QWidget#npcPanel QTreeWidget::item:selected{{background:{accent};color:#14141f;}}')

    def show_portrait(self,p):
        self._portrait_npc=p.npc_id if p else None;self.portrait.clear();self.portrait.setText('●' if p and p.custom else (p.name[:2] if p else ''))
        self.portrait.setStyleSheet(f'font-size:23px;color:{p.color if p else "#9D7BFF"};')
        if not p or not p.npc_id:return
        file=self.data_dir/'portraits'/f'{p.npc_id}.png'
        if file.exists():
            pixmap=QPixmap(str(file))
            if not pixmap.isNull():self.portrait.setPixmap(pixmap.scaled(72,72,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation));return
        if os.getenv('DOFUSMULTI_OFFLINE')=='1' or p.npc_id in self._portrait_missing or p.npc_id in self._portrait_busy:return
        npc_id=p.npc_id;self._portrait_busy.add(npc_id)
        # static.ankama.com/dofus/renderer/look/... (ancienne source) renvoie 404 pour tout
        # depuis quelque temps ; souff.fr sert un cache communautaire indexé directement par
        # npc_id - plus besoin du détour par l'API dofusdb pour résoudre le "look" en premier.
        url=f'https://static.souff.fr/cached_renderer/npc/{npc_id}.png'
        request=QNetworkRequest(QUrl(url));request.setTransferTimeout(15000);image_reply=self.network.get(request)
        def image_ready():
            try:
                data=bytes(image_reply.readAll());pixmap=QPixmap()
                if image_reply.error()!=QNetworkReply.NetworkError.NoError or not pixmap.loadFromData(data):raise ValueError('Image indisponible')
                file.parent.mkdir(parents=True,exist_ok=True);file.write_bytes(data)
                if self._portrait_npc==npc_id:self.portrait.setPixmap(pixmap.scaled(72,72,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
            except (OSError,ValueError):self._portrait_missing.add(npc_id)
            finally:self._portrait_busy.discard(npc_id);image_reply.deleteLater()
        image_reply.finished.connect(image_ready)
