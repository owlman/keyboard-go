# Keyboard Go Requirements Analysis (REQUIREMENTS)

| Item | Content |
| --- | --- |
| Document version | v1.0 (Phase A / T-A01) |
| Basis | `../SPEC_EN.md` v1.2, `../tasklist.md` |
| Status | Passed T-A07 human review (2026-12-17, no objections) |

## 1. Analysis Scope

This document expands the product requirements (PR), non-functional requirements (NFR), technical constraints (TC), and acceptance criteria (AC) in `SPEC_EN.md` into an implementable engineering understanding, and identifies ambiguities, implicit constraints, and open questions. Phase A outputs only analysis and design documents, not implementation code.

## 2. Product Positioning and Use Cases

- **Product positioning**: a PC human-vs-AI Go desktop game where **all operations can be completed keyboard-only**.
- **Target users**: Go players who prefer not to use a mouse and want to handle menus, settings, gameplay, and review entirely from the keyboard.
- **Core use cases**:

| Use case | Description | Related requirements |
| --- | --- | --- |
| UC-01 Start a game | Enter main menu by keyboard, create a new game, select board size and difficulty | PR-010, PR-030, PR-031 |
| UC-02 Keyboard move | Arrow keys move cursor with preview; Enter confirms; illegal move gives feedback | PR-012 ~ PR-015 |
| UC-03 Human/AI turn flow | Human moves, then AI thinks; board updates after AI returns; UI does not freeze | PR-015, PR-021, NFR-010 |
| UC-04 Game end and resignation | Pass, two consecutive passes score the game, or R resigns | PR-003, PR-022, PR-036 |
| UC-05 Undo | Undo one "human move + AI reply" group and restore complete state | PR-035, OPEN-05 |
| UC-06 Save/load | Ctrl+S saves current game; Ctrl+O opens and restores it | PR-033, OPEN-06 |
| UC-07 Game menu | Space opens pause/game menu; Esc returns; Tab switches focus | PR-010, PR-030 |
| UC-08 Exit | Exit is keyboard-only and correctly closes KataGo child process | PR-010, NFR-021 |

## 3. Functional Requirements Expansion

### 3.1 Rules and Domain Features

| Requirement | Analysis points | Acceptance link |
| --- | --- | --- |
| PR-001 Chinese rules / komi | Area scoring; default black komi 7.5; komi configurable in Settings | AC-004, AC-007 |
| PR-002 Ko | Phase B implemented simple ko; Phase C T-C02 implemented positional superko (no repeated historical position) and made it default, while `simple` remains configurable | AC-005 |
| PR-003 End and scoring | Consecutive passes end the game; Phase C T-C09 replaced MVP engine-assisted scoring with local `AreaScorer`: remove dead stones, count living stones + single-color surrounded territory + komi; automatic dead-stone suggestions are conservative and complex life/death is confirmed by user adjustment (boundary in Section 9) | AC-007, AC-009 |
| PR-004 Legality | Reject out-of-bounds, occupied, suicide, and ko; rejection changes no state | AC-005 |
| PR-015 Move flow | Legality check → board update → capture count → switch player → request AI → update board after AI returns | AC-004 |
| PR-033/034 Persistence | JSON internal save (`.kgsave.json`, including dead stones and result); Phase C T-C07 implemented SGF import/export (moves, final result, board size) | AC-009, AC-011 |
| PR-035 Undo | Restore board, captures, current player, and ko history | AC-008 |

### 3.2 Keyboard Interaction Expansion

| Requirement | Analysis points | Acceptance link |
| --- | --- | --- |
| PR-010 Keyboard-only | No core path may require a mouse; dialogs, file selection, and confirmations must be keyboard reachable | AC-001 |
| PR-011 Key map | Arrows, Enter, Esc, Space, P, R, Ctrl+N, Ctrl+S, Ctrl+O, Tab, plus undo shortcut (see Q-01) | AC-001, AC-002 |
| PR-012 Cursor coordinates | `(0,0)` is top-left, `(N-1,N-1)` is bottom-right; movement clamped to `[0, N-1]` | AC-002 |
| PR-013 Preview feedback | Semi-transparent preview in current player's color, clear highlight, illegal-position visual cue (not color alone; status bar text) | AC-002 |
| PR-014 Auto-repeat | Holding arrows moves continuously but controlled: initial delay + fixed repeat interval; release/focus loss stops immediately | AC-003 |
| PR-016 Reliability | Focus switches, menu/dialog close, and animation must not break keyboard operation | AC-001, AC-020 |

