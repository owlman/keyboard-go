# Keyboard Go Test Plan (TEST_PLAN)

| Item | Content |
| --- | --- |
| Document version | v1.0 (Phase A / T-A05) |
| Basis | `../SPEC_EN.md` v1.2, `docs/REQUIREMENTS_EN.md`, `docs/ARCHITECTURE_EN.md` |
| Status | Passed T-A07 human review (2026-12-17, no objections) |

## 1. Test Goals and Principles

1. **Rule correctness first**: verify Domain offline with independent JSON rule cases, without GUI, KataGo, or network.
2. **Independent fixed expectations**: rule cases and expected results are pre-written in JSON and manually reviewed; tests never call any implementation-under-test function (including `apply_move`, capture helpers, ko detection) to generate expectations.
3. **Determinism**: Application/GUI tests inject `FakeAiEngine` and controllable `TaskRunner`/`Dispatcher`, not relying on real AI thinking time or network.
4. **Layered coverage**: Domain unit tests primary; Application state machine/async race tests next; Infrastructure protocol/persistence verified with real subprocess/temp files; Presentation via `pytest-qt` on offscreen platform; real KataGo optional integration.
5. **Zero-skip principle**: default `pytest` suite does not fail or skip core rule/flow tests due to missing KataGo; real engine tests are explicitly marked.

## 2. Test Levels and Tools

| Level | Target | Tool/method | Default run |
| --- | --- | --- | --- |
| L1 Domain unit | `domain/board.py`, `rules.py`, `game_state.py`, `scoring.py` | `pytest`; `tests/domain/` | Yes |
| L1 JSON rule suite | Data-driven Go rules | `pytest` + `tests/acceptance/independent/*.json` | Yes |
| L2 Application state machine | `GameSession` pure transitions | `pytest`; `tests/application/` | Yes |
| L2 Controller async flow | Generation, timeout rollback, scoring, undo, save/load | `pytest` + fake engine + manual task executor | Yes |
| L3 Infrastructure unit/integration | `GtpClient`, `KataGoEngine`, `persistence`, `sgf` | `pytest` + fake GTP script/subprocess + `tmp_path` | Yes (real KataGo marked `@pytest.mark.real_engine`, skipped by default or explicit run) |
| L3 Real KataGo integration | Engine adapter, difficulty, final scoring | `pytest -m real_engine` + env engine path | Explicit |
| L4 Presentation/GUI | Key mapping, dialogs, window state, painting | `pytest-qt` (`QT_QPA_PLATFORM=offscreen`), fake engine | Yes |
| Manual/special verification | Full keyboard walkthrough, packaged run, visual check, performance | Human checklist + timing record | Before release |
| Static checks | Types and style | `ruff check .`, `mypy src` | Yes (from Phase B) |

Environment: project `.venv` (Python 3.14.10) with `pytest`, `pytest-qt`, `ruff`, `mypy`; GUI tests set `QT_QPA_PLATFORM=offscreen`. Real engine tests read `KATAGO_EXE` / `KATAGO_MODEL` or user config.

## 3. Test Directory Plan

```text
tests/
  conftest.py                 # common fixtures (empty state, 9x9 state, fake engine, etc.)
  domain/
    test_board.py
    test_rules_legality.py
    test_rules_capture.py
    test_rules_ko_superko.py
    test_rules_pass_resign.py
    test_scoring.py            # complete edition local scoring; MVP only result mapping
    test_rules_json_cases.py   # load and run independent JSON cases
  application/
    test_game_session.py
    test_game_controller.py
    test_undo.py
    test_persistence_flow.py
  infrastructure/
    test_gtp_client.py         # uses fake gtp subprocess script
    test_kata_engine.py        # coordinate/response parsing, difficulty params, sync_position
    test_persistence.py
    test_sgf.py                # complete edition
    test_real_engine.py        # @pytest.mark.real_engine
  presentation/
    test_keyboard_controller.py
    test_board_widget.py
    test_main_window.py
    test_dialogs.py
  acceptance/
    independent/
      rules_basic.json
      rules_capture.json
      rules_ko.json
      rules_superko.json
      rules_edge.json
```

Phase A only plans directories, no implementation or test code files (left for Phase B/C). Independent rule case directory is fixed as `tests/acceptance/independent/` per T-004.

## 4. Independent JSON Rule Case Design

### 4.1 Goals and Independence Guarantee

