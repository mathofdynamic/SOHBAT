import ctypes
import logging
import queue
import sys
import threading
import time
from dataclasses import replace
from logging.handlers import RotatingFileHandler

from PySide6.QtCore import QLockFile, QObject, QTimer, Signal
from PySide6.QtWidgets import QApplication

from sohbat.audio import Microphone, device_name, resolve_device
from sohbat.config import LANGUAGES, ROOT, Config
from sohbat.engine import make_engine, model_ready
from sohbat.hotkey import GlobalHotkey, pretty_shortcut
from sohbat.inject import Injector, foreground
from sohbat.platform_windows import set_autostart
from sohbat.polish import polish
from sohbat.ui.pill import Pill
from sohbat.ui.settings import Settings
from sohbat.ui.tray import Tray
from sohbat.ui.typography import install_font

logger = logging.getLogger(__name__)
MAX_SECONDS = 300
MODIFIER_KEYS = (0x10, 0x11, 0x12, 0x5B, 0x5C)  # Shift, Ctrl, Alt, left/right Windows


class Events(QObject):
    state = Signal(str, str)
    result = Signal(str, object)
    level = Signal(float)
    reset = Signal()
    model_status = Signal(str)
    config_changed = Signal()


class Worker(threading.Thread):
    """Owns the microphone and the speech engine. Every engine call happens on this thread."""

    def __init__(self, config, events):
        super().__init__(daemon=True, name="dictation")
        self.config, self.events = config, events
        self.commands: queue.Queue = queue.Queue()
        self.engine = None
        self.mic = Microphone()
        self.active = False
        self.target = 0
        self.started = 0.0
        self.shown = None

    def run(self):
        try:
            self.load_initial_engine()
            while True:
                try:
                    command, value = self.commands.get(timeout=.02 if self.active else None)
                except queue.Empty:
                    command, value = "audio", None
                if command == "quit":
                    break
                try:
                    self.handle(command, value)
                except Exception as error:
                    logger.exception("Dictation command %s failed", command)
                    self.fail(command, error)
        except Exception as error:
            logger.exception("Worker stopped")
            self.events.state.emit("error", str(error))
        finally:
            self.shutdown()

    def load_initial_engine(self):
        try:
            started = time.perf_counter()
            self.engine = make_engine(self.config)
            logger.info("%s model ready in %.0f ms", LANGUAGES[self.config.language], (time.perf_counter()-started)*1000)
        except Exception as error:
            logger.exception("Model unavailable")
            self.events.state.emit("error", str(error))

    def handle(self, command, value):
        if command == "model":
            self.switch_model(value)
        elif command == "start" and not self.active:
            self.begin(value)
        if self.active:
            self.pump(command)

    def switch_model(self, changes):
        if self.active:
            message = "Finish recording, then switch languages."
            self.events.model_status.emit(message)
            self.events.state.emit("error", message)
            return
        candidate = replace(self.config, **changes)
        replacement = make_engine(candidate)
        try:
            candidate.save()
        except Exception:
            replacement.close()
            raise
        if self.engine is not None:
            self.engine.close()
        self.engine = replacement
        self.config.__dict__.update(candidate.__dict__)
        logger.info("Switched to %s", LANGUAGES[self.config.language])
        self.events.config_changed.emit()
        self.events.state.emit("done", f"{LANGUAGES[self.config.language]} ready")
        self.events.model_status.emit("Model ready. Your selection is saved.")

    def begin(self, target):
        if self.engine is None:
            raise RuntimeError("No speech model. Open Settings → Language to download one.")
        self.target = target
        self.mic.start(resolve_device(self.config.mic_device, self.config.mic_name))
        self.engine.start_stream()
        self.active, self.started, self.shown = True, time.monotonic(), None
        self.events.state.emit("listening", "")

    def pump(self, command):
        """Feed captured audio to the engine; finish on stop/cancel or at the time limit."""
        assert self.engine is not None
        samples = self.mic.drain()
        if len(samples):
            self.engine.feed_audio(samples)
        self.events.level.emit(self.mic.level)
        if self.mic.error:
            raise RuntimeError(self.mic.error)
        partial = self.engine.partial_text()
        if partial != self.shown:
            self.shown = partial
            self.events.state.emit("listening", partial)
        if time.monotonic() - self.started >= MAX_SECONDS:
            command = "stop"
            self.events.reset.emit()
            self.events.state.emit("error", "Five-minute limit reached")
        if command in ("stop", "cancel"):
            self.finish(command == "stop")

    def finish(self, insert):
        assert self.engine is not None
        released = time.perf_counter()
        self.mic.stop()
        remaining = self.mic.drain()
        if len(remaining):
            self.engine.feed_audio(remaining)
        self.active = False
        self.events.state.emit("processing", "")
        text = self.engine.finalize()
        logger.info("Finalize %.1f ms", (time.perf_counter()-released)*1000)
        if insert:
            self.events.result.emit(polish(text, self.config.strip_fillers, self.config.language), self.target)
        else:
            self.events.state.emit("done", "Short tap ignored")

    def fail(self, command, error):
        if command == "model":
            self.events.model_status.emit(f"Switch failed: {error}")
        try:
            self.mic.stop()
        except Exception:
            logger.exception("Microphone cleanup failed")
        if self.active:
            self.active = False
            try:
                if self.engine is not None:
                    self.engine.finalize()
            except Exception:
                logger.exception("Stream cleanup failed")
        self.events.state.emit("error", str(error))

    def shutdown(self):
        try:
            self.mic.stop()
        except Exception:
            logger.exception("Microphone shutdown failed")
        if self.engine is not None:
            self.engine.close()