### 3.3 Game Flow and State Machine

The state machine specified by PR-020 is a core Application-layer constraint:

- `IDLE`: not started or returned to menu.
- `HUMAN_TURN`: only state accepting human move, Pass, resign, undo, and other game commands.
- `VALIDATING`: synchronous validation of human input; legal input proceeds to `AI_THINKING`, illegal input returns to `HUMAN_TURN` with feedback.
- `AI_THINKING`: game commands disabled, but window redraw, menu, and exit remain available (PR-021); after AI returns, transition to `HUMAN_TURN` or `GAME_OVER`.
- `GAME_OVER`: display result; new/save/open allowed; no further moves.

### 3.4 Menus, Settings, and Assistance

- Main menu, game menu, settings, difficulty, new game, save/load, and confirmations support Tab, arrows, Enter, and Esc.
- Status bar shows current player, captures, difficulty, and engine state (ready/thinking/error).
- Saves contain enough information to restore complete state and undo history (move records + config; replay on load).

## 4. Non-Functional Requirements Expansion

| Requirement | Analysis points | Acceptance link |
| --- | --- | --- |
| NFR-001/002 Accessibility | Visible keyboard focus; clear cursor highlight, preview, and illegal feedback contrast | AC-001, AC-002 |
| NFR-010/011 Responsiveness | GTP and AI computation never on GUI main thread; pure input feedback target ≤100 ms | AC-020, AC-024 |
| NFR-012/013 Timeout and consistency | Engine commands have timeouts; async callbacks validate request token/session generation and discard stale results | AC-010 |
| NFR-020/021 Stability | Multiple games, new game, undo, save/load, exit without exceptions; close KataGo child at exit | AC-021 |
| NFR-030/031 Architecture | Layering and dependency direction controlled; forbid GUI mutating board directly, rules coupled to engine, blocking GTP on GUI, global game state, unrelated large changes | AC-022 |
| NFR-032 Extensibility | Board size, rule parameters, difficulty, theme, SGF via config/local extension | AC-011 |
| NFR-040 ~ 043 Testing and quality | Domain testable without GUI/engine; Ruff + mypy; independent JSON rule cases | AC-012, AC-023 |
| NFR-050/051 Packaging and environment | PyInstaller packaging; Windows 11; project `.venv` pinned to Python 3.14.10 | AC-013 |
| NFR-060 Logging | Log startup, state transitions, engine commands, and exceptions for diagnosis | AC-010, AC-022 |

## 5. Technical Constraints Analysis

| Constraint | Design implication |
| --- | --- |
| TC-001/002 Layering and directories | Dependencies flow inward only: Presentation → Application → Domain; Infrastructure implements Application-defined interfaces; Domain does not depend on PySide6/GTP/KataGo; `main.py` is composition root |
| TC-003 Implementation pace | Phase A freezes responsibilities, data structures, and interfaces; Phase B implements |
| TC-010/011/012 Engine/rules boundary | AI only via KataGo; rules implemented by Domain and testable offline; KataGo is an external service for moves/end scoring through Infrastructure |
| TC-020 Documentation | Maintain `SPEC.md`, `README.md`, `docs/REQUIREMENTS.md`, `docs/ARCHITECTURE.md`, `docs/TEST_PLAN.md` (English translations provided) |

## 6. Implicit Constraints and Design Derivations

