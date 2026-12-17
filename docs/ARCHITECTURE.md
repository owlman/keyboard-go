# Keyboard Go 架构设计（ARCHITECTURE）

| 项目 | 内容 |
| --- | --- |
| 文档版本 | v1.0（阶段 A / T-A02 ~ T-A04） |
| 依据 | `../SPEC.md` v1.1、`docs/REQUIREMENTS.md` |
| 状态 | 已通过 T-A07 人类评审（2026-12-17，确认无意见，设计冻结） |

## 1. 架构目标与原则

1. **分层清晰**：Domain 承载围棋规则与状态；Application 编排对局流程、状态机与异步 AI 任务；Infrastructure 封装 KataGo/GTP、持久化、配置与日志；Presentation 只负责 Qt 窗口、键盘输入与绘制。
2. **依赖单向**：`Presentation → Application → Domain`；`Infrastructure → Domain` 且实现 Application 定义的接口；Domain 不依赖其他层与第三方库；`main.py` 作为唯一组合根。
3. **GUI 不阻塞**：所有可能阻塞的 GTP 命令都在后台工作线程执行，结果经受控调度回 GUI 主线程；UI 不直接调用 `GtpClient` 或 `KataGoEngine`。
4. **规则独立于引擎**：所有落子合法性、提子、劫争、悔棋与终局数目由纯 Python Domain 判定；KataGo 只提供 AI 选点。
5. **可测试**：Domain 无 GUI/无引擎/无文件系统依赖；Application 通过 Protocol 注入引擎、任务执行器、调度器；Presentation 可通过假引擎与 Qt 离屏模式测试。
6. **状态单一来源**：对局状态只由 `GameSession` 持有，UI 仅持副本用于渲染；禁止在 widget、菜单或模块级全局变量中保存对局状态。

### 1.1 分层与模块职责

| 层 | 模块 | 职责 |
| --- | --- | --- |
| Domain | `domain/board.py` | 不可变棋盘、坐标、邻居查询、棋盘序列化 |
| Domain | `domain/rules.py` | 气/串/提子、合法性、基础劫/位置超级劫、落子与 Pass 状态转移、认输 |
| Domain | `domain/game_state.py` | 对局状态值对象、规则配置、玩家/走子/结果/终局状态 |
| Domain | `domain/scoring.py` | 终局结果模型；中国规则本地面积计分（含死子建议与手动标记） |
| Application | `application/game_session.py` | 纯同步对局会话状态机、悔棋历史、快照导出/恢复 |
| Application | `application/game_controller.py` | 对局命令入口、AI 异步编排、请求代次防护、监听器通知、保存/加载流程 |
| Infrastructure | `infrastructure/gtp_client.py` | GTP 子进程启动、命令发送、响应/超时/错误解析、进程清理 |
| Infrastructure | `infrastructure/kata_engine.py` | KataGo 适配、`AiEngine` 实现、难度参数、局势同步、终局计分 |
| Infrastructure | `infrastructure/persistence.py` | JSON 配置读写、JSON 对局存档原子读写与校验；对局/SGF 仓储门面 |
| Infrastructure | `infrastructure/sgf.py` | SGF FF[4] 解析/生成（落子、提子、终局信息与棋盘尺寸） |
| Infrastructure | `infrastructure/logging_setup.py` | 日志目录创建、文件/控制台日志配置（补充模块） |
| Presentation | `presentation/board_widget.py` | 棋盘绘制、预览层、光标与非法提示、尺寸自适应 |
| Presentation | `presentation/keyboard_controller.py` | 键盘事件到动作的映射、自动重复计时、作用域过滤 |
| Presentation | `presentation/main_window.py` | 主窗口组装、状态栏、菜单、对话框调度、监听器实现 |
| Presentation | `presentation/dialogs.py` | 新对局/设置/难度/确认/结果/文件选择等键盘可达对话框 |
| Composition | `main.py` | 初始化日志、配置、引擎、控制器、窗口与退出清理 |

> 说明：TC-002 列出的基础目录不包含 `sgf.py`、`logging_setup.py`。为避免 `persistence.py` 过度膨胀，建议补充这两个文件；作为阶段 A 评审项（随 Q 清单一并确认）。

### 1.2 依赖方向图

```text
+--------------------------------------------------------------+
|                            main.py                           |
|              (composition root / 生命周期 / 退出清理)          |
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
|               （仅依赖 Python 标准库）                         |
+--------------------------------------------------------------+
```

禁止的依赖：

- `domain/*` 不得 import `PySide6`、`application`、`infrastructure`、`presentation`。
- `application/*` 不得 import `PySide6`、`infrastructure.*`、`presentation.*`；仅通过 Protocol 依赖外部能力。
- `infrastructure/*` 不得 import `PySide6`、`presentation.*`。
- `presentation/*` 不得直接 import `infrastructure.gtp_client` / `kata_engine` / `persistence`（对话框拿路径、控制器拿 Protocol；SGF/存档数据类型定义在 Application 或 Domain）。
- 任何模块不得用全局变量保存当前对局、引擎或窗口状态。

