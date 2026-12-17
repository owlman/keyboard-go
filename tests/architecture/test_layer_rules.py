"""架构分层约束测试（AC-022，对应 docs/ARCHITECTURE.md 第 5 节）。

通过 AST 检查各层模块的 import 白名单与禁止项：
- domain 不得依赖 PySide6 / application / infrastructure / presentation
- application 不得依赖 PySide6 / infrastructure / presentation
- infrastructure 不得依赖 PySide6 / presentation
- presentation 不得直接依赖 infrastructure，也不得直接调用 domain.rules 改状态
- 任何模块不得使用 global 保存可变全局状态
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

SRC_ROOT = Path(__file__).resolve().parents[2] / "src" / "keyboard_go"
LAYERS = ("domain", "application", "infrastructure", "presentation")
GUI_ROOTS = ("PySide6", "PySide2", "PyQt5", "PyQt6")


def _module_name(path: Path) -> str:
    rel = path.relative_to(SRC_ROOT.parent).with_suffix("")
    parts = list(rel.parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def _resolve_from(node: ast.ImportFrom, module: str) -> list[str]:
    if node.level == 0:
        base = node.module or ""
    else:
        pkg_parts = module.split(".")[:-1]
        keep = max(len(pkg_parts) - (node.level - 1), 0)
        base_parts = pkg_parts[:keep]
        base = ".".join(base_parts + ([node.module] if node.module else []))
    return [f"{base}.{alias.name}" if base else alias.name for alias in node.names]


def _imported_names(path: Path, module: str) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            names.extend(_resolve_from(node, module))
    return names


def _layer_of(name: str) -> str | None:
    prefix = "keyboard_go."
    if not name.startswith(prefix):
        return None
    parts = name[len(prefix) :].split(".")
    return parts[0] if parts and parts[0] in LAYERS else None


def _modules() -> list[tuple[str, Path]]:
    result = []
    for path in SRC_ROOT.rglob("*.py"):
        if "__pycache__" in path.parts:
            continue
        module = _module_name(path)
        if _layer_of(module) is not None:
            result.append((module, path))
    return sorted(result)


LAYER_MODULES = _modules()


def test_source_tree_is_not_empty() -> None:
    layers_found = {_layer_of(module) for module, _ in LAYER_MODULES}
    assert layers_found == set(LAYERS)


@pytest.mark.parametrize(("module", "path"), LAYER_MODULES)
def test_no_global_statements(module: str, path: Path) -> None:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Global):
            pytest.fail(f"{module} 使用了 global 声明：{node.names}")


@pytest.mark.parametrize(("module", "path"), LAYER_MODULES)
def test_layer_dependencies(module: str, path: Path) -> None:
    layer = _layer_of(module)
    assert layer is not None
    for imported in _imported_names(path, module):
        root = imported.split(".")[0]
        target = _layer_of(imported)

        if layer == "domain":
            assert root not in GUI_ROOTS, f"{module} 不能依赖 GUI 库 {imported}"
            assert target not in {
                "application",
                "infrastructure",
                "presentation",
            }, f"{module} 不能依赖上层 {imported}"

        elif layer == "application":
            assert root not in GUI_ROOTS, f"{module} 不能依赖 GUI 库 {imported}"
            assert target not in {
                "infrastructure",
                "presentation",
            }, f"{module} 不能依赖上层 {imported}"

        elif layer == "infrastructure":
            assert root not in GUI_ROOTS, f"{module} 不能依赖 GUI 库 {imported}"
            assert target != "presentation", f"{module} 不能依赖上层 {imported}"

        elif layer == "presentation":
            assert target != "infrastructure", (
                f"{module} 不能直接依赖 infrastructure（经 Application 端口）：{imported}"
            )
            assert not imported.startswith("keyboard_go.domain.rules"), (
                f"{module} 不能直接调用 domain.rules 修改对局状态：{imported}"
            )
