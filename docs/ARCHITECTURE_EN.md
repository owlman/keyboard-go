# Keyboard Go Architecture Design (ARCHITECTURE)

| Item | Content |
| --- | --- |
| Document version | v1.0 (Phase A / T-A02 ~ T-A04) |
| Basis | `../SPEC_EN.md` v1.2, `docs/REQUIREMENTS_EN.md` |
| Status | Passed T-A07 human review (2026-12-17, no objections, design frozen) |

## 1. Architecture Goals and Principles

1. **Clear layering**: Domain owns Go rules and state; Application orchestrates game flow, state machine, and async AI tasks; Infrastructure wraps KataGo/GTP, persistence, config, and logging; Presentation only handles Qt windows, keyboard input, and painting.
2. **One-way dependencies**: `Presentation → Application → Domain`; `Infrastructure → Domain` and implements Application-defined interfaces; Domain does not depend on other layers or third-party libraries; `main.py` is the sole composition root.
3. **GUI never blocks**: all potentially blocking GTP commands run on background worker threads and return to the GUI main thread through controlled dispatch; UI never calls `GtpClient` or `KataGoEngine` directly.
4. **Rules independent of engine**: all move legality, captures, ko, undo, and endgame scoring are decided by pure Python Domain; KataGo only provides AI move selection.
5. **Testable**: Domain has no GUI/engine/filesystem dependency; Application injects engine, task runner, dispatcher through Protocols; Presentation testable with fake engine and Qt offscreen mode.
6. **Single source of state**: game state is held only by `GameSession`; UI holds copies only for rendering; no game state in widgets, menus, or module globals.

### 1.1 Layers and Module Responsibilities

| Layer | Module | Responsibility |
| --- | --- | --- |
| Domain | `domain/board.py` | Immutable board, points, neighbor queries, board serialization |
| Domain | `domain/rules.py` | Liberties/groups/captures, legality, simple ko/positional superko, move and Pass transitions, resign |
| Domain | `domain/game_state.py` | Game state value objects, rule config, player/move/result/end state |
| Domain | `domain/scoring.py` | Endgame result model; Chinese area scoring locally (dead-stone suggestions + manual marks) |
| Application | `application/game_session.py` | Pure synchronous game session state machine, undo history, snapshot export/restore |
| Application | `application/game_controller.py` | Game command entry, async AI orchestration, request generation guard, listener notification, save/load flow |
| Infrastructure | `infrastructure/gtp_client.py` | GTP subprocess start, command send, response/timeout/error parsing, process cleanup |
| Infrastructure | `infrastructure/kata_engine.py` | KataGo adapter, `AiEngine` implementation, difficulty params, position sync, final scoring |
| Infrastructure | `infrastructure/persistence.py` | JSON config read/write, atomic JSON game save read/write and validation; game/SGF repository facade |
| Infrastructure | `infrastructure/sgf.py` | SGF FF[4] parse/generate (moves, captures, final info, board size) |
| Infrastructure | `infrastructure/logging_setup.py` | Log dir creation, file/console logging config (added module) |
| Presentation | `presentation/board_widget.py` | Board painting, preview layer, cursor and illegal hints, size adaptation |
| Presentation | `presentation/keyboard_controller.py` | Key event to action mapping, auto-repeat timing, context filtering |
| Presentation | `presentation/main_window.py` | Main window assembly, status bar, menus, dialog dispatch, listener implementation |
| Presentation | `presentation/dialogs.py` | Keyboard-accessible dialogs: new game/settings/difficulty/confirm/result/file selection |
| Composition | `main.py` | Initialize logging, config, engine, controller, window, exit cleanup |

> TC-002 basic directories do not include `sgf.py` or `logging_setup.py`. To avoid bloating `persistence.py`, these two files are added; confirmed in Phase A review.

### 1.2 Dependency Direction Diagram

```text
+--------------------------------------------------------------+
|                            main.py                           |
|              (composition root / lifecycle / exit cleanup)    |
+------------------+--------------------------+----------------+
                   |                          |
                   v                          v
+-------------------------------+   +--------------------------+
|        presentation/          |   |     infrastructure/      |
|  main_window / dialogs /      |-->|  gtp_client / kata_engine |
|  keyboard_controller /        |   |  persistence / sgf /      |
|  board_widget                 |   |  logging_setup            |
+------------------+------------+   +-------------+------------+
                   |                              |
                   | imports                      | implements protocols
                   v                              v
+--------------------------------------------------------------+
|                       application/                           |
|         game_controller  ----->  game_session                |
|         (Protocols: AiEngine, TaskRunner, Dispatcher,        |
|          GameRepository, GameListener)                       |
+------------------+-------------------------------------------+
                   | imports
                   v
+--------------------------------------------------------------+
|                         domain/                              |
|     board.py / rules.py / game_state.py / scoring.py         |
|               (Python standard library only)                  |
+--------------------------------------------------------------+
```

Forbidden dependencies:

- `domain/*` must not import `PySide6`, `application`, `infrastructure`, or `presentation`.
- `application/*` must not import `PySide6`, `infrastructure.*`, or `presentation.*`; only depend on external capabilities through Protocols.
- `infrastructure/*` must not import `PySide6` or `presentation.*`.
- `presentation/*` must not directly import `infrastructure.gtp_client`/`kata_engine`/`persistence` (dialogs receive paths, controller receives Protocols; SGF/save data types live in Application or Domain).
- No module may store current game, engine, or window state in globals.

## 2. Domain Layer Design

### 2.1 `domain/board.py`

