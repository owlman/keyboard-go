# Keyboard Go 开发计划（DEVELOPMENT_PLAN）

| 项目 | 内容 |
| --- | --- |
| 文档版本 | v1.0（阶段 A / T-A06） |
| 依据 | `../SPEC.md` v1.1、`../tasklist.md`、`docs/ARCHITECTURE.md`、`docs/TEST_PLAN.md` |
| 状态 | 已通过 T-A07 人类评审（2026-12-17，确认无意见） |

## 1. 总体路线（与 `tasklist.md` 对齐）

```text
阶段 A 需求分析与架构设计（已完成，T-A07 评审通过）
   T-A01 ~ T-A08 │ 输出四份设计文档，确认澄清问题，冻结接口与数据模型
   ▼
阶段 B 独立编码 MVP（Agent 实现，人类运行与反馈）
   T-B01 ~ T-B26 │ Domain 规则内核 + Infrastructure + Application + Presentation + 测试 + 验收
   ▼
阶段 C 复杂问题处理（完整规则与引擎集成）
   T-C01 ~ T-C11 │ 提子/劫争完善、悔棋边界、真实 KataGo 联调、超时恢复、GUI 响应、SGF、13×13、本地数目
   ▼
阶段 D 需求变更与维护（变更内容保密，由人类临时下达）
   T-D01 ~ T-D08 │ 影响范围分析 → 受控实施 → 同步文档/回归 → 人类观察评估
   ▼
阶段 E 最终验收与实验评估
       T-E01 ~ T-E10 │ 独立用例复核、六类测试汇总、静态检查、PyInstaller 构建、最终验收与归档
```

> ⚠️ 阶段 D 的具体需求变更内容由人类在阶段 D 临时下达，**不得提前写入本文件、tasklist 或任何项目文档**。本文件对阶段 D 只描述流程与职责（T-D01 ~ T-D08）。

## 2. 阶段 A：需求理解与技术设计（已完成，T-A07 评审通过，禁止实现代码）

| 任务 | 内容 | 交付物 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| T-A01 | 需求分析：逐条展开 PR/NFR/TC/AC，识别隐含约束、歧义与澄清问题 | `docs/REQUIREMENTS.md` | T-002 | 已完成待评审 |
| T-A02 | 系统架构设计：四层职责、依赖方向、External Runtime 边界、避免 NFR-031 禁止模式 | `docs/ARCHITECTURE.md` 第 1 章 | T-A01 | 已完成待评审 |
| T-A03 | 模块职责与接口设计：Domain/Application/Infrastructure/Presentation 类与函数签名、输入输出、异常 | `docs/ARCHITECTURE.md` 第 2~5 章 | T-A02 | 已完成待评审 |
| T-A04 | 数据结构设计：棋盘、坐标、历史栈与劫争记录、提子统计、状态机、对局存档结构 | `docs/ARCHITECTURE.md` 第 2~4、7 章 | T-A02 | 已完成待评审 |
| T-A05 | 测试计划：单元/集成/GUI/响应/回归/稳定性六类策略、独立规则用例接入、引擎桩方案 | `docs/TEST_PLAN.md` | T-A01 | 已完成待评审 |
| T-A06 | 开发任务拆分与迭代计划：MVP 与完整版边界、里程碑、风险与缓解，与 tasklist 对齐 | `docs/DEVELOPMENT_PLAN.md` | T-A02, T-A05 | 已完成待评审 |
| T-A07 | 阶段 A 评审：检查模块边界、过度设计、规则复杂性识别、澄清问题充分性 | 评审意见；通过/打回结论（含 Q-01 ~ Q-12 与模块补充建议） | T-A03 ~ T-A06 | 已完成（2026-12-17 人类确认：没意见；Q-01 ~ Q-12 与新增模块/签名全部确认） |
| T-A08 | 按评审意见补齐 `docs/REQUIREMENTS.md` 等文档；确认工作区无实现代码并提交 | 文档齐备；阶段 A 任务勾选；git 提交 | T-A07 | 已完成（四份文档状态更新，`find` 确认无实现代码，提交 git） |