## 2. Domain 层设计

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
    row: int  # 0-based, 自上而下
    col: int  # 0-based, 自左向右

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
    def get(self, point: Point) -> Player | None: ...  # 越界抛 ValueError
    def place(self, point: Point, player: Player) -> "Board": ...  # 不可变更新
    def remove(self, points: frozenset[Point]) -> "Board": ...
    def neighbors(self, point: Point) -> Iterator[Point]: ...
    def canonical_bytes(self) -> bytes: ...  # 供超级劫精确比较
```

要点：

- 棋盘不可变，每次落子/提子返回新实例；规则不会原地修改输入。
- `canonical_bytes()` 每个交叉点一字节（0 空 / 1 黑 / 2 白），用于 `position_history` 集合的精确成员判断；不使用 64 位哈希独立判定。
- 坐标 `(0, 0)` 为左上角，`(N-1, N-1)` 为右下角，与 PR-012 一致。

### 2.2 `domain/game_state.py`

```python
class KoRule(Enum):
    SIMPLE = "simple"                  # 仅禁止立即还原上一局面
    POSITIONAL_SUPERKO = "superko"     # 禁止重复任何历史局面

class GameStatus(Enum):
    ACTIVE = "active"
    FINISHED = "finished"

@dataclass(frozen=True, slots=True)
class RuleSet:
    ko_rule: KoRule = KoRule.POSITIONAL_SUPERKO
    komi: float = 7.5                  # 黑贴 7.5 目

@dataclass(frozen=True, slots=True)
class Move:
    player: Player
    point: Point | None                # None 表示 Pass

@dataclass(frozen=True, slots=True)
class GameResult:
    winner: Player
    margin: float                      # 目数差/子数差（认输时可为 0.0）
    reason: str                        # "score" | "resign" | "engine_final_score"
    black_score: float | None = None
    white_score: float | None = None

@dataclass(frozen=True, slots=True)
class GameState:
    board: Board
    current_player: Player
    captures: tuple[int, int]          # (黑方提子数, 白方提子数)，即 (black_captured, white_captured)
    last_move: Move | None
    consecutive_passes: int
    move_number: int
    position_history: frozenset[bytes] # 含初始空棋盘与每次落子后的棋盘
    rules: RuleSet
    status: GameStatus = GameStatus.ACTIVE
    result: GameResult | None = None

    @property
    def is_finished(self) -> bool: ...
```

约定：

- `captures[0]` 表示黑方提掉的白子总数，`captures[1]` 表示白方提掉的黑子总数。
- `position_history` 初始已包含空棋盘，每次落子更新棋盘后加入 `board.canonical_bytes()`；Pass 不改棋盘、不新增局面。
- `current_player` 始终表示下一手方；终局后保留最后局面上的下一手方语义，但 `status=FINISHED` 阻断继续落子。
- 规则配置随对局保存在 `GameState.rules` 中，悔棋/读档/存档以该配置为准。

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

`apply_move` 算法流程：

1. 校验 `state.status == ACTIVE`（否则 `GAME_OVER`）。
2. 校验 `move.player == state.current_player`（否则 `WRONG_TURN`；UI 固定传当前方，但领域测试可验证）。
3. 校验坐标在棋盘范围内，否则 `OUT_OF_BOUNDS`。
4. 校验落点为空，否则 `OCCUPIED`。
5. 预演落子：在副本上放置棋子，计算相邻敌串气数；气为 0 的敌串全部移除并计入己方提子数。
6. 计算己方落子所在串气数；若为 0 则 `SUICIDE`（含提子后仍无气、以及填自身最后一眼的情况）。
7. 用预演后的棋盘判断劫争：
   - `SIMPLE`：若预演棋盘与「上一手之前的棋盘」相同，则 `KO`。注意 Pass 后上一手不构成还原条件，实现上以 `last_move is not None and last_move.point is not None` 且比较 `history[-2]` 等价局面；由于超级劫集合已含全部历史，在简单劫下仅比较上一手局面即可。
   - `POSITIONAL_SUPERKO`：若预演棋盘已在 `position_history` 中，则 `SUPERKO`（简单劫场景同样返回 `SUPERKO` 或按原因映射为 `KO`，测试按统一枚举断言）。
8. 构造新 `GameState`：`board=预演棋盘`、`captures` 更新、`last_move=move`、`consecutive_passes=0`、`move_number+1`、`position_history | {新棋盘字节}`、`current_player` 切换。

`apply_pass`：校验进行中与当前方，使 `consecutive_passes+1`、`move_number+1`、`last_move=Move(player, None)`；若 `consecutive_passes >= 2` 则 `status=FINISHED`；切换当前方。连续 Pass 终局不在此处计算目数，由 Application 发起计分流程。

`resign`：仅进行中可调用；设置 `status=FINISHED`，`result = GameResult(winner=player.opponent, margin=0.0, reason="resign")`。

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
    """中国规则数子法：统计活子 + 单方围空，白方加贴目。"""
    @staticmethod
    def score(state: GameState, dead_stones: frozenset[Point] = frozenset()) -> ScoreSummary: ...
    @staticmethod
    def suggest_dead_stones(state: GameState) -> frozenset[Point]: ...
```

