# keyboard-go

[English](README_EN.md) | [简体中文](README.md)

[![CI](https://github.com/owlman/keyboard-go/actions/workflows/ci.yml/badge.svg)](https://github.com/owlman/keyboard-go/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/owlman/keyboard-go)](https://github.com/owlman/keyboard-go/releases)
[![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Qt](https://img.shields.io/badge/Qt-PySide6-41CD52?logo=qt&logoColor=white)](https://doc.qt.io/qtforpython-6/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**键盘围棋 Keyboard Go** 是一款纯键盘操作的桌面围棋游戏：方向键移动光标、Enter 落子、空格打开菜单，不用鼠标也能完成对局、存档与设置。内置 9 / 13 / 19 路棋盘、完整围棋规则、本地数目计算，并通过 KataGo 引擎提供三档 AI 对手。

面向希望不离开键盘就能下围棋的玩家，也适合作为一款轻量、可离线运行的桌面围棋练习工具。

源码托管于 [GitHub](https://github.com/owlman/keyboard-go) 与 [Gitee 镜像](https://gitee.com/owlman/keyboard-go)（均为公开仓库；正式 Release 附件与 GHCR 镜像发布在 GitHub）。

## 直接下载（v1.0.0）

无需安装 Python，从 [v1.0.0 Release](https://github.com/owlman/keyboard-go/releases/tag/v1.0.0) 下载对应平台的可执行文件即可开始：

| 产物 | 目标平台 | 下载 |
| --- | --- | --- |
| `KeyboardGo.exe` | Windows x64（单文件 Windowed） | [下载](https://github.com/owlman/keyboard-go/releases/download/v1.0.0/KeyboardGo.exe) |
| `KeyboardGo-linux-x86_64` | Ubuntu 24.04 x86_64（glibc ≥ 2.34） | [下载](https://github.com/owlman/keyboard-go/releases/download/v1.0.0/KeyboardGo-linux-x86_64) |
| `KeyboardGo-macos-arm64` | macOS Apple Silicon（macOS 14+） | [下载](https://github.com/owlman/keyboard-go/releases/download/v1.0.0/KeyboardGo-macos-arm64) |
| `KeyboardGo-macos-x86_64` | macOS Intel（macOS 14+） | [下载](https://github.com/owlman/keyboard-go/releases/download/v1.0.0/KeyboardGo-macos-x86_64) |

校验文件：[SHA256SUMS.txt](https://github.com/owlman/keyboard-go/releases/download/v1.0.0/SHA256SUMS.txt)。更新内容见 [CHANGELOG.md](CHANGELOG.md)。

> 所有二进制均**不包含 KataGo 本体与模型**，运行时仍需按下一节配置引擎。Linux 最小系统可安装以下运行库：

```bash
sudo apt install libegl1 libgl1 libxkbcommon0 libdbus-1-3 libfontconfig1 libxcb-cursor0 libxkbcommon-x11-0
```

macOS 二进制未做代码签名，首次运行按需 `chmod +x`；如被 Gatekeeper 拦截，需在系统设置中允许或清除隔离属性。

## 首次启动与配置 KataGo

首次启动程序会显示「欢迎使用键盘围棋」引导：

- 介绍基本操作与产品用途；
- 自动检测 KataGo 可执行文件、模型文件与可选配置文件是否就绪；
- 提供「打开 KataGo 下载页」按钮，以及「配置 KataGo…」按钮直接进入设置对话框；
- 可选择「稍后再说」先进入主界面；之后可从「帮助 → 首次使用引导…」重新打开引导。

在设置对话框中分别选择可执行文件、模型文件和可选配置文件后，程序会校验这些文件是否存在；如有缺失会指出具体缺失项并阻止保存。保存成功后顶部警告消失、状态栏显示「AI：就绪」即配置完成。

### 手动配置方式

配置优先级从高到低为：程序内「设置」对话框 → 环境变量 → 默认值。

| 配置项 | 环境变量 | 默认值 | 说明 |
| --- | --- | --- | --- |
| 可执行文件 | `KATAGO_EXE` | `katago` | 裸命令名会通过 `PATH` 解析 |
| 模型文件 | `KATAGO_MODEL` | `model.bin.gz` | KataGo 网络权重路径 |
| 引擎配置 | `KATAGO_CONFIG` | 空 | GTP 配置文件（如 `default_gtp.cfg`） |

也可以直接编辑用户配置文件：

- Windows：`%APPDATA%\KeyboardGo\config.json`
- Linux / macOS：`~/.config/KeyboardGo/config.json`

配置 JSON 示例（以下为 Windows 路径写法，Linux / macOS 请替换为实际绝对路径）：

```json
{
  "engine": {
    "executable": "C:\\path\\to\\katago.exe",
    "model_path": "C:\\path\\to\\model.bin.gz",
    "config_path": "C:\\path\\to\\default_gtp.cfg",
    "startup_timeout_s": 10.0,
    "move_timeout_s": 30.0,
    "score_timeout_s": 30.0
  },
  "board_size": 19,
  "komi": 7.5,
  "difficulty": "normal",
  "theme": "classic",
  "onboarding_completed": true
}
```

手动准备引擎的步骤如下：

1. 从 [KataGo Releases](https://github.com/lightvector/KataGo/releases) 下载对应平台的可执行文件，并按 [KataGo 官方文档](https://github.com/lightvector/KataGo#compiling-and-running-katago) 准备网络权重（`.bin.gz` / `.txt.gz`）与 GTP 配置文件（可参考官方 `default_gtp.cfg`）。
2. 启动游戏，在首次启动引导中点击「配置 KataGo…」，或按 Space 打开菜单 → 设置…，分别填写可执行文件、模型文件与配置文件路径；也可以使用环境变量 `KATAGO_EXE` / `KATAGO_MODEL` / `KATAGO_CONFIG`，或直接编辑 `config.json`。
3. 返回主界面后确认顶部警告消失、状态栏显示 “AI：就绪” 即配置成功；若仍显示 “AI：未配置”，请核对文件路径是否可访问。

> KataGo 未配置或文件缺失时，窗口顶部会显示持续可见的警告横幅，状态栏显示「AI：未配置」；此时按 Enter 落子会因 AI 无法应手而按规则撤回，并显示错误横幅。

## 功能概览

- **纯键盘操作**：方向键移动光标、Enter 落子、P Pass、R 认输、Ctrl+Z 悔棋、空格打开菜单、Esc 取消；菜单、设置与对话框均可仅用键盘完成。
- **完整围棋规则**：9/13/19 路棋盘，支持多块同时提子、气与边界、禁着点、简单劫/位置超级劫（默认超级劫）、Pass、认输与终局。
- **本地数目计算**：中国规则数子法（活子 + 单方围空 + 白贴目），自动给出保守死子建议；终局可在「调整死子」对话框中手动勾选/取消并重算，不依赖引擎即可完成。
- **KataGo 人机对弈**：通过 GTP 协议调用 KataGo，AI 思考在后台线程执行，不阻塞界面；超时、进程崩溃/退出或非法响应会提示并回滚本轮人类落子，可重试。
- **对局与存档**：新对局、人机成组悔棋、认输、死子重算；JSON 存档（`.kgsave.json`）与 SGF 导入/导出（落子、终局结果与棋盘尺寸）。
- **配置持久化**：棋盘尺寸、贴目、难度、主题、KataGo 可执行文件/模型/配置路径保存在用户配置目录；首次引导完成状态也会保存。
- **主题与难度**：经典 / 高对比度两套棋盘配色；简单 / 普通 / 困难三档 AI 难度（通过 KataGo `maxVisits` 与 `maxTime` 控制）。

## 环境要求

| 组件 | 要求 |
| --- | --- |
| Python | >= 3.12（推荐 3.14，仅从源码运行需要） |
| Qt 绑定 | `PySide6-Essentials>=6.10` |
| AI 引擎 | KataGo（人机对弈必需；本地终局数目计算不依赖它） |

## 从源码运行

Windows（PowerShell）：

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev]"
.venv\Scripts\python.exe src\main.py
```

Linux / macOS：

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
.venv/bin/python src/main.py
```

只运行游戏本身而不需要开发工具时，可将 `".[dev]"` 改为 `"."`。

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

顶部菜单栏另提供「对局」菜单（新建/打开/保存/导入 SGF…/导出 SGF…/悔棋/停一手/认输/退出）、「设置」与「帮助」（首次使用引导、操作说明）。

> 具体键位以 `src/keyboard_go/presentation/keyboard_controller.py` 的 `map_key` 为准（`tests/gui/test_gui.py::test_keyboard_mapping_and_context` 覆盖主要映射）。

## 对局与存档说明

- **规则**：采用中国规则数子法，默认黑贴 7.5 目；位置超级劫（Positional Superko）为默认劫争规则。
- **终局**：双方连续 Pass 后进入终局；本地数目计算给出保守死子建议，可在「调整死子」对话框中修正后重算结果。
- **悔棋**：支持人机成组悔棋，撤销一轮人类落子与 AI 应手。
- **存档格式**：`.kgsave.json` 保存配置、落子序列、死子标记与终局结果，存档内 `schema_version` 为 1；SGF 导入/导出保留落子、终局结果与棋盘尺寸。
- **AI 异常处理**：AI 思考超时、KataGo 进程退出/崩溃或返回非法响应时，界面提示错误、回滚本轮人类落子，可重新落子重试。

## 项目结构与架构

```text
src/
  main.py                      # 入口：组装依赖、启动 Qt 事件循环、后台任务线程
  keyboard_go/
    domain/                    # 纯规则层：棋盘、规则、对局状态、计分（不依赖 GUI/引擎）
    application/               # 应用层：GameSession、GameController、配置契约
    infrastructure/            # 基础设施层：GTP 客户端、KataGo 引擎适配、JSON 持久化、日志、SGF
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
  RELEASE.md                   # 版本发布流程与产物校验
  AGENT_DEVELOPMENT_REPORT.md  # 开发背景与 Agent 编程实验报告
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
- GUI 测试在无头环境需设置 `QT_QPA_PLATFORM=offscreen`。
- CI（`.github/workflows/ci.yml`）在 push / pull request 时自动执行 Ruff、mypy 与 pytest；版本标签 `v*` 会触发跨平台构建并自动发布 GitHub Release。

## 打包为独立应用

构建产物不纳入版本控制（`.gitignore` 已忽略 `build/`、`dist/`）。

### Windows

```powershell
.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean KeyboardGo.spec
```

产物为 `dist\KeyboardGo.exe`（单文件、Windowed，不包含 KataGo 本体与模型）。`KeyboardGo.spec` 保存在仓库中用于复现构建。

### Linux / macOS

PyInstaller 不支持从 Windows 交叉编译到 Linux/macOS，因此仓库提供 `.github/workflows/build-cross-platform.yml`，在 GitHub Actions 的 `ubuntu-24.04`、`macos-latest`（arm64）、`macos-15-intel`（x86_64）三个 runner 上分别构建，并在 `QT_QPA_PLATFORM=offscreen` 下启动二进制 6 秒做冒烟测试，随后上传 artifact；推送 `v*` 标签时还会汇总四个平台二进制、生成 `SHA256SUMS.txt` 并创建 GitHub Release。完整流程见 [docs/RELEASE.md](docs/RELEASE.md)。

- `dist/KeyboardGo-linux-x86_64`：Ubuntu 24.04 x86_64 ELF
- `dist/KeyboardGo-macos-arm64`：Apple Silicon Mach-O
- `dist/KeyboardGo-macos-x86_64`：Intel Mach-O

### 容器镜像（GitHub Packages / GHCR）

仓库在推送 `v*` 标签或手动触发时，通过 `.github/workflows/publish-container.yml` 将应用发布为 GitHub Container Registry 镜像，并自动关联到本仓库的 Packages：

- `ghcr.io/owlman/keyboard-go:1.0.0`
- `ghcr.io/owlman/keyboard-go:latest`

镜像基于 Debian Bookworm + Python 3.12，内置 Qt/XCB 运行库；适用于 Linux 桌面环境通过 X11 共享显示运行，需要挂载本机 KataGo 目录并在配置中指向容器内路径：

```bash
docker run --rm \
  -e DISPLAY="$DISPLAY" \
  -v /tmp/.X11-unix:/tmp/.X11-unix \
  -v "$HOME/.config/KeyboardGo:/root/.config/KeyboardGo" \
  ghcr.io/owlman/keyboard-go:1.0.0
```

若 X11 拒绝连接，可在宿主机执行 `xhost +local:docker` 临时放行。镜像为公开包，可直接拉取：`docker pull ghcr.io/owlman/keyboard-go:1.0.0`。Windows/macOS 桌面用户仍建议直接使用 Release 中的原生可执行文件，而不是容器。

## 已知限制

- 二进制不打包 KataGo 与模型，必须另行安装并配置；首次启动引导与设置校验会协助定位缺失文件，但不会自动下载引擎。
- 本地数目计算对复杂死活采用保守建议，最终结果可能需要用户在「调整死子」中手动修正。
- 无 KataGo 时只能进行本地规则与终局数目操作，无法进行人机对弈。
- macOS 构建基于 PySide6 6.12.1（要求 macOS 14+），未签名，不提供公证。
- 当前版本（v1.0.0）仅支持 9 / 13 / 19 路棋盘、中国规则数子与简单 / 普通 / 困难三档 AI 难度；暂不支持读秒、复盘分析与网络对战。
- 界面文案以中文为主，文档提供中英文版本。

## 文档

### 中文文档

- [CHANGELOG.md](CHANGELOG.md)：版本更新日志
- [SPEC.md](SPEC.md)：产品需求、非功能需求、技术约束与验收标准
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)：架构设计、分层契约与关键流程
- [docs/TEST_PLAN.md](docs/TEST_PLAN.md)：测试计划、独立 JSON 用例 schema、验收标准映射
- [docs/DEVELOPMENT_PLAN.md](docs/DEVELOPMENT_PLAN.md)：分阶段开发计划、里程碑与风险
- [docs/REQUIREMENTS.md](docs/REQUIREMENTS.md)：需求分析与澄清问题记录
- [docs/RELEASE.md](docs/RELEASE.md)：版本发布流程、下载入口与校验说明
- [docs/AGENT_DEVELOPMENT_REPORT.md](docs/AGENT_DEVELOPMENT_REPORT.md)：开发背景与 Agent 编程能力验证实验记录
- [tasklist.md](tasklist.md)：分阶段任务清单与进度
- [LICENSE](LICENSE)：MIT 开源协议

### English Documentation

- [SPEC_EN.md](SPEC_EN.md): product requirements, non-functional requirements, technical constraints, and acceptance criteria
- [docs/ARCHITECTURE_EN.md](docs/ARCHITECTURE_EN.md): architecture design, layering contracts, and key flows
- [docs/TEST_PLAN_EN.md](docs/TEST_PLAN_EN.md): test plan, independent JSON case schema, and acceptance mapping
- [docs/DEVELOPMENT_PLAN_EN.md](docs/DEVELOPMENT_PLAN_EN.md): phased development plan, milestones, and risks
- [docs/REQUIREMENTS_EN.md](docs/REQUIREMENTS_EN.md): requirements analysis and clarification records
- [docs/RELEASE_EN.md](docs/RELEASE_EN.md): release process, download links, and checksum verification
- [docs/AGENT_DEVELOPMENT_REPORT_EN.md](docs/AGENT_DEVELOPMENT_REPORT_EN.md): development background and Agent programming experiment report
- [README_EN.md](README_EN.md): English README

## 开源协议

本项目采用 [MIT License](LICENSE) 开源，Copyright (c) 2026 owlman。
