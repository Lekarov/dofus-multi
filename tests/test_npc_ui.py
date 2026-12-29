"""Qt smoke tests: no real hooks, clipboard writes or game-window input."""
import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from pathlib import Path
from types import SimpleNamespace
import importlib
import pytest
from PyQt6.QtWidgets import QApplication
from PyQt6.QtTest import QTest
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFontDatabase, QFont
from npc_panel import NpcPanel


@pytest.fixture(scope='module')
def app():
    application=QApplication.instance() or QApplication([])
    # The offscreen Qt plugin has no Windows font discovery. Load the OS font for visual QA.
    for name in ['segoeui.ttf','seguisym.ttf','seguiemj.ttf']:
        font=Path('C:/Windows/Fonts')/name
        if font.exists():QFontDatabase.addApplicationFont(str(font))
    application.setFont(QFont('Segoe UI',9))
    yield application


@pytest.fixture
def panel(app,tmp_path,monkeypatch):
    monkeypatch.setenv('DOFUSMULTI_OFFLINE','1')
    widget=NpcPanel(Path(__file__).parents[1],tmp_path)
    widget.resize(760,760);widget.show();app.processEvents()
    yield widget
    widget.close();widget.deleteLater();app.processEvents()


def test_search_copy_modes_profiles_and_favorites(panel,app):
    copied=[];sent=[];panel.copyRequested.connect(copied.append);panel.sendRequested.connect(lambda *args:sent.append(args))
    panel.search.setText('meriana');QTest.qWait(150)
    assert panel.results and panel.table.topLevelItemCount()
    panel.copy_selected();assert copied[-1].startswith('/travel ')
    panel.toggle_selected_favorite();assert len(panel.store.profile['favorites'])==1
    panel.store.add_profile('Autre équipe');panel.refresh_profiles();panel.refresh_favorites()
    assert not panel.store.profile['favorites']
    panel.mode.setCurrentText('Nom');panel.copy_selected();assert not copied[-1].startswith('/')
    assert not panel.send_button.isEnabled()
    panel.mode.setCurrentText('Trajet');panel.send_selected(False);assert sent[-1][1] is False
    panel.search.setText('[-55,15]');QTest.qWait(150);assert panel.results
    assert all((p.x,p.y)==(-55,15) for p in panel.results)
    panel.search.setText('ZZZ-no-such-character');QTest.qWait(150);assert not panel.results
    assert not panel.copy_button.isEnabled()


def test_keyboard_and_custom_place(panel,app):
    key=panel.store.put_custom('Mon atelier',4,-18);panel.store.toggle_favorite(key);panel.refresh_favorites()
    copied=[];panel.copyRequested.connect(copied.append);panel.search.setFocus()
    QTest.keyClick(panel.search,Qt.Key.Key_1);assert copied and '/travel 4,-18' in copied[-1]
    panel.search.setText('4,');QTest.keyClick(panel.search,Qt.Key.Key_1);assert panel.search.text()=='4,1'
    previous=panel.mode.currentIndex();QTest.keyClick(panel.search,Qt.Key.Key_Tab);assert panel.mode.currentIndex()!=(previous)
    QTest.keyClick(panel.search,Qt.Key.Key_Escape);assert panel.search.text()==''
    panel.refresh_results();before=panel.table.indexOfTopLevelItem(panel.table.currentItem())
    QTest.keyClick(panel.search,Qt.Key.Key_Down);assert panel.table.indexOfTopLevelItem(panel.table.currentItem())==before+1


def test_catalog_cache_corruption_falls_back_to_bundle(app,tmp_path,monkeypatch):
    monkeypatch.setenv('DOFUSMULTI_OFFLINE','1');(tmp_path/'npc-catalog.json').write_text('{bad',encoding='utf-8')
    p=NpcPanel(Path(__file__).parents[1],tmp_path)
    assert p.catalog.npc_count==6472 and p.store.warning
    assert (tmp_path/'npc-catalog.json').read_text(encoding='utf-8')=='{bad'
    p.close();p.deleteLater()


