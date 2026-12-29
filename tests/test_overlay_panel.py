"""Qt smoke tests for the floating travel overlay: no real network or game-window input."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from pathlib import Path

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QLabel, QPushButton

from npc_panel import NpcPanel
from overlay_panel import ITEM_ICONS_BASE, TravelOverlay


@pytest.fixture(scope='module')
def app():
    yield QApplication.instance() or QApplication([])


@pytest.fixture
def overlay(app, tmp_path, monkeypatch):
    monkeypatch.setenv('DOFUSMULTI_OFFLINE', '1')
    bundle = Path(__file__).parents[1]
    npc_panel = NpcPanel(bundle, tmp_path / 'npc')
    widget = TravelOverlay(npc_panel, tmp_path / 'overlay')
    widget.show()
    app.processEvents()
    yield widget
    widget.close()
    widget.deleteLater()
    npc_panel.deleteLater()
    app.processEvents()


def located(overlay, count):
    return [p for p in overlay.npc_catalog.places if p.located][:count]


def test_builds_transparent_frameless_and_defaults_to_pnj_mode(overlay):
    assert overlay.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    assert overlay.windowFlags() & Qt.WindowType.FramelessWindowHint
    assert overlay.mode == 'pnj'
    assert overlay.mode_buttons['pnj'].isChecked()
    assert overlay.list.count() > 0


def test_favorites_only_checkbox_filters_list(overlay):
    overlay._toggle_favorite(overlay.npc_store, located(overlay, 1)[0].key)
    overlay.favorites_only.setChecked(True)
    QTest.qWait(10)
    assert overlay.list.count() == 1
    overlay.favorites_only.setChecked(False)
    QTest.qWait(10)
    assert overlay.list.count() > 1


def test_max_favorites_raised_above_six(overlay):
    from npc_catalog import MAX_FAVORITES
    assert MAX_FAVORITES > 6
    keys = [p.key for p in located(overlay, MAX_FAVORITES + 1)]
    for key in keys[:-1]:
        overlay.npc_store.toggle_favorite(key)
    assert len(overlay.npc_store.profile['favorites']) == MAX_FAVORITES
    with pytest.raises(ValueError):
        overlay.npc_store.toggle_favorite(keys[-1])


def test_recent_usage_ranks_above_alphabetical_default(overlay):
    frequently_used = max((p for p in overlay.npc_catalog.places if p.located), key=lambda p: p.name)
    for _ in range(25):
        overlay.npc_store.record_usage(frequently_used.key)

    overlay.refresh_results()
    first_row_widget = overlay.list.itemWidget(overlay.list.item(0))
    first_label = first_row_widget.findChildren(QPushButton)[-1].text()
    assert frequently_used.name in first_label


def test_switching_to_pnj_mode_lists_results_and_dispatches_travel(overlay):
    sent = []
    overlay.sendRequested.connect(lambda *args: sent.append(args))
    overlay.set_mode('pnj')
    assert overlay.mode_buttons['pnj'].isChecked()
    overlay.search.setText('meriana')
    QTest.qWait(150)
    assert overlay.list.count() >= 1
    p = overlay.npc_catalog.search('meriana', '', overlay.npc_store.data, 'fr')[0]
    command = overlay.npc_catalog.command(p, 'Trajet', overlay.npc_store.data, 'fr')
    overlay._dispatch(command)
    assert sent and sent[-1][0].startswith('/travel ')


def test_quest_mode_loads_catalog_opens_quest_and_sends_travel(overlay, monkeypatch):
    calls = []

    def fake_fetch(url, callback):
        calls.append(url)
        if url.endswith('/catalog.json'):
            callback({'quests': [{'id': 584, 'name': 'Adoption éphémère', 'levelMin': 1}]}, None)
        elif url.endswith('/quests/584.json'):
            callback({'id': 584, 'name': 'Adoption éphémère', 'steps': [
                {'name': 'Ingratitude enfantine', 'description': 'Agnès Péha offre des timansots.',
                 'objectives': [
                    {'text': 'Ramener à Agnès Péha : 1 × Poisskaille',
                     'location': {'x': -63, 'y': -58, 'world': 1, 'zone': 'Lac gelé'}}],
                 'rewards': [{'items': [{'id': 11277, 'name': 'Timansot chenapan', 'quantity': 1}]}]}]}, None)
        else:
            callback(None, 'unexpected url in test')
    monkeypatch.setattr(overlay, '_fetch_json', fake_fetch)

    sent = []
    overlay.sendRequested.connect(lambda *args: sent.append(args))
    overlay.set_mode('quete')
    assert any(u.endswith('catalog.json') for u in calls)
    assert overlay.quest_catalog and overlay.quest_catalog[0]['id'] == 584

    overlay._select_quest(584)
    assert any(u.endswith('quests/584.json') for u in calls)
    assert overlay._quest_open == 584

    # The detail view is a scrollable, real step-by-step guide (name, description, every
    # objective's text, rewards) - not just a flat list of known positions.
    assert overlay.detail_scroll.isVisible() and not overlay.list.isVisible()
    rendered = overlay.detail_scroll.widget().findChildren(QLabel)
    texts = [label.text() for label in rendered]
    assert any('Étape 1 · Ingratitude enfantine' in t for t in texts)
    assert any('Agnès Péha offre des timansots' in t for t in texts)
    assert any('Ramener à Agnès Péha' in t for t in texts)
    assert any('Timansot chenapan' in t for t in texts)

    # The known objective position must still carry a working /travel dispatch button.
    buttons = overlay.detail_scroll.widget().findChildren(QPushButton)
    position_button = next(b for b in buttons if '-63, -58' in b.text())
    position_button.click()
    command = overlay._quest_travel_command({'x': -63, 'y': -58, 'world': 1})
    assert sent[-1][0] == command
    assert sent[-1][0] == '/travel -63,-58'

    overlay._back_to_quest_list()
    assert overlay._quest_open is None
    assert overlay.list.isVisible() and not overlay.detail_scroll.isVisible()


def test_quest_objective_icon_loads_caches_and_survives_missing_icon(overlay, monkeypatch):
    fetched = []

    def fake_fetch_json(url, callback):
        if url.endswith('/catalog.json'):
            callback({'quests': [{'id': 1000, 'name': 'Offrande à Lucyvan', 'levelMin': 20}]}, None)
        elif url.endswith('/quests/1000.json'):
            callback({'id': 1000, 'name': 'Offrande à Lucyvan', 'steps': [
                {'name': 'Offrande à Lucyvan', 'objectives': [
                    {'location': {'x': -4, 'y': -24, 'world': None, 'zone': ''}, 'itemIcon': 154000},
                    {'location': {'x': -4, 'y': -24, 'world': None, 'zone': ''}, 'itemIcon': None}]}]}, None)
        else:
            callback(None, 'unexpected url in test')
    monkeypatch.setattr(overlay, '_fetch_json', fake_fetch_json)

    def fake_fetch_icon(url, callback):
        fetched.append(url)
        callback(b'' if '999999' in url else b'not-a-real-png-but-nonempty')
    monkeypatch.setattr(overlay, '_fetch_icon', fake_fetch_icon)

    overlay.set_mode('quete')
    overlay._select_quest(1000)
    assert fetched == [f'{ITEM_ICONS_BASE}/154000.png']
    assert 154000 in overlay._icon_cache  # cached even though the fake bytes aren't a decodable image

    # Re-opening the same quest must not refetch an already-cached icon.
    overlay._back_to_quest_list()
    overlay._select_quest(1000)
    assert fetched.count(f'{ITEM_ICONS_BASE}/154000.png') == 1

    # A row with no itemIcon never triggers a fetch, and a failed fetch never crashes the UI.
    overlay._load_icon(999999, QLabel())
    assert overlay._icon_cache[999999].isNull()


def test_quest_catalog_failure_reports_hint_without_crashing(overlay, monkeypatch):
    monkeypatch.setattr(overlay, '_fetch_json', lambda url, callback: callback(None, 'HTTP 404'))
    overlay.set_mode('quete')
    assert 'indisponible' in overlay.hint.text()
    assert overlay.list.count() == 1  # the honest "unavailable" placeholder row


def test_dispatch_rejects_incomplete_or_unknown_command(overlay):
    sent = []
    overlay.sendRequested.connect(lambda *args: sent.append(args))
    overlay._dispatch('')
    overlay._dispatch('bonjour')
    assert not sent
    assert 'inconnue' in overlay.hint.text()


def test_window_auto_resizes_with_result_count(overlay):
    overlay.set_mode('pnj')
    overlay.search.setText('zzz-no-such-name')
    QTest.qWait(150)
    small_height = overlay.list.height()
    overlay.search.clear()
    QTest.qWait(150)
    assert overlay.list.height() >= small_height


def test_edge_detection_zones(overlay):
    from PyQt6.QtCore import QPoint

    overlay.resize(320, 140)
    assert overlay._resize_edge_at(QPoint(319, 139)) == 'br'
    assert overlay._resize_edge_at(QPoint(319, 70)) == 'r'
    assert overlay._resize_edge_at(QPoint(160, 139)) == 'b'
    assert overlay._resize_edge_at(QPoint(160, 70)) is None


def test_visible_grip_drag_resizes_window_through_real_qt_events(overlay):
    """Drives the actual grip widget via QTest (real event dispatch, not attribute poking) -
    this is the regression test for the real bug: the earlier edge-only detection lived
    entirely inside the invisible outer margin and was unusable in practice even though a
    direct Python call to _resize_edge_at/mouseMoveEvent made the old test pass."""
    from PyQt6.QtCore import QPoint

    overlay.resize(320, 140)
    app = QApplication.instance()
    app.processEvents()
    before = overlay.size()
    assert before.width() == 320 and before.height() == 140

    grip = overlay._grip
    start = QPoint(grip.width() // 2, grip.height() // 2)
    QTest.mousePress(grip, Qt.MouseButton.LeftButton, pos=start)
    global_start = grip.mapToGlobal(start)
    for step in (40, 80, 120):
        QTest.mouseMove(grip, pos=grip.mapFromGlobal(global_start + QPoint(step, step)))
        app.processEvents()
    QTest.mouseRelease(grip, Qt.MouseButton.LeftButton, pos=grip.mapFromGlobal(global_start + QPoint(120, 120)))
    app.processEvents()

    after = overlay.size()
    assert after.width() > before.width(), 'real mouse drag on the visible grip must widen the window'
    assert after.height() > before.height(), 'real mouse drag on the visible grip must heighten the window'
    assert overlay._user_resized


def test_manual_resize_sticks_and_survives_refresh(overlay):
    overlay.resize(320, 140)
    overlay._enable_manual_sizing()
    overlay.resize(600, 500)
    assert overlay._user_resized
    assert overlay.size().width() == 600 and overlay.size().height() == 500

    # A manual size must stick through whatever used to force adjustSize() back to content.
    overlay.set_mode('pnj')
    overlay.search.setText('meriana')
    QTest.qWait(150)
    assert overlay.size().width() == 600 and overlay.size().height() == 500
    assert overlay.list.maximumHeight() >= 16777215

    overlay.set_mode('quete')
    assert overlay.detail_scroll.maximumHeight() >= 16777215


def test_grip_stays_pinned_to_bottom_right_corner_after_resize(overlay):
    overlay.resize(500, 300)
    QApplication.instance().processEvents()
    from overlay_panel import GRIP_INSET, GRIP_SIZE
    expected_x = overlay.width() - GRIP_SIZE - GRIP_INSET
    expected_y = overlay.height() - GRIP_SIZE - GRIP_INSET
    assert overlay._grip.x() == expected_x
    assert overlay._grip.y() == expected_y
