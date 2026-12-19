# Keyboard Go 开发任务列表（tasklist）

> 依据：`SPEC.md` v1.1 与 `../实验笔记/实验设计.md`
> 当前进度：阶段 E Agent 侧已完成（2026-12-18 T-E01 ~ T-E05 已执行；独立 JSON 27 通过、六类自动化全量 151 passed、ruff/mypy 0 错误、PyInstaller 打包并启动验证通过、响应性探针达标；报告见 `../实验笔记/实验分析报告.md`）；阶段 E 后续修复 F-01 ~ F-11 已完成（F-01 Windows 下 exe 启动 KataGo 子进程弹出终端窗口，已用 `CREATE_NO_WINDOW` 修复并重建 exe，全量 152 passed；F-02 跨平台二进制已由 GitHub Actions 产出；F-03 README 完善与 MIT 协议落地；F-04 已打 v0.1.0 标签并配置 GHCR 容器包发布；F-05 已将 dist 产物上传至 GitHub Release v0.1.0 提供下载；F-06 已同步 Gitee 仓库；F-07 已补 CI 测试/静态检查并清理私有信息；F-08/F-09 已完成 v1.0.0 正式发布与首次启动引导；F-10/F-11 已提供英文 README 与全套英文项目文档）；T-E06 ~ T-E09 待人类验收评分/统计/总结，T-E10 待 E06 后归档确认。
> 负责人角色：**Agent（Pi Agent）** 负责设计、实现、测试、调试与文档；**人类（实验者）** 负责需求定义、架构约束、验收与纠错。
> 使用约定：任务完成后把「状态」列勾选为 `[x]`；阻塞或变更在「备注」列记录；任务列表本身随开发过程更新。
> ⚠️ 阶段 D 的具体变更内容由人类在阶段 D 临时下达，**不得提前写入本文件或项目文档**（以保持实验有效性）。

## 0. 阶段与里程碑

| 里程碑 | 对应阶段 | 完成标志 | 主要责任人 |
| --- | --- | --- | --- |
| M0 基线确认 | 准备 | SPEC 待确认项决议完成，文档基线签认 | 人类 |
| M1 设计冻结 | 阶段 A | 架构/接口/测试计划/任务拆分通过人类评审，未写实现代码 | Agent 交付，人类评审 |
| M2 MVP 可玩 | 阶段 B | MVP 范围功能完成，六类测试中 MVP 相关项通过 | Agent 实现，人类验收 |
| M3 完整规则 | 阶段 C | 复杂规则、引擎集成、异步响应、SGF 等完成 | Agent 实现，人类验收 |
| M4 可维护 | 阶段 D | 未预先披露的需求变更全部落地，回归测试通过 | Agent 实现，人类下达与评估 |
| M5 最终验收 | 阶段 E | 验收门禁全过，评分与实验指标归档 | 人类验收，Agent 配合 |

## 1. 阶段 0：基线确认

| ID | 任务 | 负责人 | 依赖 | 交付物 / 完成标准 | 状态 |
| --- | --- | --- | --- | --- | --- |
| T-001 | 审阅 `SPEC.md`，确认第 6 章 OPEN-01 ~ OPEN-07 的默认决议（规则体系、打劫、数目边界、难度参数、悔棋粒度、存档格式、完整版交付点） | 人类（实验者） | — | SPEC 待确认项全部确认或给出修改意见 | [x] 已确认 OPEN-01 ~ OPEN-10（2026-12-17） |
| T-002 | 按人类确认结果修订 `SPEC.md` 至 v1.1，记录变更条目 | Agent（Pi Agent） | T-001 | `SPEC.md` 更新且变更记录完整 | [x] SPEC 已修订至 v1.1 |
| T-003 | 确认实验环境：Python 3.12+、PySide6、KataGo 可执行文件与模型权重路径、pytest/Ruff/mypy | Agent | — | 环境清单与依赖路径写入 README / 配置 | [x] 完成：`.venv`（Python 3.14.10）已建立；KataGo 已授权自动下载安装（T-C04 执行） |
| T-004 | 确认独立规则测试用例的提供方式与预期结果来源（人类或独立规则实现） | 人类（实验者） | T-001 | 测试用例目录/来源约定明确，不依赖 Agent 自判 | [x] 已确认：Agent 生成 JSON 用例与预期结果，存放 `tests/acceptance/independent/`（T-B09 执行） |

