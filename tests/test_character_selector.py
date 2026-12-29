"""Picker tests use Qt widgets and synthetic characters, never game input."""
from pathlib import Path
from types import SimpleNamespace
import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QImage
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication
from character_selector import AppearanceStore,AppearanceDialog,CharacterSelector
from config import Config

@pytest.fixture(scope='module')
def app():
    return QApplication.instance() or QApplication([])

@pytest.fixture
def store(tmp_path):
    return AppearanceStore(Config(tmp_path/'profiles.ini'),Path(__file__).parents[1])

def char(name='DofCharacter',cls='',hwnd=101):
    return SimpleNamespace(name=name,key=name.lower(),cls=cls,hwnd=hwnd)

def test_profile_persists_by_character_name_across_sessions_and_disconnection(store):
    store.cfg.set('ClickDelayMs','77');store.cfg.set_key('dofcharacter','Ctrl+E')
    store.save('DofCharacter','Cra')
    reopened=AppearanceStore(Config(store.cfg.path),Path(__file__).parents[1])
    assert reopened.class_for(char(cls='Iop',hwnd=999))=='Cra'
    assert reopened.class_for(char('Autre','Iop'))=='Iop'
    assert reopened.cfg.keys()=={'dofcharacter':'Ctrl+E'}
    assert reopened.cfg.get('ClickDelayMs')=='77'
    reopened.save('dofcharacter','Feca')
    assert reopened.class_for(char())=='Feca'

def test_unknown_saved_profile_has_safe_fallback(store):
    store.cfg.set('dofcharacter','Unknown',section='CharacterClasses')
    store.cfg.set('dofcharacter','Unknown',section='CharacterPortraits')
    assert store.class_for(char(cls='Cra'))=='Cra'
    with pytest.raises(ValueError): store.save('dofcharacter','Unknown')

def test_all_19_local_class_assets_are_decodable(app,store):
    assert len(store.classes)==19
    assert store.classes['Cra']==9 and store.classes['Huppermage']==17
    for cls,cid in store.classes.items():
        for filename in [f'symbol_{cid}.png']:
            assert not QImage(str(store.directory/filename)).isNull(),filename
        assert not store.icon(cls).isNull()
        assert not store.icon(cls).isNull()

def test_picker_tiles_click_keyboard_and_disconnected_removal(app,store):
    store.save('dofcharacter','Cra')
    picker=CharacterSelector(store);chosen=[];edits=[]
    picker.selected.connect(chosen.append);picker.customize.connect(edits.append)
    picker.set_shortcut('F8')
    picker.open_for([char(),char('Mule','Iop',202)],101)
    app.processEvents()
    assert picker.keys==['dofcharacter','mule']
    assert not store.icon(picker.tiles[0].store.class_for(picker.tiles[0].char)).isNull()
    picker.tiles[1].click()
    assert chosen==['mule'] and not picker.isVisible()
    picker.open_for([char(),char('Mule','Iop',202)],101)
    app.processEvents()
    QTest.keyClick(picker.tiles[0],Qt.Key.Key_Right)
    assert picker.tiles[1].hasFocus()
    QTest.keyClick(picker.tiles[1],Qt.Key.Key_Return)
    assert chosen==['mule','mule'] and not picker.isVisible()
    picker.populate([char()],101)
    assert picker.keys==['dofcharacter']  # disconnected characters disappear
    picker.edit('dofcharacter');assert edits==['dofcharacter']
    picker.open_for([],0)
    assert not picker.tiles and 'Aucune session' in picker.hint.text()
    picker.close()

def test_dialog_uses_saved_emblem_without_portrait(app,store):
    store.save('dofcharacter','Cra')
    dialog=AppearanceDialog(char(cls='Iop'),store)
    assert dialog.selected_class=='Cra'
    assert dialog.class_buttons['Cra'].isChecked()
    assert not hasattr(dialog,'portrait')
    dialog.class_buttons['Iop'].click()
    assert dialog.selected_class=='Iop' and dialog.result()==dialog.DialogCode.Accepted
    dialog.close()

