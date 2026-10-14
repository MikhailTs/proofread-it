"""Executable entry-mode coverage for the shipped AutoHotkey automation."""

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
from entry_mode_helpers import (
    ScratchLayout,
    prepare_scratch_layout,
    write_editor_controller,
    write_include_host,
)


def _autohotkey_executable(repository_root: Path) -> str:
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
        pytest.skip("AutoHotkey v2 is not installed")
    return result.stdout.strip()


def _test_environment(layout: ScratchLayout) -> dict[str, str]:
    environment = os.environ.copy()
    environment["PATH"] = f"{layout.fake_bin}{os.pathsep}{environment['PATH']}"
    environment["PROOFREAD_IT_TEST_PYTHON"] = sys.executable
    environment["PROOFREAD_IT_FAKE_RUNNER"] = str(layout.fake_runner)
    return environment


def _wait_for_running(process: subprocess.Popen[str]) -> None:
    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        if process.poll() is not None:
            pytest.fail("AutoHotkey entry process exited during startup")
        time.sleep(0.05)


def _stop_owned_process(process: subprocess.Popen[str]) -> None:
    if process.poll() is None:
        process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)


@pytest.mark.parametrize("mode", ["direct", "included"])
@pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-011")
def test_shipped_entry_runs_from_direct_and_include_hosts(
    tmp_path: Path,
    mode: str,
) -> None:
    """A real hotkey reaches the scratch backend in each supported entry mode."""
    if os.environ.get("PROOFREAD_IT_RUN_INTERACTIVE_WINDOWS_TESTS") != "1":
        pytest.skip("Set PROOFREAD_IT_RUN_INTERACTIVE_WINDOWS_TESTS=1 on an isolated desktop")
    repository_root = Path(__file__).parents[2]
    executable = _autohotkey_executable(repository_root)
    layout = prepare_scratch_layout(tmp_path, repository_root)
    controller = tmp_path / "controlled-editor.ahk"
    controller_status = tmp_path / "controller-status.txt"
    write_editor_controller(controller)

    entry = layout.entry_script
    include_ready = tmp_path / "include-ready.txt"
    if mode == "included":
        entry = tmp_path / "outside-scratch-host.ahk"
        write_include_host(entry, layout.entry_script, include_ready)

    process = subprocess.Popen(
        [executable, "/ErrorStdOut=UTF-8", str(entry), str(include_ready)],
        cwd=tmp_path,
        env=_test_environment(layout),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        text=True,
    )
    try:
        _wait_for_running(process)
        if mode == "included":
            deadline = time.monotonic() + 3
            while not include_ready.exists() and time.monotonic() < deadline:
                time.sleep(0.05)
            assert include_ready.read_text(encoding="utf-8-sig") == "ready"

        controller_process = subprocess.Popen(
            [executable, "/ErrorStdOut=UTF-8", str(controller), str(layout.event_log), str(controller_status)],
            cwd=tmp_path,
            env=_test_environment(layout),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            text=True,
        )
        try:
            controller_process.wait(timeout=7)
        except subprocess.TimeoutExpired:
            _stop_owned_process(controller_process)
            if not controller_status.exists():
                pytest.skip("An interactive Windows desktop is required for real-hotkey coverage")
            pytest.fail(
                "The controlled editor did not finish: "
                + controller_status.read_text(encoding="utf-8-sig")
            )
        controller_status_text = controller_status.read_text(encoding="utf-8-sig")
        if controller_status_text == "error: Interactive desktop unavailable.":
            pytest.skip("An interactive Windows desktop is required for real-hotkey coverage")
        assert controller_process.returncode == 0, controller_status_text
        assert controller_status_text == "readycompleted"
        event_lines = layout.event_log.read_text(encoding="utf-8").splitlines()
        assert len(event_lines) == 1
        event = json.loads(event_lines[0])
        assert event["event"] == "invocation_completed"
        assert event["profile"] == "proofread"
        assert event["action"] == "copy_final"
        assert event["source_text"] == "Selection from entry mode test."
        assert event["api"] == {
            "response_id": "gap-003-fake-response",
            "model": "gpt-5.6-luna",
            "status": "completed",
        }
        assert event["normalized_result"] == {
            "corrections": [],
            "final_text": "Fixture correction.",
        }
    finally:
        _stop_owned_process(process)

    assert process.poll() is not None
