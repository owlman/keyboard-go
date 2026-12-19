# Changelog

本项目的正式版本与更新内容遵循 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/) 风格，版本号遵循语义化版本。

## [Unreleased]

### 文档

- 新增英文版 [README_EN.md](README_EN.md)，中英文 README 顶部互链，方便国际用户了解产品用途、下载与首次启动引导。
- 新增英文版项目文档：`SPEC_EN.md` 与 `docs/ARCHITECTURE_EN.md`、`docs/TEST_PLAN_EN.md`、`docs/DEVELOPMENT_PLAN_EN.md`、`docs/REQUIREMENTS_EN.md`、`docs/RELEASE_EN.md`、`docs/AGENT_DEVELOPMENT_REPORT_EN.md`；中英文 README 文档索引均已补充对应链接。

## [1.0.0] - 2026-12-18

首个正式发布版本。

### 新增

- 首次启动欢迎与 KataGo 配置引导：自动检测可执行文件、模型与可选配置文件，提供官方下载页入口、设置入口，并可在「帮助 → 首次使用引导…」中重新打开。
- 设置对话框保存前校验 KataGo 文件是否存在，缺失时列出具体缺失项并阻止保存。
- 配置持久化新增 `onboarding_completed` 字段，首次引导只自动显示一次。
- 正式发布流程：推送 `v*` 标签自动构建 Windows x64、Linux x86_64、macOS Apple Silicon、macOS Intel 四个平台二进制，汇总生成 `SHA256SUMS.txt` 并发布 GitHub Release。
- 项目文档：新增 `docs/RELEASE.md`、`docs/AGENT_DEVELOPMENT_REPORT.md` 与本更新日志。

### 变更

- README 重构为面向围棋用户的产品介绍：直接下载入口前置，产品用途与首次配置引导优先，Agent 编程实验背景移至独立开发报告。
- 版本号由 `0.1.0` 升级为 `1.0.0`（`pyproject.toml` 与 `keyboard_go.__version__`）。
- GHCR 容器镜像标签更新为 `1.0.0` 与 `latest`。

### 质量

- GitHub Actions CI 在 push / pull request 时运行 Ruff、mypy 与 pytest。
- 本地验证：Ruff 通过、mypy 22 个源文件通过、pytest `153 passed`。

## [0.1.0] - 2026-12-18

初始公开预览版本。

### 包含

- 纯键盘操作的 PySide6 桌面围棋界面：9 / 13 / 19 路棋盘、完整围棋规则、本地中国规则数目与死子调整。
- KataGo GTP 人机对弈：简单 / 普通 / 困难三档难度，后台线程调用、异常提示与落子回滚。
- JSON 存档、SGF 导入导出、配置持久化、经典 / 高对比度主题。
- 四平台预构建二进制与 GHCR 容器镜像。
- 单元、集成、GUI、稳定性、架构与独立规则 JSON 用例测试。
