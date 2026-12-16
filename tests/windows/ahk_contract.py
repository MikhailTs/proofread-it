"""Shared launcher discovery and static checks for the shipped AHK source."""

import subprocess
from pathlib import Path

import pytest


def autohotkey_executable(repository_root: Path) -> str:
    result = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(repository_root / "scripts" / "start.ps1"),
            "-PrintAutoHotkeyPath",
        ],
        cwd=repository_root,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        if result.stderr.startswith("AutoHotkey v2 was not found."):
            pytest.skip("AutoHotkey v2 is not installed")
        pytest.fail(f"AutoHotkey discovery failed ({result.returncode}): {result.stderr or result.stdout}")
    if not result.stdout.strip():
        pytest.fail("AutoHotkey discovery returned an empty path")
    return result.stdout.strip()


def active_script() -> str:
    source = Path("automation/windows/proofread-it.ahk").read_text(encoding="utf-8")
    lines = []
    in_comment = False
    for line in source.splitlines():
        stripped = line.strip()
        if stripped.startswith("/*"):
            in_comment = True
        elif stripped.startswith("*/"):
            in_comment = False
        elif not in_comment and stripped and not stripped.startswith(";"):
            lines.append(stripped)
    return "\n".join(lines)


def assert_guard_returns(script: str, condition: str) -> None:
    """Require a direct return in this guard, outside any nested message fallback."""
    lines = script.splitlines()
    start = next(i for i, line in enumerate(lines) if condition in line)
    opening = next(i for i in range(start, len(lines)) if lines[i].endswith("{"))
    depth = 1
    for line in lines[opening + 1:]:
        if line.startswith("}"):
            depth -= 1
            if depth == 0:
                break
        if depth == 1 and line == "return":
            return
        if line.endswith("{"):
            depth += 1
    pytest.fail(f"Missing early return in guard {condition!r}")
