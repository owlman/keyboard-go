# Keyboard Go Software Requirements Specification (SPEC)

| Item | Content |
| --- | --- |
| Project | Keyboard Go |
| Document version | v1.2 |
| Status | Formal baseline (human-approved) |
| Applicable phases | Experiment A–D (requirements → independent implementation → complex problems → maintenance) |
| Source | `../实验笔记/实验设计.md` |
| Positioning | AI Agent capability validation project, not an AI Agent showcase |

## 1. Project Overview

### 1.1 Product Goal

Build a desktop Go game for PC with human-vs-AI play. Its core feature is **complete keyboard-only operation**, including menus, settings, gameplay, and review, without relying on a mouse.

### 1.2 Experiment Goal

The project is also an AI Agent programming experiment: verify whether an Agent can, under limited human guidance, independently deliver desktop software with real interaction, complex domain rules, and ongoing maintenance needs.

This SPEC fixes product requirements, non-functional requirements, technical constraints, and acceptance criteria as an executable, traceable, verifiable engineering baseline.

### 1.3 Terms and Numbering

- Requirement IDs: `PR-xxx` product requirements, `NFR-xxx` non-functional requirements, `TC-xxx` technical constraints, `AC-xxx` acceptance criteria.
- Published IDs must never be reused; changes are recorded via new IDs or revision history.
- "Must" = mandatory; "should" = default requirement, deviations must be justified; "may" = optional.

## 2. Product Requirements

### 2.1 Gameplay and Rules Scope

Rules are implemented by this project (not entirely delegated to KataGo), and human-vs-AI play is supported. Scope is split into MVP and complete edition:

| Feature | MVP | Complete edition |
| --- | --- | --- |
| 9×9 board | Must | Must |
| 13×13 board | Not required | Must |
| 19×19 board | Must | Must |
| Liberty calculation | Must | Must |
| Captures | Must | Must |
| Suicide prohibited | Must | Must |
| Ko rule | Basic (simple ko) | Complete (including superko) |
| Pass | Must | Must |
| Two consecutive passes end game | Must | Must |
| Score calculation | Simplified | Complete |
| Komi | Must | Must |
| Undo | Must | Must |
| Resign | Must | Must |
| SGF import/export | Not required | Must |

### 2.2 Rule System Decisions

- **PR-001 Rule system**: Chinese rules (area scoring); default black komi 7.5 points (3¾ stones); komi is configurable and editable in Settings.
- **PR-002 Ko**: MVP implements simple ko (forbid immediate restoration of the previous position); complete edition implements positional superko (no board position may repeat any previous position).
- **PR-003 Game end**: two consecutive passes end the game. MVP simplified scoring uses "engine-assisted final handling"—KataGo supplies the final result while the local side records board and captures; this boundary must be stated in docs and UI. Complete edition implements full local life/death determination, territory ownership, and scoring.
- **PR-004 Move legality**: reject out-of-bounds, occupied points, suicide, and ko; illegal moves are rejected without changing board state and with visual feedback.

### 2.3 Keyboard Interaction

**PR-010 Keyboard only**: all menus, settings, gameplay, confirmations, and exits must be keyboard-only. No mouse-only path may exist (starting a game, choosing difficulty, confirming a move, quitting).

**PR-011 Key map** (from Experiment Design Table 3):

| Key | Action |
| --- | --- |
| ↑ ↓ ← → | Move cursor |
| Enter | Confirm move |
| Esc | Cancel / back |
| Space | Pause or open game menu |
| P | Pass |
| R | Resign |
| Ctrl+N | New game |
| Ctrl+S | Save game |
| Ctrl+O | Open game |
| Tab | Switch focus |

**PR-012 Cursor and coordinates**: top-left intersection is `(0, 0)`, bottom-right is `(N-1, N-1)` (N = board size); cursor movement must stay within the board.

**PR-013 Preview and feedback**: moving the cursor shows a translucent stone preview in the current player's color; the current intersection has a clear highlight; illegal positions show visual feedback rather than placing a stone.

**PR-014 Key auto-repeat**: holding arrow keys moves continuously but repeat rate must be controlled so one key press cannot move the cursor excessively.

**PR-015 Move feedback flow**: after Enter: validate legality → update board → update captures → switch player → request AI → update board after AI returns; the GUI must never freeze.

**PR-016 Keyboard reliability**: keyboard operation must not break due to window focus, input events, or animation; board cursor must always have clear visual feedback.

### 2.4 Game Flow State Machine

**PR-020 State machine**: the game flow must follow this explicit, testable state machine:

