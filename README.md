# keyboard-go

纯键盘操作的桌面围棋游戏，使用 Python + PySide6 实现，通过 KataGo 引擎提供 AI 对手。

## 特性

- **纯键盘操作**：方向键移动光标、Enter 落子、P Pass、R 认输、Ctrl+Z 悔棋、空格打开菜单、Esc 取消；菜单与对话框均可用键盘操作。
- **完整围棋规则（阶段 C）**：多块同时提子、气与边界、禁着点、简单劫/位置超级劫（默认超级劫）、Pass、认输、终局本地数目计算。
- **本地数目计算**：中国规则数子法（活子 + 单方围空 + 白贴目），自动给出保守死子建议，终局可通过“调整死子”对话框手动勾选/取消并重算；复杂死活不依赖引擎即可完成。
- **本地 AI**：通过 GTP 协议调用 KataGo，AI 思考在后台线程执行，不阻塞界面；超时、进程崩溃/退出、非法响应会提示并回滚本轮人类落子，可重试。
- **人机对局状态机**：新对局、人机成组悔棋、认输、死子重算、保存/读取存档（JSON，`.kgsave.json`），以及 SGF 导入/导出（落子、终局结果与棋盘尺寸）。
- **完整棋盘尺寸**：9/13/19 路全部支持，键盘光标、绘制缩放与坐标输入按尺寸自适应。
- **配置持久化**：棋盘尺寸、贴目、难度、主题、KataGo 可执行文件/模型路径保存在用户配置目录。

## 环境要求

- Python >= 3.12（推荐 3.14）
- `PySide6-Essentials>=6.10`
- KataGo（人机对弈的 AI 落子必需；终局本地数目计算不依赖它。未配置或文件缺失时，窗口顶部会显示持续可见的警告横幅，状态栏显示「AI：未配置」；此时按 Enter 落子会因 AI 无法应手而按规则撤回，并显示错误横幅）

## 安装与运行

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev]"
.venv\Scripts\python.exe src\main.py
```

配置 KataGo 的三种方式（按优先级）：程序内「设置」对话框、环境变量 `KATAGO_EXE` / `KATAGO_MODEL` / `KATAGO_CONFIG`、默认值（`katago` / `model.bin.gz`；裸命令名也会通过 `PATH` 解析）。配置文件默认位于：

- Windows：`%APPDATA%\KeyboardGo\config.json`
- 其他系统：`~/.config/KeyboardGo/config.json`

当前实验环境已安装 KataGo v1.19.0（Eigen/CPU）与模型 `kata1-b18c384nbt-s9996604416-d4316597426.bin.gz` 到 `%APPDATA%\KeyboardGo\katago\`，并在 `%APPDATA%\KeyboardGo\config.json` 中写入对应的 `executable`、`model_path` 与 `config_path`（`default_gtp.cfg`）。如果启动时看到顶部警告，请按 Space 打开菜单 → 设置… 核对三条路径。

## 键盘操作

| 按键 | 功能 |
| --- | --- |
| 方向键 | 移动棋盘光标（长按可连续移动） |
| Enter / 小键盘 Enter | 确认落子 |
| P | Pass |
| R | 认输 |
| Ctrl+Z | 悔棋 |
| N | 新建对局 |
| S | 保存对局 |
| O | 打开存档 |
| 空格 | 打开/关闭键盘菜单覆盖层（继续、新建、打开、保存、设置、退出） |
| Tab | 把焦点切到菜单按钮 |
| Esc | 关闭菜单 / 取消非法提示 |

顶部菜单栏另提供“对局”菜单（新建/打开/保存/导入 SGF…/导出 SGF…/悔棋/停一手/认输/退出）、“设置”与“帮助”（操作说明）。

> 具体键位以 `src/keyboard_go/presentation/keyboard_controller.py` 的 `map_key` 为准（测试 `tests/gui/test_gui.py::test_keyboard_mapping_and_context` 覆盖主要映射）。

## 项目结构与架构

```text
src/
  main.py                      # 入口：组装依赖、启动 Qt 事件循环、后台任务线程
  keyboard_go/
    domain/                    # 纯规则层：棋盘、规则、对局状态、计分（不依赖 GUI/引擎）
    application/               # 应用层：GameSession、GameController、配置契约
    infrastructure/            # 基础设施层：GTP 客户端、KataGo 引擎适配、JSON 持久化、日志
    presentation/              # 展示层：BoardWidget、键盘控制器、主窗口、对话框