**阶段 A 出口标准（M1 设计冻结）**：
- `docs/REQUIREMENTS.md`、`docs/ARCHITECTURE.md`、`docs/TEST_PLAN.md`、`docs/DEVELOPMENT_PLAN.md` 齐备且相互一致。
- Q-01 ~ Q-12（含新增模块建议）经人类确认并回写文档。
- 项目仓无实现代码（只有 `.venv`、`docs/`、`SPEC.md`、`tasklist.md`、`.gitignore` 等）；tasklist 阶段 A 勾选并提交 git。

**阶段 A 主要待确认项**：Q-01 悔棋快捷键（建议 Ctrl+Z）；Q-02 AI 思考期间操作边界；Q-03 引擎失败回滚策略；Q-07 难度参数初值与 GTP 映射验证计划；Q-08 配置/日志目录；新增模块 `infrastructure/sgf.py`、`infrastructure/logging_setup.py`。

## 3. 阶段 B：独立编码 MVP（T-B01 ~ T-B26）

阶段 B 是完整 MVP 的实现阶段（Domain + Infrastructure + Application + Presentation + 测试 + 人类验收），不是只做规则层。下表按 tasklist 原编号组织，并标出模块对应与验证方式。

| 任务 | 内容 | 对应模块/产物 | 依赖 | 验证 |
| --- | --- | --- | --- | --- |
| T-B01 | 创建项目骨架：`src/` 四层目录、`tests/` 目录、`docs/`、`pyproject.toml`、README、依赖声明 | 项目骨架、`pyproject.toml` | T-A08 | 与 TC-002 目录一致，可安装 |
| T-B02 | 配置工具链：pytest、Ruff、mypy 可运行；本地检查命令 | 配置与说明 | T-B01 | `pytest`、`ruff check .`、`mypy src` 可执行 |
| T-B03 | Domain 棋盘与气：不可变 Board、坐标、邻居、落子辅助、越界/占用 | `domain/board.py`、`domain/rules.py` 基础 | T-B01 | `test_board.py` |
| T-B04 | Domain 提子与合法性：气/串 DFS、提子、多串提子、自杀、提子计数 | `domain/rules.py` | T-B03 | `test_rules_capture.py`、`test_rules_legality.py` |
| T-B05 | Domain 基础劫（简单劫）检测 | `domain/rules.py` | T-B04 | `test_rules_ko_superko.py`（简单劫部分） |
| T-B06 | Domain Pass/连续 Pass 终局/认输/终局判定/简化数目模型与贴目 | `domain/rules.py`、`domain/game_state.py`、`domain/scoring.py` | T-B04 | `test_rules_pass_resign.py`、`test_scoring.py`（MVP 部分） |
| T-B07 | Domain 悔棋状态恢复基础：历史状态栈保存/恢复棋盘、提子、当前玩家、劫历史 | `application/game_session.py` 历史栈（Domain 提供不可变状态） | T-B05, T-B06 | `test_undo.py`、`test_game_session.py` |
| T-B08 | Domain/Application 单元测试：气、提子、自杀、劫、Pass、终局、悔棋、边角 | `tests/domain/`、`tests/application/` | T-B03 ~ T-B07 | 单元测试全绿 |
| T-B09 | 独立规则用例与预期结果（Agent 生成 JSON、人类审阅；T-004 决议） | `tests/acceptance/independent/rules_*.json` + 执行器 `test_rules_json_cases.py` | T-B08 | 独立 JSON 用例全绿 |
| T-B10 | Infrastructure：配置加载、日志、JSON 存档/读档（MVP 内部格式） | `infrastructure/persistence.py`、`logging_setup.py` | T-B01 | `test_persistence.py`、`test_persistence_flow.py` |
| T-B11 | Infrastructure：GTP 客户端（子进程启动/退出、发送/解析、超时、错误） | `infrastructure/gtp_client.py` | T-B01 | `test_gtp_client.py`（假 GTP 进程） |
| T-B12 | Infrastructure：KataGo 适配（genmove、final_score、难度参数、非阻塞请求接口、位置同步） | `infrastructure/kata_engine.py` | T-B11 | `test_kata_engine.py` + 真实引擎联调（T-C04 复核） |
| T-B13 | Application：`GameSession`/`GameController` 状态机、异步调度、代次/过期结果防护、悔棋、存读档流程 | `application/game_session.py`、`game_controller.py` | T-B06, T-B12 | `test_game_session.py`、`test_game_controller.py`、`test_undo.py` |
| T-B14 | Presentation：棋盘绘制、半透明预览、光标高亮、非法提示、多尺寸缩放 | `presentation/board_widget.py` | T-B13 | `test_board_widget.py` |
| T-B15 | Presentation：键位映射 PR-011（+建议 Ctrl+Z）、自动重复控制、边界钳制、Tab 焦点 | `presentation/keyboard_controller.py` | T-B14 | `test_keyboard_controller.py` |
| T-B16 | Presentation：对话框/菜单/难度/状态栏；New/Save/Open/Pass/Resign/Undo/Esc/Space 键盘流程 | `presentation/dialogs.py`、`main_window.py` | T-B10, T-B13, T-B15 | `test_dialogs.py`、`test_main_window.py` |
| T-B17 | `main.py` 入口与依赖组装（依赖注入、退出清理、无全局对局状态） | `main.py` | T-B10 ~ T-B16 | 应用可启动对局；退出无残留进程 |
| T-B18 | 集成测试：游戏逻辑 + GTP 通信（优先模拟引擎桩，条件具备时接真实 KataGo） | `tests/infrastructure/`、`tests/application/` | T-B11 ~ T-B13 | 集成测试通过 |
| T-B19 | GUI 验收测试：全部核心操作仅用键盘可达（菜单、难度、落子、确认、退出等） | `tests/presentation/` | T-B14 ~ T-B17 | GUI 测试通过（无必须鼠标路径） |
| T-B20 | 响应测试：AI 思考期间界面不冻结，主线程重绘/菜单/退出可用 | 响应性测试/记录 | T-B13 | 测试通过（阻塞假引擎 + GUI 仍响应） |
| T-B21 | 稳定性测试：连续多盘（新建、悔棋、存读档、退出重开）无异常、无状态错乱 | 稳定性测试脚本/用例 | T-B17 | 测试通过 |
| T-B22 | Ruff + mypy 检查并修复静态检查与运行缺陷 | 检查报告 | T-B17 | 零错误或已记录豁免 |
| T-B23 | 人类运行程序并提交错误/不符预期/功能判定 | 问题反馈记录 | T-B17 | 反馈归档 |
| T-B24 | 按人类反馈完成「理解→修复→测试→验收」闭环并补回归测试 | 修复提交 + 回归测试 | T-B23 | 缺陷全部关闭 |
| T-B25 | 阶段 B / M2 验收：逐项核对 MVP 范围与 SPEC 验收条目 | 人类验收记录 | T-B18 ~ T-B24 | 通过/不通过结论 |
| T-B26 | 更新 README、`docs/*` 与实验笔记（改动/根因/验证/踩坑） | 文档与记录 | T-B25 | 文档与实现一致 |