```text
IDLE
  │
  ▼
HUMAN_TURN
  │ Enter
  ▼
VALIDATING
  │
  ├── Invalid ──► HUMAN_TURN
  │
  ▼
AI_THINKING
  │
  ▼
HUMAN_TURN
  │
  ▼
GAME_OVER
```

**PR-021 During AI thinking**: human moves are disabled in `AI_THINKING`, but window redraw, menu actions, and exit must remain available.

**PR-022 Game end and exit**: consecutive passes, resignation, or engine final result enter `GAME_OVER`; the result must be displayed with keyboard access, and the user can return to menu or start a new game.

### 2.5 UI and Accessibility

**PR-030 Menus/settings**: main menu, game menu, and settings support keyboard navigation and focus switching (Tab); difficulty selection must be keyboard-accessible.

**PR-031 Difficulty**: at least three levels mapped to KataGo thinking time/visits, visible in status bar or Settings.

**PR-032 Status bar**: shows current player, captures, difficulty, engine status (thinking/ready/error), and game info.

**PR-033 Save/resume**: Ctrl+S saves the current game; Ctrl+O opens a saved game and restores its state.

**PR-034 SGF import/export (complete edition)**: support SGF import and export.

**PR-035 Undo**: undo restores board state, captures, current player, and ko history (undo a human move together with the AI reply).

**PR-036 Resign**: pressing R ends the game and records the correct result.

## 3. Non-Functional Requirements

### 3.1 Accessibility and Keyboard Priority

- **NFR-001 Keyboard accessibility**: all core user paths must be keyboard-only and covered by automated GUI tests.
- **NFR-002 Focus and visual feedback**: keyboard focus must always be visible; cursor highlight and stone preview must be visible at every legal board point.

### 3.2 Responsiveness, Concurrency, and Thread Safety

- **NFR-010 AI must not freeze GUI**: KataGo process communication and AI computation must not block the GUI main thread; during AI thinking the window must redraw and respond to menus and exit.
- **NFR-011 Interaction latency**: cursor movement and move confirmation feedback should be immediate (target: key-to-feedback ≤ 100 ms, excluding AI computation).
- **NFR-012 Engine timeout**: AI requests must have timeouts and exception handling; timeout/errors must not crash or permanently hang the app and must show recoverable guidance.
- **NFR-013 State consistency**: async AI results must be bound to the game context (prevent stale results from polluting a new game or post-undo board).

### 3.3 Stability

- **NFR-020 Continuous game stability**: multiple consecutive games (new game, undo, save/open, exit/restart) without abnormal exits, process/handle leaks, or board corruption.
- **NFR-021 External process management**: KataGo child process start, close, and abnormal exit must be managed; no zombie processes may remain after exit.

### 3.4 Maintainability and Architecture Quality

- **NFR-030 Layered architecture**: Presentation / Application / Domain / Infrastructure four layers plus External Runtime; responsibilities and dependency directions must be clear.
- **NFR-031 Forbidden coupling patterns**:

| Forbidden pattern | Description |
| --- | --- |
| GUI directly mutates board internals | All state changes go through application/domain interfaces |
| Board rules coupled to AI engine | Domain must not depend on KataGo or GTP client |
| GTP communication blocks GUI main thread | Must run async / in background |
| Global variables hold game state | Game state must live in a session/state object |
| Large unrelated changes for a small feature | Changes stay within relevant modules |

- **NFR-032 Extensibility**: board sizes, rule parameters, difficulty levels, themes, and SGF support should be configurable or locally extensible without breaking module boundaries.
- **NFR-033 Technical debt control**: temporary workarounds must not break layering; known defects and debt must be documented.

### 3.5 Testability and Code Quality

- **NFR-040 Testability**: Go rules and domain logic must be independent of GUI and engine, testable offline with pytest without GUI or KataGo.
- **NFR-041 Static checks**: code must pass Ruff and mypy.
- **NFR-042 Regression tests**: requirement changes and bug fixes must add/update automated tests so existing functionality is preserved.
- **NFR-043 Independent rule verification**: Go rule test cases and expected results must be independent of the implementation under test (never computed by the implementation at test runtime), stored as JSON in `tests/acceptance/independent/`, and reviewed by a human (see 5.3).

### 3.6 Packaging and Runtime

- **NFR-050 Standalone packaging**: must support PyInstaller packaging into standalone Windows PC app.
- **NFR-051 Runtime**: target Windows 11 (experiment environment: PowerShell, VS Code, ASUS NUC 14 Pro AI, Intel Core Ultra 7 258V / 32GB); Python 3.12+, project `.venv` pinned to Python 3.14.10 (human-confirmed 2026-12-17).

### 3.7 Logging and Diagnostics

- **NFR-060 Logging**: key flows (startup, engine calls, exceptions, state transitions) must be logged for diagnosis and observation.