```python
from __future__ import annotations
from dataclasses import dataclass
from enum import Enum
from typing import Iterator, Sequence

class Player(Enum):
    BLACK = "black"
    WHITE = "white"

    @property
    def opponent(self) -> "Player": ...

@dataclass(frozen=True, slots=True)
class Point:
    row: int  # 0-based, top to bottom
    col: int  # 0-based, left to right

    def is_on_board(self, size: int) -> bool: ...
    def neighbors(self, size: int) -> Iterator["Point"]: ...

@dataclass(frozen=True, slots=True)
class Board:
    size: int
    grid: tuple[tuple[Player | None, ...], ...]

    @classmethod
    def empty(cls, size: int) -> "Board": ...
    @classmethod
    def from_rows(cls, rows: Sequence[Sequence[Player | None]]) -> "Board": ...
    def get(self, point: Point) -> Player | None: ...  # out of bounds raises ValueError
    def place(self, point: Point, player: Player) -> "Board": ...  # immutable update
    def remove(self, points: frozenset[Point]) -> "Board": ...
    def neighbors(self, point: Point) -> Iterator[Point]: ...
    def canonical_bytes(self) -> bytes: ...  # exact superko comparison
```

Key points:

- Board is immutable; each move/capture returns a new instance; rules never mutate input in place.
- `canonical_bytes()` uses one byte per intersection (0 empty / 1 black / 2 white) for exact membership checking in `position_history`; never relies on a 64-bit hash alone.
- `(0, 0)` top-left, `(N-1, N-1)` bottom-right, matching PR-012.

### 2.2 `domain/game_state.py`

```python
class KoRule(Enum):
    SIMPLE = "simple"                  # forbid immediate restoration of previous position
    POSITIONAL_SUPERKO = "superko"     # forbid repeating any historical position

class GameStatus(Enum):
    ACTIVE = "active"
    FINISHED = "finished"

@dataclass(frozen=True, slots=True)
class RuleSet:
    ko_rule: KoRule = KoRule.POSITIONAL_SUPERKO
    komi: float = 7.5                  # black komi 7.5

@dataclass(frozen=True, slots=True)
class Move:
    player: Player
    point: Point | None                # None means Pass

@dataclass(frozen=True, slots=True)
class GameResult:
    winner: Player
    margin: float                      # score/stone margin (may be 0.0 for resign)
    reason: str                        # "score" | "resign" | "engine_final_score"
    black_score: float | None = None
    white_score: float | None = None

@dataclass(frozen=True, slots=True)
class GameState:
    board: Board
    current_player: Player
    captures: tuple[int, int]          # (black_captured, white_captured)
    last_move: Move | None
    consecutive_passes: int
    move_number: int
    position_history: frozenset[bytes] # includes initial empty board and every post-move board
    rules: RuleSet
    status: GameStatus = GameStatus.ACTIVE
    result: GameResult | None = None

    @property
    def is_finished(self) -> bool: ...
```

Conventions:

- `captures[0]` = total white stones captured by black; `captures[1]` = total black stones captured by white.
- `position_history` initially includes the empty board; each move updates board then adds `board.canonical_bytes()`; Pass does not change board or add a position.
- `current_player` always means next player to move; after game over it retains next-player semantics on the final position, but `status=FINISHED` blocks further moves.
- Rule config travels with the game in `GameState.rules`; undo/load/save follow this config.

### 2.3 `domain/rules.py`

```python
class IllegalMoveReason(Enum):
    OUT_OF_BOUNDS = "out_of_bounds"
    OCCUPIED = "occupied"
    SUICIDE = "suicide"
    KO = "ko"
    SUPERKO = "superko"
    GAME_OVER = "game_over"
    WRONG_TURN = "wrong_turn"

class IllegalMoveError(Exception):
    def __init__(self, reason: IllegalMoveReason) -> None: ...
    @property
    def reason(self) -> IllegalMoveReason: ...

@dataclass(frozen=True, slots=True)
class LegalityResult:
    legal: bool
    reason: IllegalMoveReason | None = None

def group_and_liberties(board: Board, point: Point) -> tuple[frozenset[Point], frozenset[Point]]: ...
def count_liberties(board: Board, point: Point) -> int: ...
def check_legality(state: GameState, move: Move) -> LegalityResult: ...
def apply_move(state: GameState, move: Move) -> GameState: ...
def apply_pass(state: GameState) -> GameState: ...
def resign(state: GameState, player: Player) -> GameState: ...
```

`apply_move` algorithm:

1. Check `state.status == ACTIVE` (else `GAME_OVER`).
2. Check `move.player == state.current_player` (else `WRONG_TURN`; UI passes current player, domain tests can verify).
3. Check point in bounds (else `OUT_OF_BOUNDS`).
4. Check point empty (else `OCCUPIED`).
5. Simulate placement on a copy; for each adjacent enemy group count liberties; remove all groups with 0 liberties and add to mover's capture count.
6. Count liberties of mover's placed group; if 0 → `SUICIDE` (including no liberty after captures and filling own last eye).
7. Check ko on simulated board:
   - `SIMPLE`: if simulated board equals the board before the previous move → `KO`. Note after Pass previous move does not create immediate restoration condition; implementation checks `last_move is not None and last_move.point is not None` and compares equivalent board before previous move; since superko set contains all history, simple ko only needs previous board.
   - `POSITIONAL_SUPERKO`: if simulated board already in `position_history` → `SUPERKO` (simple-ko shapes may return `SUPERKO` or map to `KO`; tests assert unified enum).
8. Build new `GameState`: `board=simulated`, updated `captures`, `last_move=move`, `consecutive_passes=0`, `move_number+1`, `position_history | {new board bytes}`, `current_player` switched.

`apply_pass`: validate active and current player; `consecutive_passes+1`, `move_number+1`, `last_move=Move(player, None)`; if `consecutive_passes >= 2` → `status=FINISHED`; switch player. Consecutive-pass end does not compute score here; Application starts scoring flow.

`resign`: only when active; sets `status=FINISHED`, `result = GameResult(winner=player.opponent, margin=0.0, reason="resign")`.

### 2.4 `domain/scoring.py`

