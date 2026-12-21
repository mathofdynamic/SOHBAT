from pathlib import Path

from PySide6.QtCore import QObject, QTimer
from PySide6.QtGui import QAction, QActionGroup, QIcon
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from sohbat.config import LANGUAGES
from sohbat.hotkey import pretty_shortcut

LANGUAGE_LABELS = {'en': 'English', 'fa': 'Persian (فارسی)'}


class Tray(QObject):
    """Tray icon: click for Settings; menu for language, pause and quit."""

    def __init__(self, open_settings, toggle_pause, switch_language, quit_app):
        super().__init__()
        self.icon = QIcon(str(Path(__file__).resolve().parents[1] / 'assets' / 'brand' / 'logo.png'))
        self.paused_icon = QIcon(self.icon.pixmap(64, QIcon.Mode.Disabled))
        self.tray = QSystemTrayIcon(self.icon)
        open_timer = QTimer(self)
        open_timer.setSingleShot(True)
        open_timer.timeout.connect(open_settings)
        # Let the shell/tray popup release focus before activating preferences.
        self.open_settings = lambda: open_timer.start(40)
        self.tray.activated.connect(self.activated)
        self.menu = QMenu()
        self.settings_action = self.menu.addAction('Settings', self.open_settings)
        self.menu.addSeparator()
        language_menu = self.menu.addMenu('Language')
        self.language_actions = {}
        group = QActionGroup(self)
        for code, label in LANGUAGE_LABELS.items():
            action = QAction(label, language_menu, checkable=True)
            action.triggered.connect(lambda _checked=False, code=code: switch_language(code))
            group.addAction(action)
            language_menu.addAction(action)
            self.language_actions[code] = action
        self.pause_action = self.menu.addAction('Pause dictation', toggle_pause)
        self.menu.addSeparator()
        self.menu.addAction('Quit SOHBAT', quit_app)
        self.tray.setContextMenu(self.menu)
        self.tray.show()

    def activated(self, reason):
        if reason in (QSystemTrayIcon.ActivationReason.Trigger,
                      QSystemTrayIcon.ActivationReason.DoubleClick):
            self.open_settings()

    def refresh(self, config, paused):
        for code, action in self.language_actions.items():
            action.setChecked(code == config.language)
        self.pause_action.setText('Resume dictation' if paused else 'Pause dictation')
        self.tray.setIcon(self.paused_icon if paused else self.icon)
        verb = 'Hold' if config.mode == 'hold' else 'Press'
        self.tray.setToolTip('SOHBAT · Paused' if paused else
                             f'SOHBAT · {verb} {pretty_shortcut(config.hotkey)} to dictate in {LANGUAGES[config.language]}')

    def hide(self):
        self.tray.hide()