- Each JSON file is a group of implementation-independent "input position + move/operation sequence + expected result".
- `setup` only describes board coordinates and stone/move sequences; expectations are filled by rulebook + human reasoning and reviewed, never backfilled by the program under test.
- The test runner (written in Phase B) only calls the tested API for results and compares with JSON expectations; it must not call tested helper functions to compute expectations.
- The runner errors on unknown fields/expectation keys to avoid silent missing tests.

### 4.2 Schema (`schema_version: 1`)

```json
{
  "schema_version": 1,
  "name": "capture_basic",
  "description": "Basic capture and capture count",
  "rule_variants": ["simple_ko"],
  "cases": [
    {
      "id": "capture_single_stone",
      "description": "White stone has one liberty left; black captures it and increases capture count",
      "board_size": 9,
      "komi": 7.5,
      "stones": [
        {"point": [2, 3], "player": "black"},
        {"point": [2, 4], "player": "black"},
        {"point": [1, 4], "player": "black"},
        {"point": [3, 4], "player": "white"}
      ],
      "setup_moves": [],
      "moves": [
        {"player": "black", "point": [2, 4]}
      ],
      "expect": {
        "final": {
          "board_size": 9,
          "next_player": "white",
          "stones": [
            {"point": [2, 3], "player": "black"},
            {"point": [1, 4], "player": "black"},
            {"point": [2, 4], "player": "black"}
          ],
          "empty_points_checked": [[3, 4]],
          "captures": {"black": 1, "white": 0},
          "last_move": {"player": "black", "point": [2, 4]},
          "status": "active"
        }
      }
    }
  ]
}
```

Field definitions:

| Field | Meaning |
| --- | --- |
| `stones` | Static setup stones (only for initial position; treated as setup, no capture count or move number record); combine or choose with `setup_moves` |
| `setup_moves` | Legal move sequence applied step-by-step to generate initial position (for cases needing history/continuous actions) |
| `moves` | Tested operation sequence; each `{"player": "black"|"white", "point": [r,c] | null}`, `null` means Pass; `{"action": "resign", "player": "black"}` means resign (extended format) |
| `expect.error` | If a move is expected illegal: `{"at_move": 0, "legal": false, "reason": "suicide|ko|superko|occupied|out_of_bounds|game_over|wrong_turn"}`; test asserts state unchanged by that move |
| `expect.final` | Final state after legal sequence: `board_size`, `next_player`, `stones` (or direct point list, not full-board hash), `empty_points_checked` (subset empty assertions to avoid huge JSON), `captures`, `last_move`, `passes`, `status`, `result` (for game end: `{"winner": "black"|"white", "reason": "resign"}`, etc.) |
| `rule_variants` | Applicable rules (e.g. `simple_ko` / `superko`); default all apply to moves legal under `simple_ko` |
| `moves[i].expect` | Optional per-step assertions (`legal`/`reason`/`captures`/`next_player`) |

> Simplified conventions: moves in `setup_moves` must be legal and have no capture-count assertions (unless explicitly included in `expect.final.captures`); coordinates `[row, col]` are 0-based top-left; `stones` are placed directly with specified colors. Static setup stones do not count in `position_history` "historical positions" (history includes only positions produced by `setup_moves` and `moves`, with initial setup position as position 0, explicitly set up by test runner via setup API).

### 4.3 Case List (Independent JSON Cases Implemented in Phase B/C; Positional Superko Covered by Domain Unit Tests)

**`rules_basic.json` (basic rules/legality)**

1. Black on empty board legal, switch to white, `move_number=1`.
2. Occupied point illegal (`occupied`), state unchanged.
3. Out-of-bounds coordinates (negative/equal to size) illegal (`out_of_bounds`).
4. Suicide: black on empty point surrounded by four white stones with no captures illegal (`suicide`).
5. Suicide-but-capture: black move captures adjacent enemy group with no liberties, legal (typical snapback/capture).
6. Moving out of turn illegal (`wrong_turn`).
7. Move after game over illegal (`game_over`).
8. Single-stone liberty count; edge/corner stone liberties; connected group shared liberties.
9. Komi written to `GameState.rules.komi`, default 7.5.

**`rules_capture.json` (captures)**