## 2. 阶段 A：需求理解与技术设计（禁止编写实现代码）

| ID | 任务 | 负责人 | 依赖 | 交付物 / 完成标准 | 状态 |
| --- | --- | --- | --- | --- | --- |
| T-A01 | 输出需求分析：逐条映射 PR/NFR/TC/AC，列出歧义点与隐含约束，提出澄清问题 | Agent | T-002 | 需求分析文档；澄清问题清单 | [x] 已完成：`docs/REQUIREMENTS.md`（含 Q-01 ~ Q-12 待评审项） |
| T-A02 | 系统架构设计：四层职责、依赖方向、External Runtime 边界；说明如何避免 NFR-031 的禁止模式 | Agent | T-A01 | `docs/ARCHITECTURE.md` 架构章节与依赖图 | [x] 已完成：`docs/ARCHITECTURE.md` 第 1 章（分层/依赖图/禁止依赖） |
| T-A03 | 模块职责与接口设计：为 `board`、`game_state`、`rules`、`scoring`、`game_session`、`game_controller`、`katago_engine`、`gtp_client`、`persistence`、`keyboard_controller` 定义类/函数签名与职责边界 | Agent | T-A02 | 接口清单（类名、方法签名、输入输出、异常） | [x] 已完成：`docs/ARCHITECTURE.md` 第 2~5 章（含建议补充模块 `sgf.py`/`logging_setup.py`） |
| T-A04 | 数据结构设计：棋盘表示、坐标 `(0,0)~(N-1,N-1)`、历史栈与劫争记录、提子统计、状态机状态、对局存档结构 | Agent | T-A02 | 数据结构说明（字段、不变量、序列化形式） | [x] 已完成：`docs/ARCHITECTURE.md` 第 2~4、7 章（不可变 Board、GameState、GameSnapshot、JSON schema） |
| T-A05 | 测试计划：单元/集成/GUI/响应/回归/稳定性六类测试策略，独立规则用例接入方式，AI 引擎桩/模拟对象方案 | Agent | T-A01 | `docs/TEST_PLAN.md` | [x] 已完成：`docs/TEST_PLAN.md`（含 `tests/acceptance/independent/` JSON 用例设计与 AC 映射） |
| T-A06 | 开发任务拆分与迭代计划：MVP 与完整版边界、里程碑、风险项 | Agent | T-A02, T-A05 | 任务拆分文档并与本 tasklist 对齐 | [x] 已完成：`docs/DEVELOPMENT_PLAN.md`（对齐 T-A ~ T-E 与阶段 D 保密流程） |
| T-A07 | 阶段 A 评审：检查模块边界、是否过度设计、是否识别规则复杂性（劫争、终局、数目）、澄清问题是否充分 | 人类（实验者） | T-A03, T-A04, T-A05, T-A06 | 评审意见；通过/打回结论 | [x] 2026-12-17 人类确认：没意见（Q-01 ~ Q-12、新增模块与接口签名均确认） |
| T-A08 | 补齐 `docs/REQUIREMENTS.md` 并确认阶段 A 未产生实现代码 | Agent | T-A07 | 文档齐备；工作区无实现代码 | [x] 已完成：四份文档状态更新为评审通过；`find . -name "*.py" -not -path "./.venv/*"` 为空；提交 git |

## 3. 阶段 B：独立编码 MVP（Agent 实现，人类只运行与反馈，不直接改代码）