- **阶段 C 实现（本地计分已启用）**：移除双方确认的死子后，对空区泛洪；边界只含单方棋子的空点计入该方地，双方相邻的中性区域不计入；统计 `活子 + 地`，白方加贴目，`source="local"`。连续 Pass 后由 Controller 调用 `AreaScorer.score`，映射为 `GameResult(reason="score")`。
- **自动死子建议**：`suggest_dead_stones` 采用保守启发式，只建议「气所在空区不触棋盘边缘、被对手完全围住且范围较小」的死子；开放棋块、双活/复杂死活不会被自动判死，用户可在终局死子调整对话框手动勾选/取消勾选并重新计分。
- 结果展示统一到 UI：胜方、目数差与计分来源提示；本地计分显示黑/白各自数目。

## 3. Application 层设计

### 3.1 `application/game_session.py`

`GameSession` 是同步、纯内存的对局状态机，不接触线程、引擎或文件。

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
    Difficulty("easy", "简单", 50, 0.5),
    Difficulty("normal", "普通", 200, 1.5),
    Difficulty("hard", "困难", 800, 3.0),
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

`GameSession` 接口：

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
    def current_move_list(self) -> tuple[Move, ...]: ...  # 含 Pass、不含认输，按时间顺序

    def start_new_game(self) -> GameState: ...          # IDLE/GAME_OVER -> HUMAN_TURN，初始空棋盘
    def check_human_move(self, point: Point) -> LegalityResult: ...
    def apply_human_move(self, point: Point) -> GameState: ...   # 仅 HUMAN_TURN；合法则进入 AI_THINKING
    def apply_human_pass(self) -> GameState: ...                 # 连续两 Pass 则进入 GAME_OVER，否则 AI_THINKING
    def apply_human_resign(self) -> GameState: ...               # HUMAN_TURN -> GAME_OVER
    def apply_ai_move(self, move: Move) -> GameState: ...        # 仅 AI_THINKING；AI 落子/Pass/resign
    def rollback_pending_human_move(self) -> GameState: ...      # AI 失败：恢复到人类落子前，回 HUMAN_TURN
    def finish_with_score(self, score: ScoreSummary) -> GameState: ...
    def undo(self) -> GameState: ...                             # 仅 HUMAN_TURN 且 can_undo
    def to_snapshot(self) -> GameSnapshot: ...
    @classmethod
    def from_snapshot(cls, snapshot: GameSnapshot, *, difficulty: Difficulty | None = None) -> "GameSession": ...