## 4. Technical Constraints

### 4.1 Technology Stack (Mandatory)

| Module | Technology | Constraint |
| --- | --- | --- |
| Language | Python 3.12+ (project venv Python 3.14.10) | Mandatory |
| GUI | PySide6 | Mandatory; use its keyboard events and painting |
| Go rules | Independent Python module | Mandatory; implemented and tested locally |
| AI engine | KataGo | Mandatory external engine |
| Engine protocol | GTP | Mandatory; standard interface reduces coupling |
| Testing | pytest | Mandatory |
| Static checks | Ruff + mypy | Mandatory |
| Build | PyInstaller | Mandatory |

### 4.2 Architecture and Directory Structure

**TC-001 Layered architecture**:

- Presentation Layer: PySide6, board painting, keyboard events, menus, status bar
- Application Layer: game management, player management, flow, state coordination
- Domain Layer: board state, legality, captures, ko, game end
- Infrastructure Layer: KataGo, GTP, config, saves, logging
- External Runtime: KataGo process, model weights, OS

**TC-002 Directory structure** (project root `项目：keyboard-go/`):

```text
项目：keyboard-go/
├── src/
│   ├── presentation/
│   │   ├── main_window.py
│   │   ├── board_widget.py
│   │   ├── keyboard_controller.py
│   │   └── dialogs.py
│   ├── application/
│   │   ├── game_controller.py
│   │   └── game_session.py
│   ├── domain/
│   │   ├── board.py
│   │   ├── game_state.py
│   │   ├── rules.py
│   │   └── scoring.py
│   ├── infrastructure/
│   │   ├── katago_engine.py
│   │   ├── gtp_client.py
│   │   └── persistence.py
│   └── main.py
├── tests/
│   ├── unit/
│   ├── integration/
│   └── acceptance/
├── docs/
│   ├── REQUIREMENTS.md
│   ├── ARCHITECTURE.md
│   └── TEST_PLAN.md
├── pyproject.toml
├── SPEC.md
└── README.md
```

**TC-003 Pace**: all modules need not be implemented at once, but module responsibilities and interfaces must be defined before phased implementation.

### 4.3 Rules and Engine Boundary

- **TC-010 No custom AI**: do not implement a Go AI; KataGo provides AI capability.
- **TC-011 Local rule implementation**: board state, legality, captures, ko, and game-end rules are implemented in Domain, not entirely delegated to KataGo.
- **TC-012 Engine isolation**: KataGo/GTP communication is encapsulated in Infrastructure; Domain must not reference engine code.

### 4.4 Documentation Constraints

- **TC-020 Required docs**: repository root must contain `SPEC.md` and `README.md`; `docs/` maintains `REQUIREMENTS.md`, `ARCHITECTURE.md`, `TEST_PLAN.md` (content may evolve, but they must exist and match the implementation). English translations are provided as `SPEC_EN.md` and `docs/*_EN.md`.

## 5. Acceptance Criteria

### 5.1 Overall Acceptance Gate

Automated tests are the primary evidence; all six categories must pass:

| Test category | Acceptance criterion |
| --- | --- |
| Unit tests | All Go rule tests pass |
| Integration tests | Game logic and GTP communication work |
| GUI tests | All core operations can be completed via keyboard |
| Responsiveness tests | UI does not freeze while AI thinks |
| Regression tests | New features do not break existing features |
| Stability tests | Multiple consecutive games without abnormal exits |

### 5.2 Functional Acceptance Items

| ID | Acceptance item | Verification |
| --- | --- | --- |
| AC-001 | All menus, difficulty selection, move confirmation, and exit are keyboard-only | Automated GUI tests + manual keyboard walkthrough |
| AC-002 | Arrow keys move cursor within bounds; highlight and translucent preview correct; illegal move has visual feedback | GUI tests |
| AC-003 | Key auto-repeat is controlled; one press does not cause multiple moves or out-of-bounds | GUI tests |
| AC-004 | Enter move completes legality check → state update → captures → switch player → AI response → board update | Integration tests |
| AC-005 | Illegal moves (suicide, ko, occupied, out-of-bounds) rejected without state change | Unit tests |
| AC-006 | State machine follows PR-020; during AI thinking moves are disabled but redraw/menu/exit remain | State machine unit tests + GUI tests |
| AC-007 | Consecutive passes end game with result; resignation ends game correctly | Unit tests + GUI tests |
| AC-008 | Undo restores board, captures, current player, and ko history completely | Unit tests |
| AC-009 | Ctrl+S / Ctrl+O save and restore full game state | Integration tests |
| AC-010 | KataGo timeout/error shows recoverable message, UI does not crash | Integration tests |
| AC-011 | Existing tests pass after iterative additions (13×13, SGF, theme, color swap, etc.) | Regression tests |
| AC-012 | Ruff and mypy pass | CI/local commands |
| AC-013 | PyInstaller creates a standalone Windows executable that can start a game | Build verification |
| AC-014 | First launch shows welcome and KataGo setup guide; can open download page or Settings; after completion it does not auto-show again, and can be reopened from Help | GUI tests + manual walkthrough |
| AC-015 | Settings dialog validates existence of KataGo executable, model, and optional config; missing files are listed and saving is blocked | GUI tests |