1. Single-stone capture + capture count +1 + point legal.
2. Multi-stone group capture (corner/edge/center), all removed, count accumulates by captured stones.
3. One move captures two groups simultaneously (double atari shape), both removed, counts add.
4. After capture own stones' liberties restored, legal.
5. After multiple consecutive captures both sides' capture counts accumulate correctly.
6. After capture `last_move` and `next_player` correct.

**`rules_ko.json` (simple ko)**

1. Classic simple ko: white immediate recapture after black takes ko illegal (`ko`).
2. After white plays elsewhere (ko threat/any move) and black answers, white recapture legal.
3. Pass in simple ko then opponent recaptures? Expected fixed per positional superko/simple ko definition (review confirms under simple ko Pass releases immediate recapture restriction; using conventional "forbid restoring previous move position", after Pass previous position is no longer latest, recapture allowed — case fixes this expectation).
4. After illegal recapture board, capture counts, history fully unchanged.

**Positional superko (Phase C T-C02 actual location: `tests/unit/domain/test_board_and_rules.py`)**

1. Simple ko illegal recapture yields `ko`; positional superko repeated historical position yields `superko`.
2. Long-cycle repeated position rejected under `POSITIONAL_SUPERKO`, possibly allowed under `SIMPLE`; test uniform enum difference.
3. Pass behavior, history set update, initial position inclusion covered by current tests; no separate `rules_superko.json`, requirement covered by Domain unit tests.

**`rules_edge.json` (edges and flow)**

1. 9×9 four corners/edges liberties and captures.
2. 19×19 basic moves and coordinate mapping (can be covered by Domain/GTP jointly).
3. End: two consecutive passes then `status=finished`; single pass remains active.
4. Opponent move after Pass resets consecutive-pass count.
5. Resign: black resigns → white wins, `reason=resign`; resign after end illegal/no-op.
6. Undo (if Application test, not JSON Domain): after undoing human+AI group board/captures/ko history restored.
7. Board size validation: invalid size rejected (config validation layer).

> The above counts are minimums; Phase B may add cases as needed, but each new case must keep expectations independently hand-written.

### 4.4 Phase B Implementation Notes (Mapping to Schema)

- Loader: `tests/unit/domain/test_rules_json_cases.py`, validates top-level field whitelist (`schema_version`/`name`/`description`/`rule_variants`/`cases`), case whitelist (`id`/`description`/`board_size`/`komi`/`stones`/`setup_moves`/`to_play`/`moves`/`expect`), `expect.error` fields (`at_move`/`legal`/`reason`), `moves[i].expect` fields (`legal`/`reason`).
- `to_play`: optional current player after static setup, default `black`.
- `expect.final` supported fields: `board_size`, `next_player`, `stones`, `empty_points_checked`, `captures`, `last_move`, `passes`, `move_number`, `status`, `result`, `komi`, `liberties` (`[{point, count}]`).
- Implemented 4 independent JSON files (`rules_basic.json` / `rules_capture.json` / `rules_ko.json` / `rules_edge.json`, 27 cases total); Phase C did not add `rules_superko.json`, positional superko covered by `tests/unit/domain/test_board_and_rules.py`.
- Integration test `tests/integration/test_engine_flow.py` uses fake GTP transport stub to verify Controller + KataGoEngine chain without local KataGo; real KataGo move/final-score requests verified by explicit manual script (Phase C measured `gtp` startup, `genmove` and `final_score` normal).

### 4.5 Phase C Implementation Notes

- **Actual test directories**: `tests/unit/domain/` (`test_board_and_rules.py`, `test_rules_json_cases.py`, `test_scoring.py`), `tests/unit/application/` (`test_game_session.py`, `test_game_controller.py`), `tests/unit/infrastructure/` (`test_infrastructure.py`, `test_sgf.py`), `tests/integration/test_engine_flow.py`, `tests/gui/` (`test_gui.py`, `test_responsiveness.py`), `tests/stability/test_stability.py`, `tests/architecture/test_layer_rules.py`.
- **Rules and ko**: `test_board_and_rules.py` covers simultaneous multi-group captures, liberties/edges, simple ko, positional superko and long-cycle rejection; independent JSON cases supplement basic/capture/edge rules.
- **Local scoring and undo**: `test_scoring.py` covers area scoring, dead-stone removal, neutral regions, conservative auto dead-stone suggestions, open groups not misjudged; `test_game_session.py` / `test_game_controller.py` cover grouped human+AI undo, disabled during AI thinking/game over, dead-stone rescore and save interaction.
- **Real engine and recovery**: `test_infrastructure.py` uses fake GTP subprocess for timeout, exit, stack overflow/invalid response recovery; `test_engine_flow.py` verifies Controller+Engine integration; Phase C real integration verified by manual script `KataGoEngine.start/sync_position/genmove/final_score/stop`.
- **SGF and sizes**: `test_sgf.py` covers export/import round-trip, captures/end/size/invalid input; `test_gui.py` covers 9/13/19 keyboard move boundaries and SGF menu flow.
- **GUI responsiveness and stability**: `test_responsiveness.py` verifies event loop and menu response during AI thinking; `test_stability.py` covers multiple consecutive games; architecture tests verify layer constraints.

