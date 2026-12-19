# Keyboard Go Development Plan (DEVELOPMENT_PLAN)

| Item | Content |
| --- | --- |
| Document version | v1.0 (Phase A / T-A06) |
| Basis | `../SPEC_EN.md` v1.2, `../tasklist.md`, `docs/ARCHITECTURE_EN.md`, `docs/TEST_PLAN_EN.md` |
| Status | Passed T-A07 human review (2026-12-17, no objections) |

## 1. Overall Roadmap (Aligned with `tasklist.md`)

```text
Phase A Requirements Analysis and Architecture Design (completed, T-A07 review passed)
   T-A01 ~ T-A08 │ four design documents, clarify questions, freeze interfaces/data models
   ▼
Phase B Independent MVP Coding (Agent implements, human runs and gives feedback)
   T-B01 ~ T-B26 │ Domain rules core + Infrastructure + Application + Presentation + tests + acceptance
   ▼
Phase C Complex Problems (complete rules and engine integration)
   T-C01 ~ T-C11 │ captures/ko completion, undo boundaries, real KataGo integration, timeout recovery, GUI responsiveness, SGF, 13×13, local scoring
   ▼
Phase D Requirements Change and Maintenance (change content confidential, assigned by human ad hoc)
   T-D01 ~ T-D08 │ impact analysis → controlled implementation → docs/regression → human observation/evaluation
   ▼
Phase E Final Acceptance and Experiment Evaluation
       T-E01 ~ T-E10 │ independent case review, six test categories summary, static checks, PyInstaller build, final acceptance and archive
```

> ⚠️ Phase D concrete requirement changes are issued by the human only during Phase D and **must not be written early into this file, tasklist, or any project document**. This file describes only Phase D process and responsibilities (T-D01 ~ T-D08).

## 2. Phase A: Requirements Understanding and Technical Design (Completed, T-A07 Passed, No Code)

| Task | Content | Deliverable | Depends on | Status |
| --- | --- | --- | --- | --- |
| T-A01 | Requirements analysis: expand PR/NFR/TC/AC, identify implicit constraints, ambiguities, clarification questions | `docs/REQUIREMENTS.md` | T-002 | Completed pending review |
| T-A02 | System architecture: four-layer responsibilities, dependency direction, External Runtime boundary, avoid NFR-031 forbidden patterns | `docs/ARCHITECTURE.md` Ch.1 | T-A01 | Completed pending review |
| T-A03 | Module responsibilities and interfaces: Domain/Application/Infrastructure/Presentation classes/signatures/IO/exceptions | `docs/ARCHITECTURE.md` Ch.2–5 | T-A02 | Completed pending review |
| T-A04 | Data structures: board, coordinates, history and ko records, capture counts, state machine, save structure | `docs/ARCHITECTURE.md` Ch.2–4,7 | T-A02 | Completed pending review |
| T-A05 | Test plan: unit/integration/GUI/responsiveness/regression/stability strategies, independent rule cases, engine stub | `docs/TEST_PLAN.md` | T-A01 | Completed pending review |
| T-A06 | Development breakdown and iteration plan: MVP vs complete boundary, milestones, risks, mitigation, aligned with tasklist | `docs/DEVELOPMENT_PLAN.md` | T-A02, T-A05 | Completed pending review |
| T-A07 | Phase A review: module boundaries, over-design, rule complexity, adequacy of clarifications | Review comments; pass/reject conclusion (including Q-01 ~ Q-12 and module additions) | T-A03 ~ T-A06 | Completed (2026-12-17 human: no objections; Q-01 ~ Q-12 and new modules/signatures all confirmed) |
| T-A08 | Update docs per review; confirm no implementation code in workspace and commit | Complete docs; Phase A tasks checked; git commit | T-A07 | Completed (docs updated, `find` confirmed no implementation code, committed) |

**Phase A exit criteria (M1 design freeze)**:
- `docs/REQUIREMENTS.md`, `docs/ARCHITECTURE.md`, `docs/TEST_PLAN.md`, `docs/DEVELOPMENT_PLAN.md` complete and mutually consistent.
- Q-01 ~ Q-12 (including new module suggestions) confirmed by human and written back.
- Project repo has no implementation code (only `.venv`, `docs/`, `SPEC.md`, `tasklist.md`, `.gitignore`, etc.); Phase A tasks checked and committed.