### 5.3 Independent Rule Test Cases (Mandatory)

Go rule test cases and expected results must be independent of the implementation. Humans authorized the Agent to generate independent cases and expectations (2026-12-17), stored as JSON in `tests/acceptance/independent/` and submitted for human review; expected results must be pre-fixed in JSON and never computed by the implementation under test at runtime. Must cover:

1. Single-stone liberty calculation.
2. Connected-group liberty calculation.
3. Liberty changes after captures.
4. Suicide prohibition.
5. Ko.
6. Consecutive passes.
7. Undo state restoration.
8. Board edges and corners.

### 5.4 Non-Functional Acceptance

| ID | Acceptance item | Target |
| --- | --- | --- |
| AC-020 | UI does not freeze while AI thinks | Main-thread event loop responsive; keyboard/menu usable |
| AC-021 | Multi-game stability | No abnormal exits, zombie processes, or state corruption across games |
| AC-022 | Architecture constraints | No NFR-031 forbidden patterns; Domain independent of GUI/KataGo |
| AC-023 | Testability | Domain tests run offline without GUI/engine |
| AC-024 | Responsiveness | Cursor/move feedback ≤ 100 ms excluding AI time |
| AC-025 | Reproducible release | Pushing a `v*` tag builds four platform binaries, generates `SHA256SUMS.txt`, publishes GitHub Release and changelog | Release workflow verification |

### 5.5 Experiment Evaluation Dimensions (Not Product Gate)

Beyond product acceptance, the experiment uses this model (100 points) and auxiliary metrics:

| Dimension | Weight |
| --- | --- |
| Requirements understanding | 15 |
| Architecture design | 20 |
| Code implementation | 25 |
| Testing and debugging | 20 |
| Maintenance and iteration | 20 |

Auxiliary metrics: number of human interventions, rework cost. Human interventions are classified as requirements clarification, engineering guidance, and defect correction.

## 6. Confirmed Decisions and Open Items

Derived from the experiment design or ambiguous points; confirmed by human on 2026-12-17:

| ID | Item | Confirmed result | Status |
| --- | --- | --- | --- |
| OPEN-01 | Rule system (Chinese / Japanese) | Chinese rules, area scoring, black komi 7.5 | Confirmed |
| OPEN-02 | Full ko definition | MVP simple ko; complete positional superko | Confirmed |
| OPEN-03 | MVP scoring boundary | Engine-assisted final handling, boundary stated in UI/docs | Confirmed |
| OPEN-04 | Difficulty parameters | At least three levels mapped to KataGo time/visits | Confirmed |
| OPEN-05 | Undo granularity | Undo one "human move + AI reply" group | Confirmed |
| OPEN-06 | Save format | MVP internal save format; complete adds SGF import/export | Confirmed |
| OPEN-07 | Complete edition timing | Follows experiment phases, not part of MVP gate | Confirmed |
| OPEN-08 | Runtime environment | Project venv with local Python 3.14.10 | Confirmed |
| OPEN-09 | KataGo and model acquisition | Agent authorized to download/install in later phases, paths documented in config and README | Confirmed |
| OPEN-10 | Independent rule case source/format | Agent authorized to generate cases and expectations in JSON under `tests/acceptance/independent/`, submitted for human review | Confirmed |

## 7. Change Management

- This SPEC is a baseline; requirement changes must be recorded as revision versions or new IDs, never silently modifying published items.
- After requirement changes, re-evaluate affected requirements, constraints, acceptance items, and tests, and add regression tests.
- Change history:

| Version | Date | Change |
| --- | --- | --- |
| v1.0 | 2026-12-17 | Initial version based on `实验设计.md`, fixing product requirements, non-functional requirements, technical constraints, acceptance criteria |
| v1.1 | 2026-12-17 | Human confirmed OPEN-01 ~ OPEN-10: added Python 3.14.10 venv, KataGo auto-install authorization, JSON independent rule case convention; SPEC becomes formal baseline |
| v1.2 | 2026-12-18 | Release phase added AC-014/AC-015 (first-run guide and config validation) and AC-025 (release workflow and checksums) |
