![SOHBAT — Your voice. Your words. Your device.](docs/assets/banner.png)

# SOHBAT

**Local push-to-talk dictation for Windows.** Hold **Ctrl + Windows**, speak, then release both keys to insert your words into the focused text field.

SOHBAT runs Moonshine Tiny Streaming on your computer for English, and [tinyasr](https://github.com/dkaraush/tinyasr) for Persian. After the initial dependency and model download, normal dictation works offline. No account, cloud transcription, or API key is required.

> English and Persian (Farsi). Windows 11 has been tested.

## Install on Windows

Download [SOHBAT Setup 0.2.0 for Windows x64](https://github.com/mathofdynamic/SOHBAT/releases/download/v0.2.0/SOHBAT-Setup-0.2.0-windows-x64.exe) from the [release page](https://github.com/mathofdynamic/SOHBAT/releases/tag/v0.2.0). The installer includes the English Tiny Streaming model, the Persian model and the Python runtime; no separate download is needed. It is unsigned, so Windows may display a publisher warning. Verify the download against the release's `SHA256SUMS.txt`.

Installation is per user and does not require administrator access. Open SOHBAT from Start, then use its tray icon for Settings. Enable **Launch SOHBAT when I sign in** to start with Windows.

For future versions, run the newer installer. It updates the same registered installation, preserves your settings and startup preference, and removes obsolete runtime files. Close SOHBAT when prompted. Older installers refuse to replace a newer version. Updates are manual; the app does not contact an update service.

Settings and logs remain in `%LOCALAPPDATA%\SOHBAT`; the default installation is `%LOCALAPPDATA%\Programs\SOHBAT`. Existing external model paths remain unchanged. A fresh installation uses the bundled model.

## What it does

- Global hold-to-talk or toggle shortcut, configurable without restarting.
- A click-through translucent recording capsule with live microphone levels and streaming partial text.
- Interruptible island-style expansion, reduced-motion and reduced-transparency options.
- Clipboard paste with clipboard restoration, plus a simulated-typing option.
- Browser and Electron editor compatibility, with focused-window checks.
- Offline cleanup of whitespace, capitalization, punctuation, and optional filler removal.
- English and Persian dictation, switchable from the tray menu without restarting.
- Right-to-left Persian text in the overlay, rendered with the bundled Vazirmatn font, and a language badge while you speak.
- Compact settings, light/dark themes, microphone selection remembered by device name, a test field, and optional Windows startup.
- One model loaded at startup and kept warm between recordings.

![SOHBAT recording settings](docs/assets/settings-light.png)

## Run from source

Requirements: **64-bit Windows**, Python **3.10–3.14**, a microphone, and an internet connection for first-time setup. Development was verified with Python 3.14.3 on Windows 11.

```powershell
git clone https://github.com/mathofdynamic/SOHBAT.git
cd SOHBAT
./scripts/setup.ps1
./run.ps1
```

Setup creates `.venv`, installs the project and development checks, then downloads the English Tiny Streaming model. If PowerShell blocks local scripts, use a process-scoped policy for the current terminal:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
```

For a console launch:

```powershell
.venv/Scripts/python -m sohbat
```

The app lives in the system tray. Click or double-click its icon to open Settings. Right-click for **Settings**, **Language** (English or Persian, applied immediately), **Pause dictation** / **Resume dictation** (the icon greys out while paused), and **Quit SOHBAT**.

### Using the shortcut

1. Click the text field you want to write into.
2. Hold **Ctrl + Windows** and speak.
3. Release **both keys**. SOHBAT finalizes the text and pastes it.

Presses under 250 ms are ignored. Silence alone does not end a recording. Toggle mode starts and stops on separate shortcut presses; each press must last at least 250 ms. Dictation is capped at five minutes.

If focus changes during dictation, insertion is canceled. Browser compatibility permits a focused Chromium/Electron editor host when Windows accessibility cannot identify its text caret. Some applications still need manual validation. Windows can block input into elevated applications.

## First-time model download

```powershell
./scripts/download-model.ps1
```

The downloader requests **English, `ModelArch.TINY_STREAMING`, architecture 2** and records its local path. SOHBAT never calls the downloader during normal startup.

For a manual download, use the eight files listed in [the model guide](docs/MODELS.md). Place them together under `models/tiny-streaming-en`, then run the path-configuration command in that guide. Model weights are excluded from this repository.

Small Streaming and Medium Streaming use architecture numbers **4** and **5**; download and switch them from Settings → Language (see below).

## Local installation and updates

The repository includes an optional local packaging and installation workflow:

```powershell
./scripts/install.ps1
```

It builds a PyInstaller directory distribution, updates `%LOCALAPPDATA%/Programs/SOHBAT`, creates a Start Menu shortcut, preserves preferences, and restarts the same app. It does **not** publish a GitHub release.

Preferences and rotating diagnostic logs live under `%LOCALAPPDATA%/SOHBAT`. Existing installations under the former Flowlet name migrate their settings and managed model files automatically. The old startup entry and shortcut are replaced. Legacy files are retained to avoid deleting user data.

Enable **Open at sign-in** in Settings → Text to start with Windows.

## Verification

```powershell
./scripts/check.ps1
```

This runs Ruff, mypy, and pytest. Tests cover text cleanup, hold/toggle gestures, real model streaming against three synthetic English fixtures, preferences keyboard/save behavior, and spring continuity. The engine test is skipped if the optional local model fixture directory is absent.

```powershell
.venv/Scripts/python scripts/benchmark.py
.venv/Scripts/python scripts/capture_ui.py
.venv/Scripts/python scripts/smoke_injection.py
```

The native capture script renders settings, overlay states, focus indicators and animation frames, and records transparency, timing and focus evidence under ignored `.perfection/` output. The injection smoke needs Windows to grant its test window foreground focus.

### Measurements from development

These are measurements on one Windows 11 machine, not performance guarantees:

| Check | Observed |
|---|---:|
| Cached Tiny Streaming model load | 223 ms |
| First partial transcript | After 0.6 s of fixture audio |
| Finalization, three 3.0–3.9 s synthetic clips | 6.95–7.95 ms |
| Fixture recognition | One substitution across 26 reference words |
| Full installed app resident memory | Approximately 249 MB |
| Settled idle CPU | 0.0% in the sampled interval |
| Success state to hidden overlay | Approximately 343 ms |

Finalization time is **not** release-to-paste latency. Cold process-to-ready time and end-to-end latency for a five-second utterance remain unmeasured. See [MANUAL_TESTS.md](MANUAL_TESTS.md) for physical-hardware and application checks.

## Current limitations

- English (Moonshine) and Persian (tinyasr) only; one language is active at a time.
- Editable-focus detection varies by application. Elevated targets and some custom editors can reject paste.
- Microphone unplug/reconnect recovery, five-minute cap/toggle synchronization, and fallback resampling need broader real-world testing.
- A model-load failure currently requires correcting the model path and relaunching.
- Clipboard restoration can fail if another process owns the clipboard; failures are logged.
- Screen-reader announcements and 200% text scaling have not been fully validated.
- The recording surface uses a clipped, sampled desktop blur rather than native Windows acrylic. If desktop sampling is unavailable, it uses a solid readable fallback.

## Project structure

```text
sohbat/
  engine/          SpeechEngine interface and Moonshine streaming adapter
  audio.py         Microphone capture, bounded buffer, levels, resampling
  hotkey.py        Global shortcut and gesture state
  inject.py        Focus checks, clipboard paste, typing
  accessibility.py Windows UI Automation focus inspection
  ui/              Preferences, tray, island, bundled typography
  config.py        Per-user JSON settings and legacy migration
  main.py          Worker, Qt signals, lifecycle and single-instance lock
scripts/           Setup, model download, checks, captures and local packaging
tests/             Unit/integration checks and synthetic WAV fixtures
docs/              Model instructions, branding and README assets
```

## Credits and license

SOHBAT's own source is licensed under [MIT](LICENSE). Speech recognition uses [Moonshine Voice](https://github.com/moonshine-ai/moonshine) for English and [tinyasr](https://github.com/dkaraush/tinyasr) for Persian. tinyasr and its models are GPL-3.0-or-later, so distributed builds that include `tinyasr.dll` are provided as a whole under GPL-3.0-or-later; see [third-party notices](installer/THIRD_PARTY_NOTICES.md). Inter and [Vazirmatn](https://github.com/rastikerdar/vazirmatn) are bundled under their SIL Open Font Licenses ([Inter](sohbat/assets/fonts/OFL.txt), [Vazirmatn](sohbat/assets/fonts/Vazirmatn-OFL.txt)).

The microphone logo and banner were created with image generation for this project. See [branding notes](docs/BRANDING.md). Model weights and third-party dependencies retain their own licenses.

### Backdrop blur

The recording capsule blurs the desktop directly behind it while keeping its caption sharp. The material refreshes at most ten times a second while visible, and reuses its cached background during expansion/collapse to keep motion smooth. Reduced transparency disables sampling and uses a solid surface. Pixels remain in memory and are discarded when the overlay hides.

The sampler briefly excludes only its own window through [Windows display affinity](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-setwindowdisplayaffinity), restores the previous setting immediately, and applies [Qt's blur effect](https://doc.qt.io/qtforpython-6/PySide6/QtWidgets/QGraphicsBlurEffect.html) before clipping the result to the capsule.

Run `.venv/Scripts/python scripts/verify_backdrop.py` for a controlled desktop-pattern check, native captures, and edge-energy/focus/fallback evidence.

![Backdrop blur over a controlled striped desktop pattern](docs/assets/backdrop-blur.png)

### Download and switch models

Open Settings → Language and keep **English** selected. Choose Tiny Streaming (fastest), Small Streaming, or Medium Streaming, then **Download and use**. Progress appears in Settings. Downloads require internet; recognition remains offline. A successful switch is saved immediately and applies without restarting. If loading fails, the current model remains active. Finish recording before switching. All three choices are English only.

### Persian (Farsi) dictation

The installer already includes the Persian model: choose **Language → Persian (فارسی)** in the tray menu, or **Use Persian** in Settings → Language. When running from source, Settings → Language → **Download and use** downloads the tinyasr `en-fa` model (about 29 MB compressed, from a pinned upstream commit, checked against SHA-256) into `%LOCALAPPDATA%\SOHBAT\models\tinyasr-en-fa`. The switch applies without restarting. Recognition is offline and adds Persian punctuation and digits. English capitalization is skipped for Persian text. Switch back by choosing **English** and **Download and use**; already downloaded models are reused.

Running from source also needs the tinyasr library, built with the Rust MSVC toolchain:

```powershell
./scripts/build-tinyasr.ps1
```

This fetches tinyasr's source at the pinned commit and writes `sohbat/engine/native/tinyasr.dll`. `scripts/package.ps1` refuses to build without it.