def setup_logging():
    ROOT.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(level=logging.INFO, handlers=[RotatingFileHandler(
        ROOT / "sohbat.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")],
        format="%(asctime)s %(levelname)s %(message)s")


def load_config():
    try:
        config = Config.load()
    except Exception:
        logger.exception("Invalid configuration; using defaults")
        config = Config().with_bundled_models()
    if config.mic_device is not None and not config.mic_name:
        # Settings from 0.1.x stored only the device number; remember its name too.
        config.mic_name = device_name(config.mic_device)
        if config.mic_name:
            try:
                config.save()
            except OSError:
                logger.exception("Could not save microphone name")
    return config


def main():
    setup_logging()
    app = QApplication(sys.argv)
    install_font(app)
    app.setQuitOnLastWindowClosed(False)
    pill = Pill()
    lock = QLockFile(str(ROOT / "instance.lock"))
    if not lock.tryLock(0):
        pill.show_state("error", "SOHBAT is already running")
        QTimer.singleShot(4500, app.quit)
        return app.exec()
    config = load_config()
    pill.configure(config.reduced_motion, config.reduced_transparency, config.language)
    events = Events()
    events.state.connect(pill.show_state)
    events.level.connect(lambda value: setattr(pill, "level", value))
    worker = Worker(config, events)
    injector = Injector()
    paused = False

    def command(action):
        if not paused:
            worker.commands.put((action, foreground()))

    try:
        hotkey = GlobalHotkey(config.hotkey, config.mode, command)
    except Exception:
        logger.exception("Invalid hotkey; reverting to default")
        config.hotkey, config.mode = Config().hotkey, "hold"
        hotkey = GlobalHotkey(config.hotkey, config.mode, command)
        pill.show_state("error", f"Shortcut reset to {pretty_shortcut(config.hotkey)}")
    events.reset.connect(lambda: hotkey.reset())

    def insert(text, target):
        # Pasting while the user still holds a modifier would turn Ctrl+V into another shortcut.
        if any(ctypes.windll.user32.GetAsyncKeyState(key) & 0x8000 for key in MODIFIER_KEYS):
            QTimer.singleShot(30, lambda: insert(text, target))
            return
        try:
            injector.insert(text, target, config.paste_method, config.compatibility)
            pill.show_state("done", "Inserted" if text else "No speech detected")
        except Exception as error:
            logger.exception("Insertion failed")
            pill.show_state("error", str(error))
    events.result.connect(insert)

    def apply(changes):
        nonlocal hotkey
        replacement = None
        try:
            candidate = replace(config, **changes)
            replacement = GlobalHotkey(candidate.hotkey, candidate.mode, command)
            set_autostart(candidate.autostart)
            candidate.save()
        except Exception:
            logger.exception("Settings failed")
            if replacement is not None:
                replacement.close()
            set_autostart(config.autostart)
            raise
        worker.commands.put(("cancel", None))
        hotkey.close()
        hotkey = replacement
        config.__dict__.update(candidate.__dict__)
        pill.configure(config.reduced_motion, config.reduced_transparency, config.language)
        tray.refresh(config, paused)

    settings = Settings(config, apply, pill)
    events.model_status.connect(settings.show_model_result)
    settings.model_requested.connect(lambda changes: worker.commands.put(("model", changes)))

    def config_changed():
        pill.configure(config.reduced_motion, config.reduced_transparency, config.language)
        settings.refresh_language()
        tray.refresh(config, paused)
    events.config_changed.connect(config_changed)

    def switch_language(language):
        if language == config.language:
            return
        if model_ready(config, language):
            pill.show_state("processing", f"Switching to {LANGUAGES[language]}…")
            worker.commands.put(("model", {"language": language}))
        else:
            settings.open_language(language)

    def pause():
        nonlocal paused
        paused = not paused
        hotkey.reset()
        worker.commands.put(("cancel", None))
        pill.show_state("done", "Paused" if paused else "Resumed")
        tray.refresh(config, paused)

    tray = Tray(settings.open_preferences, pause, switch_language, app.quit)
    tray.refresh(config, paused)
    worker.start()
    result = app.exec()
    hotkey.close()
    worker.commands.put(("quit", None))
    worker.join(10)
    lock.unlock()
    return result
