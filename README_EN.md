# keyboard-go

[English](README_EN.md) | [简体中文](README.md)

[![CI](https://github.com/owlman/keyboard-go/actions/workflows/ci.yml/badge.svg)](https://github.com/owlman/keyboard-go/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/owlman/keyboard-go)](https://github.com/owlman/keyboard-go/releases)
[![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Qt](https://img.shields.io/badge/Qt-PySide6-41CD52?logo=qt&logoColor=white)](https://doc.qt.io/qtforpython-6/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**Keyboard Go** is a keyboard-only desktop Go (Weiqi/Baduk) game: move the cursor with the arrow keys, place stones with Enter, and open the menu with Space — play, save games, and change settings without touching a mouse. It includes 9×9 / 13×13 / 19×19 boards, complete Go rules, local area scoring, and three AI difficulty levels powered by the KataGo engine.

It is designed for players who want to play Go without leaving the keyboard, and works as a lightweight, offline-friendly desktop Go practice tool.

Source code is hosted on [GitHub](https://github.com/owlman/keyboard-go) and mirrored on [Gitee](https://gitee.com/owlman/keyboard-go) (both public; official Release assets and GHCR images are published on GitHub).

## Download (v1.0.0)

No Python installation is required. Download the executable for your platform from the [v1.0.0 Release](https://github.com/owlman/keyboard-go/releases/tag/v1.0.0):

| Asset | Platform | Download |
| --- | --- | --- |
| `KeyboardGo.exe` | Windows x64 (single-file, windowed) | [Download](https://github.com/owlman/keyboard-go/releases/download/v1.0.0/KeyboardGo.exe) |
| `KeyboardGo-linux-x86_64` | Ubuntu 24.04 x86_64 (glibc ≥ 2.34) | [Download](https://github.com/owlman/keyboard-go/releases/download/v1.0.0/KeyboardGo-linux-x86_64) |
| `KeyboardGo-macos-arm64` | macOS Apple Silicon (macOS 14+) | [Download](https://github.com/owlman/keyboard-go/releases/download/v1.0.0/KeyboardGo-macos-arm64) |
| `KeyboardGo-macos-x86_64` | macOS Intel (macOS 14+) | [Download](https://github.com/owlman/keyboard-go/releases/download/v1.0.0/KeyboardGo-macos-x86_64) |

Checksums: [SHA256SUMS.txt](https://github.com/owlman/keyboard-go/releases/download/v1.0.0/SHA256SUMS.txt). See [CHANGELOG.md](CHANGELOG.md) for release notes.

> None of the binaries include KataGo or its model weights; you still need to configure an engine as described below. On minimal Linux systems, install the following runtime libraries:

```bash
sudo apt install libegl1 libgl1 libxkbcommon0 libdbus-1-3 libfontconfig1 libxcb-cursor0 libxkbcommon-x11-0
```

The macOS binaries are not code-signed. Run `chmod +x` on downloaded Linux/macOS binaries if they lack execute permission. If Gatekeeper blocks the app on macOS, allow it in System Settings or remove the quarantine attribute.

## First Launch and KataGo Setup

On first launch, the application shows a "Welcome to Keyboard Go" guide that:

- introduces the basic controls and what the app does;
- automatically checks whether the KataGo executable, model file, and optional config file are present;
- provides **Open KataGo Download Page** and **Configure KataGo…** buttons (the latter opens the Settings dialog directly);
- lets you choose **Later** to enter the main window first. You can reopen the guide later from **Help → First-Run Guide…**.

In the Settings dialog, choose the executable file, model file, and optional config file. The app validates that these files exist before saving; if anything is missing, it lists the missing items and blocks saving. After saving, the warning banner at the top disappears and the status bar shows **AI: Ready**.

### Manual Configuration

Configuration precedence, from highest to lowest: in-app Settings dialog → environment variables → defaults.

| Setting | Environment variable | Default | Notes |
| --- | --- | --- | --- |
| Executable | `KATAGO_EXE` | `katago` | Bare command names are resolved via `PATH` |
| Model file | `KATAGO_MODEL` | `model.bin.gz` | Path to KataGo network weights |
| Engine config | `KATAGO_CONFIG` | empty | GTP config file (e.g. `default_gtp.cfg`) |

You can also edit the user configuration file directly:

- Windows: `%APPDATA%\KeyboardGo\config.json`
- Linux / macOS: `~/.config/KeyboardGo/config.json`

Example configuration JSON (Windows paths shown; on Linux/macOS replace them with real absolute paths):

```json
{
  "engine": {
    "executable": "C:\\path\\to\\katago.exe",
    "model_path": "C:\\path\\to\\model.bin.gz",
    "config_path": "C:\\path\\to\\default_gtp.cfg",
    "startup_timeout_s": 10.0,
    "move_timeout_s": 30.0,
    "score_timeout_s": 30.0
  },
  "board_size": 19,
  "komi": 7.5,
  "difficulty": "normal",
  "theme": "classic",
  "onboarding_completed": true
}
```

To prepare the engine manually:

1. Download the KataGo executable for your platform from [KataGo Releases](https://github.com/lightvector/KataGo/releases), and prepare network weights (`.bin.gz` / `.txt.gz`) and a GTP config file (you can use the official `default_gtp.cfg`) following the [KataGo documentation](https://github.com/lightvector/KataGo#compiling-and-running-katago).
2. Launch the app and click **Configure KataGo…** in the first-run guide, or press Space to open the menu → Settings…, then fill in the executable, model file, and config file paths. You can also set `KATAGO_EXE` / `KATAGO_MODEL` / `KATAGO_CONFIG`, or edit `config.json` directly.
3. Return to the main window and confirm the top warning banner is gone and the status bar shows "AI: Ready". If it still shows "AI: Not configured", check that the file paths are accessible.

> When KataGo is not configured or files are missing, a persistent warning banner appears at the top of the window and the status bar shows "AI: Not configured". Pressing Enter to place a stone in this state will roll back the move because the AI cannot respond, and an error banner will appear.

## Features

- **Keyboard-only operation**: arrow keys move the cursor, Enter places a stone, P passes, R resigns, Ctrl+Z undoes, Space opens the menu, and Esc cancels. Menus, settings, and dialogs can all be operated with the keyboard alone.
- **Complete Go rules**: 9×9 / 13×13 / 19×19 boards; multi-group captures; liberties and board edges; suicide prohibition; simple ko / positional superko (positional superko by default); pass, resignation, and game end.
- **Local scoring**: Chinese area scoring (living stones + surrounded territory of one color + white komi), with conservative dead-stone suggestions. At game end you can adjust dead stones manually in the **Adjust Dead Stones** dialog and recalculate without the engine.
- **KataGo AI play**: calls KataGo via GTP in a background thread so the UI never blocks. Timeouts, crashes/exits, or invalid responses show a message and roll back the human move so you can retry.
- **Games and saves**: new game, grouped undo of human+AI moves, resignation, dead-stone adjustment; JSON save files (`.kgsave.json`) and SGF import/export (moves, final result, and board size).
- **Persistent settings**: board size, komi, difficulty, theme, and KataGo executable/model/config paths are saved in the user config directory; the first-run guide completion flag is also persisted.
- **Themes and difficulty**: Classic / High Contrast board palettes; Easy / Normal / Hard AI levels controlled via KataGo `maxVisits` and `maxTime`.

## Requirements

| Component | Requirement |
| --- | --- |
| Python | >= 3.12 (3.14 recommended; only needed to run from source) |
| Qt binding | `PySide6-Essentials>=6.10` |
| AI engine | KataGo (required for human-vs-AI play; local end-of-game scoring does not need it) |

## Run from Source

Windows (PowerShell):

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev]"
.venv\Scripts\python.exe src\main.py
```

Linux / macOS:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
.venv/bin/python src/main.py
```

To run the game without development tools, replace `".[dev]"` with `"."`.

## Keyboard Controls

| Key | Action |
| --- | --- |
| Arrow keys | Move board cursor (hold to repeat) |
| Enter / Numpad Enter | Confirm move |
| P | Pass |
| R | Resign |
| Ctrl+Z | Undo |
| N | New game |
| S | Save game |
| O | Open saved game |
| Space | Open/close keyboard menu overlay (Resume, New, Open, Save, Settings, Quit) |
| Tab | Move focus to menu buttons |
| Esc | Close menu / dismiss illegal-move message |

The top menu bar also provides **Game** (New / Open / Save / Import SGF… / Export SGF… / Undo / Pass / Resign / Quit), **Settings**, and **Help** (First-Run Guide, Controls).

> The authoritative key map is `map_key` in `src/keyboard_go/presentation/keyboard_controller.py` (covered by `tests/gui/test_gui.py::test_keyboard_mapping_and_context`).

## Games and Saves

- **Rules**: Chinese area scoring, default komi 7.5 for White; positional superko is the default ko rule.
- **Game end**: two consecutive passes end the game; local scoring gives conservative dead-stone suggestions, which you can correct in the **Adjust Dead Stones** dialog before recalculating.
- **Undo**: grouped undo removes the human move together with the AI response.
- **Save format**: `.kgsave.json` stores configuration, move list, dead-stone marks, and final result, with `schema_version` set to 1; SGF import/export preserves moves, final result, and board size.
- **AI error handling**: on AI timeout, KataGo exit/crash, or invalid response, the UI reports the error and rolls back the human move so you can retry.

## Project Structure and Architecture

```text
src/
  main.py                      # Entry point: wire dependencies, start Qt loop and worker thread
  keyboard_go/
    domain/                    # Pure rules: board, rules, game state, scoring (no GUI/engine)
    application/               # GameSession, GameController, config contracts
    infrastructure/            # GTP client, KataGo adapter, JSON persistence, logging, SGF
    presentation/              # BoardWidget, keyboard controller, main window, dialogs
tests/
  unit/                        # Unit tests (domain/application/infrastructure)
  integration/                 # Integration tests (Controller + KataGoEngine + fake GTP)
  gui/                         # GUI keyboard flows and async responsiveness tests
  stability/                   # Multi-game stability tests
  architecture/                # Layering dependency checks (AST)
  acceptance/independent/      # Independent JSON rules cases (expectations written independently)
docs/
  ARCHITECTURE.md              # Architecture and layering constraints
  TEST_PLAN.md                 # Test strategy, independent case schema, acceptance mapping
  RELEASE.md                   # Release process and artifact verification
  AGENT_DEVELOPMENT_REPORT.md  # Background and Agent programming experiment report
```

Layering rules: `domain` depends on nothing above it; `application` does not depend on infrastructure/presentation or PySide6; `presentation` depends only on application (accessing config/engine through ports), never directly on infrastructure. These are enforced by `tests/architecture/test_layer_rules.py`.

## Testing and Quality Checks

```powershell
$env:QT_QPA_PLATFORM = "offscreen"   # headless GUI tests
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m ruff check src tests
.venv\Scripts\python.exe -m mypy src
```

- Independent rules cases live in `tests/acceptance/independent/*.json`, loaded and parameterized by `tests/unit/domain/test_rules_json_cases.py`; expectations are never generated by the implementation under test.
- End-to-end tests requiring a real KataGo are marked `real_engine` and skipped by default.
- Headless GUI tests require `QT_QPA_PLATFORM=offscreen`.
- CI (`.github/workflows/ci.yml`) runs Ruff, mypy, and pytest on push / pull request. Tags matching `v*` trigger cross-platform builds and an automatic GitHub Release.

## Packaging Standalone Apps

Build outputs are not tracked (`.gitignore` excludes `build/` and `dist/`).

### Windows

```powershell
.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean KeyboardGo.spec
```

The output is `dist\KeyboardGo.exe` (single-file, windowed, without KataGo or model weights). `KeyboardGo.spec` is kept in the repository for reproducible builds.

### Linux / macOS

PyInstaller cannot cross-compile from Windows to Linux/macOS, so `.github/workflows/build-cross-platform.yml` builds on four GitHub Actions runners (`windows-latest`, `ubuntu-24.04`, `macos-latest` for arm64, `macos-15-intel` for x86_64), runs a 6-second headless startup smoke test, and uploads artifacts. Pushing a `v*` tag also collects all four platform binaries, generates `SHA256SUMS.txt`, and creates a GitHub Release. See [docs/RELEASE.md](docs/RELEASE.md) for the full process.

- `dist/KeyboardGo-linux-x86_64`: Ubuntu 24.04 x86_64 ELF
- `dist/KeyboardGo-macos-arm64`: Apple Silicon Mach-O
- `dist/KeyboardGo-macos-x86_64`: Intel Mach-O

### Container Image (GitHub Packages / GHCR)

On `v*` tags or manual dispatch, `.github/workflows/publish-container.yml` publishes a GitHub Container Registry image linked to this repository's Packages:

- `ghcr.io/owlman/keyboard-go:1.0.0`
- `ghcr.io/owlman/keyboard-go:latest`

The image is based on Debian Bookworm + Python 3.12 with Qt/XCB runtime libraries. It runs in a Linux desktop environment through X11, with your local KataGo directory mounted and configured to the in-container path:

```bash
docker run --rm \
  -e DISPLAY="$DISPLAY" \
  -v /tmp/.X11-unix:/tmp/.X11-unix \
  -v "$HOME/.config/KeyboardGo:/root/.config/KeyboardGo" \
  ghcr.io/owlman/keyboard-go:1.0.0
```

If X11 rejects the connection, try `xhost +local:docker` temporarily on the host. The image is public: `docker pull ghcr.io/owlman/keyboard-go:1.0.0`. Windows/macOS desktop users should prefer the native binaries from the Release rather than the container.

## Known Limitations

- Binaries do not bundle KataGo or model weights; you must install and configure them separately. The first-run guide and Settings validation help locate missing files but do not download engines automatically.
- Local scoring uses conservative dead-stone suggestions for complex life-and-death positions; you may need to correct them in **Adjust Dead Stones**.
- Without KataGo, you can still use local rules and end-of-game scoring, but not human-vs-AI play.
- macOS builds use PySide6 6.12.1 (macOS 14+), are unsigned, and are not notarized.
- Version v1.0.0 supports 9×9 / 13×13 / 19×19 boards, Chinese area scoring, and three AI levels; byo-yomi, game review/analysis, and online play are not supported yet.
- The application UI is currently in Chinese; documentation is available in both English and Chinese.

## Documentation

### English Documentation

- [CHANGELOG.md](CHANGELOG.md): release notes
- [SPEC_EN.md](SPEC_EN.md): product requirements, non-functional requirements, technical constraints, and acceptance criteria
- [docs/ARCHITECTURE_EN.md](docs/ARCHITECTURE_EN.md): architecture design, layering contracts, and key flows
- [docs/TEST_PLAN_EN.md](docs/TEST_PLAN_EN.md): test plan, independent JSON case schema, and acceptance mapping
- [docs/DEVELOPMENT_PLAN_EN.md](docs/DEVELOPMENT_PLAN_EN.md): phased development plan, milestones, and risks
- [docs/REQUIREMENTS_EN.md](docs/REQUIREMENTS_EN.md): requirements analysis and clarification records
- [docs/RELEASE_EN.md](docs/RELEASE_EN.md): release process, download links, and checksum verification
- [docs/AGENT_DEVELOPMENT_REPORT_EN.md](docs/AGENT_DEVELOPMENT_REPORT_EN.md): development background and Agent programming experiment report
- [LICENSE](LICENSE): MIT license

### Chinese Documentation

- [README.md](README.md): Chinese README
- [SPEC.md](SPEC.md): product requirements, non-functional requirements, technical constraints, acceptance criteria
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): architecture design, layering contracts, and key flows
- [docs/TEST_PLAN.md](docs/TEST_PLAN.md): test plan, independent JSON case schema, and acceptance mapping
- [docs/DEVELOPMENT_PLAN.md](docs/DEVELOPMENT_PLAN.md): phased development plan, milestones, and risks
- [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md): requirements analysis and clarification records
- [docs/RELEASE.md](docs/RELEASE.md): release process, download links, and checksum verification
- [docs/AGENT_DEVELOPMENT_REPORT.md](docs/AGENT_DEVELOPMENT_REPORT.md): development background and Agent programming experiment report
- [tasklist.md](tasklist.md): phased task list and progress

## License

This project is licensed under the [MIT License](LICENSE), Copyright (c) 2026 owlman.