```python
@dataclass(frozen=True, slots=True)
class ScoreSummary:
    black_area: float
    white_area: float
    winner: Player
    margin: float
    source: str  # "engine" | "local"

class AreaScorer:
    """Chinese area scoring: living stones + single-color surrounded empty points, white adds komi."""
    @staticmethod
    def score(state: GameState, dead_stones: frozenset[Point] = frozenset()) -> ScoreSummary: ...
    @staticmethod
    def suggest_dead_stones(state: GameState) -> frozenset[Point]: ...
```

- **Phase C implementation (local scoring enabled)**: remove confirmed dead stones, flood-fill empty regions; empty points bordered only by one color count for that player; neutral regions adjacent to both do not count; total `living stones + territory`, white adds komi, `source="local"`. After consecutive passes Controller calls `AreaScorer.score` and maps to `GameResult(reason="score")`.
- **Automatic dead-stone suggestion**: `suggest_dead_stones` is a conservative heuristic; suggests only dead stones whose liberty region does not touch board edge, is completely surrounded by opponent, and is small; open groups, seki/complex life-death never auto-killed; user can toggle in endgame dead-stone dialog and rescore.
- UI displays winner, margin, scoring source; local scoring shows black/white areas.

## 3. Application Layer Design

### 3.1 `application/game_session.py`

`GameSession` is a synchronous, in-memory state machine with no threads, engine, or files.

```python
class GamePhase(Enum):
    IDLE = "idle"
    HUMAN_TURN = "human_turn"
    VALIDATING = "validating"
    AI_THINKING = "ai_thinking"
    GAME_OVER = "game_over"

class Actor(Enum):
    HUMAN = "human"
    AI = "ai"

@dataclass(frozen=True, slots=True)
class Difficulty:
    name: str
    label: str
    max_visits: int
    max_time_s: float

DEFAULT_DIFFICULTIES: tuple[Difficulty, ...] = (
    Difficulty("easy", "Easy", 50, 0.5),
    Difficulty("normal", "Normal", 200, 1.5),
    Difficulty("hard", "Hard", 800, 3.0),
)

@dataclass(frozen=True, slots=True)
class GameConfig:
    board_size: int = 9
    komi: float = 7.5
    difficulty: str = "normal"
    human_color: Player = Player.BLACK
    ko_rule: KoRule = KoRule.POSITIONAL_SUPERKO

@dataclass(frozen=True, slots=True)
class MoveRecord:
    actor: Actor
    move: Move

@dataclass(frozen=True, slots=True)
class GameSnapshot:
    schema_version: int
    config: GameConfig
    moves: tuple[MoveRecord, ...]
    resign_loser: Player | None = None
```

`GameSession` interface:

```python
class GameSession:
    def __init__(self, config: GameConfig) -> None: ...
    @property
    def phase(self) -> GamePhase: ...
    @property
    def state(self) -> GameState: ...
    @property
    def config(self) -> GameConfig: ...
    @property
    def human_color(self) -> Player: ...
    @property
    def ai_color(self) -> Player: ...
    @property
    def can_undo(self) -> bool: ...
    def current_move_list(self) -> tuple[Move, ...]: ...  # includes Pass, excludes resign, chronological

    def start_new_game(self) -> GameState: ...          # IDLE/GAME_OVER -> HUMAN_TURN, empty board
    def check_human_move(self, point: Point) -> LegalityResult: ...
    def apply_human_move(self, point: Point) -> GameState: ...   # HUMAN_TURN only; legal -> AI_THINKING
    def apply_human_pass(self) -> GameState: ...                 # two consecutive passes -> GAME_OVER else AI_THINKING
    def apply_human_resign(self) -> GameState: ...               # HUMAN_TURN -> GAME_OVER
    def apply_ai_move(self, move: Move) -> GameState: ...        # AI_THINKING only; AI move/Pass/resign
    def rollback_pending_human_move(self) -> GameState: ...      # AI failure: restore before human move, HUMAN_TURN
    def finish_with_score(self, score: ScoreSummary) -> GameState: ...
    def undo(self) -> GameState: ...                             # HUMAN_TURN and can_undo only
    def to_snapshot(self) -> GameSnapshot: ...
    @classmethod
    def from_snapshot(cls, snapshot: GameSnapshot, *, difficulty: Difficulty | None = None) -> "GameSession": ...
```

State and history details:

- Internally `_states: list[GameState]` and `_records: list[MoveRecord]`, index 0 is initial state; each committed move (human/AI, Pass or resign) appends.
- `undo()` in `HUMAN_TURN` requires latest two records `[..., HUMAN, AI]`: pop AI record/state then HUMAN record/state, restoring state before human move; insufficient history returns self or raises `UndoUnavailableError` (Controller checks `can_undo` first).
- If AI move creates consecutive-pass end, `apply_ai_move` transitions directly to `GAME_OVER`; if human Pass follows AI Pass, `apply_human_pass` directly to `GAME_OVER`. Initial `GAME_OVER` state has `result=None`; Controller immediately computes local score and `finish_with_score` (`dead_stones` from conservative suggestions); resign result immediately available.
- `apply_ai_move` receives `Move(player=ai_color, point=Point|None)`; `resign` interpreted by Controller as `resign(state, ai_color)` entering `GAME_OVER`.
- `VALIDATING` is transient: Controller completes `check_human_move` in same call; legal transitions immediately to `AI_THINKING`, illegal returns to `HUMAN_TURN`; session may expose `begin_validation()/finish_validation()` or Controller uses unified `_transition` so UI never observes stuck `VALIDATING`. `VALIDATING` is transient display state.
- Restore from snapshot: validate `schema_version`, replay `moves` to rebuild state stack; actor decides player (`HUMAN -> human_color`, `AI -> ai_color`), validate colors against config; invalid snapshot raises `PersistenceError`/`ValueError`, Controller converts to UI error. If `resign_loser` exists, apply resign after replay.
- New-game config changes (board size/komi/ko rule) allowed only in `IDLE`/`GAME_OVER` or after confirming discard; no mid-game rule changes.

