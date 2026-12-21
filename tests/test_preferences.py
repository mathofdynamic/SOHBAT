from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from sohbat.config import Config
from sohbat.ui.settings import Settings
from sohbat.ui.tray import Tray


def test_tray_opens_preferences_and_reports_save_errors():
    _app = QApplication.instance() or QApplication([])
    received = []
    window = Settings(Config(), lambda *args: received.append(args))
    tray_owner = Tray(window.open_preferences, lambda: None, lambda language: None, lambda: None)
    tray, menu = tray_owner.tray, tray_owner.menu
    from PySide6.QtWidgets import QSystemTrayIcon
    tray.activated.emit(QSystemTrayIcon.ActivationReason.Trigger)
    QTest.qWait(80)
    assert window.isVisible(), 'A normal tray click must open Settings'
    window.hide()
    menu.actions()[0].trigger()
    QTest.qWait(80)
    assert window.isVisible()
    window.showMinimized()
    tray.activated.emit(QSystemTrayIcon.ActivationReason.DoubleClick)
    QTest.qWait(80)
    assert not window.isMinimized()
    window.hide()
    menu.popup(QPoint(200, 200))
    QTest.qWait(30)
    QTest.mouseClick(menu, Qt.MouseButton.LeftButton,
                     pos=menu.actionGeometry(menu.actions()[0]).center())
    QTest.qWait(80)
    assert window.isVisible()
    window.navigation.setFocus()
    QTest.keyClick(window.navigation, Qt.Key.Key_Down)
    assert window.pages.currentIndex() == 1
    window.compatibility.setFocus()
    original = window.compatibility.isChecked()
    QTest.keyClick(window.compatibility, Qt.Key.Key_Space)
    assert window.compatibility.isChecked() != original
    window.compatibility.setChecked(False)
    window.submit()
    assert received[-1][0]['compatibility'] is False
    assert "Saved." in window.feedback.text()

    def fail(*args):
        raise ValueError("Invalid shortcut")

    window.apply_changes = fail
    window.submit()
    assert "Invalid shortcut" in window.feedback.text()
    window.close()
    tray.hide()


def test_tray_reflects_language_and_pause():
    _app = QApplication.instance() or QApplication([])
    switched = []
    tray = Tray(lambda: None, lambda: None, switched.append, lambda: None)
    config = Config(language='fa', hotkey='<ctrl>+<alt>+<space>')
    tray.refresh(config, paused=False)
    assert tray.language_actions['fa'].isChecked() and not tray.language_actions['en'].isChecked()
    assert 'Ctrl + Alt + Space' in tray.tray.toolTip() and 'Persian' in tray.tray.toolTip()
    tray.refresh(config, paused=True)
    assert tray.pause_action.text() == 'Resume dictation'
    assert 'Paused' in tray.tray.toolTip()
    tray.language_actions['en'].trigger()
    assert switched == ['en']
    tray.hide()


def test_language_page_offers_instant_switch_when_model_is_present(tmp_path, monkeypatch):
    _app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(Settings, 'refresh_mics', lambda self, rescan=False: None)
    persian = tmp_path / 'fa'
    persian.mkdir()
    (persian / 'en-fa.tzf').write_bytes(b'x')
    (persian / 'silero_vad.onnx').write_bytes(b'x')
    window = Settings(Config(persian_model_path=str(persian)), lambda changes: None)
    assert window.download_button.text() == 'In use' and not window.download_button.isEnabled()
    window.language.setCurrentIndex(window.language.findData('fa'))
    assert window.download_button.text() == 'Use Persian'
    assert not window.models.isEnabled()
    requested = []
    window.model_requested.connect(requested.append)
    window.use_selected_model()
    assert requested == [{'language': 'fa', 'persian_model_path': str(persian)}]
    assert not window.language.isEnabled()
    window.config.language = 'fa'
    window.show_model_result('Model ready. Your selection is saved.')
    assert window.active_model.text() == 'In use: Persian'
    assert window.download_button.text() == 'In use'
    window.close()
