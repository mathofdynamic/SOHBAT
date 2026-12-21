import json
import re
from pathlib import Path

import numpy as np
import pytest
from scipy.io import wavfile
from scipy.signal import resample_poly

from sohbat.engine import tinyasr_engine
from sohbat.engine.tinyasr_engine import TinyAsrEngine, join_words
from sohbat.polish import polish

MODEL = Path("models/tinyasr-en-fa")


def test_join_words_respects_join_flag():
    words = [{"text": "سلام"}, {"text": "،", "join": True}, {"text": "دنیا"}, {"text": "!", "join": True}]
    assert join_words(words) == "سلام، دنیا!"
    assert join_words([]) == ""


def test_events_commit_partial_and_replace():
    engine = TinyAsrEngine.__new__(TinyAsrEngine)
    engine.committed, engine.pending = [], []
    engine._apply(json.dumps([{"type": "partial", "open": [{"text": "سلام"}], "tail": [{"text": "خو"}]}]).encode())
    assert engine.partial_text() == "سلام خو"
    engine._apply(json.dumps([{"type": "commit", "words": [{"text": "سلام."}]},
                              {"type": "partial", "open": [], "tail": [{"text": "خوبی"}]}]).encode())
    assert engine.partial_text() == "سلام. خوبی"
    engine._apply(json.dumps([{"type": "replace", "words": [{"text": "سلام،"}, {"text": "خوبی؟"}]}]).encode())
    assert engine.partial_text() == "سلام، خوبی؟"


def test_persian_polish_keeps_script_and_punctuation():
    assert polish("  سلام   دنیا ", True, "fa") == "سلام دنیا."
    assert polish("حالت چطوره؟", True, "fa") == "حالت چطوره؟"


def test_missing_model_is_reported(tmp_path):
    with pytest.raises(FileNotFoundError):
        TinyAsrEngine(str(tmp_path))


def test_real_streaming_through_dll():
    """Exercises the DLL end to end with the English fixtures (the en-fa model also speaks English)."""
    if not MODEL.is_dir():
        pytest.skip("Local tinyasr model not installed")
    try:
        tinyasr_engine.library_path()
    except FileNotFoundError:
        pytest.skip("tinyasr.dll not built")
    engine = TinyAsrEngine(str(MODEL), "en")
    try:
        phrases = json.loads(Path("tests/fixtures/expected.json").read_text(encoding="utf-8-sig"))
        for index, expected in enumerate(phrases):
            rate, audio = wavfile.read(f"tests/fixtures/clip{index}.wav")
            audio = resample_poly(audio.astype(np.float32) / 32768, 16000, rate).astype(np.float32)
            engine.start_stream()
            partial_before_end = False
            for offset in range(0, len(audio), 1600):
                engine.feed_audio(audio[offset:offset + 1600])
                if offset + 1600 < len(audio) and engine.partial_text():
                    partial_before_end = True
            actual = engine.finalize()
            words = lambda text: re.findall(r"\w+", text.lower())
            reference, result = words(expected), words(actual)
            errors = sum(a != b for a, b in zip(reference, result)) + abs(len(reference) - len(result))
            assert errors / len(reference) <= .2, (expected, actual)
            assert partial_before_end
    finally:
        engine.close()
