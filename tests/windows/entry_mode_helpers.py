"""Temporary desktop fixture support shared by entry-mode tests."""

import json
import shutil
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ScratchLayout:
    """Isolated copy of the files executed by the shipped AHK entry point."""

    root: Path
    entry_script: Path
    fake_bin: Path
    fake_runner: Path
    event_log: Path
    cli_pid: Path
    widget_prefix: Path


def prepare_scratch_layout(
    tmp_path: Path,
    repository_root: Path,
    *,
    process_names: list[str] | None = None,
    window_title_words: list[str] | None = None,
) -> ScratchLayout:
    """Copy the entry boundary and write credential-free runtime inputs."""
    root = tmp_path / "scratch-project"
    entry_script = root / "automation" / "windows" / "proofread-it.ahk"
    invoke_script = root / "scripts" / "invoke.ps1"
    settings_path = root / "config" / "settings.json"
    profiles_path = root / "config" / "profiles.json"
    fake_bin = root / "test-bin"
    fake_runner = fake_bin / "fake_uv_runner.py"
    event_log = root / "logs" / "events.jsonl"

    entry_script.parent.mkdir(parents=True)
    invoke_script.parent.mkdir(parents=True)
    settings_path.parent.mkdir(parents=True)
    fake_bin.mkdir(parents=True)
    shutil.copy2(repository_root / "automation" / "windows" / "proofread-it.ahk", entry_script)
    shutil.copy2(repository_root / "scripts" / "invoke.ps1", invoke_script)

    settings_path.write_text(
        json.dumps(
            {
                "schema_version": 2,
                "api": {
                    "model": "gpt-5.6-luna",
                    "timeout_seconds": 30,
                    "max_output_tokens": 2048,
                    "retry_count": 0,
                },
                "credential": {"source": "file"},
                "default_profile": "proofread",
                "context": {
                    "fields": [],
                    "exclusions": {
                        "process_names": process_names or [],
                        "window_title_words": window_title_words or [],
                    },
                },
                "concurrency": {"lock_path": "../locks/request.lock"},
                "logging": {"path": "../logs/events.jsonl"},
            }
        ),
        encoding="utf-8",
    )
    profiles_path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "profiles": {
                    "proofread": {
                        "task": "proofread_english",
                        "instructions": "Proofread only the supplied text.",
                        "context_fields": [],
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    _write_fake_uv(fake_bin / "uv.cmd")
    _write_fake_runner(fake_runner)

    return ScratchLayout(
        root=root,
        entry_script=entry_script,
        fake_bin=fake_bin,
        fake_runner=fake_runner,
        event_log=event_log,
        cli_pid=root / "cli-pid.txt",
        widget_prefix=root / "result-widget-",
    )


def write_include_host(path: Path, entry_script: Path, ready_path: Path) -> None:
    """Create a host outside the scratch project without copying entry globals."""
    path.write_text(
        "\n".join(
            (
                "#Requires AutoHotkey v2.0",
                f'#Include "{entry_script}"',
                'FileAppend("ready", A_Args[1], "UTF-8")',
            )
        )
        + "\n",
        encoding="utf-8",
    )


def write_editor_controller(path: Path) -> None:
    """Create an owned GUI editor that selects text and sends the real hotkey."""
    path.write_text(
        "\n".join(
            (
                "#Requires AutoHotkey v2.0",
                "#NoTrayIcon",
                'eventLogPath := A_Args[1]',
                'statusPath := A_Args[2]',
                'exitCode := 1',
                'clipboardBackup := ClipboardAll()',
                'editor := Gui("+AlwaysOnTop", "GAP-003 controlled editor")',
                'selection := editor.AddEdit("w500 h120", "Selection from entry mode test.")',
                "try {",
                '    A_Clipboard := "GAP-003 sentinel ✓"',
                "    editor.Show()",
                '    WinActivate("ahk_id " editor.Hwnd)',
                '    if !WinWaitActive("ahk_id " editor.Hwnd, , 1) {',
                '        throw Error("Interactive desktop unavailable.")',
                "    }",
                "    selection.Focus()",
                '    Send("^a")',
                '    FileAppend("ready", statusPath, "UTF-8")',
                "    Sleep(150)",
                "    SendLevel(1)",
                '    SendEvent("^!+e")',
                "    deadline := A_TickCount + 30000",
                "    while !FileExist(eventLogPath) && A_TickCount < deadline {",
                "        Sleep(25)",
                "    }",
                "    if !FileExist(eventLogPath) {",
                '        throw Error("The hotkey did not complete a backend invocation.")',
                "    }",
                '    expected := "Fixture final.`r`nSecond line."',
                "    while (A_Clipboard != expected && A_TickCount < deadline)",
                "        Sleep(25)",
                '    if (A_Clipboard != expected)',
                '        throw Error("copy_final did not update the clipboard.")',
                '    FileAppend("completed", statusPath, "UTF-8")',
                "    exitCode := 0",
                "} catch as caughtError {",
                '    FileAppend("error: " caughtError.Message, statusPath, "UTF-8")',
                "} finally {",
                "    A_Clipboard := clipboardBackup",
                "    editor.Destroy()",
                "}",
                "ExitApp(exitCode)",
            )
        )
        + "\n",
        encoding="utf-8",
    )


def write_scenario_controller(path: Path) -> None:
    """Create an owned editor that observes one real entry-point scenario."""
    path.write_text(
        "\n".join(
            (
                "#Requires AutoHotkey v2.0",
                "#NoTrayIcon",
                'statusPath := A_Args[1]',
                'clipboardPath := A_Args[2]',
                'uiPath := A_Args[3]',
                'scenario := A_Args[4]',
                'selectionText := A_Args[5]',
                'tracePath := A_Args[6]',
                'cliPidPath := A_Args[7]',
                'entryPid := A_Args[8]',
                'widgetPrefix := A_Args[9]',
                'action := A_Args[10]',
                'copyCountPath := A_Args[11]',
                'copyCount := 0',
                'FileAppend("controller started`n", tracePath, "UTF-8")',
                'title := "GAP-004 " scenario',
                'clipboardBackup := ClipboardAll()',
                'FileAppend("clipboard saved`n", tracePath, "UTF-8")',
                'sentinel := "GAP-004 sentinel ✓"',
                'exitCode := 1',
                'editor := Gui("+AlwaysOnTop", title)',
                'selection := editor.AddEdit("w500 h120", selectionText)',
                'OnMessage(0x100, CountCopyKey)',
                'FileAppend("editor created`n", tracePath, "UTF-8")',
                "try {",
                "    A_Clipboard := sentinel",
                '    FileAppend("sentinel set`n", tracePath, "UTF-8")',
                "    editor.Show()",
                '    FileAppend("editor shown`n", tracePath, "UTF-8")',
                '    WinActivate("ahk_id " editor.Hwnd)',
                '    FileAppend("activation requested`n", tracePath, "UTF-8")',
                '    if !WinWaitActive("ahk_id " editor.Hwnd, , 1)',
                '        throw Error("Interactive desktop unavailable.")',
                '    FileAppend("window active`n", tracePath, "UTF-8")',
                "    selection.Focus()",
                '    FileAppend("edit focused`n", tracePath, "UTF-8")',
                '    if (selectionText != "")',
                '        Send("^a")',
                '    FileAppend("selection sent`n", tracePath, "UTF-8")',
                '    actionKey := (action = "copy_final") ? "^!+e" : "^!e"',
                '    FileAppend("process=" WinGetProcessName("ahk_id " editor.Hwnd) "`ntitle=" title "`n", statusPath, "UTF-8")',
                '    FileAppend("editor active`n", tracePath, "UTF-8")',
                "    Sleep(150)",
                "    SendLevel(1)",
                "    SendEvent(actionKey)",
                '    FileAppend("hotkey sent`n", tracePath, "UTF-8")',
                '    if (scenario = "show_full") {',
                '        deadline := A_TickCount + 30000',
                '        while !FileExist(cliPidPath) && A_TickCount < deadline',
                '            Sleep(25)',
                '        if !FileExist(cliPidPath)',
                '            throw Error("Backend process did not start.")',
                '        resultWindow := "Proofread It ahk_pid " Trim(FileRead(cliPidPath, "UTF-8"))',
                '        if !WinWait(resultWindow, , 30)',
                '            throw Error("Result window did not appear.")',
                '        deadline := A_TickCount + 5000',
                '        while (!FileExist(widgetPrefix "0.txt") || !FileExist(widgetPrefix "1.txt")) && A_TickCount < deadline',
                '            Sleep(25)',
                '        if !FileExist(widgetPrefix "0.txt") || !FileExist(widgetPrefix "1.txt")',
                '            throw Error("Result widget observations were not produced.")',
                '        FileAppend(FileRead(widgetPrefix "0.txt", "UTF-8") "`n" FileRead(widgetPrefix "1.txt", "UTF-8"), uiPath, "UTF-8")',
                '        WinClose(resultWindow)',
                "    } else if (scenario = \"copy_final\") {",
                "        deadline := A_TickCount + 30000",
                '        expected := "Fixture final.`r`nSecond line."',
                "        while (A_Clipboard != expected && A_TickCount < deadline)",
                "            Sleep(25)",
                "        if (A_Clipboard != expected)",
                '            throw Error("copy_final did not update the clipboard.")',
                '    } else {',
                '        failureWindow := "Proofread It ahk_pid " entryPid',
                '        if !WinWait(failureWindow, , 30)',
                '            throw Error("Failure notification did not appear.")',
                '        for control in WinGetControls(failureWindow) {',
                '            if (SubStr(control, 1, 6) = "Static") {',
                '                controlText := ControlGetText(control, failureWindow)',
                '                if (controlText != "")',
                '                    FileAppend(controlText, uiPath, "UTF-8")',
                '            }',
                '        }',
                '        WinClose(failureWindow)',
                "    }",
                '    if !ClipWait(1.0)',
                '        throw Error("Clipboard text was unavailable.")',
                '    FileAppend(A_Clipboard, clipboardPath, "UTF-8")',
                '    FileAppend("completed", statusPath, "UTF-8")',
                '    FileAppend("completed`n", tracePath, "UTF-8")',
                "    exitCode := 0",
                "} catch as caughtError {",
                '    FileAppend("error: " caughtError.Message "`n", tracePath, "UTF-8")',
                '    FileAppend("error: " caughtError.Message, statusPath, "UTF-8")',
                "} finally {",
                '    FileAppend(copyCount, copyCountPath, "UTF-8")',
                '    if IsSet(resultWindow) && WinExist(resultWindow)',
                '        WinClose(resultWindow)',
                "    A_Clipboard := clipboardBackup",
                "    editor.Destroy()",
                "}",
                "ExitApp(exitCode)",
                "CountCopyKey(wParam, lParam, msg, hwnd) {",
                "    global selection, copyCount",
                '    if (hwnd = selection.Hwnd && wParam = 0x43 && GetKeyState("Ctrl"))',
                "        copyCount += 1",
                "}",
            )
        )
        + "\n",
        encoding="utf-8",
    )


def _write_fake_uv(path: Path) -> None:
    path.write_text(
        "\n".join(
            (
                "@echo off",
                "setlocal",
                '"%PROOFREAD_IT_TEST_PYTHON%" "%PROOFREAD_IT_FAKE_RUNNER%" %*',
                "exit /b %ERRORLEVEL%",
            )
        )
        + "\n",
        encoding="utf-8",
    )


def _write_fake_runner(path: Path) -> None:
    path.write_text(
        """import json
import os
import sys

from proofread_it import cli, invocation_failure, source_check
from proofread_it.errors import ProviderError
from proofread_it.providers.base import ProviderResponse
from proofread_it.presentation import result_window


def record_call(name):
    with open(os.environ["PROOFREAD_IT_CALLS"], "a", encoding="utf-8") as calls:
        calls.write(name + "\\n")


class FakeProvider:
    def __init__(self, *args, **kwargs):
        pass

    def send(self, request):
        record_call("provider")
        if os.environ.get("PROOFREAD_IT_FAKE_PROVIDER_FAILURE") == "1":
            raise ProviderError("GAP-004 fake provider failure")
        return ProviderResponse(
            response_id="gap-003-fake-response",
            model="gpt-5.6-luna",
            api_status="completed",
            output_text=json.dumps(
                {
                    "corrections": ["Fixture explanation."],
                    "final_text": "Fixture final.\\nSecond line.",
                }
            ),
            raw_response={"id": "gap-003-fake-response"},
        )


def main():
    uv_arguments = sys.argv[1:]
    for index, value in enumerate(uv_arguments):
        if value == "proofread-it":
            command = "cli"
            arguments = uv_arguments[index + 1:]
            break
        if value == "python" and uv_arguments[index + 1:index + 2] == ["-m"]:
            module = uv_arguments[index + 2]
            command = {
                "proofread_it.source_check": "source-check",
                "proofread_it.invocation_failure": "invocation-failure",
            }[module]
            arguments = uv_arguments[index + 3:]
            break
    else:
        raise ValueError("Unknown fake uv command")
    if command == "source-check":
        return source_check.main(arguments)
    if command == "invocation-failure":
        return invocation_failure.main(arguments)
    if command == "cli":
        record_call("cli")
        with open(os.environ["PROOFREAD_IT_FAKE_CLI_PID"], "w", encoding="utf-8") as pid_file:
            pid_file.write(str(os.getpid()))
        original_create_text = result_window._read_only_text
        widget_count = 0

        def observe_text(parent, value, *, height):
            nonlocal widget_count
            widget = original_create_text(parent, value, height=height)
            observation_path = os.environ["PROOFREAD_IT_WIDGET_PREFIX"] + str(widget_count) + ".txt"
            widget_count += 1

            def record():
                temporary_path = observation_path + ".tmp"
                with open(temporary_path, "w", encoding="utf-8") as observation:
                    observation.write(widget.get("1.0", "end-1c"))
                os.replace(temporary_path, observation_path)

            widget.after_idle(record)
            return widget

        result_window._read_only_text = observe_text
        def resolve_key(credential):
            record_call("resolver")
            return "fixture-key"

        cli.resolve_api_key = resolve_key
        cli.OpenAIProvider = FakeProvider
        return cli.main(arguments)
    raise ValueError(f"Unknown fake uv command: {command}")


raise SystemExit(main())
""",
        encoding="utf-8",
    )