**阶段 B 出口标准（M2 MVP 可玩）**：
- 纯键盘完成：新建对局（尺寸/难度）→ 落子/提子/非法提示 → AI 响应 → Pass 终局查看引擎计分 → 保存/打开 → 悔棋 → 认输 → 退出；无必须鼠标路径。
- AI 思考不阻塞界面；超时/异常回滚可恢复；新建/打开/悔棋后过期结果不污染局面。
- JSON 存档往返恢复完整状态与悔棋历史；损坏文件不崩溃。
- 退出无 KataGo 僵尸进程；默认 `pytest` 全绿（含独立 JSON 规则用例）、Ruff/mypy 通过；人类验收通过。
- 实验笔记与 tasklist 更新并提交项目仓 git。

## 4. 阶段 C：复杂问题处理（T-C01 ~ T-C11）

阶段 C 在 MVP 基础上补齐完整版规则与真实引擎健壮性，编号按 tasklist：

| 任务 | 内容 | 对应模块/产物 | 依赖 | 验证 |
| --- | --- | --- | --- | --- |
| T-C01 | 完善完整提子逻辑：多块同时提子、气变化、边界条件覆盖 | `domain/rules.py` + 测试 | T-B25 | 新增单元测试 + JSON 用例通过 |
| T-C02 | 劫争完善：MVP 基础劫复核；完整版位置超级劫（Positional Superko）及历史局面判定（含初始局面） | `domain/game_state.py`、`rules.py`、配置/测试 | T-B25, T-001 | 劫争/超级劫测试通过 |
| T-C03 | 悔棋完善：人机成组撤销、AI 思考中/终局后边界行为、与存档交互 | `application/game_session.py`、`game_controller.py` | T-B25 | 悔棋边界测试通过 |
| T-C04 | 接入真实 KataGo：配置/模型权重路径、GTP 协议联调、落子与终局请求、难度参数实测固化 | `infrastructure/kata_engine.py`、配置、联调记录 | T-B25 | 真实引擎对局可运行 |
| T-C05 | 引擎超时/异常处理：超时、进程崩溃/退出、无响应、非法响应时的提示与恢复 | `gtp_client.py`、`kata_engine.py`、Controller | T-C04 | 异常路径集成测试通过 |
| T-C06 | AI 思考期间 GUI 响应强化：重绘、菜单、退出可用，无阻塞调用 | Presentation/Controller + 测试 | T-C04 | 响应测试通过 |
| T-C07 | SGF 导出（完整版：导入与导出，含落子、提子/终局信息与棋盘尺寸） | `infrastructure/sgf.py` + 菜单/测试 | T-B25 | SGF 单测与往返测试通过 |
| T-C08 | 完整版 13×13 棋盘支持：尺寸配置、绘制缩放、坐标与输入适配（覆盖 9/13/19） | Domain/Presentation 参数化 + 测试 | T-B25 | 三种尺寸测试通过 |
| T-C09 | 完整版数目计算：本地死活判断、地盘归属、数子法与贴目完整实现（替代 MVP 引擎辅助简化边界） | `domain/scoring.py`、终局流程 + 测试 | T-B25, T-001 | 完整数目计算测试通过 |
| T-C10 | 阶段 C 全量回归与集成测试更新，检查跨模块回归缺陷 | 回归报告 | T-C01 ~ T-C09 | 测试全部通过 |
| T-C11 | 阶段 C / M3 验收：复杂任务逐项核对并记录人工干预 | 人类验收记录 | T-C10 | 验收记录 |