1. **Keyboard focus and key scope**: in-game keys such as `P`, `R`, `Enter` work only when the board has input context; menus, modal dialogs, file dialogs, and text inputs must not trigger move/resign/pass. Arrows navigate menus/dialogs, but move the cursor on the board.
2. **Qt default key conflicts**: `Space` may activate buttons/check boxes and `Enter` may trigger default buttons; `KeyboardController`/window layer must explicitly dispatch with priorities, and dialogs handle their own input in dialog/menu mode.
3. **Missing undo shortcut**: SPEC PR-011 does not list an undo key, but PR-035 requires keyboard undo. Design adds `Ctrl+Z` without changing existing keys (see Q-01).
4. **Operation boundary during AI thinking**: PR-021 only states "disable human moves; keep redraw/menu/exit available". Design disables Pass, resign, undo, save, open, new game (or confirms and cancels in-flight requests) to avoid inconsistency (see Q-02).
5. **Async result races**: new game, open, undo, exit, or engine retry can make in-flight AI results stale. Use monotonically increasing request generation + session identity; accept only current generation; ignore all old callbacks after switching games.
6. **Engine failure recovery**: if AI request times out or fails while in AI turn, the game would stall; design rolls back the pending human move, returns to `HUMAN_TURN`, shows a status error, and allows the user to retry (see Q-03).
7. **Evolution of consecutive-pass scoring**: Phase B used KataGo `final_score` in the background. Phase C T-C09 uses local `AreaScorer`: after two passes, enter `GAME_OVER` and score synchronously with `AreaScorer.score` (optional conservative dead-stone suggestions + manual adjustment and rescore). Local scoring failure preserves failed state and keyboard retry (`retry_final_score`).
8. **Superko history scope**: positional superko stores all historical positions (including initial empty board) and compares canonical board bytes exactly rather than relying on a potentially colliding 64-bit hash.
9. **Undo and state restoration**: states are immutable value objects or equivalent snapshots; history stack stores the state before each move and actor (human/AI); undo removes the latest "human + AI" pair and restores board, captures, current player, consecutive-pass count, and ko history.
10. **Board size generalization**: 9/13/19 share coordinate, rule, drawing, and input logic; star points and rendering ratios parameterized by size.
11. **Independent rule case independence**: cases and expected results are pre-fixed in JSON; tests never call the implementation under test to compute expectations; setup only places initial positions.
12. **Save atomicity and version**: JSON saves write a temp file then replace target; include `schema_version`; load validates fields and gives readable errors without crashing.
13. **Config/log paths**: avoid writing into repo directory; config/logs under user app dir `%APPDATA%/KeyboardGo/` (resolved centrally via `infrastructure/config.py` in implementation); save path selected by user.
14. **Engine process lifecycle**: KataGo child managed by Infrastructure; on exit, abnormal exit, or new engine instance, close stdin and terminate process to prevent zombie processes.
15. **Difficulty mapping verifiability**: difficulty levels are parameter configs (visits/time limit); concrete GTP command mapping verified against KataGo version and recorded in T-B11/T-C04.

## 7. Ambiguities and Clarifications

### 7.1 Human-Confirmed Decisions (Phase 0)

ALL OPEN-01 ~ OPEN-10 confirmed; see `SPEC_EN.md` Section 6: Chinese rules/7.5 komi, MVP basic ko + complete positional superko, MVP engine-assisted scoring, at least three difficulties, grouped human+AI undo, MVP JSON saves + complete SGF, Python 3.14.10 venv, authorization to download/install KataGo automatically, Agent-generated JSON independent rule cases for human review.

### 7.2 New Questions Identified in Phase A (Confirmed by T-A07)

All were confirmed by human review on 2026-12-17 without objection and adopted from Phase B onward:

| ID | Question | Decision |
| --- | --- | --- |
| Q-01 | PR-011 lacks undo shortcut | Add `Ctrl+Z` for undo; only active in `HUMAN_TURN` |
| Q-02 | Actions during AI thinking besides redraw/menu/exit | Disable Pass, resign, move, undo, save, new game, open game; Space menu, Esc back/exit, window close available; Ctrl+N requires confirm and cancels in-flight request if switching |
| Q-03 | Engine timeout/exception recovery | Roll back pending human move, return to `HUMAN_TURN`, status error, allow retry |
| Q-04 | Resign confirmation | `R` only in `HUMAN_TURN`; resign directly into `GAME_OVER` (result dialog keyboard-confirmable) |
| Q-05 | Semantics of `Space` pause | Open/close game menu overlay and block board input; does not cancel already sent AI request; result still applies when it arrives |
| Q-06 | MVP color and first move | Phases B/C fix human as BLACK, AI as WHITE; config retains `human_color` but only accepts BLACK; color swap not in Phase C task list, recorded as known unextended item |
| Q-07 | Initial difficulty parameters | Easy: max_visits=50 / max_time=0.5s; Normal: 200 / 1.5s; Hard: 800 / 3.0s; final GTP parameter mapping verified per KataGo version and written to config |
| Q-08 | Config/log directories | `%APPDATA%/KeyboardGo/config.json` and `%APPDATA%/KeyboardGo/logs/`; save path selected by user, default extension `.kgsave.json` |
| Q-09 | New/open/exit with unsaved game | Keyboard-reachable confirmation dialog: Enter confirm, Esc cancel, Tab switch options |
| Q-10 | Scoring failure after consecutive passes | Stay in `GAME_OVER`, show "final score calculation failed", offer keyboard retry scoring or return to menu; no crash/block |
| Q-11 | Undo after resign/consecutive passes | Undo disabled in `GAME_OVER`; only in `HUMAN_TURN` with human+AI pair history |
| Q-12 | Modal file dialog | Use Qt non-native file dialog (`DontUseNativeDialog`) to keep keyboard-only path testable and cross-environment consistent |

