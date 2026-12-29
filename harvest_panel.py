"""Manual harvest planner and compact overlay; imports no Farm Router runtime."""
import json
from pathlib import Path
from uuid import uuid4
from PyQt6.QtCore import Qt, QThread, pyqtSignal, QSize
from PyQt6.QtGui import QIcon, QPixmap
from PyQt6.QtWidgets import (QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QListWidget, QListWidgetItem, QComboBox, QSpinBox, QFormLayout, QCheckBox,
    QScrollArea, QFrame)
from harvest_planner import HarvestCatalog, plan_circuit
from harvest_routes import SuggestedRoutes
from icons import svg_icon


class CheckListWidget(QListWidget):
    """The whole resource/job row toggles, including its icon and name."""
    def mousePressEvent(self, event):
        item = self.itemAt(event.position().toPoint())
        self._check_press = (item, item.checkState(), event.position().toPoint()) if (
            item and event.button() == Qt.MouseButton.LeftButton) else None
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        pressed = getattr(self, '_check_press', None)
        self._check_press = None
        item = self.itemAt(event.position().toPoint())
        super().mouseReleaseEvent(event)
        if (pressed and event.button() == Qt.MouseButton.LeftButton
                and item is pressed[0]
                and (event.position().toPoint() - pressed[2]).manhattanLength() < QApplication.startDragDistance()
                and item.flags() & Qt.ItemFlag.ItemIsEnabled
                and item.flags() & Qt.ItemFlag.ItemIsUserCheckable
                and item.checkState() == pressed[1]):
            # Native checkbox clicks have already toggled; do not toggle twice.
            item.setCheckState(Qt.CheckState.Unchecked if pressed[1] == Qt.CheckState.Checked else Qt.CheckState.Checked)


class ClickableLabel(QLabel):
    """Label that emits clicked on a left click (used to resend the current step)."""
    clicked = pyqtSignal()

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        if event.button() == Qt.MouseButton.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()


class PlanWorker(QThread):
    ready = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, catalog, selected, limits, parent, suggested=None, route_mode='automatic'):
        super().__init__(parent)
        self.arguments = catalog, selected
        self.limits = limits
        self.suggested,self.route_mode=suggested,route_mode

    def run(self):
        try:
            if self.route_mode=='suggested':
                if not self.suggested:raise ValueError('Trajets conseillés indisponibles ; choisis Calcul automatique.')
                plans=self.suggested.plans(*self.arguments)
            else:plans=[plan_circuit(*self.arguments, **self.limits)]
            self.ready.emit(plans)
        except Exception as e: self.failed.emit(str(e))