@pytest.fixture
def main_window(app,tmp_path,monkeypatch):
    monkeypatch.setenv('DOFUSMULTI_DATA_DIR',str(tmp_path));monkeypatch.setenv('DOFUSMULTI_OFFLINE','1')
    main=importlib.import_module('main')
    monkeypatch.setattr(main.appdata,'APP_DATA_DIR',tmp_path);monkeypatch.setattr(main,'CONFIG_PATH',tmp_path/'test.ini')
    monkeypatch.setattr(main,'InputHooks',lambda *_:SimpleNamespace(set_middle_click=lambda *_:None,set_contextual_hotkeys=lambda *_:None,observe_escape=lambda *_:None,close=lambda:None))
    monkeypatch.setattr(main.winapi,'list_windows',lambda:[])
    for name in ['add_clipboard_listener','remove_clipboard_listener','register_pnj_hotkey','unregister_pnj_hotkey']:
        monkeypatch.setattr(main.winapi,name,lambda *_:True)
    clipboard={'text':'avant','sequence':1}
    def set_clip(text):clipboard.update(text=text,sequence=clipboard['sequence']+1);return True
    monkeypatch.setattr(main.winapi,'set_clipboard_text',set_clip);monkeypatch.setattr(main.winapi,'get_clipboard_text',lambda:clipboard['text'])
    monkeypatch.setattr(main.winapi,'clipboard_sequence',lambda:clipboard['sequence'])
    w=main.MainWindow();w.show();app.processEvents()
    yield main,w,clipboard
    w.close();w.deleteLater();app.processEvents()


def test_main_tabs_copy_does_not_auto_send_and_shortcut(main_window,app,monkeypatch):
    main,w,clipboard=main_window
    assert w.tabs.count()==7 and w.tabs.currentIndex()==0
    w.copy_npc_text('/travel 4,-18');assert clipboard['text']=='/travel 4,-18'
    monkeypatch.setattr(main.threading,'Thread',lambda *args,**kwargs:pytest.fail('Copy triggered game input'))
    w.chars=[SimpleNamespace(hwnd=100,key='main')]
    w._on_clipboard_update();assert not w._travel_busy
    w.toggle_pnj_window();assert w.tabs.currentIndex()==3 and w.isVisible()
    w.toggle_pnj_window();assert not w.isVisible()
    w.toggle_pnj_window();assert w.isVisible()
    w.tabs.setCurrentIndex(0);assert w.windowOpacity()==1


def test_cycle_short_and_hold_go_directly_to_current_leader(main_window,monkeypatch):
    main,w,_ = main_window
    w.chars = [SimpleNamespace(hwnd=h,key=str(h)) for h in [100,200,300]]
    active = [200]; calls = []
    monkeypatch.setattr(main.winapi,'foreground',lambda:active[0])
    monkeypatch.setattr(main.winapi,'is_window',lambda h:True)
    def activate(h): calls.append(h); active[0] = h
    monkeypatch.setattr(main.winapi,'fast_activate',activate)
    w._cycle_pressed()
    assert calls == []
    w._cycle_released()
    assert calls == [300]
    w._cycle_pressed()
    QTest.qWait(main.CYCLE_HOLD_MS + 70)
    assert calls == [300,100]
    QTest.qWait(100)
    w._cycle_released()
    assert calls == [300,100]  # no extra cycle after holding
    w.chars = [w.chars[1],w.chars[0],w.chars[2]]
    w._cycle_pressed()
    QTest.qWait(main.CYCLE_HOLD_MS + 70)
    w._cycle_released()
    assert calls == [300,100,200]  # follows the configured order


@pytest.mark.parametrize('held', [False,True])
def test_cycle_does_not_steal_focus_from_other_apps(main_window,monkeypatch,held):
    main,w,_ = main_window
    w.chars = [SimpleNamespace(hwnd=100,key='leader')]
    monkeypatch.setattr(main.winapi,'foreground',lambda:999)
    monkeypatch.setattr(main.winapi,'is_window',lambda h:True)
    monkeypatch.setattr(main.winapi,'fast_activate',lambda h:pytest.fail('Focus stolen'))
    w._cycle_pressed()
    if held: QTest.qWait(main.CYCLE_HOLD_MS + 70)
    w._cycle_released()


def test_removed_combat_ui_and_shortcuts(main_window):
    main,w,_ = main_window
    assert not hasattr(w,'watcher') and not hasattr(w,'popup_watcher')
    assert 0x77 not in w._static_hotkey_actions and 0x78 not in w._static_hotkey_actions
    assert all('FIN DE TOUR' not in label.text() for label in w.findChildren(main.QLabel))
    assert all('combat' not in box.text().lower() for box in w.findChildren(main.QCheckBox))


