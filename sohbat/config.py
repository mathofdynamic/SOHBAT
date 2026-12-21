import json
import logging
import shutil
import sys
from dataclasses import asdict, dataclass, fields
from pathlib import Path

from platformdirs import user_config_dir

ROOT = Path(user_config_dir("SOHBAT", appauthor=False))
LEGACY_ROOT = Path(user_config_dir("Flowlet", appauthor=False))
LANGUAGES = {"en": "English", "fa": "Persian"}
logger = logging.getLogger(__name__)


def bundled_path(name: str) -> str:
    """A model folder shipped next to the installed executable."""
    if getattr(sys, 'frozen', False):
        path = Path(sys.executable).parent / 'models' / name
        if path.is_dir():
            return str(path)
    return ''


def bundled_model_path() -> str:
    return bundled_path('tiny-streaming-en')


def bundled_persian_path() -> str:
    return bundled_path('tinyasr-en-fa')


# Allowed values per field; a value outside them falls back to that field's default
# instead of discarding the whole file.
CHOICES = {
    "mode": ("hold", "toggle"),
    "paste_method": ("clipboard", "typing"),
    "model_arch": (2, 4, 5),
    "language": tuple(LANGUAGES),
    "theme": ("system", "light", "dark"),
}


@dataclass
class Config:
    hotkey: str = "<ctrl>+<cmd>"
    mode: str = "hold"
    mic_device: int | None = None
    mic_name: str = ""
    paste_method: str = "clipboard"
    autostart: bool = False
    pill_position: str = "bottom-center"
    strip_fillers: bool = True
    model_arch: int = 2
    model_path: str = ""
    language: str = "en"
    persian_model_path: str = ""
    compatibility: bool = True
    theme: str = "system"
    reduced_motion: bool = False
    reduced_transparency: bool = False

    @classmethod
    def load(cls):
        path = ROOT / "config.json"
        legacy = False
        if not path.exists():
            path = LEGACY_ROOT / "config.json"
            legacy = True
        if not path.exists():
            return cls().with_bundled_models()
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(data, dict):
            raise TypeError("Configuration must be an object")
        result = cls()
        for field in fields(cls):
            if field.name not in data:
                continue
            value, default = data[field.name], getattr(result, field.name)
            valid = (value in CHOICES[field.name]) if field.name in CHOICES else (
                (value is None or (type(value) is int and value >= 0)) if field.name == "mic_device"
                else type(value) is type(default))
            if valid:
                setattr(result, field.name, value)
            else:
                logger.warning("Ignoring invalid setting %s=%r", field.name, value)
        result.with_bundled_models()
        if legacy:
            model = Path(result.model_path)
            legacy_models = LEGACY_ROOT / "models"
            if model.is_dir() and model.resolve().is_relative_to(legacy_models.resolve()):
                destination = ROOT / "models" / model.resolve().relative_to(legacy_models.resolve())
                shutil.copytree(model, destination, dirs_exist_ok=True)
                result.model_path = str(destination)
            result.save()
        return result

    def with_bundled_models(self):
        """Point missing model paths at the models shipped with the installer."""
        if not self.model_path or not Path(self.model_path).is_dir():
            bundled = bundled_model_path()
            if bundled:
                self.model_path, self.model_arch = bundled, 2
        # Prefer the copy shipped with this executable unless the user downloaded one into
        # their own model folder: a saved bundle path may belong to an old or moved installation.
        bundled = bundled_persian_path()
        downloaded = self.persian_model_path and Path(self.persian_model_path).is_dir() and \
            Path(self.persian_model_path).resolve().is_relative_to((ROOT / 'models').resolve())
        if bundled and not downloaded:
            self.persian_model_path = bundled
        elif not self.persian_model_path or not Path(self.persian_model_path).is_dir():
            self.persian_model_path = ''
        return self

    def save(self):
        ROOT.mkdir(parents=True, exist_ok=True)
        target = ROOT / "config.json"
        temporary = target.with_suffix(".tmp")
        temporary.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8-sig")
        temporary.replace(target)
