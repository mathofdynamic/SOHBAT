# Third-party software

SOHBAT's own source code is MIT-licensed. Because this distribution includes tinyasr, which is licensed under the GNU General Public License v3.0 or later, the distributed application as a whole is provided under GPL-3.0-or-later. This distribution also includes software with separate licenses, including Python, Qt/PySide6, Moonshine Voice and its English Tiny Streaming model, NumPy/SciPy, sounddevice/PortAudio, pynput, comtypes, Inter and Vazirmatn.

The `licenses` directory contains license/notice files collected from the build's installed distributions, including development packages whose code may not be present in the executable. Inter's and Vazirmatn's SIL Open Font Licenses are alongside the fonts in `_internal/sohbat/assets/fonts`. Vazirmatn (https://github.com/rastikerdar/vazirmatn) renders Persian text. Moonshine's MIT notice is included separately.

Qt/PySide6 components are dynamically linked in the `_internal` directory. Their LGPL licenses and applicable exceptions remain in force; SOHBAT's MIT license does not replace them. The directory-based app layout allows the Qt/PySide6 DLLs to be replaced with compatible modified versions. The corresponding Qt 6.10.3 and PySide6 6.10.3 source releases are available from the Qt project:

- https://download.qt.io/archive/qt/6.10/6.10.3/single/
- https://download.qt.io/official_releases/QtForPython/pyside6/PySide6-6.10.3-src/
- https://code.qt.io/cgit/pyside/pyside-setup.git/tag/?h=v6.10.3

Source code and build instructions for SOHBAT: https://github.com/mathofdynamic/SOHBAT

## tinyasr (Persian dictation)

SOHBAT's Persian dictation uses [tinyasr](https://github.com/dkaraush/tinyasr) by dkaraush, built from commit `5ee3fa3c24119d34ef9789da3b27111e1c1d40c8` as `tinyasr.dll`. tinyasr and its model files, including the `en-fa` Persian model that SOHBAT downloads on request, are licensed under GPL-3.0-or-later; see `licenses/tinyasr-GPL-3.0.txt`. Corresponding source: https://github.com/dkaraush/tinyasr/tree/5ee3fa3c24119d34ef9789da3b27111e1c1d40c8, built with `scripts/build_tinyasr.py` in the SOHBAT repository. The models were trained mainly on YODAS v3 (ESPnet, CC BY 3.0). Voice activity detection uses Silero VAD (MIT).