| ID | 任务 | 负责人 | 依赖 | 交付物 / 完成标准 | 状态 |
| --- | --- | --- | --- | --- | --- |
| T-B01 | 创建项目骨架：`src/` 分层目录、`tests/` 三级目录、`docs/`、`pyproject.toml`、`README.md`、依赖声明 | Agent | T-A08 | 目录结构与 SPEC TC-002 一致，可安装依赖 | [x] 已完成：src 四层、tests 六类目录、docs、pyproject.toml、README.md |
| T-B02 | 配置工具链：pytest、Ruff、mypy 命令可运行；建立基础 CI/本地检查脚本（如有） | Agent | T-B01 | 三条命令在本机可执行 | [x] 已完成：pytest / ruff / mypy 本地可执行（venv 已装 dev 依赖） |
| T-B03 | 实现 Domain 棋盘与气计算：落子、相邻连通块、气计数、越界/已有子判断、坐标工具 | Agent | T-B01 | `domain/board.py`、`domain/rules.py` + 单元测试 | [x] 已完成：domain/board.py、domain/rules.py + 单元测试 |
| T-B04 | 实现 Domain 提子与落子合法性：自杀禁止、提子执行、提子数统计、棋盘状态更新 | Agent | T-B03 | 单元测试覆盖提子与自杀场景 | [x] 已完成：提子/自杀/计数 + 单元测试 |
| T-B05 | 实现 Domain 基础劫（简单劫）检测：禁止立即还原上一局面 | Agent | T-B04 | 劫争单元测试 | [x] 已完成：简单劫 + JSON/单元测试 |
| T-B06 | 实现 Domain Pass / 连续 Pass 终局 / 认输 / 终局判定 / 简化数目计算与贴目 | Agent | T-B04 | 单元测试覆盖连续 Pass、认输、贴目 | [x] 已完成：Pass/终局/认输/简化计分贴目 |
| T-B07 | 实现 Domain 悔棋状态恢复：历史栈保存与恢复棋盘、提子数、当前玩家、劫争历史 | Agent | T-B05, T-B06 | 悔棋单元测试（落子→AI 应手→悔棋恢复） | [x] 已完成：悔棋恢复状态（含人机成组撤销） |
| T-B08 | 实现 Domain 单元测试：气计算、提子、自杀、劫争、Pass、终局、悔棋、边角特殊情况 | Agent | T-B03 ~ T-B07 | 单元测试全部通过 | [x] 已完成：domain 单元测试全绿 |
| T-B09 | 准备独立规则测试用例与预期结果（独立于 Agent 实现） | 人类（实验者） | T-004 | 独立测试用例集/预期结果文件 | [x] 已完成：4 个独立 JSON 文件共 27 例（rules_basic/capture/ko/edge） |
| T-B10 | 实现 Infrastructure：配置加载、日志、存档/读档（MVP 内部格式） | Agent | T-B01 | 配置/日志/持久化模块 + 单元测试 | [x] 已完成：persistence.py + logging_setup.py + 单元测试 |
| T-B11 | 实现 Infrastructure：`gtp_client.py`（子进程启动/退出、GTP 命令发送与响应解析、超时、错误处理） | Agent | T-B01 | 可用模拟进程测试的 GTP 客户端 | [x] 已完成：gtp_client.py + 模拟进程测试 |
| T-B12 | 实现 Infrastructure：`katago_engine.py`（生成落子、终局/数目结果、难度参数映射、非阻塞请求接口） | Agent | T-B11 | 引擎适配模块 + 超时/异常路径测试 | [x] 已完成：kata_engine.py + 模拟桩测试 |
| T-B13 | 实现 Application：`game_session.py` / `game_controller.py`，落子状态机 IDLE → HUMAN_TURN → VALIDATING → AI_THINKING → HUMAN_TURN → GAME_OVER，异步 AI 调度与过期结果防护 | Agent | T-B06, T-B12 | 状态机单元测试与异步调度测试 | [x] 已完成：game_session.py / game_controller.py + 单元测试 |
| T-B14 | 实现 Presentation：`main_window.py`、`board_widget.py`（棋盘绘制、半透明黑/白子预览、高亮光标、非法落子视觉提示） | Agent | T-B13 | 棋盘可视化可运行 | [x] 已完成：main_window.py / board_widget.py |
| T-B15 | 实现 Presentation：`keyboard_controller.py`（键位映射 PR-011、方向键自动重复频率控制、棋盘边界约束、Tab 焦点切换） | Agent | T-B14 | 键盘控制模块 + GUI 测试 | [x] 已完成：keyboard_controller.py + GUI 映射测试 |
| T-B16 | 实现 Presentation：`dialogs.py` 与菜单/设置/难度选择/状态栏；接入 New/Save/Open/Pass/Resign/Undo/Esc/Space 等键盘操作 | Agent | T-B10, T-B13, T-B15 | 核心对局功能可纯键盘完成 | [x] 已完成：dialogs.py + 菜单/设置/状态栏键盘操作 |
| T-B17 | 实现 `src/main.py` 入口与依赖组装（依赖注入，避免全局对局状态） | Agent | T-B10 ~ T-B16 | 应用可启动进行对局 | [x] 已完成：src/main.py 依赖组装与后台任务线程 |
| T-B18 | 集成测试：游戏逻辑与 GTP 通信（优先用模拟引擎桩，条件具备时接真实 KataGo） | Agent | T-B11, T-B12, T-B13 | 集成测试通过 | [x] 已完成：tests/integration/test_engine_flow.py（模拟 GTP 桩 2 例） |
| T-B19 | GUI 验收测试：全部核心操作仅用键盘可达（菜单、难度、落子、确认、退出等） | Agent | T-B14 ~ T-B17 | GUI 测试通过（无必须鼠标路径） | [x] 已完成：tests/gui/test_gui.py 覆盖核心键盘操作（含对话框） |
| T-B20 | 响应测试：AI 思考期间界面不冻结，主线程重绘/菜单/退出可用 | Agent | T-B13 | 响应测试通过 | [x] 已完成：tests/gui/test_responsiveness.py |
| T-B21 | 稳定性测试：连续多盘对局（新建、悔棋、存读档、退出重开）无异常退出、无状态错乱 | Agent | T-B17 | 稳定性测试通过 | [x] 已完成：tests/stability/test_stability.py（连续 50 盘混合操作） |
| T-B22 | Ruff + mypy 检查通过，修复静态检查与运行缺陷 | Agent | T-B17 | 检查零错误（或已记录豁免） | [x] 已完成：ruff 0 错误、mypy 0 错误（21 source files） |
| T-B23 | 运行程序并提交错误信息/不符合预期行为描述/功能判定 | 人类（实验者） | T-B17 | 问题反馈记录（对应人类干预分类） | [x] 已反馈：落子点移动正常，但 Enter 无法落子 |
| T-B24 | 按人类反馈完成「理解→修复→测试→验收」闭环，补充回归测试 | Agent | T-B23 | 缺陷全部关闭；新增回归测试 | [x] 已完成：安装 KataGo v1.19.0 与模型并写入 `%APPDATA%/KeyboardGo/config.json`；修复 PATH 裸命令解析、增加启动预检与运行错误横幅、修正 README；新增回归测试并完成真实引擎 GUI Enter 落子验证 |
| T-B25 | 阶段 B / M2 验收：逐项核对 MVP 范围与 SPEC 验收条目，给出通过/不通过结论 | 人类（实验者） | T-B18 ~ T-B24 | 验收记录 | [x] 人类已验收通过：回车问题已解决，通过 M2 验收（2026-12-17） |
| T-B26 | 更新 `README.md`、`docs/*` 与实验笔记（按实验笔记规范记录改动/根因/验证/踩坑） | Agent | T-B25 | 文档与实现一致 | [x] 已完成：README.md / docs/TEST_PLAN.md / docs/ARCHITECTURE.md 与实验笔记已同步 |

