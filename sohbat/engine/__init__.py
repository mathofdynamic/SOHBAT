"""Speech engines: Moonshine for English, tinyasr for Persian."""
from pathlib import Path

from sohbat.engine.base import SpeechEngine


def model_ready(config, language: str) -> bool:
    """Whether the model for `language` is on disk, so switching needs no download."""
    if language == "fa":
        from sohbat.persian_model import is_installed
        return bool(config.persian_model_path) and is_installed(Path(config.persian_model_path))
    return bool(config.model_path) and Path(config.model_path).is_dir()


def make_engine(config) -> SpeechEngine:
    if config.language == "fa":
        from sohbat.engine.tinyasr_engine import TinyAsrEngine
        return TinyAsrEngine(config.persian_model_path)
    from sohbat.engine.moonshine_engine import MoonshineEngine
    return MoonshineEngine(config.model_path, config.model_arch)