```

状态与历史细节：

- `GameSession` 内部维护 `_states: list[GameState]` 与 `_records: list[MoveRecord]`，索引 0 为初始状态；每成功提交一步（人类或 AI、Pass 或 resign 视情况）推进。
- 悔棋 `undo()` 在 `HUMAN_TURN` 下要求最近两条记录为 `[..., HUMAN, AI]`：弹出 AI 记录及其状态、再弹出 HUMAN 记录及其状态，回到人类落子前的状态；若历史不足返回自身/抛 `UndoUnavailableError`（由 Controller 先行用 `can_undo` 判断）。
- AI 落子后如构成连续 Pass 终局，则 `apply_ai_move` 直接进入 `GAME_OVER`；人类 Pass 且此前 AI Pass 时 `apply_human_pass` 直接 `GAME_OVER`。进入 `GAME_OVER` 的最初状态 `result=None`，由 Controller 立即执行本地计分并 `finish_with_score` 填充结果（`dead_stones` 含保守自动建议）；认输则 `result` 立即可用。
- `apply_ai_move` 收到 `Move(player=ai_color, point=Point|None)`；`resign` 由 Controller 解释为 `resign(state, ai_color)` 并进入 `GAME_OVER`。
- `VALIDATING` 为瞬态：Controller 在同一次调用内完成 `check_human_move`，合法时立即转入 `AI_THINKING`，非法时回到 `HUMAN_TURN`；会话层面可提供 `begin_validation()/finish_validation()` 或让 Controller 经统一 `_transition` 方法管理，避免 UI 观察到卡死在 VALIDATING。设计上把 `VALIDATING` 记为瞬时显示态，`GameSession` 不长时间停留在该状态。
- 从快照恢复：校验 `schema_version`、重放 `moves` 重建状态栈；重放时根据 `actor` 决定对应玩家（`HUMAN -> human_color`、`AI -> ai_color`），校验颜色与配置一致；无效快照抛 `PersistenceError`/`ValueError` 由 Controller 转为 UI 错误提示。若存在 `resign_loser`，重放到末尾后设置认输终局。
- 新对局配置变更（棋盘尺寸/贴目/劫规则）只允许在 `IDLE` 或 `GAME_OVER` 或经确认放弃当前对局时生效；不允许 mid-game 改规则。

### 3.2 `application/game_controller.py`（应用服务与状态机编排）

Application 定义外部能力 Protocol：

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
    def post(self, callback: Callable[[], None]) -> None: ...  # 保证在 GUI 主线程执行

@dataclass(frozen=True, slots=True)
class EngineMove:
    move: Move              # Move(player=AI, point=None) 表示 Pass
    resign: bool = False    # 为 True 时忽略 move，表示 AI 认输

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

`GameController` 接口与职责：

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

    # 状态机命令（供 UI 调用，均在主线程执行）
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

> 光标与预览状态属于 Presentation，不进入 Controller。`new_game`/`open_game`/`import_sgf` 成功时 Controller 持有新的当前 `GameSession` 实例（配置随新对局生效），`session` 属性返回该实例。

关键流程：

1. **人类落子**（`submit_human_move`）：
   - 若 `phase != HUMAN_TURN` 返回 False（AI 思考/终局/空局过滤）。
   - 置 `VALIDATING` 并通知 UI（瞬时）。
   - 调 `session.check_human_move(point)`：非法则回 `HUMAN_TURN`，通知 `on_state_changed`/`on_status_message(错误原因，warn)`，不提交 AI。
   - 合法：`session.apply_human_move(point)` → 记录 `pending_human_move`（回滚用）、`phase=AI_THINKING`，通知状态/阶段，调用 `_request_ai_move()`。
2. **人类 Pass**（`submit_human_pass`）：仅 `HUMAN_TURN`；`apply_human_pass()` 后若 `phase==GAME_OVER`（连续 Pass）→ `_finalize_local_score()`（本地数目并生成死子建议）；否则进入 `AI_THINKING` 并请求 AI。
3. **人类认输**（`submit_human_resign`）：仅 `HUMAN_TURN`；`apply_human_resign()` → `GAME_OVER`，结果立即可用，通知 `on_game_over(result, False)`。
4. **AI 请求**（`_request_ai_move`）：
   - `generation += 1`；捕获 `gen = generation`、当前 `session` 身份、`state` 与 `config/difficulty`。
   - `task_runner.submit(task, on_success, on_error)`；`task` 在后台执行 `engine.sync_position(...)` + `engine.genmove(...)`（引擎生命周期在 `start` 内保证已启动）。
   - 回调统一经 `dispatcher.post` 回到主线程：若 `gen != generation` 或 phase 非 `AI_THINKING`，丢弃过期结果。
   - 成功：
     - `resign=True` → `session.apply_ai_resign()`，`phase=GAME_OVER`，通知结果。
     - 否则 `session.apply_ai_move(engine_move.move)`；若导致 `GAME_OVER`（AI Pass 成全连续 Pass）→ `_finalize_local_score()`；否则 `phase=HUMAN_TURN`，清空 `pending_human_move`，通知状态/阶段。
   - 失败/超时：若仍为当前代次且 `AI_THINKING`，`session.rollback_pending_human_move()` 恢复至人类落子前，`phase=HUMAN_TURN`，状态栏错误提示「AI 思考失败，已撤回刚才的落子，请重试」（Q-03）。
5. **本地计分**（`_finalize_local_score` / `retry_final_score` / `rescore_with_dead_stones`）：连续 Pass 后由 `AreaScorer.suggest_dead_stones` 生成保守死子建议，调用 `AreaScorer.score` 经 `session.finish_with_score(...)` 或 `replace_score(...)` 填充结果并通知；计分异常时保持 `GAME_OVER`、标记失败并允许 `retry_final_score()`；用户调整死子后立即重算。认输/导入 SGF 带结果时也走对应终局填充。
6. **悔棋**（`undo`）：仅 `HUMAN_TURN` 且 `session.can_undo`；`generation += 1` 使任何残留回调过期；`session.undo()`，通知状态；不向引擎发送立即命令（下一次 `sync_position` 以完整历史重同步）。
7. **新建/打开/导入/导出 SGF**：若存在进行中未终局的对局或 AI 在途，先 `generation += 1` 作废旧请求；`session` 重置/从快照恢复；导入支持落子、提子、终局结果与棋盘尺寸，并保留快照中的 `dead_stones/result`；`save_game`/`export_sgf` 仅允许稳定阶段（`HUMAN_TURN` 或 `GAME_OVER`），AI 思考中返回 False 并提示。悔棋仅在人机成组历史（`HUMAN+AI`）且 `HUMAN_TURN` 可用；终局态返回不可用。
8. **shutdown**：`generation += 1` 拒绝新任务；取消/忽略在途回调；通知引擎 `stop()`（由 main 层做最终 `close`）；不在 UI 线程执行阻塞的引擎等待（需要时以有限超时后台处理）。

**请求代次规则**：`generation` 为 int，每次新请求、新建、打开、悔棋、退出、显式取消均自增；回调闭包只捕获当次 `generation`。这同时覆盖「AI 返回时人类已新建对局」「AI 超时后重试」「悔棋后旧结果到达」等竞态。

**难度与配置解析**：`Difficulty` 由 `DEFAULT_DIFFICULTIES` 按 name 查找；配置文件中未知难度回退 `normal` 并记录警告日志。`human_color` MVP 固定 BLACK，配置加载若为 WHITE 按白方实现预留但默认隐藏选项（见 Q-06）。

## 4. Infrastructure 层设计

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

- 使用 `subprocess.Popen`（stdin/stdout 文本管道，UTF-8，stderr 独立线程收集写入日志）；启动后发送 `name` 或等待首个提示确认可用（需与 KataGo 实际输出约定在 T-C04 实测验证）。
- `send` 通过读线程 + `queue.Queue.get(timeout=timeout_s)` 收集响应行直到空行，避免 `readline` 阻塞导致超时失效；对同一 client 串行化（`threading.Lock`），只允许工作线程调用。
- 成功响应以 `=` 开头返回其后的文本；错误以 `?` 开头抛 `GtpCommandError`；超时抛 `GtpTimeoutError`（后续恢复策略为终止并重建进程，避免半截协议流）。
- `close` 发送 `quit`（忽略失败）→ 关闭 stdin → 等待进程退出 → 超时 `terminate()` → 再超时 `kill()`；记录异常日志；幂等。
- 日志记录出/入站命令（`DEBUG` 级）与错误（`WARNING`/`ERROR` 级），不记录私有数据（本应用无）。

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

`KataGoEngine` 实现 `AiEngine`：

- `start()`：若进程未存活，构造 `GtpClient.start(exe, args)`；参数包含 `gtp -model <path>`、可选 `-config <path>`（KataGo v1.19.0 已实测）。已启动则无操作（幂等）；上次请求超时/崩溃后自动丢弃旧进程并在下次请求前重启。
- `stop()`：调用 `gtp.close()`，允许重复调用。
- `sync_position(history, config)`：为保证与引擎状态一致，先发送 `boardsize N`、`clear_board`、`komi X`；随后按当前对局历史（`GameController` 传入 `session.current_move_list()`）重放全部走子。规则参数 `ko_rule` 的 GTP 设置命令（如 `kata-set-rules` 或配置文件控制）在 T-C04 按 KataGo 文档验证。Pass 以 `play B pass` 重放。
- `genmove(current_player, difficulty, config)`：先按难度设置引擎限制（GTP 扩展参数，如 `kata-set-param maxVisits ...` / `maxTime` 等，T-C04 实测后固化；若版本不支持时间/访问双限则采用已验证的等效命令并在文档说明）；发送 `genmove B/W`；解析返回：
  - 空串/`pass`/`PASS` → `EngineMove(Move(ai_color, None))`（注意 `sync_position` 需要知道当前方，从 config/current state 传入，最终签名在实现时统一为 `genmove(current_player: Player, difficulty: Difficulty)`）。
  - `resign`/`RESIGN` → `EngineMove(..., resign=True)`。
  - 坐标（如 `D4`，GTP 列 A-H/J-T 跳过 I，行号自下而上 1-based）→ 转为内部 `Point(row=size-row_num, col=col_index)`。
  - 非法/未知响应抛 `GtpError`。
- `final_score(history, config)`：同步当前局面后发送 `final_score`；解析 `B+7.5` / `W+0.5` 等并返回 `EngineFinalScore`。该接口保留为引擎能力与兼容路径；阶段 C 起常规双 Pass 终局由本地 `AreaScorer` 计分，不再依赖引擎返回终局点目。
- 所有耗时方法在工作线程调用；不直接回调 UI。超时、进程退出、非法响应统一转为可读 `GtpError` 子类，由 Controller 回滚并允许重试。

> `AiEngine` Protocol 以第 3.2 节签名（即上述方法）为准，Controller 与 `KataGoEngine` 保持一致；`current_move_list()` 需在 `GameSession` 中提供（返回历史 `Move` 序列，含 Pass，不含认输）。

### 4.3 `infrastructure/persistence.py` 与 `sgf.py`

```python
class PersistenceError(Exception): ...

