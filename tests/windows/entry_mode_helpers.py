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


def prepare_scratch_layout(tmp_path: Path, repository_root: Path) -> ScratchLayout:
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
                    "exclusions": {"process_names": [], "window_title_words": []},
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
                "    editor.Show()",
                '    WinActivate("ahk_id " editor.Hwnd)',
                '    if !WinWaitActive("ahk_id " editor.Hwnd, 1) {',
                '        throw Error("Interactive desktop unavailable.")',
                "    }",
                "    selection.Focus()",
                '    Send("^a")',
                '    FileAppend("ready", statusPath, "UTF-8")',
                "    Sleep(150)",
                "    SendLevel(1)",
                '    SendEvent("^!+e")',
                "    deadline := A_TickCount + 5000",
                "    while !FileExist(eventLogPath) && A_TickCount < deadline {",
                "        Sleep(25)",
                "    }",
                "    if !FileExist(eventLogPath) {",
                '        throw Error("The hotkey did not complete a backend invocation.")',
                "    }",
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


def _write_fake_uv(path: Path) -> None:
    path.write_text(
        "\n".join(
            (
                "@echo off",
                "setlocal",
                ":find_command",
                'if "%~1"=="" exit /b 64',
                'if /I "%~1"=="python" goto source_check',
                'if /I "%~1"=="proofread-it" goto cli',
                "shift",
                "goto find_command",
                ":source_check",
                "shift",
                'if /I not "%~1"=="-m" exit /b 65',
                "shift",
                'if /I not "%~1"=="proofread_it.source_check" exit /b 66',
                "shift",
                '"%PROOFREAD_IT_TEST_PYTHON%" "%PROOFREAD_IT_FAKE_RUNNER%" source-check %*',
                "exit /b %ERRORLEVEL%",
                ":cli",
                "shift",
                '"%PROOFREAD_IT_TEST_PYTHON%" "%PROOFREAD_IT_FAKE_RUNNER%" cli %*',
                "exit /b %ERRORLEVEL%",
            )
        )
        + "\n",
        encoding="utf-8",
    )


def _write_fake_runner(path: Path) -> None:
    path.write_text(
        """import json
import sys

from proofread_it import cli, source_check
from proofread_it.providers.base import ProviderResponse


class FakeProvider:
    def __init__(self, *args, **kwargs):
        pass

    def send(self, request):
        return ProviderResponse(
            response_id="gap-003-fake-response",
            model="gpt-5.6-luna",
            api_status="completed",
            output_text=json.dumps({"corrections": [], "final_text": "Fixture correction."}),
            raw_response={"id": "gap-003-fake-response"},
        )


def main():
    command, *arguments = sys.argv[1:]
    if command == "source-check":
        return source_check.main(arguments)
    if command == "cli":
        cli.resolve_api_key = lambda credential: "fixture-key"
        cli.OpenAIProvider = FakeProvider
        return cli.main(arguments)
    raise ValueError(f"Unknown fake uv command: {command}")


raise SystemExit(main())
""",
        encoding="utf-8",
    )