def test_selector_default_custom_key_conflicts_and_safe_selection(main_window,monkeypatch):
    main,w,_=main_window
    assert w.selector_key=='é'
    actions=[]
    monkeypatch.setattr(w.hooks,'set_contextual_hotkeys',lambda mapping,context:actions.append(mapping))
    w.register_hotkeys()
    assert w._selector_binding('é')[1][0] in actions[-1]
    w.selector_key_edit.setText('F6');w.save_selector_key()
    assert w.selector_key=='é'  # existing global action protected
    w.cfg.set_key('mule','Ctrl+K')
    w.selector_key_edit.setText('Ctrl+K');w.save_selector_key()
    assert w.selector_key=='é'
    w.selector_key_edit.setText('Ctrl+F8');w.save_selector_key()
    assert w.cfg.get('CharacterSelectorHoldKey')=='Ctrl+F8'
    assert actions[-1][0x77][0][0]  # modifiers registered
    monkeypatch.setattr(main.winapi,'list_windows',lambda:[(100,'DofCharacter - Cra - Dofus'),(200,'Mule - Iop - Dofus')])
    w.refresh(force=True)
    activated=[]
    monkeypatch.setattr(main.winapi,'is_window',lambda h:True)
    monkeypatch.setattr(main.winapi,'fast_activate',activated.append)
    w.select_character('dofcharacter');assert activated==[100]
    monkeypatch.setattr(main.winapi,'list_windows',lambda:[(200,'Mule - Iop - Dofus')])
    w.select_character('dofcharacter');assert activated==[100]  # stale tile does nothing
    w._npc_route_busy=True
    w.select_character('mule');assert activated==[100]
    w._npc_route_busy=False


def test_customization_saves_character_class_without_losing_pending_keys(main_window,monkeypatch):
    main,w,_=main_window
    monkeypatch.setattr(main.winapi,'list_windows',lambda:[(100,'DofCharacter - Dofus')])
    w.refresh(force=True);w.rows[0].key.setText('Ctrl+E')
    def accept(dialog):
        dialog.selected_class='Cra'
        return main.QDialog.DialogCode.Accepted
    monkeypatch.setattr(main.AppearanceDialog,'exec',accept)
    w.rows[0].chip.click()
    assert w.cfg.get('dofcharacter',section='CharacterClasses')=='Cra'
    assert not w.cfg.get('dofcharacter',section='CharacterPortraits')
    assert w.appearances.class_for(w.chars[0])=='Cra'
    assert w.rows[0].chip.text()=='Cra'
    assert w.chars[0].cls==''  # retain the actual detected class for automatic mode
    assert w.rows[0].key.text()=='Ctrl+E'


def test_selector_reserved_keys_and_restore_only_connected_session(main_window,monkeypatch,app):
    main,w,_=main_window
    for key in ['esc','enter','left','1','F6','Ctrl+Alt+P']:
        assert w._selector_key_conflict(key)
    assert not w._selector_key_conflict('Ctrl+Space')
    monkeypatch.setattr(main.winapi,'list_windows',lambda:[(100,'DofCharacter - Cra - Dofus')])
    monkeypatch.setattr(main.winapi,'foreground',lambda:100)
    monkeypatch.setattr(main.winapi,'is_window',lambda h:True)
    activated=[];monkeypatch.setattr(main.winapi,'fast_activate',activated.append)
    w.toggle_character_selector();app.processEvents()
    assert w.character_selector.isVisible()
    w.character_selector.dismiss();assert activated==[100]
    monkeypatch.setattr(main.winapi,'list_windows',lambda:[])
    w.restore_selector_session();assert activated==[100]
    w.save_selector_opacity(72)
    assert w.cfg.get('CharacterSelectorOpacity')=='72'
    assert w.character_selector.background_opacity==72