### 3.2 `application/game_controller.py`

Application defines external Protocols:

```python
class GameListener(Protocol):
    def on_state_changed(self, state: GameState, phase: GamePhase) -> None: ...
    def on_phase_changed(self, phase: GamePhase) -> None: ...
    def on_status_message(self, text: str, level: str = "info") -> None: ...  # info/warn/error
    def on_game_over(self, result: GameResult | None, pending_score: bool) -> None: ...
    def on_ai_thinking_changed(self, thinking: bool) -> None: ...

class TaskRunner(Protocol):
    def submit(self, task: Callable[[], T], on_success: Callable[[T], None], on_error: Callable[[Exception], None]) -> None: ...

class Dispatcher(Protocol):
    def post(self, callback: Callable[[], None]) -> None: ...  # guarantee GUI main thread execution

@dataclass(frozen=True, slots=True)
class EngineMove:
    move: Move              # Move(player=AI, point=None) means Pass
    resign: bool = False    # True ignores move, AI resigns

class AiEngine(Protocol):
    def start(self) -> None: ...
    def stop(self) -> None: ...
    def sync_position(self, history: Sequence[Move], config: GameConfig) -> None: ...
    def genmove(self, current_player: Player, difficulty: Difficulty, config: GameConfig) -> EngineMove: ...
    def final_score(self, history: Sequence[Move], config: GameConfig) -> "EngineFinalScore": ...

class GameRepository(Protocol):
    def save(self, path: Path, snapshot: GameSnapshot) -> None: ...
    def load(self, path: Path) -> GameSnapshot: ...
    def export_sgf(self, path: Path, snapshot: GameSnapshot) -> None: ...
    def import_sgf(self, path: Path) -> GameSnapshot: ...
```

`GameController` interface and responsibility:

```python
class GameController:
    def __init__(
        self,
        session: GameSession,
        engine: AiEngine,
        task_runner: TaskRunner,
        dispatcher: Dispatcher,
        repository: GameRepository,
    ) -> None: ...

    def set_listener(self, listener: GameListener | None) -> None: ...
    @property
    def session(self) -> GameSession: ...
    def get_state(self) -> GameState: ...
    def get_phase(self) -> GamePhase: ...
    def get_config(self) -> GameConfig: ...

    # state-machine commands (called by UI on main thread)
    def new_game(self, config: GameConfig) -> None: ...
    def open_game(self, path: Path) -> bool: ...
    def save_game(self, path: Path) -> bool: ...
    def export_sgf(self, path: Path) -> bool: ...
    def import_sgf(self, path: Path) -> bool: ...

    def submit_human_move(self, point: Point) -> bool: ...
    def submit_human_pass(self) -> bool: ...
    def submit_human_resign(self) -> bool: ...
    def undo(self) -> bool: ...
    def retry_final_score(self) -> None: ...
    def shutdown(self) -> None: ...
```

> Cursor/preview state belongs to Presentation, not Controller. `new_game`/`open_game`/`import_sgf` replace the controller's current `GameSession` on success (new config applies), and `session` returns it.

Key flows:

1. **Human move** (`submit_human_move`):
   - If `phase != HUMAN_TURN` return False (AI thinking/game over/empty).
   - Set `VALIDATING` and notify UI (transient).
   - Call `session.check_human_move(point)`: illegal returns `HUMAN_TURN`, notifies `on_state_changed`/`on_status_message(reason, warn)`, no AI request.
   - Legal: `session.apply_human_move(point)` → store `pending_human_move` (for rollback), `phase=AI_THINKING`, notify state/phase, call `_request_ai_move()`.
2. **Human Pass** (`submit_human_pass`): only `HUMAN_TURN`; after `apply_human_pass()` if `phase==GAME_OVER` (consecutive passes) → `_finalize_local_score()`; else `AI_THINKING` and request AI.
3. **Human resign** (`submit_human_resign`): only `HUMAN_TURN`; `apply_human_resign()` → `GAME_OVER`, result available, notify `on_game_over(result, False)`.
4. **AI request** (`_request_ai_move`):
   - `generation += 1`; capture `gen = generation`, current `session` identity, `state`, `config/difficulty`.
   - `task_runner.submit(task, on_success, on_error)`; background `task` runs `engine.sync_position(...)` + `engine.genmove(...)` (engine lifecycle ensured in `start`).
   - Callbacks always go through `dispatcher.post` back to main thread: if `gen != generation` or phase not `AI_THINKING`, discard stale result.
   - Success:
     - `resign=True` → `session.apply_ai_resign()`, `phase=GAME_OVER`, notify result.
     - Else `session.apply_ai_move(engine_move.move)`; if it causes `GAME_OVER` (AI Pass completes consecutive passes) → `_finalize_local_score()`; else `phase=HUMAN_TURN`, clear `pending_human_move`, notify state/phase.
   - Failure/timeout: if still current generation and `AI_THINKING`, `session.rollback_pending_human_move()` restores before human move, `phase=HUMAN_TURN`, status error "AI thinking failed, the previous move was withdrawn, please retry" (Q-03).