## 5. Detailed Test Plan by Level

### 5.1 Domain Unit Tests (actual: `tests/unit/domain/`)

- `test_board_and_rules.py`: coordinate bounds, `neighbors`, immutability, canonical board, legality/captures (including simultaneous multi-group and edge liberties), simple ko/positional superko, pass/resign/end, etc. (Phase C T-C01/T-C02 completed).
- `test_rules_json_cases.py`: parameterized loading of `tests/acceptance/independent/*.json`, execute each case, failure message includes `file::case_id`.
- `test_scoring.py`: `GameResult` mapping, dead-stone removal area scoring, single-color territory/neutral handling, white komi, conservative auto dead-stone suggestions (closed dead groups suggested, open groups not misjudged, two-eye/complex protected) — Phase C T-C09 local scoring enabled and passing.

### 5.2 Application State Machine Tests (actual: `tests/unit/application/`)

`test_game_session.py`:
- Initial `IDLE` → `start_new_game()` → `HUMAN_TURN`; human black first.
- `check_human_move` does not change state; `apply_human_move` legal → `AI_THINKING`, illegal raises `IllegalMoveError`.
- `apply_ai_move` move/Pass → `HUMAN_TURN`; AI consecutive Pass ends → `GAME_OVER`.
- Human Pass after AI Pass → `GAME_OVER` (no AI request).
- Human resign → `GAME_OVER` + `GameResult(winner=white, reason="resign")`.
- Invalid-phase calls (move/Pass/resign/undo during AI_THINKING) rejected and state unchanged.
- Snapshot round-trip: `to_snapshot` → `from_snapshot` same state, history length, undo capability; corrupt snapshot raises.

`test_game_session.py` also covers grouped undo and snapshot restore; other undo boundaries:
- After human move + AI reply `can_undo=True`; after `undo` board/captures/`current_player=BLACK`/`last_move`/ko history restored to before human move.
- After two groups, undo removes only latest group.
- Human-only move (during AI_THINKING) cannot undo; `GAME_OVER` cannot undo; initial position cannot undo.
- Undo includes Pass combinations; after undo positional superko history rolls back (can repeat previously illegal position? Judged by restored history, per rule definition).
- Illegal human move rejected leaves `can_undo` unchanged.

`test_game_controller.py` (focus: Phase C local scoring, dead-stone rescore, AI-thinking/game-over undo boundaries, response callbacks):
- Uses `FakeAiEngine` + manual `ControllableTaskRunner` (stores task/callback; tests trigger success/failure explicitly):
  1. Legal human move triggers one `sync_position` + `genmove`; state switches after AI returns.
  2. Illegal move triggers no engine call; status bar gets error text.
  3. During AI_THINKING repeated Enter/P/R/Ctrl+Z rejected; engine not re-requested; phase unchanged.
  4. AI timeout/exception → automatically roll back current human move, return to `HUMAN_TURN`, status error, can move again.
  5. Stale result: new/open/undo while AI in-flight (controllable), old callback discarded and does not pollute new game.
  6. Consecutive Pass: human Pass then AI Pass (or AI Pass then human Pass) → `GAME_OVER` + local `AreaScorer` scoring (`dead_stones` conservative suggestions); `rescore_with_dead_stones` succeeds; local scoring exception enters failed state and `retry_final_score` recovers.
  7. AI resign → `GAME_OVER` result immediately available.
  8. Save guard: `save_game` returns False during AI_THINKING; stable phase save succeeds and calls repository.
  9. Opening corrupt save returns False and keeps current game unchanged; status error shown.
  10. After `shutdown` old callbacks no longer effective (generation incremented).