def test_selector_hold_release_fast_tap_and_selection(main_window,monkeypatch,app):
    main,w,_=main_window
    monkeypatch.setattr(main.winapi,'list_windows',lambda:[(100,'DofCharacter - Cra - Dofus'),(200,'Mule - Iop - Dofus')])
    monkeypatch.setattr(main.winapi,'foreground',lambda:100)
    monkeypatch.setattr(main.winapi,'is_window',lambda h:True)
    activated=[];monkeypatch.setattr(main.winapi,'fast_activate',activated.append)
    taps=[];monkeypatch.setattr(main.winapi,'send_vk',taps.append)
    w.refresh(force=True)
    assert w.selector_hold_ms==250 and w.selector_hold_edit.value()==250
    w.selector_hold_edit.setValue(700)
    assert w.cfg.get('CharacterSelectorHoldMs')=='700'
    w._selector_pressed();assert w._selector_hold_timer.interval()==700
    w._selector_hold_timer.stop();w._selector_held=False
    w._selector_pressed();app.processEvents()
    assert not w.character_selector.isVisible() and w._selector_hold_timer.isActive()
    w._selector_released();app.processEvents()
    # short tap: nothing shown, the key is replayed to the game for the spell shortcut
    assert not w.character_selector.isVisible() and not activated
    assert taps==[w._selector_binding('é')[1][0]]
    w._selector_pressed();w._selector_hold_timer.stop();w._selector_hold_elapsed();app.processEvents()
    assert w.character_selector.isVisible()
    w._selector_released();app.processEvents()
    assert not w.character_selector.isVisible() and activated==[100]
    assert len(taps)==1  # long hold is never replayed
    w._selector_pressed();w._selector_hold_timer.stop();w._selector_hold_elapsed();app.processEvents()
    w.character_selector.choose('mule')
    assert activated==[100,200]
    w._selector_released();app.processEvents()
    assert activated==[100,200]  # release after a click must not return to the old session
    monkeypatch.setattr(main.winapi,'foreground',lambda:999)
    w._selector_pressed();w._selector_hold_timer.stop();w._selector_hold_elapsed();app.processEvents()
    assert not w.character_selector.isVisible()
    w._selector_released();app.processEvents()


def test_selector_drag_reorders_and_persists(main_window,monkeypatch,app):
    main,w,_=main_window
    monkeypatch.setattr(main.winapi,'list_windows',lambda:[(100,'Democharacter - Cra - Dofus'),(200,'Mule - Iop - Dofus'),(300,'Tank - Sacrieur - Dofus')])
    monkeypatch.setattr(main.winapi,'foreground',lambda:100)
    monkeypatch.setattr(main.winapi,'is_window',lambda h:True)
    activated=[];monkeypatch.setattr(main.winapi,'fast_activate',activated.append)
    w.refresh(force=True);before=[c.key for c in w.chars]
    w.toggle_character_selector();app.processEvents()
    picker=w.character_selector;assert picker.isVisible()
    first,last=picker.tiles[0],picker.tiles[-1]
    QTest.mousePress(first,Qt.MouseButton.LeftButton,pos=first.rect().center())
    from PyQt6.QtCore import QPoint
    target=first.mapFromGlobal(last.mapToGlobal(last.rect().center()))+QPoint(40,0)
    QTest.mouseMove(first,first.rect().center()+QPoint(20,0));QTest.mouseMove(first,target)
    QTest.mouseRelease(first,Qt.MouseButton.LeftButton,pos=target)
    app.processEvents()
    assert not activated  # a drag never activates a session
    assert picker.keys==before[1:]+before[:1]
    assert [c.key for c in w.chars]==picker.keys
    assert w.cfg.get('CharacterOrder').split(',')[:3]==picker.keys
    assert picker.tiles[0].leader and picker.tiles[0].number==1
    picker.dismiss();app.processEvents()


def test_selector_hold_hook_is_press_release_and_captures_ampersand(main_window,monkeypatch,app):
    main,w,_=main_window
    mappings=[]
    monkeypatch.setattr(w.hooks,'set_contextual_hotkeys',lambda m,c:mappings.append(m))
    w.register_hotkeys();vk=w._selector_binding('é')[1][0]
    assert isinstance(mappings[-1][vk][0][1],main.PressReleaseAction)
    QTest.keyClick(w.selector_key_edit,Qt.Key.Key_Eacute)
    assert w.selector_key_edit.text()=='é'
    QTest.keyClick(w.selector_key_edit,Qt.Key.Key_Ampersand)
    assert w.selector_key_edit.text()=='&'


def test_ampersand_has_priority_over_top_row_one_without_changing_numpad(main_window,monkeypatch):
    main,w,_=main_window
    w.cfg.set_key('demo','2');w.locked=False
    w.trade_single_key='2'
    mappings=[]
    monkeypatch.setattr(w.hooks,'set_contextual_hotkeys',lambda m,c:mappings.append(m))
    w.register_hotkeys();vk=w._selector_binding('é')[1][0]
    assert not w._selector_key_conflict('é')
    assert len(mappings[-1][vk])==1
    assert isinstance(mappings[-1][vk][0][1],main.PressReleaseAction)
    assert 0x62 in mappings[-1] and not isinstance(mappings[-1][0x62][0][1],main.PressReleaseAction)
    assert w.cfg.keys()=={'demo':'2'} and w.trade_single_key=='2'