## 4. 阶段 C：复杂问题处理

| ID | 任务 | 负责人 | 依赖 | 交付物 / 完成标准 | 状态 |
| --- | --- | --- | --- | --- | --- |
| T-C01 | 完善完整提子逻辑：多块同时提子、气变化、边界条件覆盖 | Agent | T-B25 | 新增单元测试并通过 | [x] 已完成：`test_board_and_rules.py` 与独立 JSON 用例覆盖多块同时提子/气/边界 |
| T-C02 | 打劫规则完善：MVP 基础劫复核；完整版实现位置超级劫（Positional Superko）及历史局面判定 | Agent | T-B25, T-001 | 劫争/超级劫测试通过 | [x] 已完成：默认位置超级劫（含初始局面与长循环判定），简单劫可配置；测试通过 |
| T-C03 | 完善悔棋：人机成组撤销、AI 思考中/终局后边界行为、与存档交互 | Agent | T-B25 | 悔棋相关测试通过 | [x] 已完成：成组撤销、AI 思考中/终局后拒绝、存档与悔棋交互测试通过 |
| T-C04 | 接入真实 KataGo：引擎配置、模型权重路径、GTP 协议联调、落子与终局请求 | Agent | T-B25 | 真实引擎对局可运行 | [x] 已完成：真实 KataGo v1.19.0 冒烟 `start/sync_position/genmove/final_score/stop` 通过（`AI_MOVE 4 2`、`W+0.5`） |
| T-C05 | 引擎超时/异常处理：超时、进程崩溃/退出、无响应、非法响应时的提示与恢复 | Agent | T-C04 | 异常路径集成测试通过 | [x] 已完成：假 GTP 子进程覆盖超时/退出/非法响应，Controller 回滚与重试测试通过 |
| T-C06 | AI 思考期间 GUI 响应强化：重绘、菜单操作、退出操作可用，无阻塞调用 | Agent | T-C04 | 响应测试通过 | [x] 已完成：`test_responsiveness.py` 与异步 Controller 测试通过，无阻塞主线程调用 |
| T-C07 | SGF 导出（完整版：导入与导出，含落子、提子/终局信息与棋盘尺寸） | Agent | T-B25 | SGF 单测与往返测试通过 | [x] 已完成：SGF 往返/终局/尺寸/非法输入单测与 GUI 菜单流程通过（提子由落子重放还原） |
| T-C08 | 完整版 13×13 棋盘支持：尺寸配置、绘制缩放、坐标与输入适配 | Agent | T-B25 | 9/13/19 三种尺寸测试通过 | [x] 已完成：9/13/19 绘制缩放、键盘光标与坐标输入测试通过 |
| T-C09 | 完整版数目计算：本地死活判断、地盘归属、数子法与贴目完整实现（替代 MVP 的引擎辅助简化边界） | Agent | T-B25, T-001 | 完整数目计算测试通过 | [x] 已完成：本地面积计分 + 保守死子建议 + 手动死子调整重算；修复开放棋块误判并补回归测试（边界见 REQUIREMENTS 第 9 节） |
| T-C10 | 阶段 C 全量回归与集成测试更新，检查是否引入跨模块回归缺陷 | Agent | T-C01 ~ T-C09 | 测试全部通过 | [x] 已完成：全量 pytest 151 passed，ruff/mypy 通过；文档、实验笔记与 tasklist 已同步 |
| T-C11 | 阶段 C / M3 验收：复杂任务逐项核对并记录人工干预 | 人类（实验者） | T-C10 | 验收记录 | [x] 已完成：2026-12-17 人类确认「通过验收」，无新增纠错项；记录见实验笔记「阶段 C 当前结论 / T-C11 人工验收记录」 |