**Main Phase A items to confirm**: Q-01 undo key (suggest Ctrl+Z); Q-02 operation boundary during AI thinking; Q-03 engine failure rollback; Q-07 difficulty initial values and GTP mapping verification plan; Q-08 config/log directories; new modules `infrastructure/sgf.py`, `infrastructure/logging_setup.py`.

## 3. Phase B: Independent MVP Coding (T-B01 ~ T-B26)

Phase B is the implementation phase of the complete MVP (Domain + Infrastructure + Application + Presentation + tests + human acceptance), not only rules. Task numbers follow `tasklist.md`:

| Task | Content | Module/artifact | Depends on | Verification |
| --- | --- | --- | --- | --- |
| T-B01 | Project skeleton: `src/` four layers, `tests/`, `docs/`, `pyproject.toml`, README, dependencies | Skeleton, `pyproject.toml` | T-A08 | Matches TC-002, installable |
| T-B02 | Toolchain config: pytest, Ruff, mypy runnable; local check commands | Config and docs | T-B01 | `pytest`, `ruff check .`, `mypy src` runnable |
| T-B03 | Domain board and liberties: immutable Board, points, neighbors, placement helper, bounds/occupancy | `domain/board.py`, `domain/rules.py` basics | T-B01 | `test_board.py` |
| T-B04 | Domain captures and legality: liberties/group DFS, captures, multi-group capture, suicide, capture counts | `domain/rules.py` | T-B03 | `test_rules_capture.py`, `test_rules_legality.py` |
| T-B05 | Domain basic ko (simple ko) detection | `domain/rules.py` | T-B04 | `test_rules_ko_superko.py` (simple ko part) |
| T-B06 | Domain pass/consecutive-pass end/resign/end detection/simplified scoring and komi | `domain/rules.py`, `domain/game_state.py`, `domain/scoring.py` | T-B04 | `test_rules_pass_resign.py`, `test_scoring.py` (MVP part) |
| T-B07 | Domain undo state restoration basics: history stack saves/restores board, captures, current player, ko history | `application/game_session.py` history stack (immutable Domain states) | T-B05, T-B06 | `test_undo.py`, `test_game_session.py` |
| T-B08 | Domain/Application unit tests: liberties, captures, suicide, ko, pass, end, undo, corners/edges | `tests/domain/`, `tests/application/` | T-B03 ~ T-B07 | Unit tests green |
| T-B09 | Independent rule cases and expected results (Agent generates JSON, human reviews; T-004 decision) | `tests/acceptance/independent/rules_*.json` + runner `test_rules_json_cases.py` | T-B08 | Independent JSON cases green |
| T-B10 | Infrastructure: config load, logging, JSON save/load (MVP internal format) | `infrastructure/persistence.py`, `logging_setup.py` | T-B01 | `test_persistence.py`, `test_persistence_flow.py` |
| T-B11 | Infrastructure: GTP client (start/stop subprocess, send/parse, timeout, errors) | `infrastructure/gtp_client.py` | T-B01 | `test_gtp_client.py` (fake GTP process) |
| T-B12 | Infrastructure: KataGo adapter (genmove, final_score, difficulty params, non-blocking API, position sync) | `infrastructure/kata_engine.py` | T-B11 | `test_kata_engine.py` + real engine integration (rechecked in T-C04) |
| T-B13 | Application: `GameSession`/`GameController` state machine, async scheduling, generation/stale result protection, undo, save/load flow | `application/game_session.py`, `game_controller.py` | T-B06, T-B12 | `test_game_session.py`, `test_game_controller.py`, `test_undo.py` |
| T-B14 | Presentation: board rendering, translucent preview, cursor highlight, illegal hints, multi-size scaling | `presentation/board_widget.py` | T-B13 | `test_board_widget.py` |
| T-B15 | Presentation: PR-011 key mapping (+ suggested Ctrl+Z), auto-repeat control, boundary clamping, Tab focus | `presentation/keyboard_controller.py` | T-B14 | `test_keyboard_controller.py` |
| T-B16 | Presentation: dialogs/menus/difficulty/status bar; New/Save/Open/Pass/Resign/Undo/Esc/Space keyboard flow | `presentation/dialogs.py`, `main_window.py` | T-B10, T-B13, T-B15 | `test_dialogs.py`, `test_main_window.py` |
| T-B17 | `main.py` entry and dependency composition (DI, exit cleanup, no global game state) | `main.py` | T-B10 ~ T-B16 | App starts game; no leftover process on exit |
| T-B18 | Integration tests: game logic + GTP communication (fake engine stub preferred, real KataGo when available) | `tests/infrastructure/`, `tests/application/` | T-B11 ~ T-B13 | Integration tests pass |
| T-B19 | GUI acceptance tests: all core operations keyboard-only (menus, difficulty, moves, confirm, exit) | `tests/presentation/` | T-B14 ~ T-B17 | GUI tests pass (no mouse-only path) |
| T-B20 | Responsiveness tests: UI does not freeze while AI thinks; main-thread redraw/menu/exit available | Responsiveness tests/records | T-B13 | Pass (blocking fake engine + GUI still responsive) |
| T-B21 | Stability tests: multiple games (new, undo, save/load, exit/reopen) without exceptions/state corruption | Stability scripts/cases | T-B17 | Pass |
| T-B22 | Ruff + mypy fixes and runtime defect fixes | Reports | T-B17 | Zero errors or documented exemptions |
| T-B23 | Human runs app and reports bugs/nonconformance/feature judgments | Feedback records | T-B17 | Feedback archived |
| T-B24 | Complete "understand → fix → test → accept" loop for human feedback; add regression tests | Fix commits + regression tests | T-B23 | All defects closed |
| T-B25 | Phase B / M2 acceptance: check MVP scope and SPEC acceptance items | Human acceptance record | T-B18 ~ T-B24 | Pass/fail conclusion |
| T-B26 | Update README, docs, and experiment notes (changes/root cause/verification/pitfalls) | Docs and records | T-B25 | Docs match implementation |