def test_explicit_dispatch_and_clipboard_restore(main_window,monkeypatch):
    main,w,clipboard=main_window;started=[]
    monkeypatch.setattr(main.threading,'Thread',lambda **kwargs:SimpleNamespace(start=lambda:started.append(kwargs)))
    w.chars=[SimpleNamespace(hwnd=100),SimpleNamespace(hwnd=200)]
    w.send_npc_route('/travel 3,-17',True)
    assert len(started)==1 and len(started[0]['args'][0])==2
    w.send_npc_route('/travel 1,2',False);assert len(started)==1  # busy guard
    calls=[]
    monkeypatch.setattr(w,'_npc_clip_set',w._npc_clip_set_slot);monkeypatch.setattr(w,'_clip_get',lambda:clipboard['text'])
    monkeypatch.setattr(w,'_activate_and_wait',lambda hwnd,ms:True)
    monkeypatch.setattr(main.winapi,'is_window',lambda hwnd:True)
    for name in ['click_chat_input','send_paste','send_enter','fast_activate']:
        monkeypatch.setattr(main.winapi,name,lambda *args,n=name:calls.append((n,args)))
    monkeypatch.setattr(main.time,'sleep',lambda *_:None)
    w._npc_route_worker(*started[0]['args'])
    assert clipboard['text']=='avant'
    assert len([c for c in calls if c[0]=='send_enter'])==2
    assert not w._npc_route_busy and not w._travel_busy
    assert calls[-1]==('fast_activate',(100,))


def test_gui_preview(main_window,app,tmp_path):
    _,w,_=main_window;w.tabs.setCurrentIndex(3);w.resize(850,790)
    w.npc_panel.search.setText('meriana');QTest.qWait(150)
    artifact=tmp_path/'visuals';artifact.mkdir()
    assert w.grab().save(str(artifact/'npc-panel.png'))
    w.tabs.setCurrentIndex(0);app.processEvents();assert w.grab().save(str(artifact/'overlay-preserved.png'))


def test_other_actions_do_not_overlap_npc_route(main_window,monkeypatch):
    main,w,_=main_window
    monkeypatch.setattr(main.threading,'Thread',lambda *args,**kwargs:pytest.fail('Overlapping game action'))
    w._npc_route_busy=True
    try:
        for action in [w.paste_everywhere,w.escape_everywhere,w.invite_group,w.trade_with_main,w.trade_single_fire,w.close_all_accounts,w._cycle]:action()
        w.trade_with_specific('test');w._switch_to('test');w._on_middle_click(0,0)
    finally:w._npc_route_busy=False


def test_zaap_tool_is_gone_and_old_settings_still_load(main_window, tmp_path):
    import json
    _, w, _ = main_window
    tabs = [w.tabs.tabText(i).strip() for i in range(w.tabs.count())]
    assert tabs == ['Accueil', 'Paramètres', 'Guide', 'PNJ', 'Donjons', 'Quêtes', 'Métiers']
    assert not hasattr(w, 'zaap_panel') and 'zaap' not in w.travel_overlay.mode_buttons
    assert not w.send_npc_route('/zaap 5,-18')
    old = tmp_path/'old'; old.mkdir()
    (old/'npc-settings.json').write_text(json.dumps({'profile': 'main', 'mode': '/zaap', 'zaapDefault': True,
        'profiles': [{'id': 'main', 'name': 'Principal', 'favorites': ['npc:1:10']}]}), encoding='utf-8')
    p = NpcPanel(Path(__file__).parents[1], old)
    assert not p.store.warning and p.mode.currentText() == 'Trajet'
    assert p.store.profile['favorites'] == ['npc:1:10']
    p.close(); p.deleteLater()


def prepare_harvest(p):
    from harvest_planner import plan_circuit
    for i in range(p.jobs.count()):
        if p.jobs.item(i).text()=='Alchimiste':p.jobs.item(i).setCheckState(Qt.CheckState.Checked)
    for i in range(p.resources.count()):
        if p.resources.item(i).text() in ('Ortie','Sauge'):p.resources.item(i).setCheckState(Qt.CheckState.Checked)
    p.plans_ready([plan_circuit(p.catalog,['Ortie','Sauge'])])


