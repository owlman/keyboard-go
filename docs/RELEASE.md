# 发布流程

本文档说明 Keyboard Go 的正式版本发布步骤、产物清单与校验方式。

## 版本约定

- 版本号遵循语义化版本（`MAJOR.MINOR.PATCH`），当前正式版本为 `1.0.0`。
- 版本号同步位置：
  - `pyproject.toml` 的 `[project] version`
  - `src/keyboard_go/__init__.py` 的 `__version__`
  - `CHANGELOG.md` 对应版本小节
  - Git 标签 `vX.Y.Z`
- 每次发布前先在 `CHANGELOG.md` 记录新增、变更、修复与质量验证结果。

## 发布前检查

1. 工作树干净，所有改动已提交到 `master` 并推送 GitHub / Gitee。
2. 本地执行完整质量门禁：

   ```powershell
   $env:QT_QPA_PLATFORM = "offscreen"
   .venv\Scripts\python.exe -m ruff check src tests
   .venv\Scripts\python.exe -m mypy src
   .venv\Scripts\python.exe -m pytest -q
   ```

3. 确认 README 中的版本号、下载链接与 `CHANGELOG.md` 一致，无本机私有路径或个人环境描述。

## 自动构建与发布

仓库的 `.github/workflows/build-cross-platform.yml` 在推送 `v*` 标签时自动执行：

1. 在 `windows-latest`、`ubuntu-24.04`、`macos-latest`、`macos-15-intel` 四个 runner 上使用 PyInstaller 构建，并做 6 秒无头启动冒烟测试；
2. 汇总四个平台产物：
   - `KeyboardGo.exe`（Windows x64）；
   - `KeyboardGo-linux-x86_64`；
   - `KeyboardGo-macos-arm64`；
   - `KeyboardGo-macos-x86_64`；
3. 对发布目录生成 `SHA256SUMS.txt`，并从 `CHANGELOG.md` 提取当前版本小节作为 Release 说明；
4. 使用 `gh release create` 创建 GitHub Release 并附加全部产物与校验文件。

同时，`.github/workflows/publish-container.yml` 会在 `v*` 标签推送时构建并推送 `ghcr.io/owlman/keyboard-go:<version>` 与 `latest` 镜像。

## 发布 v1.0.0 的具体命令

```powershell
# 1. 最终检查
$env:QT_QPA_PLATFORM = "offscreen"
.venv\Scripts\python.exe -m ruff check src tests
.venv\Scripts\python.exe -m mypy src
.venv\Scripts\python.exe -m pytest -q

# 2. 提交并推送版本改动
git add -A
git commit -m "chore(release): 发布 v1.0.0"
git push origin master
git push gitee master

# 3. 创建并推送版本标签（触发自动构建、GitHub Release 与 GHCR 镜像）
git tag -a v1.0.0 -m "Keyboard Go v1.0.0"
git push origin v1.0.0
git push gitee v1.0.0
```

## 产物校验

发布后从 GitHub Release 下载 `SHA256SUMS.txt`，与二进制放在同一目录后校验：

Windows PowerShell：

```powershell
Get-FileHash .\KeyboardGo.exe -Algorithm SHA256
Get-Content .\SHA256SUMS.txt
```

Linux / macOS：

```bash
shasum -a 256 KeyboardGo-linux-x86_64
cat SHA256SUMS.txt
```

校验值应与 `SHA256SUMS.txt` 中对应文件一致。

## 已知发布限制

- 所有二进制均不包含 KataGo 引擎与模型；用户首次启动时通过引导配置外部 KataGo。
- macOS 二进制未进行 Apple Developer 签名与公证，首次运行可能需要在系统设置中放行。
- Linux 二进制在 Ubuntu 24.04（glibc ≥ 2.34）构建与验证，较旧发行版需自行从源码运行。
