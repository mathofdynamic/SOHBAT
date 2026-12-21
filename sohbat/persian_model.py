"""Download the tinyasr Persian (en-fa) model, pinned to one upstream commit."""
import gzip
import hashlib
import urllib.request
from collections.abc import Callable
from pathlib import Path

from sohbat.engine.tinyasr_engine import ASR_FILE, VAD_FILE

COMMIT = "5ee3fa3c24119d34ef9789da3b27111e1c1d40c8"
BASE_URL = f"https://raw.githubusercontent.com/dkaraush/tinyasr/{COMMIT}/models/"
# SHA-256 of the decompressed files.
FILES = {
    ASR_FILE: "35464d05b0f542c898a1194fb7d5abcb99f2743760abcf4dc48934e08a0583c8",
    VAD_FILE: "f6f4407b41e05e277e7f5cfd9b9ae957b1dfe763c6076a934734c0b448e09b31",
}
FOLDER_NAME = "tinyasr-en-fa"


def is_installed(folder: Path) -> bool:
    return all((folder / name).is_file() for name in FILES)


def download(root: Path, on_progress: Callable[[float, str], None] | None = None) -> Path:
    folder = root / FOLDER_NAME
    if is_installed(folder):
        return folder
    folder.mkdir(parents=True, exist_ok=True)
    sizes: dict[str, int] = {}
    for name in FILES:
        request = urllib.request.Request(BASE_URL + name + ".gz", method="HEAD")
        with urllib.request.urlopen(request, timeout=30) as response:
            sizes[name] = int(response.headers.get("Content-Length") or 0)
    total, done = max(1, sum(sizes.values())), 0
    for name, expected in FILES.items():
        target = folder / name
        if target.is_file():
            done += sizes[name]
            continue
        compressed = folder / (name + ".gz.part")
        with urllib.request.urlopen(BASE_URL + name + ".gz", timeout=60) as response, compressed.open("wb") as out:
            while chunk := response.read(1 << 16):
                out.write(chunk)
                done += len(chunk)
                if on_progress:
                    on_progress(done / total, name)
        digest = hashlib.sha256()
        partial = folder / (name + ".part")
        with gzip.open(compressed, "rb") as source, partial.open("wb") as out:
            while chunk := source.read(1 << 20):
                digest.update(chunk)
                out.write(chunk)
        compressed.unlink()
        if digest.hexdigest() != expected:
            partial.unlink()
            raise RuntimeError(f"{name} failed its integrity check")
        partial.replace(target)
    return folder