def test_picker_preview(app,store,tmp_path):
    picker=CharacterSelector(store)
    names=[('DofCharacter','Cra'),('Demoone','Iop'),('Demotwo','Eniripsa'),('Demofour','Pandawa'),('Demofive','Feca'),('Demosix','Enutrof')]
    store.save('dofcharacter','Cra')
    picker.open_for([char(n,c,i+100) for i,(n,c) in enumerate(names)],100)
    app.processEvents()
    assert picker.grab().save(str(tmp_path/'selector.png'))
    # Stable artifact for visual review, not a screenshot of the user's desktop.
    target=Path(os.environ.get('DOFUSMULTI_QA_DIR',str(tmp_path)))
    target.mkdir(parents=True,exist_ok=True)
    picker.grab().save(str(target/'selector.png'))
    picker.close()


def test_previews_released_on_hide_and_reopen(app,store):
    instances=[]
    class Preview:
        def __init__(self,destination,source):
            self.source=source;self.closed=False;self.updates=[];instances.append(self)
        def update(self,rect,visible,ratio):
            self.updates.append((rect,visible,ratio));return True
        def close(self):self.closed=True
    picker=CharacterSelector(store,Preview)
    picker.open_for([char(),char('Mule','Iop',202)],101);app.processEvents()
    assert len(instances)==2 and all(p.updates for p in instances)
    assert picker.tiles[0].live
    picker.hide()
    assert all(p.closed for p in instances) and not picker.preview_timer.isActive()
    picker.open_for([char()],101);app.processEvents()
    assert len(instances)==3 and not instances[-1].closed
    picker.close();assert all(p.closed for p in instances)


def test_keyboard_digit_escape_and_transparency(app,store):
    picker=CharacterSelector(store);chosen=[];dismissed=[]
    picker.selected.connect(chosen.append);picker.dismissed.connect(lambda:dismissed.append(True))
    picker.open_for([char(),char('Mule','Iop',202)],101);app.processEvents()
    image=picker.grab().toImage()
    assert image.pixelColor(3,3).alpha()==0
    assert 100 < image.pixelColor(20,100).alpha() < 255
    QTest.keyClick(picker.tiles[0],Qt.Key.Key_2)
    assert chosen==['mule'] and not picker.isVisible()
    picker.open_for([char()],101);app.processEvents()
    QTest.keyClick(picker.tiles[0],Qt.Key.Key_Escape)
    assert dismissed and not picker.isVisible()
    picker.close()


def test_automatic_class_can_be_restored(app,store):
    store.save('dofcharacter','Cra')
    dialog=AppearanceDialog(char(cls='Iop'),store)
    dialog.choose('')
    store.save('dofcharacter',dialog.selected_class)
    assert store.class_for(char(cls='Iop'))=='Iop'
    dialog.close()


def test_picker_centers_inside_game_area_instead_of_cursor_screen(app,store):
    from PyQt6.QtCore import QRect
    picker=CharacterSelector(store)
    area=QRect(80,65,700,480)
    picker.open_in_area([char(),char('Mule','Iop',202)],101,area)
    app.processEvents()
    assert area.contains(picker.geometry())
    assert (picker.geometry().center()-area.center()).manhattanLength()<=2
    picker.close()


@pytest.mark.parametrize('count',[2,6,8,12])
def test_sessions_stay_on_one_horizontal_row_with_keyboard_scroll(app,store,count):
    from PyQt6.QtCore import QRect,QPoint
    picker=CharacterSelector(store)
    chars=[char(f'Compte{i}','Cra',100+i) for i in range(count)]
    picker.open_in_area(chars,100,QRect(30,30,700,500));app.processEvents()
    assert len({tile.mapTo(picker,QPoint()).y() for tile in picker.tiles})==1
    assert picker.scroll.verticalScrollBar().maximum()==0
    if count>=6:
        assert picker.scroll.horizontalScrollBar().maximum()>0
        picker.tiles[-2].setFocus()
        QTest.keyClick(picker.tiles[-2],Qt.Key.Key_Right);app.processEvents()
        assert picker.tiles[-1].hasFocus()
        assert picker.scroll.horizontalScrollBar().value()>0
    picker.close()
