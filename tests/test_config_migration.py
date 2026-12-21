import json

import sohbat.config as config_module
from sohbat.config import Config


def test_legacy_settings_and_managed_models_migrate(tmp_path, monkeypatch):
    legacy = tmp_path / 'legacy'
    current = tmp_path / 'current'
    model = legacy / 'models' / 'tiny-streaming-en'
    model.mkdir(parents=True)
    (model / 'streaming_config.json').write_text('{}')
    (legacy / 'config.json').write_text(json.dumps({
        'hotkey': '<ctrl>+<cmd>', 'model_path': str(model),
        'theme': 'dark', 'autostart': True,
    }))
    monkeypatch.setattr(config_module, 'ROOT', current)
    monkeypatch.setattr(config_module, 'LEGACY_ROOT', legacy)
    result = Config.load()
    assert result.theme == 'dark'
    assert result.autostart
    assert result.model_path == str(current / 'models' / 'tiny-streaming-en')
    assert (current / 'models' / 'tiny-streaming-en' / 'streaming_config.json').is_file()
    assert (legacy / 'config.json').is_file()
    assert Config.load() == result


def test_existing_sohbat_settings_take_precedence(tmp_path, monkeypatch):
    monkeypatch.setattr(config_module, 'ROOT', tmp_path / 'current')
    monkeypatch.setattr(config_module, 'LEGACY_ROOT', tmp_path / 'legacy')
    saved = Config(theme='light')
    saved.save()
    config_module.LEGACY_ROOT.mkdir()
    (config_module.LEGACY_ROOT / 'config.json').write_text('{invalid')
    assert Config.load().theme == 'light'


def test_invalid_fields_fall_back_individually(tmp_path, monkeypatch):
    monkeypatch.setattr(config_module, 'ROOT', tmp_path / 'current')
    monkeypatch.setattr(config_module, 'LEGACY_ROOT', tmp_path / 'legacy')
    (tmp_path / 'current').mkdir()
    (tmp_path / 'current' / 'config.json').write_text(json.dumps({
        'theme': 'dark', 'mode': 'sideways', 'mic_device': -3, 'language': 'fa',
        'autostart': 'yes', 'model_arch': 4, 'unknown': 1,
    }))
    result = Config.load()
    assert (result.theme, result.language, result.model_arch) == ('dark', 'fa', 4)
    assert (result.mode, result.mic_device, result.autostart) == ('hold', None, False)


def test_bundled_persian_model_wins_over_stale_bundle_path(tmp_path, monkeypatch):
    monkeypatch.setattr(config_module, 'ROOT', tmp_path / 'current')
    stale = tmp_path / 'old-install' / 'models' / 'tinyasr-en-fa'
    stale.mkdir(parents=True)
    bundled = tmp_path / 'new-install' / 'models' / 'tinyasr-en-fa'
    bundled.mkdir(parents=True)
    monkeypatch.setattr(config_module, 'bundled_persian_path', lambda: str(bundled))
    assert Config(persian_model_path=str(stale)).with_bundled_models().persian_model_path == str(bundled)
    downloaded = tmp_path / 'current' / 'models' / 'tinyasr-en-fa'
    downloaded.mkdir(parents=True)
    assert Config(persian_model_path=str(downloaded)).with_bundled_models().persian_model_path == str(downloaded)
    monkeypatch.setattr(config_module, 'bundled_persian_path', lambda: '')
    assert Config(persian_model_path=str(tmp_path / 'gone')).with_bundled_models().persian_model_path == ''