tests/
  unit/                        # 单元测试（domain/application/infrastructure）
  integration/                 # 集成测试（Controller + KataGoEngine + 模拟 GTP 桩）
  gui/                         # GUI 键盘流程与异步响应性测试
  stability/                   # 连续多盘混合操作稳定性测试
  architecture/                # 分层依赖约束检查（AST）
  acceptance/independent/      # 独立 JSON 规则用例（期望值独立手写）
docs/
  ARCHITECTURE.md              # 架构与分层约束
  TEST_PLAN.md                 # 测试策略、独立用例 schema 与验收映射
```

分层依赖约束：`domain` 不依赖上层；`application` 不依赖 infrastructure/presentation 与 PySide6；`presentation` 只依赖 application（经端口访问配置/引擎），不直接依赖 infrastructure。由 `tests/architecture/test_layer_rules.py` 自动校验。

## 测试与质量检查

```powershell
$env:QT_QPA_PLATFORM = "offscreen"   # 无头环境下跑 GUI 测试
.venv\Scripts\python.exe -m pytest -q
.venv\Scripts\python.exe -m ruff check src tests
.venv\Scripts\python.exe -m mypy src
```

- 独立规则用例位于 `tests/acceptance/independent/*.json`，由 `tests/unit/domain/test_rules_json_cases.py` 加载并参数化执行，运行时不调用被测实现生成期望值。
- 需要真实 KataGo 的端到端测试标记为 `real_engine`，默认跳过。

## 打包为独立应用

```powershell
.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean KeyboardGo.spec
```

产物为 `dist\KeyboardGo.exe`（单文件、Windowed，不包含 KataGo 本体与模型；运行时仍按设置/环境变量/默认路径查找 KataGo）。`build/`、`dist/` 属于构建产物，已由 `.gitignore` 忽略；`KeyboardGo.spec` 保存在仓库中用于复现构建。

### Linux / macOS

PyInstaller 不支持从 Windows 交叉编译到 Linux/macOS，因此仓库提供 `.github/workflows/build-cross-platform.yml`，在 GitHub Actions 的三个 runner 上分别构建并通过 offscreen 启动冒烟测试：

- `dist/KeyboardGo-linux-x86_64`：Ubuntu 24.04 x86_64 ELF；需要 glibc ≥ 2.34 与 `libegl1` 等 Qt 运行库（桌面版 Ubuntu 通常已具备；最小系统可执行 `sudo apt install libegl1 libgl1 libxkbcommon0 libdbus-1-3 libfontconfig1 libxcb-cursor0 libxkbcommon-x11-0`）。
- `dist/KeyboardGo-macos-arm64`：Apple Silicon（arm64）Mach-O 可执行文件。
- `dist/KeyboardGo-macos-x86_64`：Intel（x86_64）Mach-O 可执行文件。

macOS 二进制基于 PySide6 6.12.1（wheel 要求 macOS 14+），未做代码签名；首次运行按需 `chmod +x`，如被 Gatekeeper 拦截需在系统设置中允许或清除隔离属性。跨平台产物同样不包含 KataGo 本体与模型。

## 文档

- [SPEC.md](SPEC.md)：产品需求、非功能需求、技术约束与验收标准
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)：架构设计、分层契约与关键流程
- [docs/TEST_PLAN.md](docs/TEST_PLAN.md)：测试计划、独立 JSON 用例 schema、验收标准映射
- [tasklist.md](tasklist.md)：分阶段任务清单与进度