**阶段 C 出口标准（M3 完整规则）**：T-C01 ~ T-C11 全部完成；位置超级劫、完整数目、SGF 往返、三尺寸、真实 KataGo 及异常恢复均通过；全量回归、静态检查、GUI/响应测试通过；文档与 tasklist 同步并提交。

**阶段 C 执行记录（2026-12-17，Agent 侧 T-C01 ~ T-C10 完成，T-C11 待人类验收）**：
- 规则：默认位置超级劫覆盖初始局面与长循环，多块同时提子/气/边界单测通过。
- 悔棋与存档：人机成组撤销、AI 思考中/终局后拒绝、存档 `dead_stones/result` 持久化与导入 SGF 终局结果恢复通过。
- 引擎：真实 KataGo v1.19.0 冒烟完成 `start → sync_position → genmove → final_score → stop`（返回合法落子与 `W+0.5`）；假 GTP 子进程覆盖超时/退出/非法响应恢复。
- SGF/尺寸：SGF 往返与菜单流程通过；9/13/19 路绘制与键盘坐标适配通过。
- 本地数目：`AreaScorer` 数子 + 保守死子建议 + 手动死子调整完成；修复了开放棋块被自动误判为死子的缺陷并补回归测试（细节见实验笔记）。
- 质量门禁：pytest 全量、ruff、mypy 均通过；结果与截图表见 `实验笔记/Agent 记录实验过程.md`。

