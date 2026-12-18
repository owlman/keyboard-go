# Keyboard Go 测试计划（TEST_PLAN）

| 项目 | 内容 |
| --- | --- |
| 文档版本 | v1.0（阶段 A / T-A05） |
| 依据 | `../SPEC.md` v1.1、`docs/REQUIREMENTS.md`、`docs/ARCHITECTURE.md` |
| 状态 | 已通过 T-A07 人类评审（2026-12-17，确认无意见） |

## 1. 测试目标与原则

1. **规则正确性优先**：用独立 JSON 规则用例离线验证 Domain，不依赖 GUI、不依赖 KataGo、不联网。
2. **预期值独立固化**：规则用例与预期结果预先写入 JSON 并由人工审阅；测试运行时不调用被测实现的任何函数（包括 `apply_move`、提子辅助、劫争检测）来生成期望值。
3. **确定性**：Application/GUI 测试注入 `FakeAiEngine` 与可控 `TaskRunner`/`Dispatcher`，不依赖真实 AI 思考时间与网络。
4. **分层覆盖**：Domain 单元测试为主；Application 状态机/异步竞态测试次之；Infrastructure 协议与持久化用真实子进程/临时文件验证；Presentation 用 `pytest-qt` 在离屏平台运行；真实 KataGo 为可选集成测试。
5. **零跳过原则**：默认 `pytest` 套件不因缺少 KataGo 而失败或跳过核心规则/流程测试；真实引擎测试通过 marker 显式标注。

## 2. 测试层级与工具

| 层级 | 对象 | 工具/方式 | 是否默认运行 |
| --- | --- | --- | --- |
| L1 Domain 单元测试 | `domain/board.py`、`rules.py`、`game_state.py`、`scoring.py` | `pytest`；`tests/domain/` | 是 |
| L1 JSON 规则套件 | 围棋规则数据驱动 | `pytest` + `tests/acceptance/independent/*.json` | 是 |
| L2 Application 状态机 | `GameSession` 纯状态转换 | `pytest`；`tests/application/` | 是 |
| L2 Controller 异步流程 | 代次、超时回滚、计分、悔棋、存读档流程 | `pytest` + 假引擎 + 手动任务执行器 | 是 |
| L3 Infrastructure 单元/集成 | `GtpClient`、`KataGoEngine`、`persistence`、`sgf` | `pytest` + 假 GTP 脚本/子进程 + `tmp_path` | 是（真实 KataGo 标 `@pytest.mark.real_engine` 默认跳过或仅显式运行） |
| L3 真实 KataGo 联调 | 引擎适配、难度、终局计分 | `pytest -m real_engine` + 环境变量指定引擎路径 | 显式运行 |
| L4 Presentation/GUI | 键盘映射、对话框、窗口状态、绘制 | `pytest-qt`（`QT_QPA_PLATFORM=offscreen`），假引擎 | 是 |
| 手工/专项验证 | 完整键盘走查、打包运行、视觉检查、性能 | 人工 checklist + 计时记录 | 发布前执行 |
| 静态检查 | 类型与风格 | `ruff check .`、`mypy src` | 是（阶段 B 起） |

环境：项目 `.venv`（Python 3.14.10）内安装 `pytest`、`pytest-qt`、`ruff`、`mypy`；GUI 测试设置 `QT_QPA_PLATFORM=offscreen`。真实引擎测试从环境变量 `KATAGO_EXE` / `KATAGO_MODEL` 读取，或读取用户配置。

## 3. 测试目录规划