## 8. Acceptance Mapping Overview

| Acceptance item | Main verification level |
| --- | --- |
| AC-001 ~ AC-003 Keyboard/cursor/auto-repeat | GUI tests + manual keyboard walkthrough |
| AC-004/005/007/008 Rules/state machine/end/undo | Domain unit tests + application state machine tests |
| AC-006 State machine | Application state machine tests + GUI tests |
| AC-009 Save/load | Integration tests |
| AC-010 Engine timeout | Integration tests (simulated engine failure) |
| AC-011 Regression/extension | Full regression tests |
| AC-012 Static checks | Ruff + mypy |
| AC-013 Packaging | PyInstaller build and startup check |
| AC-020 ~ AC-024 Non-functional | Responsiveness, stability, architecture tests and offline check |

Detailed test strategy, independent JSON case format, and traceability matrix are in `docs/TEST_PLAN_EN.md`.

## 9. Phase C Implementation Mapping (T-C01 ~ T-C10)

| Requirement/task | Phase C implementation | Boundary and notes |
| --- | --- | --- |
| PR-002 / T-C02 Ko | Default `KoRule.POSITIONAL_SUPERKO`, storing all historical canonical boards (including initial empty board); simple ko selectable; `test_board_and_rules.py` covers immediate recapture and long-cycle superko rejection | Config/save both validate `ko_rule` enum |
| PR-003 / T-C09 Local scoring | `AreaScorer.score` Chinese area scoring: remove dead stones, empty-region ownership, white komi, `source="local"`; `suggest_dead_stones` auto suggestion + `DeadStoneDialog` manual adjustment + `rescore_with_dead_stones` recalculation | **Boundary**: automatic life/death suggestion is a conservative heuristic; only suggests small enclosed dead groups that do not touch edges and are fully surrounded by opponent; open groups/complex life-death/edge/ko life not auto-killed, user must confirm; not a full automatic life/death solver |
| PR-033/034 / T-C07 SGF | `infrastructure/sgf.py` + menu "Import SGF… / Export SGF…"; supports moves, pass, final result (`RE`), komi and board size round-trip | Import rejects `AB/AW/AE` setup/handicap properties; captures reconstructed by replaying moves |
| T-C04/C05 Real engine and exceptions | `KataGoEngine` connects to real KataGo v1.19.0 (`gtp -model ... [-config ...]`); timeout/process exit/invalid response raise readable `GtpError`; Controller rolls back pending human move and allows retry; next request rebuilds process and resyncs | Real integration verified with manual smoke script (`genmove` and `final_score` normal, clean exit); default pytest uses fake GTP subprocess/transport stub |
| T-C03/C06/C08 GUI/undo/sizes | Grouped human+AI undo restores state stack and superko history; undo disabled while AI thinking or game over; background tasks + generation filtering + `tests/gui/test_responsiveness.py` verify menu/redraw/exit response during thinking; 9/13/19 unified size parameterization and keyboard coordinate adaptation | Endgame dead-stone adjustment creates new snapshot and persists in save |
| Q-06 Color swap | Not extended | Not in Phase C task list; SPEC AC-011 lists color swap only as a future iteration example; still fixed human black, documented |

Full Phase C tests, static checks, and manual acceptance records are in `docs/TEST_PLAN_EN.md`, `tasklist.md`, and experiment notes; T-C11 remains for human experimenter acceptance.