def test_harvest_selection_calculation_and_persistence(main_window,app):
    _,w,_=main_window;p=w.harvest_panel
    item=next(p.jobs.item(i) for i in range(p.jobs.count()) if p.jobs.item(i).text()=='Alchimiste')
    item.setCheckState(Qt.CheckState.Checked)
    assert p.resources.count()>0
    names={p.resources.item(i).text() for i in range(p.resources.count())}
    assert 'Ortie' in names and 'Fer' not in names
    for i in range(p.resources.count()):
        if p.resources.item(i).text() in ('Ortie','Sauge'):p.resources.item(i).setCheckState(Qt.CheckState.Checked)
    p.calculate_plans()
    for _ in range(100):
        QTest.qWait(25)
        if p.calculate.isEnabled():break
    assert p.plans and p.plan and p.start_button.isEnabled()
    assert p.preview.count()==len(p.plan.stops)
    import json
    saved=json.loads(p.path.read_text(encoding='utf-8'))
    assert saved['resources']==['Ortie','Sauge']
    p.hop.setValue(3);assert not p.plan and not p.start_button.isEnabled()


def test_harvest_dispatch_progress_failure_and_loop(main_window,app,monkeypatch):
    main,w,_=main_window;p=w.harvest_panel;prepare_harvest(p)
    started=[]
    monkeypatch.setattr(main.threading,'Thread',lambda **kwargs:SimpleNamespace(start=lambda:started.append(kwargs)))
    w.chars=[SimpleNamespace(hwnd=100),SimpleNamespace(hwnd=200)]
    p.start();assert p.pending and p.index==-1 and w.harvest_active
    assert len(started[-1]['args'][0])==1
    first_command=p.pending[0]
    assert first_command==p.plan.command_at(0)
    w._npc_route_busy=w._travel_busy=False;w.sig_route_done.emit(first_command,True)
    assert p.index==0 and p.overlay.next_button.isEnabled()
    p.all_accounts.setChecked(True)
    assert w.harvest_all and w.cb_harvest.isChecked()
    p.overlay.next_button.click();assert len(started[-1]['args'][0])==2
    command=p.pending[0];before=len(started);p.next_step();assert len(started)==before
    w._npc_route_busy=w._travel_busy=False;w.sig_route_done.emit(command,False)
    assert p.index==0 and not p.pending
    for _ in range(len(p.plan.stops)):
        p.next_step();command=p.pending[0]
        w._npc_route_busy=w._travel_busy=False;w.sig_route_done.emit(command,True)
    assert p.index==0 and p.lap==2
    # Clicking the current step resends the same travel without advancing or counting a lap.
    from PyQt6.QtTest import QTest as _QT
    from PyQt6.QtCore import Qt as _Qt
    _QT.mouseClick(p.overlay.position,_Qt.MouseButton.LeftButton)
    assert p.pending and p.pending[0]==p.plan.command_at(0)
    command=p.pending[0];w._npc_route_busy=w._travel_busy=False;w.sig_route_done.emit(command,True)
    assert p.index==0 and p.lap==2 and not p.pending
    p.overlay.close();assert not w.harvest_active and not p.active


def test_harvest_no_accounts_rejects_start_without_advancing(main_window):
    _,w,_=main_window;p=w.harvest_panel;prepare_harvest(p)
    p.start()
    assert not p.pending and p.index==-1 and not p.active
    assert not p.overlay.isVisible()


def test_harvest_visual_preview(main_window,app,tmp_path):
    _,w,_=main_window;p=w.harvest_panel;prepare_harvest(p)
    w.tabs.setCurrentIndex(6);w.resize(840,860);app.processEvents()
    artifact=tmp_path
    assert w.grab().save(str(artifact/'harvest-panel.png'))
    p.overlay.show_step(p.plan.stops[0],0,len(p.plan.stops),1,p.plan.resources)
    p.overlay.show();QTest.qWait(50)
    assert p.overlay.grab().save(str(artifact/'harvest-overlay.png'))
    p.overlay.close()


def test_harvest_middle_click_scope_is_limited_to_mode(main_window,monkeypatch):
    main,w,_=main_window;calls=[]
    w.chars=[SimpleNamespace(hwnd=100),SimpleNamespace(hwnd=200)]
    monkeypatch.setattr(main.winapi,'root_window_at',lambda *_:200)
    monkeypatch.setattr(main.winapi,'window_rect',lambda *_:(0,0,800,600))
    monkeypatch.setattr(main.winapi,'fast_activate',lambda *_:None)
    monkeypatch.setattr(w,'_click_at_current',lambda hwnd:calls.append(hwnd))
    monkeypatch.setattr(w,'_click_on_window',lambda hwnd,*_:calls.append(hwnd))
    w.set_harvest_mode(True);w.set_harvest_all(False)
    w._sync_lock.acquire();w._sync_click_worker(10,10)
    assert calls==[100]
    calls.clear();w.set_harvest_all(True)
    w._sync_lock.acquire();w._sync_click_worker(10,10)
    assert calls==[200,100]
    calls.clear();w.set_harvest_all(False);w.set_harvest_mode(False)
    w._sync_lock.acquire();w._sync_click_worker(10,10)
    assert calls==[200,100]  # normal synchronization unchanged outside harvest mode