```text
tests/
  conftest.py                 # 通用 fixture（空 state、9 路 state、假引擎等可选）
  domain/
    test_board.py
    test_rules_legality.py
    test_rules_capture.py
    test_rules_ko_superko.py
    test_rules_pass_resign.py
    test_scoring.py            # 完整版本地计分；MVP 仅结果映射
    test_rules_json_cases.py   # 加载并执行独立 JSON 用例
  application/
    test_game_session.py
    test_game_controller.py
    test_undo.py
    test_persistence_flow.py
  infrastructure/
    test_gtp_client.py         # 使用 fake gtp 子进程脚本
    test_kata_engine.py        # 坐标/响应解析、难度参数、sync_position
    test_persistence.py
    test_sgf.py                # 完整版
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

阶段 A 只规划目录，不创建实现或测试代码文件（留待阶段 B/C 创建）。独立规则用例目录按 T-004 约定固定为 `tests/acceptance/independent/`。

## 4. 独立 JSON 规则用例设计

### 4.1 目标与独立性保证

- 每个 JSON 文件是一组与实现无关的「输入局面 + 走子/操作序列 + 期望结果」。
- setup 只描述棋盘坐标与棋子/走子序列；期望项由规则书+人工推演填写并评审，不得用被测程序回填。
- 测试运行器（阶段 B 编写）只调用被测 API 获取结果并与 JSON 期望比较；不得调用被测辅助函数计算期望值。
- 测试运行器本身对未知字段/未识别期望键报错，避免静默漏测。

### 4.2 Schema（`schema_version: 1`）

```json
{
  "schema_version": 1,
  "name": "capture_basic",
  "description": "基础提子与提子计数",
  "rule_variants": ["simple_ko"],
  "cases": [
    {
      "id": "capture_single_stone",
      "description": "白子仅剩一口气，黑落子提掉并增加提子数",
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

字段定义：

| 字段 | 含义 |
| --- | --- |
| `stones` | 静态摆子（仅用于测试初始局面；可视为 setup，不产生提子计数、移动步数记录）；与 `setup_moves` 二选一或组合 |
| `setup_moves` | 合法走子序列，按规则逐步应用以生成初始局面（用于需要历史/连续动作的用例） |
| `moves` | 被测操作序列；每项 `{"player": "black"|"white", "point": [r,c] | null}`，`null` 表示 Pass；`{"action": "resign", "player": "black"}` 表示认输（扩展格式） |
| `expect.error` | 若某步预期非法：`{"at_move": 0, "legal": false, "reason": "suicide|ko|superko|occupied|out_of_bounds|game_over|wrong_turn"}`；测试断言状态未被该步改变 |
| `expect.final` | 合法序列结束后的最终状态：`board_size`、`next_player`、`stones`（或全盘哈希不可用，直接列点）、`empty_points_checked`（部分空格断言为空，避免大 JSON）、`captures`、`last_move`、`passes`（如省略按最后一次移动推导？显式包含更好）、`status`、`result`（当终局：`{"winner": "black"|"white", "reason": "resign"}` 等） |
| `rule_variants` | 用例适用规则（如 `simple_ko` / `superko`）；默认全部适用 `simple_ko` 中合法的走法 |
| `moves[i].expect` | 可选逐步断言（`legal`/`reason`/`captures`/`next_player`） |

> 简化约定：`setup_moves` 中的走子要求合法且无提子计数断言（除非 `expect.final.captures` 显式包含）；坐标 `[row, col]` 为 0-based 左上角；`stones` 内的棋子按指定颜色直接摆放。静态摆子不计入 `position_history` 的「历史局面」（历史仅含由 `setup_moves` 与 `moves` 走子产生的局面，初始 setup 局面作为位置 0 条目，实现时由测试运行器显式调用 setup 接口）。

### 4.3 用例清单（阶段 B/C 已落地的独立 JSON 用例；位置超级劫由 Domain 单测覆盖）

**`rules_basic.json`（基础规则/合法性）**

1. 空棋盘黑落子合法，切换白方，`move_number=1`。
2. 已有子位置落子非法（`occupied`），状态不变。
3. 越界坐标（负值/等于尺寸）非法（`out_of_bounds`）。
4. 自杀：黑在四个白子包围且无提子的空点落子非法（`suicide`）。
5. 自杀但能提子：黑落子使相邻敌串气尽被提，则合法（典型「打吃反提」）。
6. 非当前方走子非法（`wrong_turn`）。
7. 终局后落子非法（`game_over`）。
8. 单子气数计算；边角子气数；多子连通串共享气。
9. 贴目配置写入 `GameState.rules.komi`，默认 7.5。

**`rules_capture.json`（提子）**

1. 单子提子 + 提子数 +1 + 落点合法。
2. 多子串提子（角落/边/中腹）所有子移除，计数按被提子数累加。
3. 一手同时提两串（双打吃形态），两串都移除，计数相加。
4. 提子后己方棋子气恢复，合法。
5. 连续多手提子后双方提子数分别累计正确。
6. 提子后 `last_move` 与 `next_player` 正确。

**`rules_ko.json`（简单劫）**

1. 典型单劫：黑提劫后白立即回提非法（`ko`）。
2. 白先在别处走一手（劫材/任意一手）后，黑应一手，白再回提合法。
3. 单劫中 Pass 后对方回提？按位置超级劫/简单劫规则定义预期并固化（需评审确认简单劫下 Pass 是否解除立即回提限制；采用常规「禁止还原上一手局面」，Pass 后上一局面不再是最新，允许回提——用例固化该预期）。
4. 非法回提后棋盘、提子数、历史完全不变。

**位置超级劫（阶段 C T-C02 实际落位：`tests/unit/domain/test_board_and_rules.py`）**

1. 简单劫非法回提产生 `ko`；位置超级劫下重复历史局面产生 `superko`。
2. 长循环形成的重复历史局面在 `POSITIONAL_SUPERKO` 下被拒绝，而在 `SIMPLE` 下可能允许，断言统一枚举差异。
3. Pass 行为、历史集合更新与初始局面包含在现状测试中覆盖；未单设 `rules_superko.json`，需求由上述 Domain 单测满足。

**`rules_edge.json`（边界与流程）**

1. 9 路四角/四边气数与提子。
2. 19 路大棋盘基本落子与坐标映射（可由 Domain/GT P 联合覆盖）。
3. 终局：连续两次 Pass 后 `status=finished`；单次 Pass 后仍 active。
4. Pass 后对方落子重置连续 Pass 计数。
5. 认输：黑认输 → 白胜、`reason=resign`；终局后认输非法/无操作。
6. 悔棋（若在 Application 测试，不在 JSON Domain 用例）：撤销人机组后棋盘/提子/劫历史恢复。
7. 棋盘尺寸校验：非法尺寸拒绝（配置校验层）。

> 上述数量为最低要求；阶段 B 可按需增加用例，但每个新增用例必须保持预期独立手写。

### 4.4 阶段 B 实现说明（与上表 schema 的对应关系）

- 加载器：`tests/unit/domain/test_rules_json_cases.py`，校验顶层字段白名单（`schema_version`/`name`/`description`/`rule_variants`/`cases`）、case 字段白名单（`id`/`description`/`board_size`/`komi`/`stones`/`setup_moves`/`to_play`/`moves`/`expect`）、`expect.error` 字段（`at_move`/`legal`/`reason`）与 `moves[i].expect` 字段（`legal`/`reason`）。
- `to_play`：可选，静态摆子后的当前行棋方，缺省 `black`。
- `expect.final` 支持字段：`board_size`、`next_player`、`stones`、`empty_points_checked`、`captures`、`last_move`、`passes`、`move_number`、`status`、`result`、`komi`、`liberties`（`liberties` 为 `[{point, count}]`）。
- 已落地 4 个独立 JSON 文件（`rules_basic.json` / `rules_capture.json` / `rules_ko.json` / `rules_edge.json`，共 27 例）；阶段 C 未新增 `rules_superko.json`，位置超级劫改由 `tests/unit/domain/test_board_and_rules.py` 覆盖（见上）。
- 集成测试 `tests/integration/test_engine_flow.py` 使用模拟 GTP 传输桩验证 Controller + KataGoEngine 全链路，不依赖本机安装 KataGo；真实 KataGo 落子与终局请求通过显式手工脚本验证（阶段 C 实测 `gtp` 启动、`genmove` 与 `final_score` 返回正常）。

### 4.5 阶段 C 实现落位说明

- **实际测试目录**：`tests/unit/domain/`（`test_board_and_rules.py`、`test_rules_json_cases.py`、`test_scoring.py`）、`tests/unit/application/`（`test_game_session.py`、`test_game_controller.py`）、`tests/unit/infrastructure/`（`test_infrastructure.py`、`test_sgf.py`）、`tests/integration/test_engine_flow.py`、`tests/gui/`（`test_gui.py`、`test_responsiveness.py`）、`tests/stability/test_stability.py`、`tests/architecture/test_layer_rules.py`。
- **规则与劫**：`test_board_and_rules.py` 覆盖多块同时提子、气/边界、简单劫、位置超级劫与长循环拒绝；独立 JSON 用例补充基础/提子/边角规则。
- **本地计分与悔棋**：`test_scoring.py` 覆盖数目、死子移除、中立区域、保守自动死子建议与开放棋块不误判；`test_game_session.py` / `test_game_controller.py` 覆盖人机成组撤销、AI 思考中/终局后不可悔棋、死子重算与存档交互。
- **真实引擎与恢复**：`test_infrastructure.py` 通过假 GTP 子进程验证超时、退出、栈溢出/非法响应恢复；`test_engine_flow.py` 验证 Controller+Engine 集成；阶段 C 真实联调以手动脚本验证 `KataGoEngine.start/sync_position/genmove/final_score/stop`。
- **SGF 与尺寸**：`test_sgf.py` 覆盖导出导入往返、提子/终局/尺寸/非法输入；`test_gui.py` 覆盖 9/13/19 路键盘落子边界与 SGF 菜单流程。
- **GUI 响应与稳定性**：`test_responsiveness.py` 验证 AI 思考时事件循环与菜单响应；`test_stability.py` 覆盖多盘连续操作；架构测试验证分层约束。

## 5. 各测试层详细计划

### 5.1 Domain 单元测试（实际：`tests/unit/domain/`）

- `test_board_and_rules.py`：坐标边界、`neighbors`、不可变性、规范化棋盘、落子合法性/提子（含多块同时提子与边界气）、简单劫/位置超级劫、Pass/认输/终局等（阶段 C T-C01/T-C02 已补全）。
- `test_rules_json_cases.py`：参数化加载 `tests/acceptance/independent/*.json`，逐 case 执行，失败信息包含 `file::case_id`。
- `test_scoring.py`：`GameResult` 映射、移除死子数目、单方围空/中立区处理、白贴目、保守自动死子建议（封闭死子建议、开放棋块不误判、双眼/复杂死活保护）——阶段 C T-C09 本地计分已启用并通过。

### 5.2 Application 状态机测试（实际：`tests/unit/application/`）

`test_game_session.py`：
- 初始 `IDLE` → `start_new_game()` → `HUMAN_TURN`；人类执黑先手。
- `check_human_move` 不改变状态；`apply_human_move` 合法 → `AI_THINKING`，非法抛 `IllegalMoveError`。
- `apply_ai_move` 落子/Pass → 回 `HUMAN_TURN`；AI 连续 Pass 终局 → `GAME_OVER`。
- 人类 Pass 且前一手 AI Pass → `GAME_OVER`（不请求 AI）。
- 人类认输 → `GAME_OVER` + `GameResult(winner=white, reason="resign")`。
- 非法阶段调用（AI_THINKING 时落子/Pass/认输/undo）被拒绝且状态不变。
- 快照往返：`to_snapshot` → `from_snapshot` 后状态、历史步数、悔棋能力一致；损坏快照抛错。

`test_game_session.py` 内也覆盖分组悔棋与快照恢复；其余悔棋边界： 
- 人落子 + AI 应手后 `can_undo=True`；`undo` 后棋盘/提子/`current_player=BLACK`/`last_move`/劫历史恢复到人类落子前。
- 连续两组落子后 undo 仅撤销最近一组。
- 仅有人类一步（AI_THINKING 中）不可 undo；`GAME_OVER` 不可 undo；初始局面不可 undo。
- undo 包含 Pass 的组合；undo 后位置超级劫历史也回退（可重复此前被判非法的局面？按恢复后的历史判断，符合规则定义）。
- 人类落子非法被拒后 `can_undo` 不变。

`test_game_controller.py`（重点，含阶段 C 本地计分、死子重算、AI 思考/终局悔棋边界与响应回调）：
- 使用 `FakeAiEngine` + 手动 `ControllableTaskRunner`（保存 task 与回调，测试显式触发成功/失败）验证：
  1. 合法人类落子触发一次 `sync_position` + `genmove`，AI 返回后状态切换。
  2. 非法落子不触发引擎调用，状态栏收到错误文本。
  3. AI_THINKING 期间重复 Enter/P/R/Ctrl+Z 被拒绝，引擎不重复请求，phase 保持。
  4. AI 超时/异常 → 自动回滚本轮人类落子，回到 `HUMAN_TURN`，状态栏错误提示，后续可重新落子。
  5. 过期结果：AI 在途时新建对局或打开对局或悔棋（构造可控），旧回调到达被丢弃，不污染新对局。
  6. 连续 Pass：人类 Pass 后 AI Pass（或 AI 已 Pass 后人类 Pass）→ `GAME_OVER` + 本地 `AreaScorer` 计分（`dead_stones` 为保守建议）；调用 `rescore_with_dead_stones` 重算成功；本地计分异常时进入失败状态并可 `retry_final_score` 恢复。
  7. AI 认输 → `GAME_OVER` 结果立即可用。
  8. 保存守卫：AI_THINKING 时 `save_game` 返回 False；稳定阶段保存成功且调用 repository。
  9. 打开损坏存档返回 False 并保持当前对局不变，状态栏收到错误。
  10. `shutdown` 后旧回调不再生效（代次自增）。

`test_persistence_flow.py`：真实 `GameRepositoryImpl` + 临时目录，与 Controller 联合验证保存→新建→打开恢复所有状态与悔棋历史；非法 JSON/缺字段/版本不支持/重放非法走子报 `PersistenceError`。

### 5.3 Infrastructure 测试（实际：`tests/unit/infrastructure/` + `tests/integration/`）

`test_gtp_client.py`（用测试临时生成的 Python 假 GTP 子进程脚本，不依赖 KataGo）：
- 成功响应解析（`= ...` + 空行）、多行响应。
- `?` 错误响应抛 `GtpCommandError`。
- 超时不响应抛 `GtpTimeoutError`，不挂起（用短超时验证）。
- 进程提前退出/启动失败抛 `GtpProcessError`/`GtpError`。
- `close()` 幂等且终止子进程，无残留。
- 命令串行化（多线程调用不交叉响应，仅测试工具虽实际单线程）。

`test_kata_engine.py`（用 `FakeGtpClient` 或脚本记录命令）：
- GTP 坐标 ↔ 内部 `Point` 映射（含跳过 I 列、行号反转、19 路边界）。
- `genmove` 返回落子/`pass`/`resign`/非法文本异常。
- `sync_position` 生成的命令序列（`boardsize`、`clear_board`、`komi`、逐手 `play ...`，Pass 写成 `play B pass`；不含 resign）。
- 难度参数设置命令（按 T-C04 固化后的映射断言）。
- `final_score` 解析 `B+7.5`、`W+0.5`、和棋/异常格式。
- 进程崩溃后下次 `start` 自动重建并重新同步。

`test_persistence.py`：
- 配置默认创建、读取、损坏回退默认；原子写入（临时文件清理）。
- 存档保存/读取往返；schema 版本缺失/不支持；字段类型错误；坐标越界；actor/color 不一致；写入不可写目录报 `PersistenceError` 且不破坏原文件。

`test_sgf.py`（阶段 C 已启用）：生成/解析 SGF 往返、Pass、提子/终局结果/棋盘尺寸、非法输入报错。

`test_infrastructure.py` 另覆盖 GTP 超时/进程退出/非法响应的恢复、配置默认/损坏回退、存档原子读写与校验。

真实 KataGo（T-C04/T-C05）：项目未落盘 `test_real_engine.py`，阶段 C 通过显式脚本 `D:/Working/writing/temp/stage_c_real_katago_smoke.py` 实测 `start → sync_position → genmove → final_score → stop`（结果 `AI_MOVE 4 2, FINAL_SCORE white +0.5`，退出无残留）；该脚本为一次性联调产物，不纳入 pytest 套件。

### 5.4 Presentation / GUI 测试（实际：`tests/gui/`，阶段 C 覆盖响应性/13 路/SGF/死子弹窗）

使用 `pytest-qt`，在 `conftest.py` 中设置 `QT_QPA_PLATFORM=offscreen` 并注入 `FakeAiEngine` + 同步任务执行器 + 临时 Config/Repo。

`test_keyboard_controller.py`：
- 键位映射表逐项：方向键、Enter、Esc、Space、P、R、Ctrl+N/S/O、Tab、Ctrl+Z 对应动作与修饰键区分（无 Ctrl 的 Z 不触发悔棋）。
- 键盘自动重复策略：用可注入时钟/假定时器验证首次延迟与重复间隔；release/focus-out 停止。
- 上下文过滤：`DIALOG`/`MENU` 上下文中对局热键不产生动作；文本输入框内输入 P/R 不触发动作。

`test_board_widget.py`：
- 不同尺寸（9/13/19）在多个窗口尺寸下棋盘保持正方形、棋子/光标坐标一致（请求 `sizeHint` 与绘制坐标辅助函数单测）。
- 状态变更后重绘不崩；预览/非法提示/禁用状态下 `interaction_enabled` 行为；暴露的坐标转换函数（`point_to_pixel`/`pixel_to_point`）互逆。
- 使用 `QImage`/`widget.grab()` 仅作烟雾验证，不断言易碎的像素外观。

`test_dialogs.py`：
- 每个对话框：Tab 循环可达全部可交互控件；方向键/空格切换选项；Enter 触发确认；Esc 取消；默认焦点合理。
- 新建对局返回配置；设置对话框保存路径/主题；确认对话框返回值；结果对话框计分中/失败/重试状态可键盘操作。
- 文件对话框逻辑（路径选择回调）可用键盘路径输入，非原生对话框标志生效（可检查 options）。

`test_main_window.py`（核心键盘路径自动化）：
1. 启动进入可操作状态，焦点在棋盘。
2. 方向键移动光标并钳制边界；预览位置随光标更新。
3. Enter 合法落子 → 假引擎（同步或手动触发）返回后棋盘出现 AI 子，状态栏更新。
4. Enter 非法落子 → 状态栏错误文本，无 AI 调用。
5. P Pass、R 认输、Ctrl+Z 悔棋走通状态变化；AI 思考中 P/R/Ctrl+Z 无效。
6. Space 打开/关闭菜单；菜单打开时方向键/Enter 操作菜单而非棋盘；Esc 返回后焦点回棋盘。
7. Ctrl+N / Ctrl+S / Ctrl+O 经非原生文件/确认对话框完成新局/保存/打开（可用 monkeypatch 对话框结果或以键盘事件驱动 `QFileDialog`）。
8. 未保存关闭/新建弹确认框，Esc 取消保持原局，Enter 确认执行。
9. 对话框关闭后按键不粘连（焦点恢复、无自动重复残留）。
10. AI 超时回滚后界面恢复为人类回合且显示错误提示。

### 5.5 手工验收走查（发布前）

- 真实 Windows 桌面环境中**不使用鼠标**完成：启动 → 新建对局 → 设置难度 → 落子若干 → 提子 → Pass 终局 → 查看结果 → 保存 → 打开 → 悔棋 → 认输 → 退出。
- 只用键盘操作所有菜单、对话框（含文件对话框）、Tab 焦点顺序。
- 分别测试 9/13/19 路、窗口缩放/最大化、最小化恢复后键盘仍有效。
- 连续快速按方向键/长时间按住验证自动重复不失控、不失焦。
- 退出后用任务管理器/`tasklist` 确认无残留 `katago.exe`。

## 6. 验收标准（AC）到测试映射

| AC | 验收要求摘要 | 自动化测试 | 手工/补充 |
| --- | --- | --- | --- |
| AC-001 | 全流程纯键盘（菜单/对话框/文件选择/确认） | `test_main_window.py`、`test_dialogs.py`、`test_keyboard_controller.py` | 纯键盘走查 |
| AC-002 | 方向键光标移动、钳制、预览、非法视觉提示 | `test_board_widget.py`、`test_main_window.py` | 视觉检查 |
| AC-003 | 自动重复可用且可控（松键/失焦停止） | `test_keyboard_controller.py` | 手工按住方向键 |
| AC-004 | 规则正确（提子、气、禁着点、中国规则、贴目） | `test_rules_*.py`、JSON 用例 `rules_basic/capture` | — |
| AC-005 | 基础劫与位置超级劫正确 | JSON `rules_ko` + `test_board_and_rules.py` 的简单劫/超级劫/长循环用例 | — |
| AC-006 | 状态机正确：人类/校验/AI/终局阶段转换 | `test_game_session.py`、`test_game_controller.py` | — |
| AC-007 | 终局计分正确（阶段 C 本地数子） | `test_scoring.py`、`test_game_controller.py` 的连续 Pass/死子重算流程、`test_sgf.py` 终局结果 | 真实引擎 `final_score` 冒烟脚本 |
| AC-008 | 悔棋恢复棋盘/提子/当前方/劫历史 | `test_undo.py`、`test_game_session.py` | — |
| AC-009 | 存读档往返与错误处理（JSON 与 SGF） | `test_infrastructure.py` 存档用例、`test_game_controller.py` 存读档流程、`test_sgf.py`、`test_gui.py` SGF 菜单流程 | 手动另存/打开 |
| AC-010 | 引擎超时/异常不挂起、过期结果不污染 | `test_gtp_client.py`、`test_game_controller.py` | 断开引擎手测 |
| AC-011 | 回归测试通过、尺寸/难度/主题可扩展 | 全量 pytest、`test_board_widget.py` 多尺寸、参数化难度 | 手工切换 |
| AC-012 | 无类型错误与明显 lint | `ruff check .`、`mypy src` | — |
| AC-013 | PyInstaller 打包可独立启动 | 打包脚本/构建检查（T-E04） | 打包产物键盘走查 |
| AC-020 | 非功能验收：界面响应/输入反馈/启动 | `test_main_window.py` 异步不阻塞检查 | 计时/响应性走查（输入反馈 ≤100ms、启动目标 ≤3s 不含引擎） |
| AC-021 | 稳定性：连续多盘/悔棋/存读档/无崩溃 | 控制器/会话压力用例（如 50 盘快速开关循环） | 手工连续对局 |
| AC-022 | 架构约束：Domain 不依赖 GUI/引擎，GUI 不直接改领域状态 | `tests/architecture/test_layer_rules.py`（import AST 检查）；代码评审 | — |
| AC-023 | Domain 测试离线独立运行（无 GUI/KataGo/网络） | `pytest tests/domain` 在纯环境运行 | — |
| AC-024 | 引擎调用不阻塞 GUI 主线程 | `test_game_controller.py` 异步任务断言 + `tests/gui/test_responsiveness.py` 阻塞假引擎下窗口/菜单仍响应 | 真实引擎思考时操作菜单 |

> 阶段 B/C 实现时，`tests/architecture/test_layer_rules.py` 通过 AST 检查各层 import 白名单与禁止项；Domain 测试可在未安装 PySide6 的临时解释器/隔离 venv 验证可选。

## 7. 测试数据、Fixture 与工具约定

- 通用 fixture（`tests/conftest.py`）：`empty_state(size=9)`、`sample_state()`、`FakeGtpClient`、`FakeAiEngine`（可配置脚本化返回队列）、`ControllableTaskRunner`、`RecordingDispatcher`、`tmp_config_dir`、`qtbot` 窗口工厂。
- `FakeAiEngine` 记录调用历史（`sync_position(history)`、`genmove(...)`、`final_score(...)` 次数与参数），支持延迟/抛指定异常/返回指定 `EngineMove`/`resign`。
- 所有测试禁止访问真实网络；真实 KataGo 测试仅 `@pytest.mark.real_engine`。
- 日志测试不依赖真实时间/日志文件轮转细节，使用 `caplog`。
- 时间相关测试使用可注入时钟/超时参数，避免长时间 sleep（单测总时长目标 < 30 秒，不含真实引擎测试与打包）。

## 8. 执行命令与环境（阶段 B/C 实测）

```powershell
# 在项目根（项目：keyboard-go）下
.\.venv\Scripts\python.exe -m pytest tests\unit\domain -q
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check src tests
.\.venv\Scripts\python.exe -m mypy src
```

GUI 测试需设置 `$env:QT_QPA_PLATFORM = "offscreen"`（或通过 `conftest.py` 自动设置）。真实 KataGo 联调不属于默认 pytest 套件：请通过环境变量 `KATAGO_EXE` / `KATAGO_MODEL` / `KATAGO_CONFIG`，或在用户配置文件（Windows 为 `KeyboardGo/config.json`，Linux / macOS 为 `~/.config/KeyboardGo/config.json`）中配置 `engine` 字段后运行自定义冒烟脚本。

## 9. 缺陷分级与通过标准

| 级别 | 定义 | 要求 |
| --- | --- | --- |
| P0 | 违反围棋规则/数据损坏/崩溃/进程残留/状态机死锁 | 立即修复，禁止发布 |
| P1 | 键盘流程中断、快捷键失效、异步竞态污染对局、存档不可恢复 | 发布前必须修复 |
| P2 | 视觉/提示/日志可读性问题、非核心对话框易用性 | 发布前修复或经用户确认记录 |
| P3 | 建议类优化 | 记入 tasklist |

阶段 B 出口标准（MVP，对应 T-B01 ~ T-B26）：Domain + Application 单元测试全绿（含 `tests/acceptance/independent/` 下 MVP 所需独立 JSON 规则用例）；GUI 纯键盘路径自动化绿；异步 AI 不阻塞与超时回滚通过；JSON 存档往返通过；稳定性测试无异常；Ruff/mypy 对已实现代码无错误；Domain 测试无 GUI/引擎/网络依赖；人工纯键盘走查通过；README/实验笔记同步。
阶段 C 出口标准（完整规则与复杂问题，对应 T-C01 ~ T-C11）：多块同时提子/边界完善、位置超级劫、悔棋边界、真实 KataGo 联调与超时/崩溃恢复、SGF 导入导出、9/13/19 三尺寸、本地完整数目计算全部测试通过，全量回归无跨模块回归缺陷。
阶段 E 出口标准（最终验收，对应 T-E01 ~ T-E10）：独立规则用例复核、六类自动化测试与静态检查通过、PyInstaller 独立应用在 Windows 11 验证启动、响应性指标与人工验收通过、归档完成且仓库干净。

## 10. 阶段 E Agent 侧验证记录（2026-12-18）

详细报告见 `../实验笔记/实验分析报告.md`，关键实测值如下：

- 独立 JSON 规则用例：4 文件 27 例（basic 11 / capture 6 / ko 4 / edge 6）全部通过（`27 passed in 0.03s`）。
- 六类自动化测试：单元 98、集成 2、GUI 8、响应性 1、稳定性 1、架构 41，全量 `151 passed in 1.00s`（无头 `QT_QPA_PLATFORM=offscreen`，Python 3.14.10）。
- 静态检查：`ruff check src tests` → `All checks passed!`；`mypy src` → `Success: no issues found in 22 source files`。
- 打包验证：PyInstaller 6.22.3，`dist/KeyboardGo.exe` 单文件 39,314,354 字节（约 38 MB）；在临时 `APPDATA` + offscreen 环境启动后进程存活 6 秒、日志目录已创建，随后清理进程；打包配置 `KeyboardGo.spec` 入库。
- 响应性探针（offscreen，排除 AI 思考耗时）：光标移动 40 次平均 0.12 ms / 最大 0.65 ms；落子确认 5 次平均 0.32 ms / 最大 0.43 ms；AI 阻塞思考时主线程菜单/事件循环响应测试通过（`test_gui_stays_responsive_while_ai_is_thinking`）。
- 待人类执行：T-E06 最终验收、T-E07 评分、T-E08 干预统计、T-E09 总结定稿，以及 T-E10 最终归档确认。
