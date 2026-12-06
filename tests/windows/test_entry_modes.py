"""Executable entry-mode coverage for the shipped AutoHotkey automation."""

import json
import os
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

import pytest
from entry_mode_helpers import (
    ScratchLayout,
    prepare_scratch_layout,
    write_editor_controller,
    write_include_host,
    write_scenario_controller,
)

from proofread_it.config.loader import load_settings

_SELECTION = "Čuvaj š и\nsecond line."
_SENTINEL = "GAP-004 sentinel ✓"
_FINAL_TEXT = "Fixture final.\nSecond line."


@dataclass(frozen=True)
class EntryScenario:
    name: str
    action: str
    selection: str
    exclusion: str | None = None
    provider_failure: bool = False


_GAP_004_SCENARIOS = (
    pytest.param(
        EntryScenario("show_full", "show_full", _SELECTION),
        marks=pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-129"),
        id="show_full",
    ),
    pytest.param(
        EntryScenario("copy_final", "copy_final", _SELECTION),
        marks=pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-129"),
        id="copy_final",
    ),
    *(EntryScenario("process_exclusion", action, _SELECTION, exclusion="process")
      for action in ("show_full", "copy_final")),
    *(EntryScenario("title_exclusion", action, _SELECTION, exclusion="title")
      for action in ("show_full", "copy_final")),
    *(EntryScenario("no_selection", action, "") for action in ("show_full", "copy_final")),
    *(EntryScenario("backend_failure", action, _SELECTION, provider_failure=True)
      for action in ("show_full", "copy_final")),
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


def _test_environment(
    layout: ScratchLayout,
    *,
    provider_failure: bool = False,
) -> dict[str, str]:
    environment = os.environ.copy()
    environment["PATH"] = f"{layout.fake_bin}{os.pathsep}{environment['PATH']}"
    environment["PROOFREAD_IT_TEST_PYTHON"] = sys.executable
    environment["PROOFREAD_IT_FAKE_RUNNER"] = str(layout.fake_runner)
    environment["PROOFREAD_IT_FAKE_CLI_PID"] = str(layout.cli_pid)
    environment["PROOFREAD_IT_WIDGET_PREFIX"] = str(layout.widget_prefix)
    environment["PROOFREAD_IT_CALLS"] = str(layout.root / "calls.txt")
    if provider_failure:
        environment["PROOFREAD_IT_FAKE_PROVIDER_FAILURE"] = "1"
    else:
        environment.pop("PROOFREAD_IT_FAKE_PROVIDER_FAILURE", None)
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


def _diagnostic_file(path: Path) -> str:
    if not path.exists():
        return "<not created>"
    return path.read_text(encoding="utf-8-sig", errors="replace")[-4000:] or "<empty>"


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
            controller_process.wait(timeout=40)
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
            "corrections": ["Fixture explanation."],
            "final_text": _FINAL_TEXT,
        }
    finally:
        _stop_owned_process(process)

    assert process.poll() is not None


