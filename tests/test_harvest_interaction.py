"""Actual mouse selection and planning; no game windows or user settings."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from pathlib import Path
import json
import pytest
from PyQt6.QtCore import Qt, QPoint
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication
from harvest_panel import HarvestPanel

ROOT = Path(__file__).resolve().parents[1]

@pytest.fixture
def panel(tmp_path):
    app = QApplication.instance() or QApplication([])
    widget = HarvestPanel(ROOT, tmp_path)
    widget.resize(800, 850)
    widget.show()
    app.processEvents()
    yield widget
    if widget.worker:
        widget.worker.wait(10000)
    widget.close()
    widget.overlay.close()
    widget.deleteLater()
    app.processEvents()

def item_named(widget, name):
    return next(widget.item(i) for i in range(widget.count()) if widget.item(i).text() == name)

def click_label(widget, item):
    widget.scrollToItem(item)
    rect = widget.visualItemRect(item)
    QTest.mouseClick(widget.viewport(), Qt.MouseButton.LeftButton,
                    pos=QPoint(rect.left() + 85, rect.center().y()))

def wait_plan(panel):
    for _ in range(200):
        QTest.qWait(25)
        if panel.calculate.isEnabled():
            break
    assert panel.calculate.isEnabled(), 'Calculation did not finish'

def test_clicking_job_and_resource_names_selects_and_can_start(panel):
    job = item_named(panel.jobs, 'Paysan')
    click_label(panel.jobs, job)
    assert job.checkState() == Qt.CheckState.Checked
    resource = item_named(panel.resources, 'Ble')
    click_label(panel.resources, resource)
    assert resource.checkState() == Qt.CheckState.Checked
    panel.calculate.click()
    wait_plan(panel)
    assert panel.plan and panel.start_button.isEnabled()
    sent = []
    panel.commandRequested.connect(sent.append)
    panel.start_button.click()
    assert sent == [panel.plan.command_at(0)] and sent[0].startswith('/travel ')
    panel.complete(sent[0], True)
    assert panel.active and panel.index == 0
    assert panel.overlay.next_button.isEnabled()
    panel.stop()

def test_start_from_selected_step_counts_laps_from_there(panel):
    item_named(panel.jobs, 'Bûcheron').setCheckState(Qt.CheckState.Checked)
    item_named(panel.resources, "Bois d'Orme").setCheckState(Qt.CheckState.Checked)
    panel.calculate.click()
    wait_plan(panel)
    count = len(panel.plan.stops)
    assert count == 47
    sent = []
    panel.commandRequested.connect(sent.append)
    panel.preview.setCurrentRow(10)
    panel.start_button.click()
    panel.complete(sent[-1], True)
    assert sent == [panel.plan.command_at(10)] and panel.index == 10
    for step in range(1, count + 1):
        assert panel.lap == 1
        panel.next_step()
        panel.complete(sent[-1], True)
    assert panel.index == 10 and panel.lap == 2
    assert all(c.startswith('/travel ') and 'zaap' not in c for c in sent)
    panel.stop()

def test_checkbox_click_toggles_once_and_keyboard_still_works(panel):
    item = item_named(panel.jobs, 'Paysan')
    rect = panel.jobs.visualItemRect(item)
    QTest.mouseClick(panel.jobs.viewport(), Qt.MouseButton.LeftButton,
                    pos=QPoint(rect.left() + 10, rect.center().y()))
    assert item.checkState() == Qt.CheckState.Checked
    QTest.mouseClick(panel.jobs.viewport(), Qt.MouseButton.LeftButton,
                    pos=QPoint(rect.left() + 10, rect.center().y()))
    assert item.checkState() == Qt.CheckState.Unchecked
    panel.jobs.setCurrentItem(item)
    QTest.keyClick(panel.jobs, Qt.Key.Key_Space)
    assert item.checkState() == Qt.CheckState.Checked

@pytest.mark.parametrize('selected', [['Ble'], ['Frostiz', 'Ble']])
def test_saved_suggested_mode_falls_back_for_unsupported_resources(panel, selected):
    item_named(panel.jobs, 'Paysan').setCheckState(Qt.CheckState.Checked)
    for name in selected:
        item_named(panel.resources, name).setCheckState(Qt.CheckState.Checked)
    panel.route_mode.setCurrentIndex(0)
    panel.calculate.click()
    wait_plan(panel)
    assert panel.plan and panel.start_button.isEnabled(), panel.notice.text()
    assert panel.route_mode.currentData() == 'automatic'
    assert 'automatique' in panel.notice.text().lower()
    assert set(json.loads(panel.path.read_text(encoding='utf-8'))['resources']) == set(selected)

def test_frigost_suggested_route_is_kept(panel):
    item_named(panel.jobs, 'Paysan').setCheckState(Qt.CheckState.Checked)
    item_named(panel.resources, 'Frostiz').setCheckState(Qt.CheckState.Checked)
    panel.route_mode.setCurrentIndex(0)
    panel.calculate.click()
    wait_plan(panel)
    assert panel.plan and panel.plan.mode == 'Trajet conseillé'
    assert panel.route_mode.currentData() == 'suggested'

