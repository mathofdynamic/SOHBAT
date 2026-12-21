"""Bundled typography shared by every SOHBAT surface.

Inter covers Latin text; Vazirmatn covers Persian, which Inter lacks. Listing both
as families lets Qt pick Vazirmatn per character, so mixed text renders correctly.
"""
from pathlib import Path

from PySide6.QtCore import QCoreApplication
from PySide6.QtGui import QFont, QFontDatabase, QIcon
from PySide6.QtWidgets import QApplication

from sohbat import __version__

FAMILIES = ['Inter', 'Vazirmatn']
ASSETS = Path(__file__).resolve().parents[1] / 'assets'
_loaded = False


def ui_font(pixel_size: int | None = None, weight: QFont.Weight | None = None) -> QFont:
    font = QFont()
    font.setFamilies(FAMILIES)
    font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    if pixel_size:
        font.setPixelSize(pixel_size)
    if weight is not None:
        font.setWeight(weight)
    return font


def install_font(app: QCoreApplication | None) -> None:
    global _loaded
    if not isinstance(app, QApplication):
        raise TypeError('SOHBAT requires a QApplication')
    if not _loaded:
        for name in ('Inter.ttf', 'Vazirmatn.ttf'):
            if QFontDatabase.addApplicationFont(str(ASSETS / 'fonts' / name)) < 0:
                raise RuntimeError(f'Bundled font {name} could not be loaded')
        _loaded = True
        font = ui_font()
        font.setPointSize(10)
        app.setFont(font)
        app.setApplicationName('SOHBAT')
        app.setApplicationVersion(__version__)
        app.setApplicationDisplayName('SOHBAT')
        app.setWindowIcon(QIcon(str(ASSETS / 'brand' / 'app.ico')))
