import threading
from collections import deque
from math import gcd
from typing import Any

import numpy as np
import sounddevice as sd


def rescan_devices() -> None:
    """PortAudio lists devices once at start-up; re-initialise it to see plugged-in hardware.
    Only call this while no stream is open."""
    sd._terminate()
    sd._initialize()


def device_name(index: int | None) -> str:
    if index is None:
        return ""
    try:
        return str(sd.query_devices(index)["name"])
    except (sd.PortAudioError, OSError, ValueError, IndexError):
        return ""


def resolve_device(index: int | None, name: str = "") -> int | None:
    """Find the saved microphone again. Device numbers change when hardware is plugged in or out.
    Falls back to the system default (None) when the device is gone."""
    if not name:
        return index
    for attempt in range(2):
        try:
            devices = list(sd.query_devices())
        except (sd.PortAudioError, OSError):
            return None
        inputs = [i for i, device in enumerate(devices)
                  if device["name"] == name and device["max_input_channels"] > 0]
        if index in inputs:
            return index
        found = inputs[0] if inputs else None
        if found is not None or attempt:
            return found
        rescan_devices()
    return None


class Microphone:
    def __init__(self):
        self.blocks: deque = deque(maxlen=100)
        self.lock = threading.Lock()
        self.level = 0.0
        self.error = ""
        self.stream: Any = None
        self.rate = 16000

    def start(self, device=None):
        self.blocks.clear()
        self.error = ""
        info = sd.query_devices(device, "input")
        self.rate = int(info["default_samplerate"])
        try:
            sd.check_input_settings(device=device, channels=1, samplerate=16000, dtype="float32")
            self.rate = 16000
        except sd.PortAudioError:
            pass
        self.stream = sd.InputStream(device=device, channels=1, samplerate=self.rate,
                                     dtype="float32", blocksize=self.rate // 50,
                                     callback=self._capture)
        self.stream.start()

    def _capture(self, data, frames, timing, status):
        with self.lock:
            if status or len(self.blocks) == self.blocks.maxlen:
                self.error = "Microphone audio lost. Try again."
            self.blocks.append(data[:, 0].copy())
        self.level = min(1.0, float(np.sqrt(np.mean(data * data))) * 8)

    def drain(self):
        with self.lock:
            blocks = list(self.blocks)
            self.blocks.clear()
        if not blocks:
            return np.empty(0, dtype=np.float32)
        samples = np.concatenate(blocks)
        if self.rate != 16000:
            from scipy.signal import (
                resample_poly,  # ~1 s import; only needed for devices without 16 kHz
            )
            divisor = gcd(self.rate, 16000)
            samples = resample_poly(samples, 16000 // divisor, self.rate // divisor)
        return np.asarray(samples, dtype=np.float32)

    def stop(self):
        if self.stream is not None:
            stream = self.stream
            self.stream = None
            try:
                stream.stop()
            finally:
                stream.close()