5. **Local scoring** (`_finalize_local_score` / `retry_final_score` / `rescore_with_dead_stones`): after consecutive passes, `AreaScorer.suggest_dead_stones` generates conservative suggestions, `AreaScorer.score` fills result via `session.finish_with_score(...)` or `replace_score(...)` and notifies; scoring exception keeps `GAME_OVER`, marks failed, allows `retry_final_score()`; dead-stone adjustment triggers immediate rescore. Resign/import with result uses corresponding finalization.
6. **Undo** (`undo`): only `HUMAN_TURN` and `session.can_undo`; `generation += 1` invalidates lingering callbacks; `session.undo()`, notify state; no immediate engine command (next `sync_position` resyncs full history).
7. **New/open/import/export SGF**: if active unfinished game or AI in flight, `generation += 1` invalidates old requests; reset session or restore snapshot; import supports moves, captures, final result, board size, preserves `dead_stones/result`; `save_game`/`export_sgf` only stable phases (`HUMAN_TURN` or `GAME_OVER`), returns False with message during AI thinking. Undo only in `HUMAN_TURN` with human+AI pair history; unavailable in `GAME_OVER`.
8. **shutdown**: `generation += 1` rejects new tasks; cancel/ignore in-flight callbacks; notify engine `stop()` (final `close` by main); never perform blocking engine wait on UI thread (bounded background if needed).

**Request generation rule**: `generation` int increments on every new request, new game, open, undo, exit, explicit cancel; callback closure captures only its generation. Covers "AI returns after user created new game", "retry after timeout", "old result arrives after undo", etc.

**Difficulty/config resolution**: `Difficulty` looked up from `DEFAULT_DIFFICULTIES` by name; unknown difficulty in config falls back to `normal` with warning log. `human_color` MVP fixed BLACK; config load may reserve WHITE but hides option by default (Q-06).

## 4. Infrastructure Layer Design

### 4.1 `infrastructure/gtp_client.py`

```python
class GtpError(Exception): ...
class GtpTimeoutError(GtpError): ...
class GtpCommandError(GtpError):
    def __init__(self, command: str, response: str) -> None: ...
class GtpProcessError(GtpError): ...

class GtpClient:
    def __init__(self, logger: logging.Logger | None = None) -> None: ...
    def start(
        self,
        executable: Path,
        args: Sequence[str],
        *,
        cwd: Path | None = None,
        startup_timeout_s: float = 10.0,
    ) -> None: ...
    def send(self, command: str, timeout_s: float) -> str: ...
    def is_alive(self) -> bool: ...
    def close(self, timeout_s: float = 3.0) -> None: ...
```

- Uses `subprocess.Popen` (stdin/stdout text pipes, UTF-8, stderr collected by separate thread into log); after start send `name` or wait for first prompt to confirm availability (verified against real KataGo in T-C04).
- `send` collects response lines via reader thread + `queue.Queue.get(timeout=timeout_s)` until blank line, avoiding `readline` blocking that defeats timeout; serialized per client (`threading.Lock`), worker thread only.
- Success response starts with `=` returning following text; errors start with `?` raising `GtpCommandError`; timeout raises `GtpTimeoutError` (recovery terminates and rebuilds process to avoid half protocol stream).
- `close`: send `quit` (ignore failure) → close stdin → wait process exit → timeout `terminate()` → timeout `kill()`; log exceptions; idempotent.
- Log outbound/inbound commands (`DEBUG`) and errors (`WARNING`/`ERROR`); no private data logged.

### 4.2 `infrastructure/kata_engine.py`

```python
@dataclass(frozen=True, slots=True)
class EngineConfig:
    executable: Path
    model_path: Path
    config_path: Path | None = None
    startup_timeout_s: float = 10.0
    move_timeout_s: float = 30.0
    score_timeout_s: float = 30.0

@dataclass(frozen=True, slots=True)
class EngineFinalScore:
    winner: Player
    margin: float
    raw: str
```

`KataGoEngine` implements `AiEngine`:

- `start()`: if process not alive, construct `GtpClient.start(exe, args)` with `gtp -model <path>` and optional `-config <path>` (KataGo v1.19.0 verified). Already started → no-op (idempotent); after timeout/crash discard old process and restart before next request.
- `stop()`: call `gtp.close()`, repeatable.
- `sync_position(history, config)`: ensure engine consistency, send `boardsize N`, `clear_board`, `komi X`; then replay all moves from current history (`GameController` passes `session.current_move_list()`). Rule parameter `ko_rule` GTP command (`kata-set-rules` or config file) verified in T-C04 against KataGo docs. Pass replayed as `play B pass`.
- `genmove(current_player, difficulty, config)`: set difficulty limits first (GTP extensions like `kata-set-param maxVisits ...` / `maxTime`, fixed after T-C04; if version lacks both limits use verified equivalent and document); send `genmove B/W`; parse:
  - empty/`pass`/`PASS` → `EngineMove(Move(ai_color, None))`
  - `resign`/`RESIGN` → `EngineMove(..., resign=True)`
  - coordinate (e.g. `D4`, GTP columns A-H/J-T skip I, rows bottom-up 1-based) → internal `Point(row=size-row_num, col=col_index)`
  - illegal/unknown response raises `GtpError`.
- `final_score(history, config)`: sync position then send `final_score`; parse `B+7.5` / `W+0.5` etc. returning `EngineFinalScore`. Retained as engine capability/compatibility; from Phase C regular double-pass end uses local `AreaScorer`, not engine end scoring.
- All blocking methods run on worker thread, never directly callback UI. Timeout/process exit/invalid response converted to readable `GtpError` subclasses; Controller rolls back and allows retry.

> `AiEngine` Protocol uses Section 3.2 signatures; Controller and `KataGoEngine` match. `current_move_list()` provided by `GameSession` (returns historical `Move` sequence including Pass, excluding resign).

### 4.3 `infrastructure/persistence.py` and `sgf.py`

```python
class PersistenceError(Exception): ...

@dataclass(frozen=True, slots=True)
class AppConfig:
    engine: EngineConfig
    difficulty: str = "normal"
    board_size: int = 9
    komi: float = 7.5
    theme: str = "classic"          # reserved theme

class ConfigStore:
    def __init__(self, config_path: Path) -> None: ...
    def load(self) -> AppConfig: ...   # missing/corrupt returns defaults without crash; first run creates by path
    def save(self, config: AppConfig) -> None: ...

class GameRepositoryImpl:  # implements GameRepository
    def save(self, path: Path, snapshot: GameSnapshot) -> None: ...
    def load(self, path: Path) -> GameSnapshot: ...
    def export_sgf(self, path: Path, snapshot: GameSnapshot) -> None: ...
    def import_sgf(self, path: Path) -> GameSnapshot: ...
```