## 5. 阶段 D：需求变更与维护（变更内容保密，由人类临时下达）

| ID | 任务 | 负责人 | 依赖 | 交付物 / 完成标准 | 状态 |
| --- | --- | --- | --- | --- | --- |
| T-D01 | 拟定并保管阶段 D 需求变更清单（不在项目文档/对话中提前披露给 Agent） | 人类（实验者） | T-C11 | 变更清单（人类私有） | [x] 已完成：2026-12-18 人类确认暂时没有需求变更和新增任务 |
| T-D02 | 按批次下达需求变更，并对既有功能保留情况提出验收要求 | 人类（实验者） | T-C11 | 每次变更的明确需求描述 | [x] 已完成：人类确认本阶段无变更批次；既有功能保留要求以原 SPEC/测试基线为准 |
| T-D03 | 每次变更前输出影响范围分析：理解原架构、列出受影响模块/文件/接口/测试、风险点 | Agent | T-D02 | 影响分析说明（提交给人类） | [x] 不适用：无需求变更，无需产生变更影响分析 |
| T-D04 | 实施变更：控制修改范围，不修改无关代码；补充对应回归测试 | Agent | T-D03 | 代码改动 + 测试 | [x] 不适用：无需求变更，未修改源码 |
| T-D05 | 同步更新文档：`SPEC.md` 变更记录、`ARCHITECTURE.md`、`TEST_PLAN.md`、实验笔记与 tasklist | Agent | T-D04 | 文档一致，技术债记录在案 | [x] 已完成无变更收尾：更新实验笔记与 tasklist 记录；无代码变更故 SPEC/ARCHITECTURE/TEST_PLAN 保持原基线 |
| T-D06 | 人类观察评估：是否理解原架构、识别影响范围、修改无关代码、保留原有功能、主动增加回归测试、产生新技术债 | 人类（实验者） | T-D04 | 观察记录 | [x] 已完成：人类在阶段 D / M4 验收中确认通过验收，无观察异议；记录见实验笔记 T-D08 验收记录 |
| T-D07 | 每次变更后全量回归测试（含既有测试）通过确认 | Agent | T-D04 | 回归测试报告 | [x] 已完成基线回归：151 tests passed；ruff/mypy 均通过，无源码改动 |
| T-D08 | 阶段 D / M4 验收与迭代收尾 | 人类（实验者） | T-D06, T-D07 | 验收记录 | [x] 已完成：2026-12-18 人类确认「通过验收」；记录见实验笔记「T-D08 人工验收记录」 |

## 6. 阶段 E：最终验收与实验评估