def test_harvest_invalid_settings_are_preserved(app,tmp_path):
    from harvest_panel import HarvestPanel
    bundle=Path(__file__).parents[1]
    (tmp_path/'harvest-settings.json').write_text('{bad',encoding='utf-8')
    p=HarvestPanel(bundle,tmp_path)
    assert p.warning and list(tmp_path.glob('harvest-settings.json.invalid-*'))
    assert not p.path.exists()
    p.close();p.deleteLater()


def test_suggested_mode_persists_and_remains_manual(main_window,app,monkeypatch,tmp_path):
    main,w,_=main_window;p=w.harvest_panel
    for i in range(p.jobs.count()):
        if p.jobs.item(i).text()=='Paysan':p.jobs.item(i).setCheckState(Qt.CheckState.Checked)
    for i in range(p.resources.count()):
        if p.resources.item(i).text()=='Frostiz':p.resources.item(i).setCheckState(Qt.CheckState.Checked)
    p.route_mode.setCurrentIndex(p.route_mode.findData('suggested'))
    assert not p.hop.isEnabled()
    p.calculate_plans()
    for _ in range(100):
        QTest.qWait(20)
        if p.calculate.isEnabled():break
    assert p.plan and p.plan.mode=='Trajet conseillé' and len(p.plan.stops)==34
    assert p.plan.length==76 and '76' in p.summary.text()
    started=[]
    monkeypatch.setattr(main.threading,'Thread',lambda **kwargs:SimpleNamespace(start=lambda:started.append(kwargs)))
    w.chars=[SimpleNamespace(hwnd=100),SimpleNamespace(hwnd=200)]
    p.start();command=p.pending[0];assert len(started)==1
    w._npc_route_busy=w._travel_busy=False;w.sig_route_done.emit(command,True)
    QTest.qWait(100);assert p.index==0 and len(started)==1  # no automatic next step
    p.overlay.next_button.click();assert p.pending[0]==p.plan.command_at(1) and len(started)==2
    w._npc_route_busy=w._travel_busy=False;w.sig_route_done.emit(p.pending[0],True)
    p.stop()
    import json
    assert json.loads(p.path.read_text(encoding='utf-8'))['route_mode']=='suggested'
    from harvest_panel import HarvestPanel
    restored=HarvestPanel(p.bundle,p.data_dir)
    assert restored.route_mode.currentData()=='suggested'
    assert restored.checked(restored.resources)==['Frostiz']
    restored.close();restored.deleteLater()
    w.tabs.setCurrentIndex(6);w.resize(870,910);app.processEvents()
    assert w.grab().save(str(tmp_path/'suggested-panel.png'))
    p.route_mode.setCurrentIndex(p.route_mode.findData('automatic'))
    assert p.plan is None and p.hop.isEnabled()


def test_missing_suggested_file_keeps_automatic_planning(app,tmp_path):
    import shutil
    from harvest_panel import HarvestPanel
    bundle=tmp_path/'bundle';(bundle/'data').mkdir(parents=True)
    shutil.copy2(Path(__file__).parents[1]/'data/harvest.json',bundle/'data/harvest.json')
    p=HarvestPanel(bundle,tmp_path/'settings')
    assert p.suggested is None and p.route_mode.currentData()=='automatic'
    p.close();p.deleteLater()


