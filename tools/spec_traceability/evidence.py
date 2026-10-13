"""Full test discovery and reproducible evidence identity."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from .model import InvalidSpec


def git(root: Path, *arguments: str) -> str:
    executable = shutil.which("git")
    if executable is None:
        raise InvalidSpec("git is required to identify evidence and the gap baseline")
    result = subprocess.run(  # noqa: S603 -- fixed git subcommands; no shell
        [executable, *arguments],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode:
        raise InvalidSpec(f"git {' '.join(arguments)}: {result.stderr.strip()}")
    return result.stdout.strip()


def evidence_basis(root: Path) -> dict[str, str]:
    digest = hashlib.sha256()
    paths: set[Path] = set()
    for directory in (
        "src",
        "tests",
        "tools",
        "config",
        "automation",
        "scripts",
        "specs",
        "docs",
        ".githooks",
    ):
        paths.update((root / directory).rglob("*"))
    paths.update(
        root / name
        for name in (
            "pyproject.toml",
            "uv.lock",
            ".python-version",
            ".gitignore",
            "AGENTS.md",
            "README.md",
        )
    )
    for path in sorted(paths):
        if not path.is_file() or "__pycache__" in path.parts or path.name == "WAL.md":
            continue
        data = path.read_bytes().replace(b"\r\n", b"\n")
        if path.name == "verification.toml":
            # Manual results must not invalidate their own basis. Case definitions and gaps do.
            import tomllib

            registry = tomllib.loads(data.decode("utf-8"))
            registry.pop("manual_results", None)
            data = json.dumps(registry, sort_keys=True, ensure_ascii=False).encode("utf-8")
        digest.update(path.relative_to(root).as_posix().encode("utf-8") + b"\0" + data + b"\0")
    return {"head": git(root, "rev-parse", "HEAD"), "fingerprint": digest.hexdigest()}


def collect_inventory(root: Path) -> dict[str, Any]:
    """Collect every test, including opt-in cases; never execute fixtures or tests."""
    with tempfile.TemporaryDirectory(prefix="spec-inventory-") as directory:
        target = Path(directory) / "inventory.json"
        environment = os.environ.copy()
        environment.pop("PYTEST_ADDOPTS", None)
        result = subprocess.run(  # noqa: S603 -- trusted repository tests, collection only
            [
                sys.executable,
                "-m",
                "pytest",
                "--collect-only",
                "-q",
                "-o",
                "addopts=",
                "-p",
                "no:cacheprovider",
                "-p",
                "tools.spec_traceability.pytest_plugin",
                "--spec-inventory",
                str(target),
                "tests",
            ],
            cwd=root,
            env=environment,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if result.returncode or not target.is_file():
            raise InvalidSpec(f"full pytest collection failed:\n{result.stdout}\n{result.stderr}")
        return json.loads(target.read_text(encoding="utf-8"))  # type: ignore[no-any-return]


def outcome(reports: list[dict[str, Any]]) -> str:
    """A successful call is insufficient when setup/teardown fails or a run is interrupted."""
    for report in reports:
        if report["outcome"] == "failed":
            return "FAIL" if report["when"] == "call" else "ERROR"
    if any(r.get("wasxfail") and r["outcome"] == "passed" for r in reports):
        return "XPASS"
    if any(r.get("wasxfail") and r["outcome"] == "skipped" for r in reports):
        return "XFAIL"
    if any(r["outcome"] == "skipped" for r in reports):
        return "SKIP"
    if all(
        any(r["when"] == stage and r["outcome"] == "passed" for r in reports)
        for stage in ("setup", "call", "teardown")
    ):
        return "PASS"
    return "NOT_RUN"
