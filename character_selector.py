"""Persistent class emblems and a one-click class chooser."""
import json
from pathlib import Path
from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QDialog, QGridLayout, QHBoxLayout, QLabel, QPushButton, QToolButton, QVBoxLayout


class AppearanceStore:
    def __init__(self,cfg,resources:Path):
        self.cfg=cfg
        self.directory=resources/'assets/classes'
        self.classes=json.loads((self.directory/'manifest.json').read_text(encoding='utf-8'))

    def class_for(self,char):
        saved=self.cfg.get(char.key,'',section='CharacterClasses')
        return saved if saved in self.classes else char.cls if char.cls in self.classes else ''

    def save(self,key,cls):
        if cls not in self.classes and cls!='':raise ValueError('Classe inconnue')
        self.cfg.set(key.lower(),cls,section='CharacterClasses')
        self.cfg.save()

    def icon(self,cls):
        cid=self.classes.get(cls)
        return QIcon(str(self.directory/f'symbol_{cid}.png')) if cid is not None else QIcon()


class AppearanceDialog(QDialog):
    def __init__(self,char,store,parent=None):
        super().__init__(parent,Qt.WindowType.Dialog | Qt.WindowType.WindowStaysOnTopHint)
        self.setWindowTitle(f'Classe — {char.name}')
        self.setStyleSheet("""
            QDialog {background:#1c1a2b;color:#f4f0ff;font-family:'Segoe UI';}
            QLabel {color:#e9e3f7;background:transparent;}
            QToolButton {background:#302b44;color:#f4f0ff;border:1px solid #514665;border-radius:9px;padding:6px;}
            QToolButton:hover {background:#514065;border-color:#b79afa;}
            QToolButton:checked {background:#4c3d63;border:2px solid #b79afa;}
            QPushButton {background:#302b44;color:#e9e3f7;border:1px solid #514665;border-radius:7px;padding:8px;}
        """)
        self.selected_class=store.cfg.get(char.key,'',section='CharacterClasses')
        layout=QVBoxLayout(self);layout.setContentsMargins(20,18,20,18);layout.setSpacing(12)
        title=QLabel(char.name);title.setStyleSheet('font-size:21px;font-weight:600;');layout.addWidget(title)
        hint=QLabel('Choisis un emblème : le changement est enregistré immédiatement.');hint.setWordWrap(True);layout.addWidget(hint)
        grid=QGridLayout();grid.setSpacing(7);layout.addLayout(grid)
        self.class_buttons={}
        for i,cls in enumerate(sorted(store.classes)):
            button=QToolButton();button.setText(cls);button.setIcon(store.icon(cls));button.setIconSize(QSize(38,38))
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            button.setFixedSize(90,77);button.setCheckable(True);button.setChecked(store.class_for(char)==cls)
            button.setAccessibleName(f'Choisir {cls}');button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda checked=False,c=cls:self.choose(c))
            grid.addWidget(button,i//5,i%5);self.class_buttons[cls]=button
        bottom=QHBoxLayout()
        automatic=QPushButton('Détection automatique');automatic.clicked.connect(lambda:self.choose(''));bottom.addWidget(automatic)
        cancel=QPushButton('Annuler');cancel.clicked.connect(self.reject);bottom.addWidget(cancel);layout.addLayout(bottom)

    def choose(self,cls):
        self.selected_class=cls;self.accept()


from session_picker import CharacterSelector