def test_escape_everywhere_cancels_group_trade_mid_sequence(main_window,monkeypatch):
    """F6/Échap pendant un échange "toutes les mules" doit annuler toute la file, pas
    juste perturber les clics en cours sur la mule active."""
    main,w,_=main_window
    from main import TRADE_STEPS
    w.trade_ratios={s.key:(0.5,0.5) for s in TRADE_STEPS}
    mule1=SimpleNamespace(hwnd=200,name='Mule1',key='m1')
    mule2=SimpleNamespace(hwnd=300,name='Mule2',key='m2')
    main_char=SimpleNamespace(hwnd=100,name='Main',key='main')
    w.chars=[main_char,mule1,mule2]
    monkeypatch.setattr(main.winapi,'is_window',lambda hwnd:True)
    monkeypatch.setattr(w,'_activate_and_wait',lambda hwnd,ms,**kwargs:True)
    monkeypatch.setattr(main.time,'sleep',lambda *_:None)
    clicks=[]
    def click_at(hwnd,ratio,button,**kwargs):
        clicks.append((hwnd,button))
        if len(clicks)==2:  # juste après le 2e clic (étape "Propose") : simule le F6 utilisateur
            w.escape_everywhere()
        return True
    monkeypatch.setattr(main.winapi,'click_at',click_at)
    monkeypatch.setattr(main.winapi,'send_vk',lambda vk:None)
    toasts=[]
    w.sig_toast.connect(lambda text,ms:toasts.append(text))
    w._trade_queue=[mule1,mule2]
    w._trade_busy=True
    w._trade_queue_worker(main_char)  # appelé directement, synchrone (pas de vrai thread)
    assert any('annulé' in t for t in toasts)
    assert not w._trade_queue  # file vidée entièrement, pas juste la mule en cours
    assert not w._trade_busy and not w._trade_cancel_requested
    # 2 clics avant l'annulation (OpenRClick, Propose) ; rien après, ni sur l'autre mule
    assert len(clicks)==2


@pytest.mark.parametrize('cancel_after', range(1, 9))
def test_physical_escape_cancels_at_every_trade_click(main_window, monkeypatch, cancel_after):
    main, w, _ = main_window
    leader = SimpleNamespace(hwnd=100, name='Main', key='main')
    mule = SimpleNamespace(hwnd=200, name='Mule', key='mule')
    next_mule = SimpleNamespace(hwnd=300, name='Next', key='next')
    w.chars = [leader, mule, next_mule]
    w.trade_ratios = {s.key: (.5, .5) for s in main.TRADE_STEPS}
    w._trade_queue = [mule, next_mule]
    w._trade_busy = True
    monkeypatch.setattr(main.winapi, 'is_window', lambda hwnd: True)
    monkeypatch.setattr(w, '_activate_and_wait', lambda *args, **kwargs: not w._trade_cancel_requested)
    monkeypatch.setattr(w, '_trade_wait', lambda seconds: not w._trade_cancel_requested)
    clicked = []
    def click(hwnd, ratio, button, **kwargs):
        clicked.append(hwnd)
        if len(clicked) == cancel_after:
            # Same callback as the passive physical Escape observer, including repeats.
            w.cancel_trade()
            w.cancel_trade()
        return True
    monkeypatch.setattr(main.winapi, 'click_at', click)
    w._trade_queue_worker(leader)
    assert len(clicked) == cancel_after
    assert 300 not in clicked
    assert not w._trade_queue and not w._trade_busy


def test_trade_wait_wakes_immediately_and_f6_cancels_even_while_busy(main_window):
    import threading
    import time
    _, w, _ = main_window
    w._trade_busy = True
    waiting = threading.Event()
    result = []
    def wait():
        waiting.set()
        result.append(w._trade_wait(15))
    worker = threading.Thread(target=wait)
    worker.start()
    assert waiting.wait(1)
    w._escape_all_busy = True
    start = time.monotonic()
    w.escape_everywhere()
    worker.join(.5)
    assert not worker.is_alive() and result == [False]
    assert time.monotonic() - start < .5
    w._trade_busy = False


def test_cancel_between_mules_clears_queue_and_explicit_restart_resets_event(main_window, monkeypatch):
    main, w, _ = main_window
    leader = SimpleNamespace(hwnd=100, name='Main', key='main')
    mule = SimpleNamespace(hwnd=200, name='Mule', key='mule')
    other = SimpleNamespace(hwnd=300, name='Other', key='other')
    w.chars = [leader, mule, other]
    w._trade_queue = [mule, other]
    w._trade_busy = True
    visited = []
    monkeypatch.setattr(w, '_trade_one', lambda char, leader: visited.append(char.key) or True)
    def wait(seconds):
        w.cancel_trade()
        return False
    monkeypatch.setattr(w, '_trade_wait', wait)
    w._trade_queue_worker(leader)
    assert visited == ['mule'] and not w._trade_queue
    assert w._trade_cancel_event.is_set()
    w.trade_ratios = {s.key: (.5, .5) for s in main.TRADE_STEPS}
    started = []
    monkeypatch.setattr(main.threading, 'Thread', lambda **kwargs: SimpleNamespace(start=lambda: started.append(kwargs)))
    w.trade_with_specific('mule')
    assert started and not w._trade_cancel_event.is_set() and not w._trade_cancel_requested
    w._trade_busy = False