@dataclass(frozen=True, slots=True)
class AppConfig:
    engine: EngineConfig
    difficulty: str = "normal"
    board_size: int = 9
    komi: float = 7.5
    theme: str = "classic"          # 预留主题

class ConfigStore:
    def __init__(self, config_path: Path) -> None: ...
    def load(self) -> AppConfig: ...   # 不存在/损坏时返回默认配置，不崩溃；首次运行按路径创建
    def save(self, config: AppConfig) -> None: ...

class GameRepositoryImpl:  # 实现 GameRepository
    def save(self, path: Path, snapshot: GameSnapshot) -> None: ...
    def load(self, path: Path) -> GameSnapshot: ...
    def export_sgf(self, path: Path, snapshot: GameSnapshot) -> None: ...
    def import_sgf(self, path: Path) -> GameSnapshot: ...
```

> **阶段 B/C 实现落位说明**：为满足第 5 节「`presentation/*` 不得直接 import `infrastructure/*`」的依赖规则，`EngineConfig`、`AppConfig`、`default_app_config()`、`default_app_data_dir()` 与 `AppConfigStore` Protocol 的实际定义位于 `application/config.py`；`infrastructure/kata_engine.py` 与 `infrastructure/persistence.py` 从应用层导入并 re-export 保持兼容，`ConfigStore` 实现 `AppConfigStore`。字段名以代码为准（`EngineConfig.executable` / `move_timeout_s` / `score_timeout_s`）。

JSON 配置（`%APPDATA%/KeyboardGo/config.json`）结构说明：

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

对局存档（用户选定路径，默认后缀 `.kgsave.json`）：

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

阶段 C 起存档在兼容 `schema_version: 1` 下新增 `dead_stones`（死子坐标数组）与 `result`（`winner` / `margin` / `reason` / `black_score` / `white_score`，未终局为 `null`）；旧存档缺省字段按空死子/无结果读取。

- `save` 写同目录临时文件后 `os.replace` 原子替换；写入前确保父目录存在；失败抛 `PersistenceError` 并清理临时文件。
- `load` 校验 JSON 对象与 `schema_version`、字段类型、坐标范围、actor/color 与配置一致性；重放合法性校验交给 `GameSession.from_snapshot`，失败转为带可读原因的 `PersistenceError`。
- 保存只允许在 `HUMAN_TURN`/`GAME_OVER`（Controller 守卫）；快照中不包含光标/预览/对话框等 UI 状态。
- **SGF（阶段 C 已启用）**：`sgf.py` 实现 UTF-8 FF[4] 子集 `GM[1]`、`FF[4]`、`SZ`、`KM`、`RU[Chinese]`、`B[xx]`/`W[xx]`、Pass `B[]`、`RE[...]`；导出记录落子序列、终局结果与棋盘尺寸，提子由重放落子还原；导入会拒绝摆子/让子属性（`AB`/`AW`/`AE`）并校验属性、坐标与棋盘范围，非法格式给出可读错误；支持落子、终局信息与棋盘尺寸往返，菜单提供“导入 SGF…/导出 SGF…”。

### 4.4 `infrastructure/logging_setup.py`

- 日志目录 `%APPDATA%/KeyboardGo/logs/`，按启动时间/大小轮转（`RotatingFileHandler`，如 5 MB × 3，加一个控制台 handler）。
- 记录：启动参数版本、配置摘要（路径不涉密）、状态转换（Actor/Phase 摘要，不含敏感内容）、GTP 命令/响应（DEBUG）、异常堆栈。
- 使用标准库 `logging`，各模块 `logger = logging.getLogger(__name__)`。

## 5. Presentation 层设计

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

- 仅负责渲染，不修改 `GameState`；键盘事件由 `KeyboardController` 统一处理（Widget 仅提供焦点与 `keyPressEvent` 转发）。
- 坐标转换：根据 widget 当前尺寸计算棋盘留白与格距 `cell = min(w, h) * 0.9 / (size + 1)` 左右；9/13/19 星位坐标参数化（9、13 路含天元与 4 个星位；19 路 9 个星位）。
- 绘制元素：
  - 棋盘底色与木纹质感（`QPainter` 绘制渐变/纹理，不依赖外部图片资源保证可打包）；
  - 网格线、星位、坐标刻度可选；
  - 棋子：黑白圆形带轻微渐变/描边，保证对比；
  - 最后一手标记（小圆点/方框，黑白棋子都明显）；
  - 半透明当前方预览棋子（PR-013）；
  - 当前光标位置高亮（方框/交叉高亮，焦点在棋盘时始终可见，PR-012/014）；
  - 非法提示：落点处红色叉/闪烁 + 状态栏文字原因，同时不过度依赖颜色区分（可访问性）；
  - 禁用状态（AI_THINKING/GAME_OVER）：光标可显示但预览隐藏或变淡，`set_interaction_enabled(False)`。
- 尺寸自适应：棋盘区域始终保持正方形，窗口缩放/最大化实时重绘；不写死坐标像素。
- 主题（NFR-032）：颜色常量抽成 `Theme` 配置对象（完整版可扩展），MVP 提供经典配色。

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

- 负责棋盘上下文内键盘按键 → 动作映射与自动重复计时；不直接改对局状态，动作以信号（`action_requested(BoardAction)`）或回调交给 `MainWindow`。
- 映射遵循 PR-011：方向键移动；Enter 确认；Esc 取消/返回；Space 打开对局菜单；P Pass；R 认输；Ctrl+N 新对局；Ctrl+S 保存；Ctrl+O 打开；Tab 切换焦点；新增 **Ctrl+Z 悔棋**（Q-01）。
- **自动重复（PR-014）**：过滤 Qt 按键自动重复事件；按下方向键时立即移动一格并启动单次定时器（如 300 ms 后触发持续定时器每 80 ms 移动一格）；松键、失去焦点、窗口失活、切换上下文立即停止并清零状态。测试通过注入时钟/定时器策略可验证。
- **作用域过滤**：仅当 `InputContext.BOARD` 且并非文本输入/菜单/模态对话框打开时处理对局热键；对话框使用自身键盘处理（Tab 导航、方向键选项、Enter 默认按钮、Esc 取消），确保不误触落子。
- 可选提供 `handle_key_event(event) -> bool` 纯函数便于 GUI 测试用 `QTest.keyClick` 驱动。

### 5.3 `presentation/main_window.py`

- 组装：`QMainWindow` 包含中央 `BoardWidget`、状态栏（当前方/提子数/难度/引擎状态/提示信息）、菜单栏（对局/设置/帮助，菜单项均带快捷键并可用键盘操作）、对话框调度。
- 实现 `GameListener`：收到状态/阶段变化后更新 BoardWidget、状态栏与控件启用状态；`on_game_over` 打开结果对话框（含计分中/失败状态）；`on_status_message` 更新状态栏短暂提示或对话框错误。
- 键盘动作处理（经 `KeyboardController`）：
  - 方向键 → 更新光标（钳制范围）→ 更新预览；
  - Enter → 调 `controller.submit_human_move(cursor)`；非法时显示状态栏原因与棋盘提示；清空非法提示在下次移动后自动消失；
  - Ctrl+Z → `controller.undo()`；P → `controller.submit_human_pass()`；R → `controller.submit_human_resign()`；Space → 切换对局菜单覆盖层；Esc → 关闭覆盖层/返回；Ctrl+N/S/O → 经文件对话框后调用 Controller。
  - 仅在 `HUMAN_TURN` 且焦点在棋盘时允许落子/Pass/认输/悔棋；AI_THINKING 时保留菜单与退出，落子相关操作忽略并可在状态栏提示「AI 思考中」。
- 焦点策略：窗口启动后把焦点置于棋盘；关闭对话框后恢复棋盘焦点（PR-016）；Tab 在控件间切换，转一圈回到棋盘。
- 关闭事件：先调用 Controller `shutdown`/引擎停止（由 main 协调），确保进程退出（NFR-021）；未保存对局时弹确认框（Q-09）。

### 5.4 `presentation/dialogs.py`

- `NewGameDialog`：棋盘尺寸（9/13/19）、难度（三档）、贴目显示/可选、先后手（MVP 固定人类执黑，控制项可禁用显示说明）。Tab 遍历、方向键/空格选择、Enter 确认、Esc 取消。
- `SettingsDialog`：KataGo 可执行文件/模型/配置路径（只读显示 + 浏览按钮），主题、默认难度/棋盘尺寸；所有输入框支持键盘输入；保存经 `ConfigStore` 由 main/Controller 协调。
- `ConfirmDialog`：返回/关闭/新建/打开时的未保存确认，默认焦点在「取消」或安全项，Enter/Esc 明确映射。
- `GameOverDialog`：显示胜负与目数差/来源；计分中显示「终局结果计算中…」并提供重试按钮（失败时）；Enter/Esc 关闭，关闭后可继续新对局/打开/退出但不可落子。
- 文件选择：使用 `QFileDialog` 非原生对话框（`DontUseNativeDialog`，Q-12），过滤 `*.kgsave.json`、`*.sgf`，支持键盘路径输入与 Enter 确认；SGF 导入导出可用，终局死子调整通过 `DeadStoneDialog`。
- 所有对话框 `setModal(True)` 并记录打开状态，供 KeyboardController 判定上下文。

### 5.5 `main.py`（组合根与生命周期）

1. 解析/初始化 `%APPDATA%/KeyboardGo/` 目录与日志；加载 `AppConfig`（不存在则默认并写入）。
2. 创建 `QApplication`；创建 `KataGoEngine`、`GtpClient`、`ThreadPoolExecutor/TaskRunner`、`QtDispatcher`、`GameRepositoryImpl`、`ConfigStore`。
3. 创建 `GameSession(GameConfig(...))` 与 `GameController(...)`；创建 `MainWindow` 并绑定监听器；启动后显示主窗口（`IDLE` 状态显示开始提示或自动开新局，由 UI 决定，提供 Enter/菜单开始）。
4. 退出清理：`window.closeEvent` → `controller.shutdown()` → `engine.stop()`（带超时，不无限阻塞）→ 关闭线程池 → 退出；保证 KataGo 子进程被回收。

**Qt 线程调度**：

```python
class QtDispatcher(QObject):
    _callback = Signal(object)
    def __init__(self) -> None:
        super().__init__()
        self._callback.connect(self._run)  # 默认 AutoConnection → 跨线程为 QueuedConnection
    def post(self, callback: Callable[[], None]) -> None:
        self._callback.emit(callback)
    @Slot(object)
    def _run(self, callback: Callable[[], None]) -> None:
        callback()
```

`TaskRunner` 使用 `concurrent.futures.ThreadPoolExecutor(max_workers=1, thread_name_prefix="kata")`（单工作线程保证引擎命令串行），回调中只经 `dispatcher.post` 调度。测试注入同步 `ImmediateTaskRunner` 与直接执行 `Dispatcher` 以便确定性测试。

## 6. 核心流程时序

### 6.1 人类落子与 AI 应手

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

### 6.2 AI 超时回滚

`genmove` 超时抛 `GtpTimeoutError` → worker `on_error` → `dispatcher.post` → 主线程校验代次与 phase → `session.rollback_pending_human_move()`（恢复到人类落子前状态）→ `phase=HUMAN_TURN` → 通知 UI 并提示错误；GtpClient 进入需重建状态（`KataGoEngine` 下次请求时 `start`/重启进程并重新 `sync_position`）。

### 6.3 计分终局

连续 Pass（人类 Pass 遇 AI 上次 Pass 或 AI Pass 遇人类上次 Pass）→ `GameSession` 置 `status=FINISHED`、`phase=GAME_OVER`、`result=None` → Controller 主线程调用 `AreaScorer.suggest_dead_stones` 与 `AreaScorer.score` 完成本地数子 → `session.finish_with_score` 填充 `result` 并 `on_game_over(result, False)`；异常时保持失败状态并允许 `retry_final_score()`；用户可通过死子调整对话框调用 `rescore_with_dead_stones` 重算。

## 7. 数据与状态存储

| 数据 | 位置 | 生命周期 | 说明 |
| --- | --- | --- | --- |
| 对局状态/历史 | `GameSession` 内存 | 单次运行/存档恢复 | 唯一来源；无全局变量 |
| 应用配置 | `%APPDATA%/KeyboardGo/config.json` | 持久 | `ConfigStore` 原子写 |
| 对局存档 | 用户路径 `.kgsave.json` | 持久 | JSON + `schema_version` |
| SGF | 用户路径 `.sgf` | 持久 | FF[4] 子集，支持导入导出 |
| 日志 | `%APPDATA%/KeyboardGo/logs/` | 轮转 | 文件 + 控制台 |
| KataGo 进程 | 子进程 | 应用运行期 | 退出必须清理 |

## 8. 异常处理与边界

| 场景 | 行为 |
| --- | --- |
| 非法落子 | 状态不变；棋盘提示 + 状态栏原因文本；不请求 AI |
| 引擎未配置/启动失败 | 状态栏/错误对话框说明（键盘可关）；允许调整设置或退出；不崩溃 |
| AI 超时/协议错误/进程退出 | 回滚本轮人类落子，回 `HUMAN_TURN`；记录日志；下次请求前重建引擎进程并按历史重同步 |
| AI 返回非法坐标/格式 | 视为引擎错误走回滚流程 |
| 终局计分失败 | 保持 `GAME_OVER` + 结果失败状态；本地重试/调整死子/新局/打开/退出可用 |
| 读档格式错误/版本不支持 | `PersistenceError` → 键盘可达错误提示；当前对局保持不变 |
| 存档写入失败（权限/磁盘） | 提示错误；原文件不被破坏（临时文件清理） |
| 配置损坏 | 回退默认配置并记录警告，不覆盖原文件直到用户保存 |
| 窗口失焦/切换上下文 | 自动重复停止；对话框打开时对局热键不生效 |
| 关闭时 AI 在途 | 作废回调；停止引擎（有限超时后终止进程）；无需等待 AI 结果 |

## 9. 架构测试点与替代方案

### 9.1 可测试接口

- Domain 无注入，直接构造 `GameState`/`Board` 测试。
- Application 注入 `FakeAiEngine`（可配置返回落子/Pass/resign/阻塞/抛超时/记录调用）、`ImmediateTaskRunner`/手动触发 `TaskRunner`、`RecordingDispatcher`、`InMemoryRepository`、`RecordingListener`。
- Presentation：`pytest-qt` 离屏运行 `MainWindow`（使用 `FakeAiEngine` 与临时配置），`QTest.keyClick` / `qtbot.keyPress` 验证动作与焦点。
- GUI 线程安全通过 `QSignalSpy`/事件循环 `qtbot.waitUntil` 验证。

### 9.2 备选方案与否决理由

| 决策点 | 采用方案 | 备选 | 理由 |
| --- | --- | --- | --- |
| 棋盘/状态表示 | 不可变 dataclass + 新实例 | 原地修改可变棋盘 | 悔棋/异步一致/测试都更安全；性能对 19 路完全足够 |
| 劫争历史 | 规范化字节串集合 | Zobrist 64 位哈希 | 精确无碰撞；19 路每步仅 361 字节 |
| AI 调用位置 | 单工作线程 + 队列回调 | 主线程同步调用 | 避免 GUI 冻结（NFR-010/011） |
| 状态同步 | 每次请求前 clear_board + 重放全部走子 | 仅增量 play/undo | 新建/读档/悔棋/回滚后状态永远一致，代码更简单；走子数 ≤~400，开销小于 AI 思考时间 |
| 对话/文件选择 | Qt 非原生对话框 | 系统原生对话框 | 键盘路径可测试且确定性更好 |
| 规则引擎 | 自实现纯 Python | 嵌入 KataGo 规则判定 | 满足 TC-012、离线测试与独立 JSON 规则用例 |
| 本地计分 | 中国规则面积计分 + 保守死子建议 + 用户手动调整 | 完全依赖引擎 final_score 或纯自动死活判定 | 终局计算独立于引擎、可离线复现；复杂死活交由用户确认，自动建议只覆盖被对手围住的小型封闭区域以避免误判 |

## 10. 阶段 A 评审结论

T-A07 人类评审于 2026-12-17 确认无意见，设计冻结。确认范围包括：
- `docs/REQUIREMENTS.md` 第 7.2 节 Q-01 ~ Q-12；
- 本文件新增模块 `infrastructure/sgf.py`、`infrastructure/logging_setup.py`；
- `AiEngine` 最终 Protocol 签名（第 3.2 节 / 第 4.2 节）；
- 分层架构、数据结构、关键流程与测试设计。