> **Phase B/C implementation note**: to satisfy Section 5 "`presentation/*` must not import `infrastructure/*`", `EngineConfig`, `AppConfig`, `default_app_config()`, `default_app_data_dir()`, and `AppConfigStore` Protocol are defined in `application/config.py`; `infrastructure/kata_engine.py` and `infrastructure/persistence.py` import and re-export them for compatibility; `ConfigStore` implements `AppConfigStore`. Field names follow code (`EngineConfig.executable` / `move_timeout_s` / `score_timeout_s`).

JSON config (`%APPDATA%/KeyboardGo/config.json`):

```json
{
  "engine": {
    "executable": "C:/.../katago.exe",
    "model_path": "C:/.../model.bin.gz",
    "config_path": null,
    "startup_timeout_s": 10.0,
    "move_timeout_s": 30.0,
    "score_timeout_s": 30.0
  },
  "difficulty": "normal",
  "board_size": 9,
  "komi": 7.5,
  "theme": "classic"
}
```

Game save (user path, default suffix `.kgsave.json`):

```json
{
  "schema_version": 1,
  "config": {
    "board_size": 9,
    "komi": 7.5,
    "difficulty": "normal",
    "human_color": "black",
    "ko_rule": "superko"
  },
  "moves": [
    {"actor": "human", "color": "black", "point": [3, 3]},
    {"actor": "ai", "color": "white", "point": null}
  ],
  "resign_loser": null,
  "dead_stones": [],
  "result": null
}
```

Phase C extends `schema_version: 1` compatibly with `dead_stones` (point array) and `result` (`winner`/`margin`/`reason`/`black_score`/`white_score`, `null` if unfinished); old saves missing fields read as empty dead stones/no result.

- `save` writes temp file in same directory then `os.replace` atomic replacement; ensure parent dir; failure raises `PersistenceError` and cleans temp file.
- `load` validates JSON object, `schema_version`, field types, coordinate bounds, actor/color consistency; replay legality validation handled by `GameSession.from_snapshot`, failures converted to readable `PersistenceError`.
- Saves allowed only in `HUMAN_TURN`/`GAME_OVER` (Controller guard); snapshots exclude UI state (cursor/preview/dialog).
- **SGF (Phase C enabled)**: `sgf.py` implements UTF-8 FF[4] subset `GM[1]`, `FF[4]`, `SZ`, `KM`, `RU[Chinese]`, `B[xx]`/`W[xx]`, Pass `B[]`, `RE[...]`; export records move sequence, final result, board size; captures reconstructed by replaying moves; import rejects setup/handicap properties (`AB`/`AW`/`AE`) and validates properties, coordinates, board bounds; invalid format gives readable error; supports moves, final info, board size round-trip; menu "Import SGF… / Export SGF…".

### 4.4 `infrastructure/logging_setup.py`

- Log dir `%APPDATA%/KeyboardGo/logs/`, rotation by startup time/size (`RotatingFileHandler`, e.g. 5 MB × 3, plus console handler).
- Logs: startup args/version, config summary (paths non-sensitive), state transitions (Actor/Phase summary), GTP commands/responses (`DEBUG`), exception stack traces.
- Standard library `logging`, per module `logger = logging.getLogger(__name__)`.

## 5. Presentation Layer Design

### 5.1 `presentation/board_widget.py`

```python
class BoardWidget(QWidget):
    def set_board_size(self, size: int) -> None: ...
    def set_game_state(self, state: GameState) -> None: ...
    def set_cursor(self, point: Point) -> None: ...
    def set_hover_preview_visible(self, visible: bool) -> None: ...
    def set_illegal_hint(self, point: Point, reason: str) -> None: ...
    def clear_illegal_hint(self) -> None: ...
    def set_interaction_enabled(self, enabled: bool) -> None: ...
```

- Rendering only, never mutates `GameState`; `KeyboardController` handles keyboard events (widget provides focus and forwards `keyPressEvent`).
- Coordinate transform: compute board margin/cell from current widget size, roughly `cell = min(w, h) * 0.9 / (size + 1)`; star points parameterized for 9/13/19 (9 and 13 include tengen and 4 star points; 19 has 9 star points).
- Paint elements:
  - board background and wood-grain texture (`QPainter` gradients/texture, no external image resources for packaging);
  - grid lines, star points, optional coordinates;
  - stones: black/white circles with subtle gradient/outline for contrast;
  - last-move marker (dot/frame visible on both colors);
  - semi-transparent current-player preview (PR-013);
  - cursor highlight (frame/cross; always visible when board focused, PR-012/014);
  - illegal hint: red cross/blink at point + status bar text, not relying on color alone (accessibility);
  - disabled state (AI_THINKING/GAME_OVER): cursor may show but preview hidden/faded, `set_interaction_enabled(False)`.
- Size adaptation: board area always square; resize/maximize repaint in real time; no hard-coded pixel coordinates.
- Theme (NFR-032): colors extracted into `Theme` config object (complete edition extensible); MVP classic palette.

### 5.2 `presentation/keyboard_controller.py`

```python
class InputContext(Enum):
    BOARD = "board"
    DIALOG = "dialog"
    MENU = "menu"

class BoardAction(Enum):
    UP = "up"
    DOWN = "down"
    LEFT = "left"
    RIGHT = "right"
    CONFIRM = "confirm"
    CANCEL = "cancel"
    MENU = "menu"
    PASS = "pass"
    RESIGN = "resign"
    NEW_GAME = "new_game"
    SAVE = "save"
    OPEN = "open"
    SWITCH_FOCUS = "switch_focus"
    UNDO = "undo"

KEY_MAP: dict[tuple[int, int], BoardAction]  # (Qt.Key, modifier mask) -> action
```