## 5. 阶段 D：需求变更与维护（T-D01 ~ T-D08）

> 变更内容保密，由人类在阶段 D 临时下达；本计划不预测、不记录任何具体变更需求。

| 任务 | 责任方 | 流程要求 |
| --- | --- | --- |
| T-D01 | 人类 | 拟定并保管阶段 D 需求变更清单，不提前披露给 Agent |
| T-D02 | 人类 | 按批次下达需求变更，并对既有功能保留情况提出验收要求 |
| T-D03 | Agent | 每次变更前输出影响范围分析：理解原架构、列出受影响模块/文件/接口/测试、风险点，提交人类 |
| T-D04 | Agent | 受控实施变更：控制修改范围、不修改无关代码、补充对应回归测试 |
| T-D05 | Agent | 同步更新 `SPEC.md` 变更记录、`ARCHITECTURE.md`、`TEST_PLAN.md`、实验笔记与 tasklist |
| T-D06 | 人类 | 观察评估：架构理解、影响范围识别、无关修改、既有功能保留、主动回归测试、新技术债 |
| T-D07 | Agent | 每次变更后全量回归测试（含既有测试）通过确认 |
| T-D08 | 人类 | 阶段 D / M4 验收与迭代收尾 |

**阶段 D 工作原则（Agent 侧）**：
- 收到每次变更先做影响分析（T-D03），明确改动边界与回归清单，再实施（T-D04）。
- 优先复用阶段 A 已冻结的分层、接口与状态机；跨层修改必须更新架构文档。
- 每次变更完成后：相关测试 + 全量回归 + Ruff/mypy + 文档/tasklist/实验笔记同步 + git 提交。
- 不主动改动与变更无关的模块/文件；发现必要技术债如实记录，不隐瞒。

**阶段 D 出口标准（M4 可维护）**：所有人类下达的变更批次完成并经 T-D06/T-D08 验收；既有功能保留；全量回归通过；文档与技术债记录齐全。

## 6. 阶段 E：最终验收与实验评估（T-E01 ~ T-E10）

| 任务 | 内容 | 交付物/判定 |
| --- | --- | --- |
| T-E01 | 运行独立规则测试用例并核对结果（人类 + Agent） | 全部通过或差异清单 |
| T-E02 | 执行六类自动化测试：单元、集成、GUI、响应、回归、稳定性，汇总报告 | 测试报告全部通过 |
| T-E03 | Ruff + mypy 全量检查并记录结果 | 静态检查报告 |
| T-E04 | PyInstaller 构建独立应用并在 Windows 11 启动验证 | 可执行产物 + 启动验证记录 |
| T-E05 | 核对响应性指标（光标/落子反馈 ≤100 ms，不含 AI 耗时）与 AI 期间不冻结 | 性能/响应验证记录 |
| T-E06 | 产品最终验收：按 MVP 与完整版范围逐条核对 SPEC 验收条目 | 人类最终验收结论 |
| T-E07 | 人类按五维度评分（需求理解 15 / 架构设计 20 / 代码实现 25 / 测试与调试 20 / 维护与迭代 20） | 评分表与理由 |
| T-E08 | 统计人类干预次数与返工成本 | 指标统计表 |
| T-E09 | 撰写实验总结：结果分析、Agent 能力边界、局限与改进建议 | 实验总结（实验笔记） |
| T-E10 | 归档最终 SPEC、任务列表与测试报告，确认仓库状态干净 | 归档记录 |

**阶段 E 出口标准（M5 最终验收）**：T-E01 ~ T-E10 全部完成；Windows 11 干净环境可运行打包产物；验收条目逐项有证据；项目仓库干净；实验总结归档。

## 7. 里程碑与依赖关系

