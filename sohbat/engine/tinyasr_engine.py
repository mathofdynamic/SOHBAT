"""Persian dictation through tinyasr (GPL-3.0-or-later), loaded with ctypes.

tinyasr is a Rust library with a C API (include/tinyasr.h upstream). SOHBAT loads
it as tinyasr.dll and feeds it 16 kHz mono float audio.
"""
import ctypes
import json
import os
import sys
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

ASR_FILE = "en-fa.tzf"
VAD_FILE = "silero_vad.onnx"
LANGUAGE = "fa"


def library_path() -> Path:
    name = "tinyasr.dll"
    candidates = [Path(__file__).resolve().parent / "native" / name]
    if getattr(sys, "frozen", False):
        candidates.insert(0, Path(sys.executable).parent / name)
        candidates.insert(0, Path(getattr(sys, "_MEIPASS", "")) / "sohbat" / "engine" / "native" / name)
    for path in candidates:
        if path.is_file():
            return path
    raise FileNotFoundError("tinyasr.dll missing. Run scripts/build-tinyasr.ps1 first.")


def _bind(lib: ctypes.CDLL) -> ctypes.CDLL:
    p, c, u32, sz = ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32, ctypes.c_size_t
    signatures: dict[str, tuple[Any, list[Any]]] = {
        "tinyasr_version": (u32, []),
        "tinyasr_load": (p, [c, sz, c, sz, ctypes.c_char_p, sz]),
        "tinyasr_free": (None, [p]),
        "tinyasr_set_threads": (None, [p, u32]),
        "tinyasr_lang_count": (u32, [p]),
        "tinyasr_lang": (c, [p, u32]),
        "tinyasr_session_new": (p, [p, c, c, p, u32, ctypes.c_int]),
        "tinyasr_session_push": (c, [p, ctypes.POINTER(ctypes.c_float), sz]),
        "tinyasr_session_finish": (c, [p]),
        "tinyasr_session_free": (None, [p]),
    }
    for name, (restype, argtypes) in signatures.items():
        function = getattr(lib, name)
        function.restype, function.argtypes = restype, argtypes
    return lib


def join_words(words: list[dict]) -> str:
    text = ""
    for word in words:
        piece = str(word.get("text", ""))
        if not piece:
            continue
        text += piece if word.get("join") or not text else " " + piece
    return text.strip()


class TinyAsrEngine:
    """All methods are called on one worker thread."""

    def __init__(self, model_path: str, language: str = LANGUAGE):
        self.language = language
        folder = Path(model_path) if model_path else None
        if folder is None or not (folder / ASR_FILE).is_file() or not (folder / VAD_FILE).is_file():
            raise FileNotFoundError("Persian model missing. Download it in Settings → Models.")
        self.lib = _bind(ctypes.CDLL(str(library_path())))
        asr = (folder / ASR_FILE).read_bytes()
        vad = (folder / VAD_FILE).read_bytes()
        error = ctypes.create_string_buffer(512)
        self.models = self.lib.tinyasr_load(asr, len(asr), vad, len(vad), error, len(error))
        if not self.models:
            raise RuntimeError(f"Persian model failed to load: {error.value.decode('utf-8', 'replace')}")
        languages = [self.lib.tinyasr_lang(self.models, i).decode() for i in range(self.lib.tinyasr_lang_count(self.models))]
        if language not in [code.lower() for code in languages]:
            self.lib.tinyasr_free(self.models)
            raise RuntimeError(f"Model does not include {language} (languages: {', '.join(languages)})")
        self.lib.tinyasr_set_threads(self.models, max(1, min(4, (os.cpu_count() or 2) // 2)))
        self.session: int | None = None
        self.committed: list[dict] = []
        self.pending: list[dict] = []

    def _apply(self, raw: bytes | None) -> None:
        if not raw:
            return
        for event in json.loads(raw.decode("utf-8")):
            kind = event.get("type")
            if kind == "commit":
                self.committed.extend(event.get("words", []))
                self.pending = []
            elif kind == "replace":
                self.committed = list(event.get("words", []))
                self.pending = []
            elif kind == "partial":
                self.pending = list(event.get("open", [])) + list(event.get("tail", []))

    def start_stream(self) -> None:
        self._free_session()
        self.committed, self.pending = [], []
        self.session = self.lib.tinyasr_session_new(self.models, self.language.encode(), self.language.encode(), None, 0, 0)
        if not self.session:
            raise RuntimeError("Could not start Persian recognition")

    def feed_audio(self, samples: NDArray[np.float32]) -> None:
        if self.session is None or not len(samples):
            return
        audio = np.ascontiguousarray(samples, dtype=np.float32)
        pointer = audio.ctypes.data_as(ctypes.POINTER(ctypes.c_float))
        self._apply(self.lib.tinyasr_session_push(self.session, pointer, len(audio)))

    def partial_text(self) -> str:
        return join_words(self.committed + self.pending)

    def finalize(self) -> str:
        if self.session is None:
            return ""
        try:
            self._apply(self.lib.tinyasr_session_finish(self.session))
            return join_words(self.committed)
        finally:
            self._free_session()

    def _free_session(self) -> None:
        if self.session is not None:
            self.lib.tinyasr_session_free(self.session)
            self.session = None

    def close(self) -> None:
        self._free_session()
        if self.models:
            self.lib.tinyasr_free(self.models)
            self.models = None
