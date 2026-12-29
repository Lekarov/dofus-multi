"""Translucent, keyboard-accessible session picker with native Windows previews."""
from PyQt6.QtCore import QEvent, QPoint, QRect, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QCursor, QFont, QKeySequence, QPainter, QPen, QShortcut, QWindow
from PyQt6.QtWidgets import QApplication, QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea, QToolButton, QVBoxLayout, QWidget, QSizePolicy


class SessionTile(QToolButton):
    def __init__(self, char, store, number, active=False, leader=False, width=236):
        super().__init__()
        self.char, self.store, self.number = char, store, number
        self.active, self.leader, self.live = active, leader, False
        self.setFixedSize(width,204)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAccessibleName(f'Activer {char.name}')
        self.setToolTip(f'{char.name} · {store.class_for(char) or "Classe à choisir"}')

    def preview_rect(self):
        return QRect(10,10,self.width()-20,119)

    def paintEvent(self, event):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        focus = self.hasFocus() or self.underMouse()
        border = '#b79afa' if focus else '#73d9b1' if self.active else '#51465f'
        p.setPen(QPen(QColor(border),2 if focus or self.active else 1))
        p.setBrush(QColor(52,43,71,225) if focus else QColor(35,30,49,210))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1,1,-1,-1),12,12)
        preview = self.preview_rect()
        p.setPen(Qt.PenStyle.NoPen); p.setBrush(QColor('#151320'))
        p.drawRoundedRect(QRectF(preview),6,6)
        cls = self.store.class_for(self.char)
        if not self.live:
            emblem = self.store.icon(cls).pixmap(76,76)
            if emblem.isNull():
                p.setPen(QColor('#a99abb')); p.setFont(QFont('Segoe UI',24))
                p.drawText(preview,Qt.AlignmentFlag.AlignCenter,self.char.name[:2].upper())
            else:
                p.drawPixmap(preview.center().x()-emblem.width()//2,preview.center().y()-emblem.height()//2,emblem)
        icon = self.store.icon(cls).pixmap(30,30)
        if not icon.isNull(): p.drawPixmap(12,141,icon)
        p.setFont(QFont('Segoe UI',11,QFont.Weight.DemiBold)); p.setPen(QColor('#f5f0ff'))
        name = p.fontMetrics().elidedText(self.char.name,Qt.TextElideMode.ElideRight,self.width()-62)
        p.drawText(QRect(49,139,self.width()-61,23),Qt.AlignmentFlag.AlignVCenter,name)
        p.setFont(QFont('Segoe UI',9)); p.setPen(QColor('#b6a7ce'))
        p.drawText(QRect(49,162,self.width()-61,20),Qt.AlignmentFlag.AlignVCenter,cls or 'Classe à choisir')
        p.setFont(QFont('Segoe UI',8)); p.setPen(QColor('#80dcbc') if self.active else QColor('#b8a7d2'))
        status = '● ACTIVE' if self.active else 'MENEUR' if self.leader else f'SESSION {self.number:02}'
        p.drawText(QRect(13,184,self.width()-26,15),Qt.AlignmentFlag.AlignVCenter,status)


class CharacterSelector(QWidget):
    selected = pyqtSignal(str)
    customize = pyqtSignal(str)
    dismissed = pyqtSignal()
    reordered = pyqtSignal(list)  # nouvelles clés dans l'ordre, après un glisser-déposer

    def __init__(self, store, thumbnail_factory=None):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
        self.store, self.thumbnail_factory = store, thumbnail_factory
        self.thumbnails, self.tiles, self.keys, self.cards = [], [], [], []
        self._drag = None  # {'tile', 'start', 'active'} pendant un clic maintenu sur une vignette
        self.columns, self.background_opacity = 1, 88
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle('DofMulti — Sessions')
        self.setStyleSheet("""
            QWidget {color:#eee8fa;font-family:'Segoe UI';font-size:12px;}
            QLabel, QScrollArea, QWidget#sessionContent {background:transparent;border:0;}
            QPushButton {background:rgba(88,68,115,120);border:1px solid #655177;border-radius:7px;padding:5px 10px;color:#d5c7ee;}
            QPushButton:hover {background:#645077;color:white;}
            QScrollBar:horizontal {background:transparent;height:7px;}
            QScrollBar::handle:horizontal {background:#8a6caf;border-radius:3px;min-width:30px;}
            QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {width:0;}
            QScrollBar:vertical {background:transparent;width:7px;}
            QScrollBar::handle:vertical {background:#6d5988;border-radius:3px;min-height:25px;}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {height:0;}
        """)
        layout = QVBoxLayout(self); layout.setContentsMargins(18,14,18,14); layout.setSpacing(8)
        line = QHBoxLayout(); heading = QVBoxLayout(); heading.setSpacing(3)
        kicker = QLabel('DOFMULTI  /  ÉQUIPE'); kicker.setStyleSheet('color:#b49bd7;font-size:10px;letter-spacing:2px;')
        heading.addWidget(kicker)
        kicker.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
        title = QLabel('Tes sessions'); title.setStyleSheet('font-size:21px;font-weight:600;')
        title.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
        heading.addWidget(title); line.addLayout(heading,1)
        self.count = QLabel(); self.count.setStyleSheet('color:#b9aacd;padding-right:12px;'); line.addWidget(self.count)
        close = QPushButton('Fermer  ×'); close.clicked.connect(self.dismiss); line.addWidget(close)
        layout.addLayout(line)
        self.hint = QLabel(); self.hint.setStyleSheet('color:#baadcc;'); self.hint.setWordWrap(True)
        self.hint.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
        layout.addWidget(self.hint)
        self.scroll = QScrollArea(); self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.viewport().installEventFilter(self)
        layout.addWidget(self.scroll,1)
        self.content = QWidget(); self.content.setObjectName('sessionContent')
        self.grid = QGridLayout(self.content); self.grid.setContentsMargins(0,0,0,2); self.grid.setSpacing(12)
        self.grid.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)
        self.scroll.setWidget(self.content)
        self.footer = QLabel(); self.footer.setWordWrap(True); self.footer.setStyleSheet('color:#ad9cbe;font-size:11px;')
        self.footer.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred)
        layout.addWidget(self.footer)
        self.shortcut = QShortcut(self); self.shortcut.setAutoRepeat(False); self.shortcut.activated.connect(self.dismiss)
        self.escape = QShortcut(QKeySequence('Escape'),self); self.escape.activated.connect(self.dismiss)
        self.scroll.horizontalScrollBar().valueChanged.connect(self.update_previews)
        self.preview_timer = QTimer(self); self.preview_timer.setInterval(250)
        self.preview_timer.timeout.connect(self.update_previews)
        self.set_shortcut('&')

    def paintEvent(self, event):
        p = QPainter(self); p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(183,154,236,155),1)); p.setBrush(QColor(22,19,33,round(self.background_opacity*2.55)))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1,1,-1,-1),19,19)

    def set_shortcut(self, key):
        aliases = {'esc':'Escape','enter':'Return','pageup':'PgUp','pagedown':'PgDown','scrolllock':'ScrollLock'}
        self.shortcut.setKey(QKeySequence())  # release is handled by the physical hook
        self.footer.setText(f'Clic  Ouvrir    Glisser  Changer l’ordre    ← →  Choisir    1–9  Accès direct    Maintenir {key or "la touche"} · Relâcher / Échap  Fermer')

    def set_background_opacity(self, value):
        self.background_opacity = max(55,min(100,int(value))); self.update()

    def populate(self, chars, active_hwnd, width=1100):
        self.clear_previews()
        while self.grid.count():
            item = self.grid.takeAt(0)
            if item.widget(): item.widget().hide(); item.widget().deleteLater()
        self.tiles, self.keys, self.cards, self._drag = [], [], [], None
        self.columns = max(1,len(chars))
        self.tile_width = max(160,min(236,(width-72-12*(max(1,len(chars))-1))//max(1,len(chars))))
        self.content.setMinimumWidth(max(0,len(chars)*(self.tile_width+12)-12))
        self.count.setText(f'{len(chars)} connectée' + ('s' if len(chars)!=1 else ''))
        self.hint.setText('Choisis une fenêtre pour y revenir instantanément.' if chars else 'Aucune session connectée. Connecte tes personnages puis réouvre ce panneau.')
        self.hint.setVisible(not chars)
        for i,char in enumerate(chars):
            card = QWidget(); body = QVBoxLayout(card); body.setContentsMargins(0,0,0,0); body.setSpacing(5)
            tile = SessionTile(char,self.store,i+1,char.hwnd==active_hwnd,i==0,self.tile_width)
            tile.clicked.connect(lambda checked=False,k=char.key:self.choose(k))
            tile.installEventFilter(self); body.addWidget(tile)
            edit = QPushButton('Personnaliser'); edit.setFixedHeight(26)
            edit.setToolTip(f'Choisir l’emblème de classe de {char.name}')
            edit.setAccessibleName(f'Personnaliser {char.name}')
            edit.clicked.connect(lambda checked=False,k=char.key:self.edit(k)); body.addWidget(edit)
            self.grid.addWidget(card,0,i)
            self.tiles.append(tile); self.keys.append(char.key); self.cards.append(card)
        self.active_index = next((i for i,c in enumerate(chars) if c.hwnd==active_hwnd),0)

    def open_for(self, chars, active_hwnd):
        # Foreign QWindow geometry is expressed in Qt logical coordinates, including DPI.
        anchor = None
        if active_hwnd and QApplication.platformName() == 'windows':
            foreign = QWindow.fromWinId(active_hwnd)
            if foreign is not None:
                anchor = QRect(foreign.geometry())
                foreign.deleteLater()  # release only Qt's non-owning wrapper
        self.open_in_area(chars,active_hwnd,anchor)

    def open_in_area(self, chars, active_hwnd, anchor=None):
        screen = QApplication.screenAt(anchor.center() if anchor else QCursor.pos()) or QApplication.primaryScreen()
        area = screen.availableGeometry()
        if anchor and anchor.isValid():
            clipped = area.intersected(anchor)
            if clipped.width() >= 310 and clipped.height() >= 260:
                area = clipped
        self.populate(chars,active_hwnd,area.width())
        self.resize(min(area.width()-24,self.columns*(self.tile_width+12)+44),min(area.height()-24,412))
        self.move(area.center()-self.rect().center()); self.show(); self.raise_(); self.activateWindow()
        # A hidden independent Tool window can keep a stale Qt active-window state
        # after reopening. Update it before moving keyboard focus to a new tile.
        QApplication.setActiveWindow(self)
        if self.tiles:
            self.tiles[self.active_index].setFocus()
            QTimer.singleShot(0,lambda:self.scroll.ensureWidgetVisible(self.tiles[self.active_index],8,0) if self.tiles else None)
        QTimer.singleShot(0,self.start_previews)

    def start_previews(self):
        if not self.isVisible(): return
        self.clear_previews(); factory = self.thumbnail_factory
        if factory is None:
            if QApplication.platformName() != 'windows': return
            from session_thumbnails import WindowThumbnail
            factory = WindowThumbnail
        for tile in self.tiles:
            try: self.thumbnails.append((tile,factory(int(self.winId()),tile.char.hwnd)))
            except (OSError,AttributeError): pass
        self.update_previews(); self.preview_timer.start()

    def update_previews(self):
        viewport = self.scroll.viewport(); clip = QRect(viewport.mapTo(self,QPoint()),viewport.size())
        for tile,preview in self.thumbnails:
            rect = tile.preview_rect().translated(tile.mapTo(self,QPoint()))
            visible = self.isVisible() and clip.contains(rect)
            live = preview.update(rect,visible,self.devicePixelRatioF()) and visible
            if tile.live != live: tile.live = live; tile.update()

    def clear_previews(self):
        self.preview_timer.stop()
        for tile,preview in self.thumbnails: preview.close(); tile.live = False; tile.update()
        self.thumbnails.clear()

    def dismiss(self):
        self.hide(); self.dismissed.emit()

    def choose(self, key):
        self.hide(); self.selected.emit(key)

    def edit(self, key):
        self.hide(); self.customize.emit(key)

    def hideEvent(self, event):
        self.clear_previews(); super().hideEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event); QTimer.singleShot(0,self.update_previews)

    def event(self, event):
        if event.type()==QEvent.Type.WindowDeactivate and self.isVisible(): self.hide()
        return super().event(event)

    def keyPressEvent(self, event):
        if Qt.Key.Key_1 <= event.key() <= Qt.Key.Key_9 and not event.modifiers():
            i = event.key()-Qt.Key.Key_1
            if i < len(self.keys): self.choose(self.keys[i])
            event.accept(); return
        super().keyPressEvent(event)

    def move_tile(self, src, dst):
        """Déplace la vignette src à la position dst (aperçu immédiat pendant le glisser)."""
        if src == dst or not (0 <= src < len(self.tiles)) or not (0 <= dst < len(self.tiles)):
            return
        for seq in (self.tiles, self.keys, self.cards):
            seq.insert(dst, seq.pop(src))
        for card in self.cards:
            self.grid.removeWidget(card)
        for i, (card, tile) in enumerate(zip(self.cards, self.tiles)):
            self.grid.addWidget(card, 0, i)
            tile.number, tile.leader = i+1, i == 0
            tile.update()
        self.grid.activate()
        QTimer.singleShot(0, self.update_previews)

    def _drop_index(self, global_pos):
        x = self.content.mapFromGlobal(global_pos).x()
        for i, card in enumerate(self.cards):
            if x < card.geometry().center().x():
                return i if i <= self._drag_index() else max(0, i-1)
        return len(self.cards)-1

    def _drag_index(self):
        return self.tiles.index(self._drag['tile']) if self._drag and self._drag['tile'] in self.tiles else -1

    def _drag_event(self, obj, event):
        kind = event.type()
        if kind == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            self._drag = {'tile': obj, 'start': event.globalPosition().toPoint(), 'active': False, 'order': list(self.keys)}
            return False  # le bouton garde son clic normal tant qu'on ne bouge pas
        if not self._drag or self._drag['tile'] is not obj:
            return False
        if kind == QEvent.Type.MouseMove and event.buttons() & Qt.MouseButton.LeftButton:
            pos = event.globalPosition().toPoint()
            if not self._drag['active']:
                if (pos-self._drag['start']).manhattanLength() < QApplication.startDragDistance():
                    return False
                self._drag['active'] = True
                obj.setDown(False); obj.setCursor(Qt.CursorShape.ClosedHandCursor)
            self.move_tile(self._drag_index(), self._drop_index(pos))
            return True
        if kind == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton:
            drag, self._drag = self._drag, None
            if not drag['active']:
                return False  # simple clic : activation de la session
            obj.setDown(False); obj.setCursor(Qt.CursorShape.PointingHandCursor)
            if self.keys != drag['order']:
                self.reordered.emit(list(self.keys))
            return True  # pas de clic après un glisser
        return False

    def eventFilter(self, obj, event):
        if obj in self.tiles and event.type() in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseMove, QEvent.Type.MouseButtonRelease):
            if self._drag_event(obj, event):
                return True
        if obj is self.scroll.viewport() and event.type()==QEvent.Type.Wheel:
            bar = self.scroll.horizontalScrollBar()
            if bar.maximum()>0:
                delta = event.pixelDelta().x() or event.pixelDelta().y() or event.angleDelta().x() or event.angleDelta().y()
                bar.setValue(bar.value()-delta); return True
        if obj in self.tiles and event.type()==QEvent.Type.KeyPress:
            key = event.key(); i = self.tiles.index(obj)
            if key in (Qt.Key.Key_Return,Qt.Key.Key_Enter): self.choose(self.keys[i]); return True
            delta = {Qt.Key.Key_Left:-1,Qt.Key.Key_Right:1,Qt.Key.Key_Up:-1,Qt.Key.Key_Down:1}.get(key)
            if delta is not None:
                tile = self.tiles[(i+delta)%len(self.tiles)]; tile.setFocus(); self.scroll.ensureWidgetVisible(tile); return True
        return super().eventFilter(obj,event)