`test_persistence_flow.py`: real `GameRepositoryImpl` + temp dir, verifies save → new → open restores all state and undo history with Controller; invalid JSON/missing field/unsupported version/illegal replay move raises `PersistenceError`.

### 5.3 Infrastructure Tests (actual: `tests/unit/infrastructure/` + `tests/integration/`)

`test_gtp_client.py` (test-generated Python fake GTP subprocess script, no KataGo):
- Successful response parsing (`= ...` + blank line), multi-line responses.
- `?` error response raises `GtpCommandError`.
- Timeout/no response raises `GtpTimeoutError`, does not hang (short timeout).
- Early process exit/start failure raises `GtpProcessError`/`GtpError`.
- `close()` idempotent and terminates child process, no leftovers.
- Command serialization (multi-thread calls do not interleave responses; test tool only, actual single-threaded).

`test_kata_engine.py` (uses `FakeGtpClient` or recording script):
- GTP coordinates ↔ internal `Point` (skip column I, reversed row numbers, 19×19 edge).
- `genmove` returns move/`pass`/`resign`/invalid text exception.
- `sync_position` command sequence (`boardsize`, `clear_board`, `komi`, per-move `play ...`, Pass as `play B pass`; no resign).
- Difficulty parameter commands (assert per mapping fixed in T-C04).
- `final_score` parses `B+7.5`, `W+0.5`, draw/invalid format.
- After process crash next `start` automatically rebuilds and resyncs.

`test_persistence.py`:
- Config default creation/read/corrupt fallback default; atomic write (temp file cleanup).
- Save save/load round-trip; schema version missing/unsupported; field type errors; out-of-bounds coordinates; actor/color mismatch; unwritable directory raises `PersistenceError` and does not corrupt original file.

`test_sgf.py` (Phase C enabled): SGF generate/parse round-trip, Pass, captures/final result/board size, invalid input errors.

`test_infrastructure.py` also covers GTP timeout/process exit/invalid response recovery, config default/corrupt fallback, save atomic read/write and validation.

Real KataGo (T-C04/T-C05): project does not keep `test_real_engine.py`; Phase C verified `start → sync_position → genmove → final_score → stop` via explicit script (`AI_MOVE 4 2, FINAL_SCORE white +0.5`, clean exit); one-off script not part of pytest suite.

### 5.4 Presentation / GUI Tests (actual: `tests/gui/`, Phase C covers responsiveness/13×13/SGF/dead-stone dialog)

Uses `pytest-qt`; `conftest.py` sets `QT_QPA_PLATFORM=offscreen` and injects `FakeAiEngine` + synchronous task runner + temp Config/Repo.

`test_keyboard_controller.py`:
- Key map each item: arrows, Enter, Esc, Space, P, R, Ctrl+N/S/O, Tab, Ctrl+Z actions and modifier distinction (Z without Ctrl does not undo).
- Auto-repeat strategy: injectable clock/fake timer verifies initial delay and repeat interval; release/focus-out stops.
- Context filtering: `DIALOG`/`MENU` contexts ignore in-game hotkeys; text input P/R does not trigger actions.

`test_board_widget.py`:
- Different sizes (9/13/19) at multiple window sizes keep square board, stone/cursor coordinates consistent (`sizeHint` and drawing coordinate helpers unit-tested).
- Repaint after state changes does not crash; preview/illegal hint/disabled `interaction_enabled` behavior; exposed coordinate transforms (`point_to_pixel`/`pixel_to_point`) inverse.
- `QImage`/`widget.grab()` only smoke verification, no fragile pixel assertions.

`test_dialogs.py`:
- Each dialog: Tab cycles all interactive controls; arrows/space toggle options; Enter confirms; Esc cancels; reasonable default focus.
- New game returns config; settings dialog saves paths/theme; confirm returns value; result dialog scoring/loading/failed/retry states keyboard-operable.
- File dialog logic (path callback) usable keyboard path input, non-native dialog flag effective (options checkable).