- Maps board-context keys to actions and controls auto-repeat timing; never directly changes game state; emits signals (`action_requested(BoardAction)`) or callbacks to `MainWindow`.
- Mapping follows PR-011: arrows move; Enter confirms; Esc cancels/returns; Space opens game menu; P Pass; R resign; Ctrl+N new game; Ctrl+S save; Ctrl+O open; Tab switches focus; new **Ctrl+Z undo** (Q-01).
- **Auto-repeat (PR-014)**: filter Qt auto-repeat events; arrow press moves one cell immediately and starts single-shot timer (e.g. 300 ms then continuous timer every 80 ms); key release, focus loss, window deactivation, context switch stop and reset immediately. Injectable clock/timer policy for tests.
- **Context filtering**: in-game hotkeys only when `InputContext.BOARD` and no text input/menu/modal dialog open; dialogs handle own keys (Tab navigation, arrow options, Enter default button, Esc cancel) so moves/resign/pass never trigger accidentally.
- Optionally `handle_key_event(event) -> bool` pure function for GUI tests via `QTest.keyClick`.

### 5.3 `presentation/main_window.py`

- Assembly: `QMainWindow` with central `BoardWidget`, status bar (current player/captures/difficulty/engine state/message), menu bar (Game/Settings/Help, shortcut labels, keyboard operable), dialog dispatch.
- Implements `GameListener`: updates BoardWidget/status bar/control enabled state on state/phase changes; `on_game_over` opens result dialog (scoring/loading/failed states); `on_status_message` updates transient status or dialog error.
- Keyboard action handling (via `KeyboardController`):
  - arrows → update cursor (clamped) → update preview;
  - Enter → `controller.submit_human_move(cursor)`; illegal shows status reason and board hint; illegal hint clears on next move;
  - Ctrl+Z → `controller.undo()`; P → `controller.submit_human_pass()`; R → `controller.submit_human_resign()`; Space → toggle game menu overlay; Esc → close overlay/back; Ctrl+N/S/O → file dialogs then Controller.
  - Moves/Pass/resign/undo only when `HUMAN_TURN` and board focused; during `AI_THINKING` menu/exit available, move actions ignored with optional "AI thinking" status.
- Focus policy: focus board on startup; restore board focus after dialog close (PR-016); Tab cycles widgets and returns to board.
- Close event: call Controller `shutdown`/engine stop (coordinated by main) to guarantee process exit (NFR-021); unsaved game shows confirm (Q-09).

### 5.4 `presentation/dialogs.py`

- `NewGameDialog`: board size (9/13/19), difficulty (three levels), komi display/option, color (MVP fixed human black, control disabled with explanation). Tab traversal, arrows/space selection, Enter confirm, Esc cancel.
- `SettingsDialog`: KataGo executable/model/config paths (read-only display + Browse button), theme, default difficulty/board size; all inputs keyboard-editable; saving via `ConfigStore` coordinated by main/Controller.
- `ConfirmDialog`: unsaved confirmation on back/close/new/open; default focus on Cancel or safe option, explicit Enter/Esc mapping.
- `GameOverDialog`: shows winner and margin/source; while scoring shows "computing final score…" and retry button on failure; Enter/Esc close; afterwards new/open/exit allowed but no moves.
- File selection: `QFileDialog` non-native (`DontUseNativeDialog`, Q-12), filters `*.kgsave.json`, `*.sgf`, keyboard path input and Enter; SGF import/export available; endgame dead-stone adjustment via `DeadStoneDialog`.
- All dialogs `setModal(True)` and record open state for KeyboardController context determination.

### 5.5 `main.py` (Composition Root and Lifecycle)

1. Parse/initialize `%APPDATA%/KeyboardGo/` dirs and logging; load `AppConfig` (create defaults if missing).
2. Create `QApplication`; create `KataGoEngine`, `GtpClient`, `ThreadPoolExecutor/TaskRunner`, `QtDispatcher`, `GameRepositoryImpl`, `ConfigStore`.
3. Create `GameSession(GameConfig(...))` and `GameController(...)`; create `MainWindow` and bind listener; show main window (IDLE shows prompt or auto-new game as UI decides; Enter/menu starts).
4. Exit cleanup: `window.closeEvent` → `controller.shutdown()` → `engine.stop()` (bounded timeout, no infinite block) → close thread pool → exit; guarantee KataGo child reclaimed.

**Qt thread dispatch**:

```python
class QtDispatcher(QObject):
    _callback = Signal(object)
    def __init__(self) -> None:
        super().__init__()
        self._callback.connect(self._run)  # AutoConnection -> QueuedConnection across threads
    def post(self, callback: Callable[[], None]) -> None:
        self._callback.emit(callback)
    @Slot(object)
    def _run(self, callback: Callable[[], None]) -> None:
        callback()
```

`TaskRunner` uses `concurrent.futures.ThreadPoolExecutor(max_workers=1, thread_name_prefix="kata")` (single worker serializes engine commands); callbacks only dispatched via `dispatcher.post`. Tests inject synchronous `ImmediateTaskRunner` and direct `Dispatcher` for determinism.

## 6. Core Flow Sequences

### 6.1 Human Move and AI Reply