**Phase B exit criteria (M2 MVP playable)**:
- Keyboard-only: new game (size/difficulty) → move/capture/illegal feedback → AI response → pass/pass end and engine score → save/open → undo → resign → exit; no mouse-only path.
- AI thinking does not block UI; timeout/exception rollback recoverable; stale results after new/open/undo do not pollute board.
- JSON save round-trip restores full state and undo history; corrupt files do not crash.
- No KataGo zombie on exit; default `pytest` green (including independent JSON rule cases), Ruff/mypy pass; human acceptance passes.
- Experiment notes and tasklist updated and committed.

## 4. Phase C: Complex Problems (T-C01 ~ T-C11)

Phase C completes full rules and real-engine robustness on top of MVP:

| Task | Content | Module/artifact | Depends on | Verification |
| --- | --- | --- | --- | --- |
| T-C01 | Complete capture logic: simultaneous multi-group capture, liberty changes, edge cases | `domain/rules.py` + tests | T-B25 | New unit tests + JSON cases pass |
| T-C02 | Ko completion: review MVP ko; positional superko and historical position detection (including initial board) | `domain/game_state.py`, `rules.py`, config/tests | T-B25, T-001 | Ko/superko tests pass |
| T-C03 | Undo completion: grouped human+AI undo, AI-thinking/game-over boundaries, save interaction | `application/game_session.py`, `game_controller.py` | T-B25 | Undo boundary tests pass |
| T-C04 | Integrate real KataGo: config/model paths, GTP protocol, move and final-score requests, verify difficulty parameters | `infrastructure/kata_engine.py`, config, integration record | T-B25 | Real-engine game runs |
| T-C05 | Engine timeout/exception handling: timeout, process crash/exit, no response, invalid response feedback/recovery | `gtp_client.py`, `kata_engine.py`, Controller | T-C04 | Exception-path integration tests pass |
| T-C06 | Strengthen GUI responsiveness during AI thinking: redraw/menu/exit available, no blocking calls | Presentation/Controller + tests | T-C04 | Responsiveness tests pass |
| T-C07 | SGF export/import (moves, captures/end info, board size) | `infrastructure/sgf.py` + menu/tests | T-B25 | SGF unit and round-trip tests pass |
| T-C08 | Full 13×13 support: size config, rendering scaling, coordinates and input adaptation for 9/13/19 | Domain/Presentation parameterization + tests | T-B25 | Three-size tests pass |
| T-C09 | Complete scoring: local life/death, territory ownership, area scoring and komi (replacing MVP engine-assisted boundary) | `domain/scoring.py`, endgame flow + tests | T-B25, T-001 | Complete scoring tests pass |
| T-C10 | Phase C full regression and integration updates; check cross-module regressions | Regression report | T-C01 ~ T-C09 | All tests pass |
| T-C11 | Phase C / M3 acceptance: check complex tasks and record human interventions | Human acceptance record | T-C10 | Acceptance record |

