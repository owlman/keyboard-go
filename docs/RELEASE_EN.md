# Release Process

This document describes the formal release steps, artifact list, and verification methods for Keyboard Go.

## Versioning

- Versions follow semantic versioning (`MAJOR.MINOR.PATCH`); the current release is `1.0.0`.
- Version numbers are synchronized in:
  - `pyproject.toml` `[project] version`
  - `src/keyboard_go/__init__.py` `__version__`
  - the matching section of `CHANGELOG.md`
  - the Git tag `vX.Y.Z`
- Before each release, record additions, changes, fixes, and quality verification results in `CHANGELOG.md`.

## Pre-Release Checks

1. Working tree is clean; all changes are committed to `master` and pushed to GitHub / Gitee.
2. Run the full local quality gate:

   ```powershell
   $env:QT_QPA_PLATFORM = "offscreen"
   .venv\Scripts\python.exe -m ruff check src tests
   .venv\Scripts\python.exe -m mypy src
   .venv\Scripts\python.exe -m pytest -q
   ```

3. Confirm README version numbers, download links, and `CHANGELOG.md` are consistent, with no private local paths or personal environment details.

## Automatic Builds and Release

On a `v*` tag push, `.github/workflows/build-cross-platform.yml` automatically:

1. Builds with PyInstaller on `windows-latest`, `ubuntu-24.04`, `macos-latest`, and `macos-15-intel`, with a 6-second headless startup smoke test;
2. Collects four platform artifacts:
   - `KeyboardGo.exe` (Windows x64);
   - `KeyboardGo-linux-x86_64`;
   - `KeyboardGo-macos-arm64`;
   - `KeyboardGo-macos-x86_64`;
3. Generates `SHA256SUMS.txt` for the release directory and extracts the current version section from `CHANGELOG.md` as Release notes;
4. Creates a GitHub Release with `gh release create` and attaches all artifacts plus checksum file.

Meanwhile, `.github/workflows/publish-container.yml` builds and pushes `ghcr.io/owlman/keyboard-go:<version>` and `latest` images on `v*` tag pushes.

## Commands Used for v1.0.0

```powershell
# 1. Final checks
$env:QT_QPA_PLATFORM = "offscreen"
.venv\Scripts\python.exe -m ruff check src tests
.venv\Scripts\python.exe -m mypy src
.venv\Scripts\python.exe -m pytest -q

# 2. Commit and push version changes
git add -A
git commit -m "chore(release): 发布 v1.0.0"
git push origin master
git push gitee master

# 3. Create and push tag (triggers builds, GitHub Release, GHCR image)
git tag -a v1.0.0 -m "Keyboard Go v1.0.0"
git push origin v1.0.0
git push gitee v1.0.0
```

## Artifact Verification

After release, download `SHA256SUMS.txt` from the GitHub Release, place it beside the binaries, and verify:

Windows PowerShell:

```powershell
Get-FileHash .\KeyboardGo.exe -Algorithm SHA256
Get-Content .\SHA256SUMS.txt
```

Linux / macOS:

```bash
shasum -a 256 KeyboardGo-linux-x86_64
cat SHA256SUMS.txt
```

The computed digest must match the corresponding file in `SHA256SUMS.txt`.

## Known Release Limitations

- No binary bundles KataGo or model weights; users configure external KataGo through the first-run guide on first launch.
- macOS binaries are not signed/notarized by Apple Developer and may need approval in System Settings on first run.
- The Linux binary is built and verified on Ubuntu 24.04 (glibc ≥ 2.34); older distributions must run from source.