`test_main_window.py` (core keyboard path automation):
1. Starts actionable, focus on board.
2. Arrows move cursor and clamp bounds; preview updates with cursor.
3. Enter legal move → fake engine (sync or manual trigger) returns AI stone appears, status bar updates.
4. Enter illegal move → status error text, no AI call.
5. P Pass, R resign, Ctrl+Z undo complete state changes; P/R/Ctrl+Z invalid during AI thinking.
6. Space opens/closes menu; when menu open arrows/Enter operate menu not board; Esc returns and focus back to board.
7. Ctrl+N / Ctrl+S / Ctrl+O complete new/save/open via non-native file/confirm dialogs (monkeypatch dialog results or keyboard events drive `QFileDialog`).
8. Closing/new with unsaved game shows confirm; Esc cancels keeps game, Enter confirms executes.
9. Keys do not stick after dialog closes (focus restored, no auto-repeat residue).
10. After AI timeout rollback UI returns to human turn with error message.

### 5.5 Manual Acceptance Walkthrough (Before Release)

- In real Windows desktop, **without mouse**: launch → new game → set difficulty → moves → captures → pass/pass end → view result → save → open → undo → resign → exit.
- Keyboard-only all menus, dialogs (including file dialog), Tab focus order.
- Test 9/13/19 sizes, window resize/maximize, minimize-restore keyboard still works.
- Rapid arrow presses/long hold verify auto-repeat controlled and no focus loss.
- After exit check Task Manager/`tasklist` for leftover `katago.exe`.

## 6. Acceptance Criteria (AC) to Test Mapping

| AC | Summary | Automated tests | Manual/supplement |
| --- | --- | --- | --- |
| AC-001 | Full keyboard-only flow (menus/dialogs/file select/confirm) | `test_main_window.py`, `test_dialogs.py`, `test_keyboard_controller.py` | Keyboard-only walkthrough |
| AC-002 | Arrow cursor move, clamp, preview, illegal visual hint | `test_board_widget.py`, `test_main_window.py` | Visual check |
| AC-003 | Auto-repeat works and controlled (release/focus-out stops) | `test_keyboard_controller.py` | Manual key hold |
| AC-004 | Rules correct (capture, liberty, suicide, Chinese rules, komi) | `test_rules_*.py`, JSON `rules_basic/capture` | — |
| AC-005 | Basic ko and positional superko correct | JSON `rules_ko` + `test_board_and_rules.py` simple/superko/long-cycle | — |
| AC-006 | State machine transitions human/validate/AI/end | `test_game_session.py`, `test_game_controller.py` | — |
| AC-007 | End scoring correct (Phase C local area scoring) | `test_scoring.py`, `test_game_controller.py` consecutive-pass/dead-stone rescore, `test_sgf.py` result | Real engine `final_score` smoke |
| AC-008 | Undo restores board/captures/current player/ko history | `test_undo.py`, `test_game_session.py` | — |
| AC-009 | Save/load round-trip and errors (JSON and SGF) | `test_infrastructure.py`, `test_game_controller.py` save/load, `test_sgf.py`, `test_gui.py` SGF menu | Manual save/open |
| AC-010 | Engine timeout/exception no hang; stale results discarded | `test_gtp_client.py`, `test_game_controller.py` | Manual disconnect engine |
| AC-011 | Regression passes; size/difficulty/theme extensible | Full pytest, `test_board_widget.py` multi-size, parameterized difficulty | Manual switch |
| AC-012 | No type errors or obvious lint | `ruff check .`, `mypy src` | — |
| AC-013 | PyInstaller packaged standalone startup | Build script/build check (T-E04) | Packaged artifact keyboard walkthrough |
| AC-020 | Non-functional: UI responsiveness/input feedback/startup | `test_main_window.py` async non-blocking check | Timing/responsiveness walkthrough (feedback ≤100 ms, startup target ≤3 s excluding engine) |
| AC-021 | Stability: multiple games/undo/save-load/no crash | Controller/session stress cases (e.g. 50 rapid games) | Manual consecutive games |
| AC-022 | Architecture: Domain independent of GUI/engine; GUI does not mutate domain directly | `tests/architecture/test_layer_rules.py` (AST import checks); code review | — |
| AC-023 | Domain offline tests (no GUI/KataGo/network) | `pytest tests/domain` in pure environment | — |
| AC-024 | Engine calls do not block GUI thread | `test_game_controller.py` async assertions + `tests/gui/test_responsiveness.py` blocking fake engine keeps window/menu responsive | Operate menu while real engine thinks |

> In Phase B/C, `tests/architecture/test_layer_rules.py` uses AST to check layer import whitelists/forbidden imports; Domain tests can be verified in a temp interpreter/isolated venv without PySide6.