class HarvestOverlay(QWidget):
    nextRequested = pyqtSignal()
    resendRequested = pyqtSignal()
    stopped = pyqtSignal()

    def __init__(self, bundle, parent=None):
        super().__init__(parent, Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint)
        self.setWindowTitle('Récolte'); self.resize(300, 210)
        self.bundle = bundle
        self.setStyleSheet('QWidget {background:#171725;color:#f0f1ec;} '
                           'QPushButton {background:#b49aff;color:#14141f;padding:9px;border-radius:5px;font-weight:bold;}')
        layout = QVBoxLayout(self)
        self.position = ClickableLabel('Préparation du départ…')
        self.position.setStyleSheet('QLabel {font-size:15px;font-weight:bold;} QLabel:hover {color:#b49aff;text-decoration:underline;}')
        self.position.setCursor(Qt.CursorShape.PointingHandCursor)
        self.position.setToolTip('Clic : relancer le trajet vers cette étape (arrêt manuel ou bug). La position réelle n’est pas lue.')
        self.position.clicked.connect(self.resendRequested)
        layout.addWidget(self.position)
        self.progress = QLabel(); self.progress.setWordWrap(True); layout.addWidget(self.progress)
        self.scroll = QScrollArea(); self.scroll.setWidgetResizable(True); self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setMinimumHeight(65); layout.addWidget(self.scroll)
        self.next_button = QPushButton('Suivant'); self.next_button.clicked.connect(self.nextRequested); layout.addWidget(self.next_button)

    def show_step(self, stop, index, count, lap, selected):
        self.position.setText(f'Étape actuelle : [{stop["x"]},{stop["y"]}]  ↻')
        self.progress.setText(f'{stop["region"]} · Carte {index+1}/{count} · Tour {lap} · Suivant après ta récolte · clic sur l’étape pour relancer')
        contents = QWidget(); rows = QVBoxLayout(contents); rows.setContentsMargins(0,0,0,0)
        for name, qty in sorted(stop['resources'].items()):
            line = QHBoxLayout(); picture = QLabel(); pix = QPixmap(str(self.bundle/'data/harvest-icons'/f'{name}.png'))
            picture.setPixmap(pix.scaled(28,28,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
            picture.setFixedSize(30,30); line.addWidget(picture)
            label = QLabel(f'{name} ×{qty}' + ('  ✓' if name in selected else '')); label.setWordWrap(True)
            line.addWidget(label,1); rows.addLayout(line)
        self.scroll.setWidget(contents)

    def closeEvent(self, event):
        self.stopped.emit(); super().closeEvent(event)


class HarvestPanel(QWidget):
    commandRequested = pyqtSignal(str)
    modeChanged = pyqtSignal(bool)
    allAccountsChanged = pyqtSignal(bool)

    def __init__(self, bundle, data_dir, all_accounts=False, parent=None):
        super().__init__(parent)
        self.setStyleSheet('QListWidget::item {padding:4px;} '
                           'QListWidget::indicator,QCheckBox::indicator {width:14px;height:14px;border:1px solid #85829d;border-radius:3px;background:#28283e;} '
                           'QListWidget::indicator:checked,QCheckBox::indicator:checked {background:#b49aff;border-color:#d6c8ff;} '
                           'QListWidget::item:selected {background:#353154;}')
        self.bundle, self.data_dir = Path(bundle), Path(data_dir)
        self.path = self.data_dir/'harvest-settings.json'
        self.catalog = HarvestCatalog.load(self.bundle)
        self.suggested=None
        try:self.suggested=SuggestedRoutes.load(self.bundle)
        except (OSError,ValueError,KeyError,TypeError):pass  # automatic planning remains available
        self.saved = {}; self.warning = ''
        if self.path.exists():
            try:
                self.saved = json.loads(self.path.read_text(encoding='utf-8'))
                if not isinstance(self.saved,dict): raise ValueError('Format invalide')
                if not all(isinstance(self.saved.get(k,[]),list) and all(isinstance(x,str) for x in self.saved.get(k,[])) for k in ('jobs','resources')): raise ValueError('Sélection invalide')
                for key in ('max_hop',):
                    if key in self.saved and type(self.saved[key]) is not int: raise ValueError('Limite invalide')
            except (ValueError, OSError, TypeError):
                backup = self.path.with_name(self.path.name+'.invalid-'+uuid4().hex[:8])
                self.path.rename(backup); self.saved = {}; self.warning = 'Anciens réglages illisibles conservés dans une sauvegarde.'
        self.plans=[]; self.plan=None; self.index=-1; self.first=0; self.lap=1
        self.active=False; self.pending=None; self.worker=None; self._loading=True
        # Fenêtre indépendante (sans parent) : reste au premier plan même si la fenêtre principale est réduite.
        self.overlay = HarvestOverlay(self.bundle, None)
        self.overlay.nextRequested.connect(self.next_step); self.overlay.resendRequested.connect(self.resend_step); self.overlay.stopped.connect(self.stop)
        layout = QVBoxLayout(self); layout.setContentsMargins(14,14,14,14); layout.setSpacing(12)
        title = QLabel('Métiers'); title.setObjectName('title'); layout.addWidget(title)
        intro = QLabel('Choisis tes métiers et ressources, puis calcule le circuit : il enchaîne toutes les zones en /travel. Chaque déplacement se lance avec un clic.')
        intro.setObjectName('hint'); intro.setWordWrap(True); layout.addWidget(intro)

        # ---- carte "sélection" : métiers/ressources + réglages du parcours ----
        select_card = QFrame(); select_card.setObjectName('card')
        select_lay = QVBoxLayout(select_card); select_lay.setContentsMargins(12,10,12,10); select_lay.setSpacing(8)
        choices = QHBoxLayout()
        left = QVBoxLayout(); left.addWidget(QLabel('1 · Métiers')); self.jobs = CheckListWidget(); self.jobs.setMaximumWidth(175); left.addWidget(self.jobs)
        right = QVBoxLayout(); right.addWidget(QLabel('2 · Ressources')); self.resources = CheckListWidget(); self.resources.setIconSize(QSize(26,26)); right.addWidget(self.resources)
        choices.addLayout(left); choices.addLayout(right,1); select_lay.addLayout(choices,1)
        for job in dict.fromkeys(r['job'] for r in self.catalog.resources):
            item=QListWidgetItem(job); item.setFlags(item.flags()|Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if job in self.saved.get('jobs',[]) else Qt.CheckState.Unchecked); self.jobs.addItem(item)
        self.jobs.itemChanged.connect(self.jobs_changed); self.resources.itemChanged.connect(self.selection_changed)
        modes=QHBoxLayout();modes.addWidget(QLabel('Parcours'))
        self.route_mode=QComboBox();self.route_mode.addItem('Trajet conseillé','suggested');self.route_mode.addItem('Calcul automatique','automatic')
        saved_mode=self.saved.get('route_mode','automatic')
        self.route_mode.setCurrentIndex(0 if saved_mode=='suggested' else 1)
        self.route_mode.currentIndexChanged.connect(self.route_mode_changed);modes.addWidget(self.route_mode,1);select_lay.addLayout(modes)
        self.mode_hint=QLabel();self.mode_hint.setObjectName('hint');self.mode_hint.setWordWrap(True);select_lay.addWidget(self.mode_hint)
        limits = QHBoxLayout()
        self.hop = self._spin(1,8,self.saved.get('max_hop',4))
        limits.addWidget(QLabel('Cartes proches : jusqu’à')); limits.addWidget(self.hop); limits.addWidget(QLabel('cartes d’écart')); limits.addStretch()
        self.hop.valueChanged.connect(self.selection_changed)
        select_lay.addLayout(limits)
        hint = QLabel('Les cartes proches sont terminées d’abord, toujours au plus proche, puis direction le groupe suivant, toutes régions confondues.')
        hint.setObjectName('hint');hint.setWordWrap(True);select_lay.addWidget(hint)
        self.hop.setToolTip('Écart maximal entre deux cartes d’un même groupe. Un groupe est terminé avant de partir vers le suivant.')
        self.all_accounts = QCheckBox('Récolte · agir sur tous les personnages')
        self.all_accounts.setChecked(all_accounts); self.all_accounts.toggled.connect(self.allAccountsChanged); select_lay.addWidget(self.all_accounts)
        self.all_accounts.setToolTip('En mode récolte : déplacements et clic molette pour tous les comptes si activé, sinon pour le principal.')
        self.calculate = QPushButton('  Calculer le circuit'); self.calculate.setObjectName('primary')
        self.calculate.setIcon(svg_icon('search')); self.calculate.setIconSize(QSize(16,16))
        self.calculate.clicked.connect(self.calculate_plans); select_lay.addWidget(self.calculate)
        layout.addWidget(select_card)

        # ---- carte "résultat" : boucle calculée + démarrage ----
        result_card = QFrame(); result_card.setObjectName('card')
        result_lay = QVBoxLayout(result_card); result_lay.setContentsMargins(12,10,12,10); result_lay.setSpacing(8)
        self.summary = QLabel('Sélectionne tes ressources pour calculer un circuit.'); self.summary.setWordWrap(True); result_lay.addWidget(self.summary)
        self.preview = QListWidget(); self.preview.setMaximumHeight(180); result_lay.addWidget(self.preview)
        self.preview.setToolTip('Sélectionne une étape pour démarrer le circuit à cet endroit ; sinon il part de la première.')
        actions = QHBoxLayout(); actions.setSpacing(8)
        self.start_button=QPushButton('  Démarrer'); self.start_button.setObjectName('primary')
        self.start_button.setIcon(svg_icon('play')); self.start_button.setIconSize(QSize(16,16))
        self.start_button.clicked.connect(self.start)
        self.stop_button=QPushButton('  Arrêter'); self.stop_button.setObjectName('danger')
        self.stop_button.setIcon(svg_icon('x-circle')); self.stop_button.setIconSize(QSize(16,16))
        self.stop_button.clicked.connect(self.stop)
        actions.addWidget(self.start_button); actions.addWidget(self.stop_button); result_lay.addLayout(actions)
        layout.addWidget(result_card)

        self.notice=QLabel(self.warning or 'Positions statiques de Farm Router · quantités recensées, disponibilité en jeu non suivie.')
        self.notice.setObjectName('hint'); self.notice.setWordWrap(True); layout.addWidget(self.notice)
        self.jobs_changed(); self._loading=False; self.update_mode_controls();self.update_buttons()

    @staticmethod
    def _spin(low, high, value):
        spin=QSpinBox();spin.setRange(low,high);spin.setValue(value);return spin

    @staticmethod
    def checked(widget):
        return [widget.item(i).text() for i in range(widget.count()) if widget.item(i).checkState()==Qt.CheckState.Checked]

    def notify(self, text): self.notice.setText(text)

    def update_mode_controls(self):
        automatic=self.route_mode.currentData()=='automatic'
        self.hop.setEnabled(automatic)
        self.calculate.setText('Calculer le circuit' if automatic else 'Préparer le trajet conseillé')
        self.mode_hint.setText('Un seul circuit avec toutes les cartes de tes ressources, dans toutes les zones.' if automatic else 'Circuits Frigost vérifiés : Frostiz, Tremble, Perce-Neige, seuls ou combinés. Toutes les cartes de récolte sont conservées.')

    def route_mode_changed(self):
        self.update_mode_controls();self.selection_changed()

    def jobs_changed(self):
        selected = set(self.checked(self.resources)) if not self._loading else set(self.saved.get('resources',[]))
        jobs = set(self.checked(self.jobs)); self.resources.blockSignals(True); self.resources.clear()
        for r in self.catalog.resources:
            if r['job'] not in jobs: continue
            item=QListWidgetItem(QIcon(str(self.bundle/'data/harvest-icons'/r['icon'])),r['name'])
            item.setFlags(item.flags()|Qt.ItemFlag.ItemIsUserCheckable)
            if r['name'] not in self.catalog.available:
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEnabled)
                item.setToolTip('Aucune position de surface exploitable dans les données importées.')
            item.setCheckState(Qt.CheckState.Checked if r['name'] in selected and r['name'] in self.catalog.available else Qt.CheckState.Unchecked)
            self.resources.addItem(item)
        self.resources.blockSignals(False)
        if not self._loading: self.selection_changed()

    def selection_changed(self, *_):
        if self._loading:return
        self.stop();self.plans=[];self.plan=None;self.preview.clear()
        self.summary.setText('Sélection modifiée : recalcule le circuit.');self.save();self.update_buttons()

    def save(self):
        data=dict(jobs=self.checked(self.jobs),resources=self.checked(self.resources),max_hop=self.hop.value(),route_mode=self.route_mode.currentData())
        self.data_dir.mkdir(parents=True,exist_ok=True);temp=self.path.with_suffix('.tmp')
        temp.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8');temp.replace(self.path)

    def calculate_plans(self):
        selected=self.checked(self.resources)
        if not selected:self.notify('Choisis au moins une ressource.');return
        if self.worker and self.worker.isRunning():return
        self._fallback_reason = ''
        if self.route_mode.currentData() == 'suggested' and not (
                self.suggested and any(set(p['resources']) == set(selected) for p in self.suggested.data['profiles'])):
            self._fallback_reason = 'Aucun trajet conseillé pour cette sélection : calcul automatique utilisé. '
            # Block the change handler so the existing selection is preserved.
            self.route_mode.blockSignals(True)
            self.route_mode.setCurrentIndex(self.route_mode.findData('automatic'))
            self.route_mode.blockSignals(False)
            self.update_mode_controls()
        self.stop();self.save()
        self.jobs.setEnabled(False);self.resources.setEnabled(False)
        self.route_mode.setEnabled(False)
        self.hop.setEnabled(False)
        self.calculate.setEnabled(False);self.start_button.setEnabled(False)
        self.notify('Préparation du trajet conseillé…' if self.route_mode.currentData()=='suggested' else 'Calcul du circuit sur toutes les zones…')
        limits=dict(max_hop=self.hop.value())
        self.worker=PlanWorker(self.catalog,selected,limits,self,self.suggested,self.route_mode.currentData())
        self.worker.ready.connect(self.plans_ready);self.worker.failed.connect(self.calculation_failed)
        self.worker.finished.connect(self.calculation_finished);self.worker.start()

    def plans_ready(self, plans):
        self.plans=plans;self.choose_plan(0)
        self.notify(getattr(self, '_fallback_reason', '') + ('Trajet conseillé contrôlé contre ta base ; toutes les cartes sélectionnées de Frigost sont incluses.' if self.route_mode.currentData()=='suggested' else 'Toutes les cartes de tes ressources sont incluses ; distances estimées. Sélectionne une étape pour démarrer ailleurs.'))

    def calculation_failed(self, text):
        self.plans=[];self.plan=None;self.preview.clear();self.summary.setText('Aucun circuit calculé.');self.notify(text)

    def calculation_finished(self):
        self.jobs.setEnabled(True);self.resources.setEnabled(True)
        self.route_mode.setEnabled(True);self.update_mode_controls()
        self.calculate.setEnabled(True);self.update_buttons()

    def choose_plan(self, index):
        self.stop();self.plan=self.plans[index] if 0<=index<len(self.plans) else None;self.preview.clear()
        if self.plan:
            p=self.plan
            regions=len({s['region'] for s in p.stops})
            text=f'{p.mode} · {len(p.stops)} cartes · {sum(p.resources.values())} points · {regions} région{"s" if regions>1 else ""} · trajet ≈ {p.length} cartes. '+p.reason
            if p.missing:text+=' Sans position connue : '+', '.join(p.missing)+'.'
            self.summary.setText(text)
            for i,s in enumerate(p.stops):
                selected=[f'{n} ×{q}' for n,q in s['resources'].items() if n in p.resources]
                self.preview.addItem(f'{i+1}. [{s["x"]},{s["y"]}] {s["region"]} · '+', '.join(selected))
        self.update_buttons()

    def start(self):
        if not self.plan or self.pending:return
        chosen=self.preview.selectedIndexes()
        self.index=-1;self.first=chosen[0].row() if chosen else 0
        self.lap=1;self.active=True;self.modeChanged.emit(True)
        self.overlay.position.setText('Départ du circuit…');self.overlay.progress.setText('Envoi du trajet vers la première étape')
        self.overlay.scroll.setWidget(QWidget())
        self.overlay.show();self.overlay.raise_();self._request(self.first,True)

    def _request(self, index, initial=False, resend=False):
        if self.pending or not self.plan:return
        command=self.plan.command_at(index)
        self.pending=(command,index,initial,resend);self.update_buttons();self.commandRequested.emit(command)

    def complete(self, command, success):
        if not self.pending or self.pending[0]!=command:return
        _,index,initial,resend=self.pending;self.pending=None
        if success and self.active:
            if not initial and not resend and index==self.first:self.lap+=1
            self.index=index
            self.overlay.show_step(self.plan.stops[index],index,len(self.plan.stops),self.lap,self.plan.resources)
            self.notify(f'Étape {index+1}/{len(self.plan.stops)} envoyée. Clique Suivant après la récolte.')
        elif not success:
            self.notify('Trajet non envoyé à tous les destinataires : étape conservée, réessaie.')
            self.overlay.progress.setText('Envoi incomplet · étape conservée · réessaie')
            if self.index<0:self.stop()
        self.update_buttons()

    def next_step(self):
        if self.active and self.index>=0 and not self.pending:self._request((self.index+1)%len(self.plan.stops))

    def resend_step(self):
        """Resend the trajectory to the current step (manual stop or bugged travel)."""
        if not self.active or self.pending or not self.plan:return
        if self.index<0:self._request(self.first,True)
        else:self._request(self.index,resend=True)

    def stop(self):
        self.active=False;self.modeChanged.emit(False);self.overlay.hide();self.update_buttons()

    def update_buttons(self):
        if not hasattr(self,'start_button'):return
        busy=self.pending is not None or bool(self.worker and self.worker.isRunning())
        self.start_button.setEnabled(self.plan is not None and not busy and not self.active)
        self.stop_button.setEnabled(self.active)
        self.overlay.next_button.setEnabled(self.active and self.index>=0 and not busy)