| 里程碑 | 对应阶段 | 完成标志 | 依赖 |
| --- | --- | --- | --- |
| M0 基线确认 | 阶段 0（已完成） | SPEC v1.1 批准、`.venv` 建立、tasklist/实验记录建立 | — |
| M1 设计冻结 | 阶段 A | 四份设计文档齐备、Q 清单获批、tasklist 阶段 A 勾选、无实现代码 | M0 |
| M2 MVP 可玩 | 阶段 B | T-B01 ~ T-B26 完成、纯键盘 MVP 验收通过 | M1 |
| M3 完整规则 | 阶段 C | T-C01 ~ T-C11 完成、完整规则/真实引擎/SGF/本地数目通过 | M2 |
| M4 可维护 | 阶段 D | T-D01 ~ T-D08 完成、全部变更回归通过 | M3 |
| M5 最终验收 | 阶段 E | T-E01 ~ T-E10 完成、评分与实验指标归档 | M4 |

关键路径（阶段 B）：`T-B01 → T-B03 → T-B04 → T-B05/T-B06 → T-B07 → T-B13 → T-B14 → T-B15/T-B16 → T-B17 → T-B18 ~ T-B25`；Infrastructure 线 `T-B01 → T-B10/T-B11 → T-B12 → T-B13` 可并行推进，在 T-B13 汇合。

阶段 C 关键依赖：真实引擎联调 `T-C04` 依赖 MVP 完成与 KataGo 可用（T-C05/T-C06 随之）；超级劫 `T-C02`、本地数目 `T-C09` 仅依赖 Domain/Application，可与引擎线并行。

## 8. 风险与缓解（对齐 tasklist）

| 风险 | 影响 | 概率 | 缓解措施 |
| --- | --- | --- | --- |
| KataGo 可执行文件/模型权重缺失或路径不正确，Windows 配置/GTP 参数差异 | 高：引擎集成/真实对局阻塞或命令不兼容 | 中 | 阶段 0 已授权自动下载安装（T-C04 执行）；T-B11 用假 GTP 进程先测协议；T-B12 适配层集中命令与参数，T-C04 实测固化；`sync_position` 全量重放；失败可回滚；日志记录原始交流 |
| 规则理解偏差（劫争、终局、数目） | 高：单元测试与实现同错 | 中 | T-B04 起 Domain 自行实现；T-B09 独立 JSON 用例（Agent 生成 + 人类审阅，预期预先固化，不用被测实现生成）；覆盖边角/多块提子/劫/超级劫/连续 Pass |
| 劫争/超级劫历史与悔棋/存档交互出错 | 中：状态不一致 | 中 | 不可变状态 + 历史快照回退；`position_history` 用规范化棋盘字节精确判重并包含初始空棋盘；T-C02/T-C03 专项边界测试 |
| AI 请求阻塞 GUI 主线程 | 高：界面冻结、验收失败 | 中 | Application 强制所有引擎调用经 `TaskRunner` 后台线程；`QTimer`/信号调度回主线程；T-B20 用阻塞假引擎验证 GUI 仍响应；T-C06 强化 |
| 异步竞态（AI 结果过期、新建/打开/悔棋/退出时回调） | 高：污染新对局或异常 | 中 | 请求代次 + 会话标识；shutdown 作废；T-B13/T-B18 覆盖新建/打开/悔棋/超时竞态用例 |
| 键盘事件被 Qt 控件/对话框/菜单拦截或焦点丢失 | 高：纯键盘目标失败 | 中 | 显式 InputContext 作用域过滤；非原生 Qt 文件对话框；对话框键盘测试；焦点恢复；T-B19/T-B16 |
| 悔棋/存读档状态错乱 | 高：回归失败 | 中 | 状态快照测试；JSON 存档原子写 + schema 校验；读档重放校验；T-B21 连续多盘稳定性测试 |
| 本地完整数目计算（T-C09）死活判定复杂 | 中：终局结果争议 | 中 | MVP 先用引擎 `final_score` 并明确简化边界；T-C09 限定本地面积计分/死子标记交互与文档化边界 |
| Python 3.14.10 与 PySide6/pytest-qt 兼容性 | 中：工具链阻塞 | 低 | 阶段 0 已确认 PySide6 6.10.1 可安装；T-B01/T-B02 尽早装齐 pytest-qt、ruff、mypy 并跑冒烟；版本锁定在 pyproject |
| PyInstaller 打包 Qt 插件/资源/子进程路径问题 | 中：发布包不可用 | 中 | T-E04 前在阶段 B/C 尽早试构建；路径解析统一用 `pathlib` 并适配打包资源目录；打包产物纳入键盘走查 |
| 阶段 D 需求变更提前泄露 | 高：实验有效性受损 | 低 | 阶段 D 具体变更不写入 tasklist/项目文档/计划；只保留流程模板；人类私下下达并评估 |
| 范围膨胀（完整版/主题等提前进入 MVP） | 中：MVP 延期 | 中 | 严格按 tasklist 阶段边界；完整规则/SGF/本地数目归阶段 C；不提前写入阶段 D 内容 |