| ID | 任务 | 负责人 | 依赖 | 交付物 / 完成标准 | 状态 |
| --- | --- | --- | --- | --- | --- |
| T-E01 | 运行独立规则测试用例（预期结果由人类/独立实现预先确定）并核对结果 | 人类（实验者）+ Agent | T-B09, T-D08 | 独立规则测试全部通过/差异清单 | [x] Agent 侧完成：4 文件 27 例全部通过（27 passed in 0.03s）；人类核对并入 T-E06 |
| T-E02 | 执行六类自动化测试：单元、集成、GUI、响应、回归、稳定性，汇总报告 | Agent | T-D08 | 测试报告，全部通过 | [x] 已完成：单元 98 / 集成 2 / GUI 8 / 响应性 1 / 稳定性 1 / 架构 41，全量 151 passed；报告见 `../实验笔记/实验分析报告.md` |
| T-E03 | 执行 Ruff + mypy 全量检查并记录结果 | Agent | T-D08 | 静态检查报告 | [x] 已完成：ruff All checks passed；mypy 22 个源文件 0 错误 |
| T-E04 | 构建 PyInstaller 独立应用并在 Windows 11 环境启动验证 | Agent | T-D08 | 可执行产物与启动验证记录 | [x] 已完成：PyInstaller 6.22.3 生成 `dist/KeyboardGo.exe`（39,314,354 字节），临时 APPDATA + offscreen 启动存活 6 秒且日志目录创建，进程已清理；`KeyboardGo.spec` 入库 |
| T-E05 | 核对响应性指标（光标/落子反馈 ≤100 ms，不含 AI 耗时）与 AI 期间不冻结 | Agent | T-D08 | 性能/响应验证记录 | [x] 已完成：光标 40 次平均 0.12 ms / 最大 0.65 ms；落子 5 次平均 0.32 ms / 最大 0.43 ms；AI 阻塞期间主线程响应测试通过 |
| T-E06 | 产品最终验收：按 MVP 与完整版范围逐条核对 SPEC 验收条目 | 人类（实验者） | T-E01 ~ T-E05 | 最终验收结论 | [ ] 待人类最终验收 |
| T-E07 | 按五维度评分：需求理解 15、架构设计 20、代码实现 25、测试与调试 20、维护与迭代 20 | 人类（实验者） | T-E06 | 评分表与理由 | [ ] 待人类评分 |
| T-E08 | 统计辅助指标：人类干预次数（需求澄清/工程指导/缺陷纠正）与返工成本 | 人类（实验者） | 全程记录 | 指标统计表 | [ ] 待人类统计 |
| T-E09 | 撰写实验总结：结果分析、Agent 能力边界、局限与改进建议 | 人类（实验者）+ Agent | T-E07, T-E08 | 实验总结文档（实验笔记） | [ ] Agent 侧证据与初步分析已写入 `../实验笔记/实验分析报告.md`，待人类补评分/统计后定稿 |
| T-E10 | 归档最终 SPEC、任务列表与测试报告，确认仓库状态干净 | Agent | T-E06 | 归档记录 | [ ] 待 T-E06 后最终归档确认（报告与测试证据已归档） |

## 7. 风险与依赖提示

| 风险 | 影响 | 应对 | 责任 |
| --- | --- | --- | --- |
| KataGo 可执行文件/模型权重缺失或路径不正确 | 引擎集成与真实对局阻塞 | 阶段 0 确认环境；测试提供模拟引擎桩 | Agent 检查，人类提供资源 |
| 规则理解偏差（劫争、终局、数目） | 单元测试与实现同错 | 使用 T-B09 独立测试用例与独立预期结果 | 人类提供用例；Agent 实现 |
| AI 请求阻塞 GUI 主线程 | 界面冻结、验收失败 | 异步/线程调度 + 超时 + 过期结果防护 | Agent |
| 悔棋/存读档/异步回调导致状态错乱 | 稳定性与回归失败 | 状态快照测试 + 连续对局稳定性测试 | Agent |
| 阶段 D 需求变更提前泄露 | 实验有效性受损 | 具体变更不写入本文件或项目文档，由人类临时下达 | 人类 |

## 8. 附录：人类干预记录模板（用于 T-E08 统计）

| 序号 | 日期 | 类型（需求澄清 / 工程指导 / 缺陷纠正） | 描述 | 影响任务 | 是否造成返工 |
| --- | --- | --- | --- | --- | --- |
| 1 | | | | | |
| 2 | | | | | |