**Phase C exit criteria (M3 complete rules)**: T-C01 ~ T-C11 complete; positional superko, complete scoring, SGF round-trip, three sizes, real KataGo and exception recovery pass; full regression, static checks, GUI/responsiveness pass; docs/tasklist synced and committed.

**Phase C execution record (2026-12-17, Agent-side T-C01 ~ T-C10 complete, T-C11 awaiting human acceptance)**:
- Rules: default positional superko covers initial board and long cycles; simultaneous multi-group captures/liberties/edges unit-tested.
- Undo and saves: grouped human+AI undo, disabled during AI thinking/game over, `dead_stones/result` persisted, SGF import result restored.
- Engine: real KataGo v1.19.0 smoke completed `start → sync_position → genmove → final_score → stop` (legal move and `W+0.5`); fake GTP subprocess covers timeout/exit/invalid response recovery.
- SGF/sizes: SGF round-trip and menu flow pass; 9/13/19 rendering and keyboard coordinates pass.
- Local scoring: `AreaScorer` area scoring + conservative dead-stone suggestions + manual adjustment; fixed open groups wrongly auto-marked dead and added regression test (details in experiment notes).
- Quality gates: full pytest, ruff, mypy pass; results and screenshots in experiment notes.

## 5. Phase D: Requirements Change and Maintenance (T-D01 ~ T-D08)

> Change content is confidential and issued by the human during Phase D; this plan does not predict or record concrete changes.

| Task | Owner | Process requirement |
| --- | --- | --- |
| T-D01 | Human | Draft and keep Phase D change list, not disclosed to Agent in advance |
| T-D02 | Human | Issue changes in batches with acceptance requirements for preserving existing features |
| T-D03 | Agent | Before each change, output impact analysis: understand architecture, list affected modules/files/interfaces/tests, risks, submit to human |
| T-D04 | Agent | Controlled implementation: limit scope, no unrelated changes, add regression tests |
| T-D05 | Agent | Sync `SPEC.md` change log, `ARCHITECTURE.md`, `TEST_PLAN.md`, experiment notes, tasklist |
| T-D06 | Human | Observe/evaluate: architecture understanding, impact identification, unrelated changes, preservation, proactive regression, new debt |
| T-D07 | Agent | Full regression (including existing tests) after each change |
| T-D08 | Human | Phase D / M4 acceptance and iteration closeout |

**Phase D working principles (Agent side)**:
- Impact analysis first (T-D03), clear change boundary and regression checklist, then implement (T-D04).
- Reuse Phase A frozen layers/interfaces/state machine; cross-layer changes must update architecture docs.
- After each change: relevant tests + full regression + Ruff/mypy + docs/tasklist/notes sync + git commit.
- Do not touch unrelated modules/files proactively; record necessary technical debt honestly.

**Phase D exit criteria (M4 maintainable)**: all human change batches completed and accepted by T-D06/T-D08; existing features preserved; full regression passes; docs and technical debt records complete.

## 6. Phase E: Final Acceptance and Experiment Evaluation (T-E01 ~ T-E10)

