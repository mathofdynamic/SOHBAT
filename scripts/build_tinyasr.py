"""Fetch tinyasr source at the pinned commit and build sohbat/engine/native/tinyasr.dll.

Requires the Rust MSVC toolchain (rustup default stable-x86_64-pc-windows-msvc).
Only the source files are fetched; the upstream repository also holds ~500 MB of models.
"""
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sohbat.persian_model import COMMIT

SOURCES = ["Cargo.toml", "LICENSE", "include/tinyasr.h"] + [f"src/{name}.rs" for name in (
    "compat", "fbank", "ffi", "file", "kernels", "lib", "model", "no_std_runtime", "onnx", "par",
    "pool", "session", "text", "tinypar", "vad", "zapformer")]


def fetch(relative: str, destination: Path) -> None:
    url = f"https://raw.githubusercontent.com/dkaraush/tinyasr/{COMMIT}/{relative}"
    for attempt in range(4):
        try:
            with urllib.request.urlopen(url, timeout=60) as response:
                destination.write_bytes(response.read())
            return
        except OSError as error:
            if attempt == 3:
                raise SystemExit(f"Could not download {relative}: {error}")
            time.sleep(2)


def main() -> None:
    cargo = shutil.which("cargo") or str(Path.home() / ".cargo" / "bin" / "cargo.exe")
    with tempfile.TemporaryDirectory(prefix="tinyasr-") as temporary:
        source = Path(temporary)
        for relative in SOURCES:
            (source / relative).parent.mkdir(parents=True, exist_ok=True)
            fetch(relative, source / relative)
        subprocess.run([cargo, "rustc", "--release", "--features", "c-api", "--lib", "--crate-type", "cdylib"],
                       cwd=source, check=True)
        target = ROOT / "sohbat" / "engine" / "native"
        target.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source / "target" / "release" / "tinyasr.dll", target / "tinyasr.dll")
        shutil.copy2(source / "LICENSE", target / "TINYASR_LICENSE.txt")
    print(f"Built tinyasr {COMMIT[:7]} into {target}")


if __name__ == "__main__":
    main()