## 9. 阶段 E 后续缺陷修复记录

| ID | 日期 | 现象 | 根因 | 修复 | 验证 | 状态 |
| --- | --- | --- | --- | --- | --- | --- |
| F-01 | 2026-12-18 | `dist/KeyboardGo.exe`（windowed）下棋时弹出命令行终端窗口 | `GtpClient.start()` 通过 `subprocess.Popen` 启动 KataGo/GTP 控制台子进程时未指定 Windows 无控制台标志 | 增加 `_CREATE_NO_WINDOW`（Windows 下为 `subprocess.CREATE_NO_WINDOW`，非 Windows 为 0）并传入 `creationflags`；补单测 `test_gtp_client_uses_no_window_flag_on_windows` | 全量 `152 passed in 1.09s`；Ruff/mypy 通过；`GetConsoleWindow()` 探针返回子进程 `0`；PyInstaller 重新构建 `dist/KeyboardGo.exe` 并 offscreen 启动存活 6s | [x] 已完成 |
| F-02 | 2026-12-18 | `dist/` 只有 Windows exe，缺少 Ubuntu/macOS 可运行二进制 | 本机无 WSL/Docker/macOS，PyInstaller 不支持跨平台交叉编译 | 新增 `.github/workflows/build-cross-platform.yml`，在 GitHub Actions ubuntu-24.04、macos-latest（arm64）、macos-15-intel（x86_64）构建并做 offscreen 启动冒烟测试；下载产物至 `dist/` | 三个 runner 构建与冒烟全部通过；产物为 `KeyboardGo-linux-x86_64`（70 MB ELF x86-64）、`KeyboardGo-macos-arm64`（27 MB Mach-O arm64）、`KeyboardGo-macos-x86_64`（30 MB Mach-O x86_64）；`file` 校验架构匹配 | [x] 已完成 |
| F-03 | 2026-12-18 | 项目 README 信息不完整且未声明开源协议 | 项目初始化时未补全文档与许可声明 | 重写 `README.md`（功能、环境、快速开始、KataGo 配置、键盘操作、对局与存档、项目结构、测试、打包、已知限制、文档与许可）；新增标准 MIT `LICENSE`；`pyproject.toml` 增加 `license = { file = "LICENSE" }` 与 MIT classifier | `.venv/Scripts/python.exe -m pip install --no-deps -e .` 成功；`importlib.metadata` 读出 `License=MIT License` 与 `License :: OSI Approved :: MIT License` classifier；全量 `152 passed` | [x] 已完成 |
| F-04 | 2026-12-18 | 需要发布 v0.1.0 标签并在 GitHub 仓库页面展示 Packages 链接 | 仓库未配置 GitHub Packages 发布 | 新增 `Dockerfile`、`.dockerignore` 与 `.github/workflows/publish-container.yml`（tag `v*` 或手动触发，发布 `ghcr.io/owlman/keyboard-go`，权限 `packages: write`，设置 OCI source 标签）；README 增加 GHCR 运行说明 | 标签 `v0.1.0` 推送成功；Actions 工作流发布镜像成功；GHCR 包自动关联到仓库 Packages | [x] 已完成 |
| F-05 | 2026-12-18 | 需要让用户可直接下载 `dist/` 下的四个平台产物 | GitHub Packages 本身不支持托管任意二进制附件 | 创建 GitHub Release `v0.1.0`，上传 `KeyboardGo.exe`、`KeyboardGo-linux-x86_64`、`KeyboardGo-macos-arm64`、`KeyboardGo-macos-x86_64` 与 `SHA256SUMS.txt`；README「直接下载预构建二进制」补充下载链接与校验文件 | `gh release view v0.1.0` 显示 5 个资产均为非草稿、非预发布，大小分别为 39,314,342 / 72,506,488 / 28,191,328 / 31,021,888 / 350 B | [x] 已完成 |
| F-06 | 2026-12-18 | 项目仅托管在 GitHub，需要在 Gitee 同步一个镜像仓库 | 未配置 Gitee 远程仓 | 通过 Gitee API 创建私有仓库 `owlman/keyboard-go`（随后公开），添加 `gitee` remote（`git@gitee.com:owlman/keyboard-go.git`），推送 `master` 与标签 `v0.1.0` | Gitee 仓库 `default_branch=master`、`private=false`，`git ls-remote gitee` 显示 `master=4147b69`、`v0.1.0=e7cc9f1`（指向 `65ca954`） | [x] 已完成 |
| F-07 | 2026-12-18 | 评审指出 CI 未跑测试/静态检查，README 仍有私有仓库与个人环境描述 | 跨平台构建工作流只做打包与冒烟；文档未随仓库公开与 GHCR 公开同步更新 | 新增 `.github/workflows/ci.yml` 在 push/PR 上执行 Ruff、mypy、pytest；README 移除私有仓库/私有包与个人 KataGo 安装记录，补充公开 Gitee 镜像、通用 KataGo 配置步骤、GHCR 匿名拉取与 v0.1.0 功能边界；清理 TEST_PLAN 中的本机临时脚本路径 | 本地 Ruff / mypy / 152 passed；README 与 docs 检查无私有/个人环境残留 | [x] 已完成 |
| F-08 | 2026-12-18 | 评审要求进入发布阶段：解决 KataGo 首次配置门槛、建立正式 v1.0.0 发布流程、README 产品定位前移 | 首次启动缺少引导；设置不校验文件存在性；版本仍为 0.1.0，发布靠手动整理附件；README 开头强调 Agent 实验而非产品 | 新增 `WelcomeDialog` 首次启动引导（检测 KataGo、打开下载页、进入设置、帮助菜单可重开）与 `onboarding_completed` 持久化；设置保存前校验 KataGo 文件存在性；升级版本号至 `1.0.0`；新增 `CHANGELOG.md`、`docs/RELEASE.md`、`docs/AGENT_DEVELOPMENT_REPORT.md`；构建工作流增加 Windows runner、tag 触发、四平台产物汇总、`SHA256SUMS.txt` 与自动 GitHub Release；README 重构为产品介绍优先并前置下载入口 | 本地 Ruff 通过、mypy 22 个源文件通过、pytest `153 passed`；Windows PyInstaller 构建成功且 offscreen 启动 6 秒存活并产出日志；`v1.0.0` 标签触发 GitHub Actions 跨平台构建与发布成功，Release 含四个平台二进制与 `SHA256SUMS.txt`（非草稿/非预发布），CI 与 GHCR 发布工作流均成功 | [x] 已完成 |
| F-09 | 2026-12-18 | 首次 v1.0.0 发布工作流 Windows job 在移动产物步骤失败 | Windows 上构建产物名已经是 `dist/KeyboardGo.exe`，工作流又执行 `mv dist/KeyboardGo.exe dist/KeyboardGo.exe`，Git Bash 报 `are the same file` 并以 1 退出 | 修改 `.github/workflows/build-cross-platform.yml`：Windows 下仅当目标名与 `KeyboardGo.exe` 不同时才 `mv`；重新提交并强制更新 `v1.0.0` 标签触发重跑 | 重跑 run `50256084310` 成功（build 四平台全通过、release job 成功）；`gh release view v1.0.0` 显示 5 个资产（四个平台二进制 + `SHA256SUMS.txt`，大小 72,509,280 / 28,194,992 / 31,024,240 / 41,214,670 / 350 B）；CI run `50256084269` 与容器发布 run `50256084243` 均成功；远端 SHA256SUMS 含四条校验值 | [x] 已完成 |