@pytest.mark.parametrize("mode", ["direct", "included"])
@pytest.mark.parametrize("scenario", _GAP_004_SCENARIOS, ids=lambda item: f"{item.name}-{item.action}")
@pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-012")
def test_entry_modes_preserve_hotkey_boundary_behavior(
    tmp_path: Path,
    mode: str,
    scenario: EntryScenario,
) -> None:
    """Both real entry modes retain the observable desktop contract for each boundary."""
    if os.environ.get("PROOFREAD_IT_RUN_INTERACTIVE_WINDOWS_TESTS") != "1":
        pytest.skip("Set PROOFREAD_IT_RUN_INTERACTIVE_WINDOWS_TESTS=1 on an isolated desktop")
    repository_root = Path(__file__).parents[2]
    executable = _autohotkey_executable(repository_root)
    process_names = [Path(executable).name] if scenario.exclusion == "process" else None
    title_words = [f"GAP-004 {scenario.name}"] if scenario.exclusion == "title" else None
    layout = prepare_scratch_layout(
        tmp_path,
        repository_root,
        process_names=process_names,
        window_title_words=title_words,
    )
    settings_path = layout.root / "config" / "settings.json"
    settings_document = json.loads(settings_path.read_text(encoding="utf-8"))
    assert not {"hotkeys", "bindings", "routing", "actions"} & settings_document.keys()
    assert load_settings(settings_path).default_profile == "proofread"
    controller = tmp_path / "gap-004-controlled-editor.ahk"
    status_path = tmp_path / "controller-status.txt"
    clipboard_path = tmp_path / "clipboard.txt"
    copy_count_path = tmp_path / "copy-count.txt"
    ui_path = tmp_path / "observed-ui.txt"
    trace_path = tmp_path / "controller-trace.txt"
    controller_error_path = tmp_path / "controller-stderr.txt"
    entry_error_path = tmp_path / "entry-stderr.txt"
    write_scenario_controller(controller)

    entry = layout.entry_script
    include_ready = tmp_path / "include-ready.txt"
    if mode == "included":
        entry = tmp_path / "outside-scratch-host.ahk"
        write_include_host(entry, layout.entry_script, include_ready)

    with entry_error_path.open("w", encoding="utf-8") as entry_errors:
        process = subprocess.Popen(
            [executable, "/ErrorStdOut=UTF-8", str(entry), str(include_ready)],
            cwd=tmp_path,
            env=_test_environment(layout, provider_failure=scenario.provider_failure),
            stdout=subprocess.DEVNULL,
            stderr=entry_errors,
            text=True,
        )
    try:
        _wait_for_running(process)
        if mode == "included":
            deadline = time.monotonic() + 3
            while not include_ready.exists() and time.monotonic() < deadline:
                time.sleep(0.05)
            assert include_ready.read_text(encoding="utf-8-sig") == "ready"
        with controller_error_path.open("w", encoding="utf-8") as controller_errors:
            controller_process = subprocess.Popen(
                [
                    executable,
                    "/ErrorStdOut=UTF-8",
                    str(controller),
                    str(status_path),
                    str(clipboard_path),
                    str(ui_path),
                    scenario.name,
                    scenario.selection,
                    str(trace_path),
                    str(layout.cli_pid),
                    str(process.pid),
                    str(layout.widget_prefix),
                    scenario.action,
                    str(copy_count_path),
                ],
                cwd=tmp_path,
                env=_test_environment(layout, provider_failure=scenario.provider_failure),
                stdout=subprocess.DEVNULL,
                stderr=controller_errors,
                text=True,
            )
        try:
            controller_process.wait(timeout=70)
        except subprocess.TimeoutExpired:
            _stop_owned_process(controller_process)
            pytest.fail(
                "The GAP-004 controlled editor did not finish.\n"
                f"Controller trace: {_diagnostic_file(trace_path)}\n"
                f"Controller status: {_diagnostic_file(status_path)}\n"
                f"Controller stderr: {_diagnostic_file(controller_error_path)}\n"
                f"Entry stderr: {_diagnostic_file(entry_error_path)}\n"
                f"Entry return code: {process.poll()}"
            )
        status = status_path.read_text(encoding="utf-8-sig") if status_path.exists() else ""
        if "Interactive desktop unavailable." in status:
            pytest.skip("An interactive Windows desktop is required for real-hotkey coverage")
        assert controller_process.returncode == 0, (
            f"{status}\nController trace: {_diagnostic_file(trace_path)}\n"
            f"Controller stderr: {_diagnostic_file(controller_error_path)}\n"
            f"Entry stderr: {_diagnostic_file(entry_error_path)}"
        )
        assert status.endswith("completed")
        observed_clipboard = clipboard_path.read_text(encoding="utf-8-sig")
        observed_ui = ui_path.read_text(encoding="utf-8-sig") if ui_path.exists() else ""
        assert layout.event_log.exists(), (
            f"Backend event log was not created.\nController trace: {_diagnostic_file(trace_path)}\n"
            f"Controller status: {status}\nObserved UI: {observed_ui[-4000:]}\n"
            f"Controller stderr: {_diagnostic_file(controller_error_path)}\n"
            f"Entry stderr: {_diagnostic_file(entry_error_path)}"
        )
        event_lines = layout.event_log.read_text(encoding="utf-8").splitlines()
        events = [json.loads(line) for line in event_lines]
        calls_path = layout.root / "calls.txt"
        calls = calls_path.read_text(encoding="utf-8").splitlines() if calls_path.exists() else []
        copy_count = int(copy_count_path.read_text(encoding="utf-8-sig"))
        if scenario.name in {"show_full", "copy_final", "backend_failure"}:
            assert calls == ["cli", "resolver", "provider"]
        else:
            assert calls == []
        assert copy_count == (0 if scenario.exclusion else 1)

        if scenario.name in {"show_full", "copy_final"}:
            assert len(events) == 1
            event = events[0]
            assert event["event"] == "invocation_completed"
            assert event["profile"] == "proofread"
            assert event["action"] == scenario.action
            assert event["source_text"].replace("\r\n", "\n") == _SELECTION
            assert event["normalized_result"] == {
                "corrections": ["Fixture explanation."],
                "final_text": _FINAL_TEXT,
            }
            if scenario.name == "show_full":
                assert observed_clipboard == _SENTINEL
                explanation = Path(f"{layout.widget_prefix}0.txt").read_text(encoding="utf-8")
                result = Path(f"{layout.widget_prefix}1.txt").read_text(encoding="utf-8")
                assert explanation == "Fixture explanation."
                assert result == _FINAL_TEXT
            else:
                assert observed_clipboard == _FINAL_TEXT
        elif scenario.exclusion is not None:
            assert observed_clipboard == _SENTINEL
            assert len(events) == 1
            event = events[0]
            assert event["event"] == "invocation_blocked"
            assert event["action"] == scenario.action
            expected_kind = "process_name" if scenario.exclusion == "process" else "window_title_word"
            expected_value = Path(executable).name if scenario.exclusion == "process" else f"GAP-004 {scenario.name}"
            assert event["context_policy"]["matched_exclusion"] == {"kind": expected_kind, "value": expected_value}
            assert event["source"]["process_name"] == Path(executable).name
            assert event["source"]["window_title"] == f"GAP-004 {scenario.name}"
            assert event["profile"] == "proofread"
            assert set(event) == {"timestamp", "event", "profile", "action", "source", "context_policy"}
            assert _SELECTION not in event_lines[0]
            assert observed_ui == f"Proofreading is blocked by source exclusion: {expected_kind}={expected_value}.\n"
        else:
            assert observed_clipboard == _SENTINEL
            assert len(events) == 1
            event = events[0]
            assert event["event"] == "invocation_failed"
            assert event["action"] == scenario.action
            if scenario.name == "no_selection":
                assert event["stage"] == "selection"
                assert event["source_text"] is None
                assert observed_ui == "No selected text was detected."
            else:
                assert event["error"]["type"] == "ProviderError"
                assert observed_ui == "GAP-004 fake provider failure\n"
        assert "fixture-key" not in observed_ui
    finally:
        _stop_owned_process(process)

    assert process.poll() is not None