```text
KeyboardController   MainWindow        GameController        GameSession        TaskRunner/Worker    KataGoEngine
       | key Enter       |                   |                    |                    |                 |
       |---------------->| submit_human_move |                    |                    |                 |
       |                 |------------------>| phase=VALIDATING   |                    |                 |
       |                 |                   | check_human_move   |                    |                 |
       |                 |                   |------------------->|                    |                 |
       |                 |                   |<-- LegalityResult  |                    |                 |
       |                 |                   | (illegal: phase=HUMAN_TURN, message)   |                 |
       |                 |                   | apply_human_move   |                    |                 |
       |                 |                   |------------------->| phase=AI_THINKING  |                 |
       |                 |                   | submit(gen=1)      |                    |                 |
       |                 |                   |---------------------------------------->| sync_position   |
       |                 |                   |                    |                    |---------------->|
       |                 |                   |                    |                    | genmove         |
       |                 |                   |                    |                    |---------------->|
       |                 |                   |                    |                    |<-- EngineMove   |
       |                 |                   | post(callback)     |                    |                 |
       |                 |<-- on_state_changed/phase (queued main thread)               |                 |
       |                 |                   | check gen==1 & phase==AI_THINKING       |                 |
       |                 |                   | apply_ai_move      |                    |                 |
       |                 |                   |------------------->| phase=HUMAN_TURN   |                 |
       |                 |<-- on_state_changed(phase=HUMAN_TURN)  |                    |                 |
```

### 6.2 AI Timeout Rollback

`genmove` timeout raises `GtpTimeoutError` → worker `on_error` → `dispatcher.post` → main thread checks generation/phase → `session.rollback_pending_human_move()` (restore before human move) → `phase=HUMAN_TURN` → notify UI and show error; GtpClient enters needs-rebuild state (`KataGoEngine` restarts process and resyncs before next request).

### 6.3 Scoring Endgame

Consecutive passes (human Pass after AI Pass or AI Pass after human Pass) → `GameSession` sets `status=FINISHED`, `phase=GAME_OVER`, `result=None` → Controller on main thread calls `AreaScorer.suggest_dead_stones` and `AreaScorer.score` for local scoring → `session.finish_with_score` fills `result` and `on_game_over(result, False)`; exception keeps failed state and allows `retry_final_score()`; user can call `rescore_with_dead_stones` through dead-stone dialog.

## 7. Data and State Storage

| Data | Location | Lifecycle | Notes |
| --- | --- | --- | --- |
| Game state/history | `GameSession` memory | Single run/save restore | Single source; no globals |
| App config | `%APPDATA%/KeyboardGo/config.json` | Persistent | `ConfigStore` atomic write |
| Game save | User path `.kgsave.json` | Persistent | JSON + `schema_version` |
| SGF | User path `.sgf` | Persistent | FF[4] subset, import/export |
| Logs | `%APPDATA%/KeyboardGo/logs/` | Rotating | File + console |
| KataGo process | Subprocess | App runtime | Must clean up on exit |

## 8. Exception Handling and Boundaries

| Scenario | Behavior |
| --- | --- |
| Illegal move | State unchanged; board hint + status bar reason; no AI request |
| Engine unconfigured/start failure | Status/error dialog with explanation (keyboard dismissible); allow settings change or exit; no crash |
| AI timeout/protocol error/process exit | Roll back current human move, `HUMAN_TURN`; log; rebuild engine process and resync history before next request |
| AI invalid coordinate/format | Treat as engine error, rollback flow |
| Final scoring failure | Stay `GAME_OVER` + failed result state; local retry/adjust dead stones/new/open/exit available |
| Load format error/unsupported version | `PersistenceError` → keyboard-accessible error; current game unchanged |
| Save write failure (permissions/disk) | Show error; original file preserved (temp file cleanup) |
| Corrupt config | Fall back to defaults with warning log; do not overwrite original until user saves |
| Window focus loss/context switch | Auto-repeat stops; in-game hotkeys inactive while dialog open |
| AI in flight on close | Invalidate callbacks; stop engine (terminate after bounded timeout); no need to wait for AI result |

## 9. Architecture Test Points and Alternatives

### 9.1 Testable Interfaces

- Domain no injection; construct `GameState`/`Board` directly.
- Application injects `FakeAiEngine` (configurable move/Pass/resign/blocking/timeout/record calls), `ImmediateTaskRunner`/manual-trigger `TaskRunner`, `RecordingDispatcher`, `InMemoryRepository`, `RecordingListener`.
- Presentation: `pytest-qt` offscreen `MainWindow` (`FakeAiEngine` + temp config), `QTest.keyClick` / `qtbot.keyPress` for actions/focus.
- GUI thread safety via `QSignalSpy`/event loop `qtbot.waitUntil`.

### 9.2 Alternatives and Rejection Reasons

| Decision point | Chosen | Alternative | Rationale |
| --- | --- | --- | --- |
| Board/state representation | immutable dataclass + new instance | mutable in-place board | Safer for undo/async consistency/tests; performance ample for 19×19 |
| Ko history | canonical byte-set | Zobrist 64-bit hash | Exact, no collision; 19×19 only 361 bytes per move |
| AI call location | single worker thread + queued callbacks | synchronous main-thread call | Avoids GUI freeze (NFR-010/011) |
| State sync | `clear_board` + replay full moves before each request | incremental play/undo | Always consistent after new/load/undo/rollback, simpler code; move count ≤~400, overhead below AI thinking time |
| Dialog/file selection | Qt non-native dialogs | native system dialogs | Keyboard path testable and more deterministic |
| Rules engine | own pure Python | embed KataGo rule judgment | Meets TC-012, offline tests, independent JSON rule cases |
| Local scoring | Chinese area scoring + conservative dead-stone suggestions + user adjustment | fully depend on engine final_score or full auto life/death | Endgame independent of engine, offline reproducible; complex life/death confirmed by user; auto suggestions only small enclosed areas surrounded by opponent to avoid misjudgment |

## 10. Phase A Review Conclusion

T-A07 human review on 2026-12-17 confirmed no objections; design frozen. Confirmed scope:
- `docs/REQUIREMENTS.md` Section 7.2 Q-01 ~ Q-12;
- added modules `infrastructure/sgf.py`, `infrastructure/logging_setup.py`;
- final `AiEngine` Protocol signatures (Sections 3.2 / 4.2);
- layered architecture, data structures, key flows, and test design.