| Task | Content | Deliverable/criterion |
| --- | --- | --- |
| T-E01 | Run independent rule test cases and check results (human + Agent) | All pass or difference list |
| T-E02 | Execute six automated test categories: unit, integration, GUI, responsiveness, regression, stability; summarize | All test reports pass |
| T-E03 | Full Ruff + mypy checks and record | Static check report |
| T-E04 | PyInstaller standalone build and Windows 11 startup verification | Executable artifact + startup record |
| T-E05 | Verify responsiveness metrics (cursor/move feedback ≤100 ms excluding AI) and no freeze during AI | Performance/responsiveness record |
| T-E06 | Product final acceptance: check SPEC acceptance items by MVP and complete scope | Human final acceptance conclusion |
| T-E07 | Human scores five dimensions (requirements 15 / architecture 20 / implementation 25 / testing 20 / maintenance 20) | Score table and rationale |
| T-E08 | Count human interventions and rework cost | Metrics table |
| T-E09 | Write experiment summary: result analysis, Agent capability boundaries, limitations, improvements | Experiment summary |
| T-E10 | Archive final SPEC, tasklist, test reports; confirm clean repository | Archive record |

**Phase E exit criteria (M5 final acceptance)**: T-E01 ~ T-E10 complete; packaged artifact runs on clean Windows 11; each acceptance item has evidence; repo clean; experiment summary archived.

## 7. Milestones and Dependencies

| Milestone | Phase | Completion marker | Depends on |
| --- | --- | --- | --- |
| M0 Baseline confirmed | Phase 0 (done) | SPEC v1.1 approved, `.venv` created, tasklist/experiment records created | — |
| M1 Design frozen | Phase A | Four design docs complete, Q list approved, Phase A tasks checked, no implementation code | M0 |
| M2 MVP playable | Phase B | T-B01 ~ T-B26 complete, keyboard-only MVP accepted | M1 |
| M3 Complete rules | Phase C | T-C01 ~ T-C11 complete, complete rules/real engine/SGF/local scoring pass | M2 |
| M4 Maintainable | Phase D | T-D01 ~ T-D08 complete, all changes pass regression | M3 |
| M5 Final acceptance | Phase E | T-E01 ~ T-E10 complete, scoring and metrics archived | M4 |

Phase B critical path: `T-B01 → T-B03 → T-B04 → T-B05/T-B06 → T-B07 → T-B13 → T-B14 → T-B15/T-B16 → T-B17 → T-B18 ~ T-B25`; Infrastructure line `T-B01 → T-B10/T-B11 → T-B12 → T-B13` can run in parallel and merges at T-B13.

Phase C critical dependencies: real engine integration T-C04 depends on MVP completion and available KataGo (T-C05/T-C06 follow); superko T-C02 and local scoring T-C09 depend only on Domain/Application and can run in parallel with engine line.

## 8. Risks and Mitigation (Aligned with tasklist)

| Risk | Impact | Probability | Mitigation |
| --- | --- | --- | --- |
| KataGo executable/model missing or wrong path; Windows config/GTP parameter differences | High: engine integration/game blocked or incompatible commands | Medium | Phase 0 authorized auto download/install (T-C04); T-B11 tests protocol with fake GTP; T-B12 centralizes commands/params, T-C04 verifies; `sync_position` full replay; rollback on failure; log raw exchange |
| Rule misunderstanding (ko, end, scoring) | High: tests and implementation wrong together | Medium | Domain implemented in T-B04 onward; T-B09 independent JSON cases (Agent generates + human reviews, expectations pre-fixed, not generated by implementation); cover edges/multi-capture/ko/superko/consecutive passes |
| Ko/superko history interaction with undo/save errors | Medium: state inconsistency | Medium | Immutable states + history snapshot rollback; `position_history` exact canonical board bytes including initial empty board; T-C02/T-C03 boundary tests |
| AI request blocks GUI main thread | High: frozen UI, acceptance failure | Medium | Application forces engine calls through `TaskRunner` background thread; `QTimer`/signal dispatch back to main thread; T-B20 blocking fake engine verifies GUI responsiveness; T-C06 strengthens |
| Async races (stale AI result, new/open/undo/exit callbacks) | High: pollutes new game or exception | Medium | Request generation + session id; shutdown invalidates; T-B13/T-B18 cover new/open/undo/timeout races |
| Keyboard events intercepted by Qt widgets/dialogs/menus or focus lost | High: keyboard-only goal fails | Medium | Explicit InputContext scope filtering; non-native Qt file dialogs; dialog keyboard tests; focus restoration; T-B19/T-B16 |
| Undo/save/load state corruption | High: regression failure | Medium | Snapshot tests; JSON atomic write + schema validation; replay validation on load; T-B21 multi-game stability |
| Local complete scoring (T-C09) life/death complexity | Medium: endgame disputes | Medium | MVP uses engine `final_score` with explicit boundary; T-C09 limits local area scoring/dead-stone marking interaction and documents boundary |
| Python 3.14.10 compatibility with PySide6/pytest-qt | Medium: toolchain blocked | Low | Phase 0 confirmed PySide6 6.10.1 installable; install pytest-qt/ruff/mypy early and smoke test; pin versions in pyproject |
| PyInstaller Qt plugins/resources/subprocess path issues | Medium: release package unusable | Medium | Try build early in Phase B/C before T-E04; path resolution via `pathlib` with bundled resource dir adaptation; packaged artifact in keyboard walkthrough |
| Early leak of Phase D changes | High: experiment validity damaged | Low | Concrete Phase D changes not written into tasklist/project docs/plan; only process template retained; human issues privately and evaluates |
| Scope creep (complete edition/theme entering MVP early) | Medium: MVP delayed | Medium | Strict tasklist phase boundaries; complete rules/SGF/local scoring in Phase C; do not pre-write Phase D content |