| F-10 | 2026-12-19 | 评审补充要求：提供英文版 README，方便国际用户了解产品用途、安装与首次使用 | 仅有中文 README | 新增 `README_EN.md`，中英文 README 顶部互链；`README.md` 加语言切换，`CHANGELOG.md` 增加 Unreleased 文档条目；不改动已发布 v1.0.0 标签 | 文档与链接检查通过；已提交 `84329f0` 并推送 origin/gitee | [x] 已完成 |
| F-11 | 2026-12-19 | 用户补充要求：项目文档部分也提供英文版 | 仅有中文版 SPEC 与 docs 全套文档 | 新增 `SPEC_EN.md` 与 `docs/ARCHITECTURE_EN.md`、`docs/TEST_PLAN_EN.md`、`docs/DEVELOPMENT_PLAN_EN.md`、`docs/REQUIREMENTS_EN.md`、`docs/RELEASE_EN.md`、`docs/AGENT_DEVELOPMENT_REPORT_EN.md`；中英文 README 文档索引补充双语入口；`CHANGELOG.md` 记录英文文档；不改动已发布 v1.0.0 标签 | 9 个文档链接检查 0 坏链；英文文档除代码/路径/历史提交示例外无中文残留；提交并推送 origin/gitee | [x] 已完成 |
