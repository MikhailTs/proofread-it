"""Static contract tests for the AutoHotkey entry point."""

import re
from pathlib import Path

import pytest
from ahk_contract import active_script, assert_guard_returns


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-026",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-027",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-127",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-128",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-132",
)
def test_default_hotkeys_route_action_and_allow_profile_override() -> None:
    script = active_script()

    assert '^!e::InvokeDefault("show_full")' in script.splitlines()
    assert '^!+e::InvokeDefault("copy_final")' in script.splitlines()
    assert 'Invoke("", action)' in script
    assert 'profileOption := profile = "" ? ""' in script
    assert "scripts\\invoke.ps1" in script
    assert "powershell.exe -NoProfile -NonInteractive" in script
    assert "PROOFREAD_IT_SOURCE_PROCESS_NAME" in script
    assert "PROOFREAD_IT_SOURCE_WINDOW_TITLE" in script
    assert "python -m proofread_it.source_check" in script


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-013",
)
def test_repository_paths_are_relative_to_the_automation_file() -> None:
    script = active_script()

    assert "SplitPath(A_LineFile, , &AutomationDir)" in script
    assert 'ProjectRoot := AutomationDir "\\..\\.."' in script
    assert 'InvokeScriptPath := ProjectRoot "\\scripts\\invoke.ps1"' in script
    assert "ProjectRoot := A_ScriptDir" not in script


@pytest.mark.spec_exempt(
    reason='Documentation consistency check; does not execute or prove the described acceptance behavior.',
)
def test_windows_acceptance_documents_credential_free_automation_startup() -> None:
    instructions = Path("docs/windows-acceptance.md").read_text(encoding="utf-8")

    direct = instructions.split("## Selected-text capture and invocation logging", 1)[1].split("\n## ", 1)[0]
    include_host = instructions.split("## `#Include` compatibility", 1)[1].split("\n## ", 1)[0]

    def command_lines(section: str) -> list[str]:
        joined = re.sub(r"`\n[ \t]*", " ", section)
        return [" ".join(line.split()) for line in joined.splitlines()]

    command = r"powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\scripts\start.ps1"
    assert command in command_lines(direct)
    assert f'{command} -AutomationPath "C:\\path\\to\\temporary-host.ahk"' in command_lines(include_host)
    assert "does not read or inject the API credential" in instructions
    assert "per-invocation wrapper" in instructions
    assert "real, billable OpenAI Responses API requests" in instructions
    assert "placeholder" not in instructions
    assert "clipboard must contain only its normalized `final_text`" in instructions
    assert "Proofreading is already in progress." in instructions
    assert "concurrency.lock_path" in instructions


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-059",
)
def test_automation_never_reads_or_receives_the_api_credential() -> None:
    script = active_script()

    assert "openai_token.txt" not in script
    assert "OPENAI_API_KEY" not in script
    assert "scripts\\invoke.ps1" in script


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-087",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-088",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-089",
)
def test_source_exclusions_are_checked_before_clipboard_capture_and_backend_invocation() -> None:
    script = active_script()

    policy_run = script.index("RunCaptured(policyCommand")
    blocked_guard = script.index("policyExitCode != 0")
    assert_guard_returns(script, "policyExitCode != 0")
    clipboard_capture = script.index("selectedText := CaptureSelectedText()")
    backend_run = script.index("RunCaptured(command")

    assert policy_run < blocked_guard < clipboard_capture < backend_run


@pytest.mark.spec_exempt(
    reason='Hidden helper console is an implementation detail, not an independently approved product requirement.',
)
def test_policy_and_backend_processes_cannot_show_a_focus_stealing_console() -> None:
    script = active_script()

    hidden_prefix = "powershell.exe -NoProfile -NonInteractive -WindowStyle Hidden"

    assert script.count(hidden_prefix) == 3
    assert "-Command uv run --project" in script
    assert "python -m proofread_it.invocation_failure" in script
    assert "-ExecutionPolicy Bypass -File" in script


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-136",
)
def test_child_process_wait_allows_duplicate_hotkey_threads_to_run_immediately() -> None:
    script = active_script()

    assert script.count("RunCaptured(") == 4
    assert 'RunWait(target, , "Hide")' in script
    assert 'ComObject("WScript.Shell").Exec' not in script
    assert ".StdOut.ReadAll()" not in script
    assert "A_ComSpec" in script
    assert "2>" in script