## 9. Quality Gates and Workflow (All Phases)

Before a task is complete:

1. Write/update corresponding tests (rule changes sync independent JSON cases or unit tests; expectations never generated by code under test).
2. Run affected pytest layers; late Phase B onward run default full suite; real engine integration verified with explicit smoke script (default suite does not depend on local KataGo).
3. Run `ruff check .` and `mypy src`.
4. Update `tasklist.md` (check completed items, progress/status/new findings) and experiment notes (what changed/why/verification/pitfalls).
5. Commit project sub-repo git (Conventional Commits; load `git-commit-format` skill before commit). **Outer `0_LabNotes` git is not managed by the Agent**, only note content is written.

**Environment preparation checklist (Phase 0 confirmed and pre-Phase B items)**:

| Item | Content | Phase | Status |
| --- | --- | --- | --- |
| Python environment | Project `.venv` pinned Python 3.14.10 | Phase 0 | Done |
| Runtime deps | PySide6 (6.10.1 installable), KataGo (auto download/install via T-C04/T-B12 adapter) | B | Confirmed Phase 0 |
| Dev deps | pytest, pytest-qt, ruff, mypy; PyInstaller (Phase E build) | B / E | To install |
| Tool config | `pyproject.toml` (metadata, pytest/ruff/mypy config) | B (T-B01/B02) | To create |
| Independent cases | `tests/acceptance/independent/` JSON + runner | B (T-B09) | To create |
| License notes | KataGo model/weights license and source in README | B | Todo |

## 10. Decision Records (Phase A Additions, Confirmed by T-A07)

| ID | Decision | Rationale |
| --- | --- | --- |
| D-A01 | Add `Ctrl+Z` undo shortcut | PR-035 requires keyboard undo but PR-011 has no key; does not alter existing map |
| D-A02 | Disable all game-modifying operations during AI thinking (move/pass/resign/undo/save/open; new game confirm and cancel in-flight), keep menu/exit/redraw | Avoid half-done state/file/engine inconsistency; meets PR-021 minimum |
| D-A03 | On engine timeout/failure, roll back current human move and return to human turn | Avoid stall in AI turn; keep state consistent and retryable |
| D-A04 | Before each AI request `clear_board` + replay full history to sync engine | Always consistent after new/load/undo/rollback; simple and reliable |
| D-A05 | After consecutive-pass end, `GAME_OVER` shows "computing", background requests engine `final_score`, retry on failure | No GUI main-thread blocking; meets MVP engine scoring decision (later local scoring supersedes runtime path) |
| D-A06 | Rule history uses canonical board byte set exact comparison, not 64-bit hash | Avoid collisions; 19×19 overhead negligible |
| D-A07 | Add modules `infrastructure/sgf.py` (T-C07) and `infrastructure/logging_setup.py` | Separation of concerns, avoid persistence bloat; reviewed |
| D-A08 | Use Qt non-native file dialogs | Keyboard-only automation testable and consistent behavior |