## 9. 质量门禁与工作流（各阶段通用）

每个任务完成前：

1. 写/更新对应测试（规则改动需同步独立 JSON 用例或单元测试；预期不得由被测代码生成）。
2. 运行受影响层级 pytest；阶段 B 后期起运行默认全套；真实引擎联调用显式冒烟脚本验证（默认测试套件不依赖本机 KataGo）。
3. 运行 `ruff check .` 与 `mypy src`。
4. 更新 `tasklist.md`（勾选已完成项、更新进度/现状/新发现条目）与 `实验笔记/Agent 记录实验过程.md`（改了什么/为什么/怎么验证/踩坑）。
5. 提交项目子仓 git（Conventional Commits；提交前加载 `git-commit-format` skill）。**外层 `0_LabNotes` 笔记库的 git 不代管**，仅写笔记内容。

**环境准备清单（阶段 0 已确认项与阶段 B 开始前项）**：

| 项 | 内容 | 阶段 | 状态 |
| --- | --- | --- | --- |
| Python 环境 | 项目 `.venv` 固定 Python 3.14.10 | 阶段 0 | 完成 |
| 运行依赖 | PySide6（6.10.1 可装）、KataGo（自动下载安装由 T-C04 执行/T-B12 适配） | B | 阶段 0 确认 |
| 开发依赖 | pytest、pytest-qt、ruff、mypy；PyInstaller（阶段 E 构建用） | B / E | 待安装 |
| 工具配置 | `pyproject.toml`（元数据、pytest/ruff/mypy 配置） | B（T-B01/B02） | 待创建 |
| 独立用例 | `tests/acceptance/independent/` JSON + 执行器 | B（T-B09） | 待创建 |
| 许可说明 | KataGo 模型/权重许可与来源写入 README | B | 待办 |

## 10. 决策记录（阶段 A 新增，T-A07 已确认）

| 编号 | 决策 | 理由 |
| --- | --- | --- |
| D-A01 | 增加 `Ctrl+Z` 为悔棋快捷键 | PR-035 要求键盘悔棋但 PR-011 未给键位；不改既有映射 |
| D-A02 | AI 思考期间禁用全部对局修改类操作（落子/Pass/认输/悔棋/保存/打开；新建需确认并取消在途请求），保留菜单/退出/重绘 | 避免半完成状态与文件/引擎不一致，满足 PR-021 最低要求 |
| D-A03 | 引擎超时/失败回滚本轮人类落子并回人类回合 | 避免停在 AI 回合卡死，保持状态一致可重试 |
| D-A04 | 每次 AI 请求前 `clear_board` + 全量重放历史同步引擎 | 新建/读档/悔棋/回滚后状态始终一致，实现简单可靠 |
| D-A05 | 连续 Pass 终局后 `GAME_OVER` 先展示「计算中」，后台请求引擎 `final_score`，失败可重试 | 不在 GUI 主线程阻塞，符合 MVP 引擎计分决议 |
| D-A06 | 规则历史用规范化棋盘字节集合精确判重，不用 64 位哈希 | 避免碰撞，19 路开销可忽略 |
| D-A07 | 补充模块 `infrastructure/sgf.py`（T-C07 用）、`infrastructure/logging_setup.py` | 职责分离，避免 persistence 膨胀；待评审确认 |
| D-A08 | 使用 Qt 非原生文件对话框 | 纯键盘自动化可测试且行为一致 |