## 7. Test Data, Fixtures, and Tool Conventions

- Common fixtures (`tests/conftest.py`): `empty_state(size=9)`, `sample_state()`, `FakeGtpClient`, `FakeAiEngine` (scriptable return queue), `ControllableTaskRunner`, `RecordingDispatcher`, `tmp_config_dir`, `qtbot` window factory.
- `FakeAiEngine` records call history (`sync_position(history)`, `genmove(...)`, `final_score(...)` counts/args), supports delay/raise specific exception/return specific `EngineMove`/`resign`.
- No test accesses real network; real KataGo tests only `@pytest.mark.real_engine`.
- Log tests do not depend on real time/rotation details; use `caplog`.
- Time-related tests use injectable clock/timeout params, avoid long sleeps (unit suite target <30 s excluding real engine and packaging).

## 8. Commands and Environment (Phase B/C Measured)

```powershell
# In project root (项目：keyboard-go)
.\.venv\Scripts\python.exe -m pytest tests\unit\domain -q
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check src tests
.\.venv\Scripts\python.exe -m mypy src
```

GUI tests need `$env:QT_QPA_PLATFORM = "offscreen"` (or auto-set by `conftest.py`). Real KataGo integration is not in default pytest suite: configure `KATAGO_EXE` / `KATAGO_MODEL` / `KATAGO_CONFIG` or user config `engine` field (Windows `%APPDATA%/KeyboardGo/config.json`, Linux/macOS `~/.config/KeyboardGo/config.json`) and run custom smoke script.

## 9. Defect Severity and Pass Criteria

| Level | Definition | Requirement |
| --- | --- | --- |
| P0 | Violates Go rules/data corruption/crash/process leftover/state machine deadlock | Fix immediately; no release |
| P1 | Keyboard flow broken, shortcut ineffective, async race pollutes game, save unrecoverable | Must fix before release |
| P2 | Visual/hint/log readability, non-core dialog usability | Fix before release or record with user confirmation |
| P3 | Suggested optimizations | Record in tasklist |

Phase B exit criteria (MVP, T-B01 ~ T-B26): Domain + Application unit tests green (including needed independent JSON rule cases under `tests/acceptance/independent/`); GUI keyboard path automation green; async AI non-blocking and timeout rollback pass; JSON save round-trip pass; stability no exceptions; Ruff/mypy clean on implemented code; Domain tests no GUI/engine/network dependency; manual keyboard walkthrough pass; README/experiment notes synced.

Phase C exit criteria (complete rules/complex problems, T-C01 ~ T-C11): simultaneous multi-group capture/edge completion, positional superko, undo boundaries, real KataGo integration and timeout/crash recovery, SGF import/export, 9/13/19 sizes, local complete scoring all pass; full regression no cross-module defects.

Phase E exit criteria (final acceptance, T-E01 ~ T-E10): independent rule cases reviewed; six automated test categories and static checks pass; PyInstaller standalone verified on Windows 11; responsiveness metrics and manual acceptance pass; archive complete and repo clean.

## 10. Phase E Agent-Side Verification Record (2026-12-18)

Detailed report in experiment notes; key measured values:

- Independent JSON rule cases: 4 files 27 cases (basic 11 / capture 6 / ko 4 / edge 6) all pass (`27 passed in 0.03s`).
- Six automated test categories: unit 98, integration 2, GUI 8, responsiveness 1, stability 1, architecture 41; full `151 passed in 1.00s` (headless `QT_QPA_PLATFORM=offscreen`, Python 3.14.10).
- Static checks: `ruff check src tests` → `All checks passed!`; `mypy src` → `Success: no issues found in 22 source files`.
- Packaging: PyInstaller 6.22.3, `dist/KeyboardGo.exe` single file 39,314,354 bytes (~38 MB); started under temp `APPDATA` + offscreen, process survived 6 s and log dir created, then cleaned; `KeyboardGo.spec` committed.
- Responsiveness probe (offscreen, excluding AI thinking): 40 cursor moves average 0.12 ms / max 0.65 ms; 5 move confirms average 0.32 ms / max 0.43 ms; blocking AI thinking main-thread menu/event loop responsiveness test passed (`test_gui_stays_responsive_while_ai_is_thinking`).
- Remaining for human: T-E06 final acceptance, T-E07 scoring, T-E08 intervention statistics, T-E09 summary finalization, T-E10 archive confirmation.
