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


def write_editor_controller(path: Path, *, hotkey: str = "^!+e") -> None:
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
                f'    SendEvent("{hotkey}")',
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
        "\n".join(  # noqa: S608 -- These strings form an AutoHotkey script, not SQL.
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
                'completionPath := A_Args[12]',
                'binaryClipboard := A_Args[13] = "1"',
                'preventCopy := A_Args[14] = "1"',
                'windowEventsPath := A_Args[15]',
                'hookReadyPath := A_Args[16]',
                'resultHwndPath := A_Args[17]',
                'barrierAckPath := A_Args[18]',
                'copyCount := 0',
                'eventHook := 0',
                'barrierSeen := false',
                'FileAppend("controller started`n", tracePath, "UTF-8")',
                'title := "GAP-004 " scenario',
                'clipboardBackup := ClipboardAll()',
                'FileAppend("clipboard saved`n", tracePath, "UTF-8")',
                'sentinel := "GAP-004 sentinel ✓"',
                'exitCode := 1',
                'editor := Gui("+AlwaysOnTop", title)',
                'selection := editor.AddEdit("w500 h120", selectionText)',
                'OnMessage(0x100, CountCopyKey)',
                'eventCallback := CallbackCreate(ObserveWindowShow, "F", 7)',
                'SetTimer(InstallCliHook, 10)',
                'FileAppend("editor created`n", tracePath, "UTF-8")',
                "try {",
                '    if binaryClipboard',
                '        SetTestDib(editor.Hwnd)',
                '    else',
                "        A_Clipboard := sentinel",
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
                '        FileAppend(WinExist(resultWindow), resultHwndPath, "UTF-8")',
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
                '        if !WinWait(failureWindow, , 60)',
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
                '    deadline := A_TickCount + 30000',
                '    while !FileExist(completionPath) && A_TickCount < deadline',
                '        Sleep(25)',
                '    if !FileExist(completionPath)',
                '        throw Error("Invocation did not return.")',
                '    if FileExist(cliPidPath) && !barrierSeen',
                '        throw Error("CLI window event barrier was not observed.")',
                '    if (scenario = "copy_final" && A_Clipboard != expected)',
                '        throw Error("copy_final clipboard changed after invocation returned.")',
                '    if binaryClipboard {',
                '        VerifyTestDib()',
                '        FileAppend("CF_DIB verified", clipboardPath, "UTF-8")',
                '    } else {',
                '        if !ClipWait(1.0)',
                '            throw Error("Clipboard text was unavailable.")',
                '        FileAppend(A_Clipboard, clipboardPath, "UTF-8")',
                '    }',
                '    FileAppend("completed", statusPath, "UTF-8")',
                '    FileAppend("completed`n", tracePath, "UTF-8")',
                "    exitCode := 0",
                "} catch as caughtError {",
                '    FileAppend("error: " caughtError.Message "`n", tracePath, "UTF-8")',
                '    FileAppend("error: " caughtError.Message, statusPath, "UTF-8")',
                "} finally {",
                '    try {',
                '        FileAppend(copyCount, copyCountPath, "UTF-8")',
                '        if IsSet(resultWindow) && WinExist(resultWindow)',
                '            WinClose(resultWindow)',
                '    } finally {',
                '        try',
                '            A_Clipboard := clipboardBackup',
                '        finally',
                '            editor.Destroy()',
                '    }',
                '    SetTimer(InstallCliHook, 0)',
                '    if eventHook',
                '        DllCall("User32\\UnhookWinEvent", "Ptr", eventHook)',
                '    CallbackFree(eventCallback)',
                "}",
                "ExitApp(exitCode)",
                'InstallCliHook() {',
                '    global cliPidPath, eventHook, eventCallback, hookReadyPath',
                '    if eventHook || !FileExist(cliPidPath)',
                '        return',
                '    try cliPid := Integer(Trim(FileRead(cliPidPath, "UTF-8")))',
                '    catch',
                '        return',
                '    eventHook := DllCall("User32\\SetWinEventHook", "UInt", 0x8002, "UInt", 0x8002, "Ptr", 0, "Ptr", eventCallback, "UInt", cliPid, "UInt", 0, "UInt", 0, "Ptr")',
                '    if !eventHook',
                '        throw Error("Could not install PID-filtered window-show hook.")',
                '    FileAppend("ready", hookReadyPath, "UTF-8")',
                '    SetTimer(InstallCliHook, 0)',
                '}',
                "CountCopyKey(wParam, lParam, msg, hwnd) {",
                "    global selection, copyCount, preventCopy",
                '    if (hwnd = selection.Hwnd && wParam = 0x43 && GetKeyState("Ctrl")) {',
                "        copyCount += 1",
                '        if preventCopy',
                '            return 0',
                '    }',
                "}",
                "ObserveWindowShow(hook, event, hwnd, objectId, childId, threadId, eventTime) {",
                '    global windowEventsPath, barrierSeen, barrierAckPath',
                '    if (objectId = 2147483645) {',
                '        barrierSeen := true',
                '        FileAppend("ack", barrierAckPath, "UTF-8")',
                '        return',
                '    }',
                '    if (!hwnd || objectId != 0 || childId != 0)',
                '        return',
                '    FileAppend(hwnd "`n", windowEventsPath, "UTF-8")',
                '}',
                "SetTestDib(ownerHwnd) {",
                '    handle := DllCall("Kernel32\\GlobalAlloc", "UInt", 0x42, "UPtr", 44, "Ptr")',
                '    if !handle',
                '        throw Error("Could not allocate test DIB.")',
                '    pointer := DllCall("Kernel32\\GlobalLock", "Ptr", handle, "Ptr")',
                '    if !pointer {',
                '        DllCall("Kernel32\\GlobalFree", "Ptr", handle)',
                '        throw Error("Could not lock test DIB.")',
                '    }',
                '    NumPut("UInt", 40, pointer, 0)',
                '    NumPut("Int", 1, pointer, 4)',
                '    NumPut("Int", 1, pointer, 8)',
                '    NumPut("UShort", 1, pointer, 12)',
                '    NumPut("UShort", 32, pointer, 14)',
                '    NumPut("UInt", 4, pointer, 20)',
                '    NumPut("UInt", 0x00334455, pointer, 40)',
                '    DllCall("Kernel32\\GlobalUnlock", "Ptr", handle)',
                '    if !DllCall("User32\\OpenClipboard", "Ptr", ownerHwnd, "Int") {',
                '        DllCall("Kernel32\\GlobalFree", "Ptr", handle)',
                '        throw Error("Could not open clipboard for test DIB.")',
                '    }',
                '    try {',
                '        if !DllCall("User32\\EmptyClipboard", "Int")',
                '            throw Error("Could not clear clipboard for test DIB.")',
                '        if !DllCall("User32\\SetClipboardData", "UInt", 8, "Ptr", handle, "Ptr")',
                '            throw Error("Could not set test DIB.")',
                '        handle := 0',
                '    } finally {',
                '        DllCall("User32\\CloseClipboard")',
                '        if handle',
                '            DllCall("Kernel32\\GlobalFree", "Ptr", handle)',
                '    }',
                "}",
                "VerifyTestDib() {",
                '    if !DllCall("User32\\OpenClipboard", "Ptr", 0, "Int")',
                '        throw Error("Could not open clipboard to verify test DIB.")',
                '    try {',
                '        handle := DllCall("User32\\GetClipboardData", "UInt", 8, "Ptr")',
                '        if !handle',
                '            throw Error("CF_DIB was not restored.")',
                '        pointer := DllCall("Kernel32\\GlobalLock", "Ptr", handle, "Ptr")',
                '        if !pointer',
                '            throw Error("Could not lock restored DIB.")',
                '        try {',
                '            if (DllCall("Kernel32\\GlobalSize", "Ptr", handle, "UPtr") < 44',
                '                || NumGet(pointer, 0, "UInt") != 40 || NumGet(pointer, 4, "Int") != 1',
                '                || NumGet(pointer, 8, "Int") != 1 || NumGet(pointer, 12, "UShort") != 1',
                '                || NumGet(pointer, 14, "UShort") != 32 || NumGet(pointer, 16, "UInt") != 0',
                '                || NumGet(pointer, 20, "UInt") != 4 || NumGet(pointer, 24, "UInt") != 0',
                '                || NumGet(pointer, 28, "UInt") != 0 || NumGet(pointer, 32, "UInt") != 0',
                '                || NumGet(pointer, 36, "UInt") != 0',
                '                || NumGet(pointer, 40, "UInt") != 0x00334455)',
                '                throw Error("Restored CF_DIB data differed.")',
                '        } finally {',
                '            DllCall("Kernel32\\GlobalUnlock", "Ptr", handle)',
                '        }',
                '    } finally {',
                '        DllCall("User32\\CloseClipboard")',
                '    }',
                "}",
            )
        )
        + "\n",
        encoding="utf-8",
    )


def write_concurrency_controller(path: Path) -> None:
    """Hold one provider call and observe both duplicate hotkeys in an owned editor."""
    path.write_text(
        r'''#Requires AutoHotkey v2.0
#NoTrayIcon
statusPath := A_Args[1]
holdPath := A_Args[2]
releasePath := A_Args[3]
abortPath := A_Args[4]
cliPidPath := A_Args[5]
entryPid := A_Args[6]
tracePath := A_Args[7]
clipboardBackup := ClipboardAll()
sentinel := "Concurrency sentinel ✓"
copyCount := 0
exitCode := 1
editor := Gui("+AlwaysOnTop", "GAP concurrency editor")
selection := editor.AddEdit("w500 h120", "Selection for held request.")
OnMessage(0x100, CountCopyKey)
try {
    A_Clipboard := sentinel
    editor.Show()
    WinActivate("ahk_id " editor.Hwnd)
    if !WinWaitActive("ahk_id " editor.Hwnd, , 1)
        throw Error("Interactive desktop unavailable.")
    selection.Focus()
    Send("^a")
    Sleep(150)
    SendLevel(1)
    SendEvent("^!e")
    deadline := A_TickCount + 30000
    while !FileExist(holdPath) && A_TickCount < deadline
        Sleep(25)
    if !FileExist(holdPath)
        throw Error("Provider hold was not reached.")
    if (copyCount != 1 || A_Clipboard != sentinel)
        throw Error("Initial capture did not restore the clipboard.")
    ObserveDuplicate("^!e", "show_full")
    ObserveDuplicate("^!+e", "copy_final")
    if (copyCount != 1 || A_Clipboard != sentinel)
        throw Error("Duplicate hotkey copied or changed the clipboard.")
    FileAppend("release", releasePath, "UTF-8")
    deadline := A_TickCount + 30000
    while !FileExist(cliPidPath) && A_TickCount < deadline
        Sleep(25)
    if !FileExist(cliPidPath)
        throw Error("CLI PID was not recorded.")
    cliPid := Integer(Trim(FileRead(cliPidPath, "UTF-8")))
    resultWindow := "Proofread It ahk_pid " cliPid
    if !WinWait(resultWindow, , 30)
        throw Error("Held request result window did not appear.")
    WinClose(resultWindow)
    ProcessWaitClose(cliPid, 10)
    if ProcessExist(cliPid)
        throw Error("CLI did not exit after its result window closed.")
    if (A_Clipboard != sentinel || copyCount != 1)
        throw Error("Clipboard or copy count changed during completion.")
    FileAppend("completed", statusPath, "UTF-8")
    exitCode := 0
} catch as caughtError {
    FileAppend("error: " caughtError.Message, statusPath, "UTF-8")
} finally {
    try {
        if !FileExist(releasePath) && !FileExist(abortPath)
            FileAppend("abort", abortPath, "UTF-8")
        if IsSet(resultWindow) && WinExist(resultWindow)
            WinClose(resultWindow)
        if !IsSet(cliPid) && FileExist(cliPidPath)
            cliPid := Integer(Trim(FileRead(cliPidPath, "UTF-8")))
        if IsSet(cliPid) && ProcessExist(cliPid) {
            cleanupDeadline := A_TickCount + 10000
            lateWindow := "Proofread It ahk_pid " cliPid
            while ProcessExist(cliPid) && A_TickCount < cleanupDeadline {
                if WinExist(lateWindow)
                    WinClose(lateWindow)
                Sleep(25)
            }
            if ProcessExist(cliPid)
                throw Error("Controlled CLI did not exit during cleanup.")
        }
    } finally {
        try
            A_Clipboard := clipboardBackup
        finally
            editor.Destroy()
    }
}
ExitApp(exitCode)

ObserveDuplicate(key, label) {
    global entryPid, tracePath
    sequenceBefore := DllCall("User32\GetClipboardSequenceNumber", "UInt")
    SendEvent(key)
    tooltip := "ahk_class tooltips_class32 ahk_pid " entryPid
    if !WinWait(tooltip, , 5)
        throw Error("No concurrent notification for " label ".")
    FileAppend(label ":visible`n", tracePath, "UTF-8")
    if !WinWaitClose(tooltip, , 5)
        throw Error("Concurrent notification did not disappear.")
    if (DllCall("User32\GetClipboardSequenceNumber", "UInt") != sequenceBefore)
        throw Error("Clipboard changed during duplicate " label ".")
}

CountCopyKey(wParam, lParam, msg, hwnd) {
    global selection, copyCount
    if (hwnd = selection.Hwnd && wParam = 0x43 && GetKeyState("Ctrl"))
        copyCount += 1
}
''',
        encoding="utf-8",
    )


def write_clipboard_guard(path: Path, *, registration_test_mode: bool = False) -> None:
    """Restore an in-memory clipboard backup even if the test controller is killed."""
    script = r'''#Requires AutoHotkey v2.0
#NoTrayIcon
readyPath := A_Args[1]
releasePath := A_Args[2]
restoredPath := A_Args[3]
parentPid := Integer(A_Args[4])
trackingDir := A_Args[5]
tracked := Map()
jobs := Map()
''' + ('' if registration_test_mode else 'clipboardBackup := ClipboardAll()\n') + r'''
FileAppend("ready", readyPath, "UTF-8")
try {
    deadline := A_TickCount + 300000
    while !FileExist(releasePath) && ProcessExist(parentPid) && A_TickCount < deadline {
        TrackOwnedProcesses()
        Sleep(50)
    }
} finally {
    TrackOwnedProcesses()
    for path, handle in jobs {
        if !DllCall("Kernel32\TerminateJobObject", "Ptr", handle, "UInt", 1)
            ExitApp(3)
        accounting := Buffer(48, 0)
        deadline := A_TickCount + 15000
        loop {
            if !DllCall("Kernel32\QueryInformationJobObject", "Ptr", handle, "Int", 1, "Ptr", accounting, "UInt", 48, "Ptr", 0)
                ExitApp(4)
            if (NumGet(accounting, 40, "UInt") = 0)
                break
            if (A_TickCount >= deadline)
                ExitApp(5)
            Sleep(25)
        }
        DllCall("Kernel32\CloseHandle", "Ptr", handle)
    }
    for path, handle in tracked {
        if (DllCall("Kernel32\WaitForSingleObject", "Ptr", handle, "UInt", 10000, "UInt") != 0) {
            DllCall("Kernel32\TerminateProcess", "Ptr", handle, "UInt", 1)
            if (DllCall("Kernel32\WaitForSingleObject", "Ptr", handle, "UInt", 10000, "UInt") != 0)
                ExitApp(2)
        }
        DllCall("Kernel32\CloseHandle", "Ptr", handle)
    }
''' + ('' if registration_test_mode else '    A_Clipboard := clipboardBackup\n') + r'''
    FileAppend("restored", restoredPath, "UTF-8")
}
ExitApp()
TrackOwnedProcesses() {
    global trackingDir, tracked, jobs
    Loop Files trackingDir "\*.job" {
        path := A_LoopFileFullPath
        if jobs.Has(path)
            continue
        try name := Trim(FileRead(path, "UTF-8"))
        catch {
            ; READ_FAILURE_MARKER
            continue
        }
        handle := DllCall("Kernel32\OpenJobObjectW", "UInt", 0xC, "Int", false, "Str", name, "Ptr")
        if !handle
            throw Error("Could not track owned job " name)
        jobs[path] := handle
        FileAppend("ack", path ".ack", "UTF-8")
    }
    Loop Files trackingDir "\*.pid" {
        path := A_LoopFileFullPath
        if tracked.Has(path)
            continue
        try pid := Integer(Trim(FileRead(path, "UTF-8")))
        catch {
            ; READ_FAILURE_MARKER
            continue
        }
        handle := DllCall("Kernel32\OpenProcess", "UInt", 0x100001, "Int", false, "UInt", pid, "Ptr")
        if !handle
            throw Error("Could not track owned process " pid)
        tracked[path] := handle
        FileAppend("ack", path ".ack", "UTF-8")
    }
}
'''
    if registration_test_mode:
        script = script.replace(
            '; READ_FAILURE_MARKER',
            'if !FileExist(path ".read-failed")\n                FileAppend("read-failed", path ".read-failed", "UTF-8")',
        )
    path.write_text(script, encoding="utf-8")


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
        """import ctypes
import json
import os
import sys
import time
from pathlib import Path

import httpx2
from openai import OpenAI
from proofread_it import cli, invocation_failure, source_check
from proofread_it.errors import ProviderError
from proofread_it.providers.base import ProviderResponse
from proofread_it.providers.credentials import CredentialError
from proofread_it.providers.openai import OpenAIProvider
from proofread_it.presentation import result_window


def window_event_probe(flash=False):
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    user32.CreateWindowExW.argtypes = [ctypes.c_uint32, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint32,
                                     ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                     ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
    user32.CreateWindowExW.restype = ctypes.c_void_p
    user32.NotifyWinEvent.argtypes = [ctypes.c_uint32, ctypes.c_void_p, ctypes.c_long, ctypes.c_long]
    user32.DestroyWindow.argtypes = [ctypes.c_void_p]
    user32.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
    hwnd = user32.CreateWindowExW(0, "STATIC", "Window event probe", 0, 0, 0, 10, 10, None, None, None, None)
    if not hwnd:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        if flash:
            user32.ShowWindow(hwnd, 5)
        else:
            user32.NotifyWinEvent(0x8002, hwnd, 2147483645, 0)
            ack = Path(os.environ["PROOFREAD_IT_WINDOW_BARRIER_ACK"])
            deadline = time.monotonic() + 15
            while not ack.exists() and time.monotonic() < deadline:
                time.sleep(0.01)
            if not ack.exists():
                raise TimeoutError("Window event barrier was not acknowledged")
    finally:
        user32.DestroyWindow(hwnd)


def send_window_event_barrier():
    window_event_probe()


def record_call(name):
    with open(os.environ["PROOFREAD_IT_CALLS"], "a", encoding="utf-8") as calls:
        calls.write(name + "\\n")


def observe_loader(original, name):
    def load(path, *args, **kwargs):
        result = original(path, *args, **kwargs)
        observation = {"loader": name, "path": str(Path(path).resolve())}
        with open(os.environ["PROOFREAD_IT_CONFIG_OBSERVATIONS"], "a", encoding="utf-8") as output:
            output.write(json.dumps(observation) + "\\n")
        return result
    return load


class FakeProvider:
    def __init__(self, *args, **kwargs):
        pass

    def send(self, request):
        record_call("provider")
        hold = os.environ.get("PROOFREAD_IT_PROVIDER_HOLD")
        if hold:
            hold_path = Path(hold)
            hold_path.write_text("ready", encoding="utf-8")
            release_path = Path(os.environ["PROOFREAD_IT_PROVIDER_RELEASE"])
            abort_path = Path(os.environ["PROOFREAD_IT_PROVIDER_ABORT"])
            deadline = time.monotonic() + 90
            while not release_path.exists() and not abort_path.exists() and time.monotonic() < deadline:
                time.sleep(0.025)
            if abort_path.exists() or not release_path.exists():
                raise ProviderError("Controlled provider hold was aborted")
        if os.environ.get("PROOFREAD_IT_FAKE_PROVIDER_FAILURE") == "1":
            raise ProviderError("GAP-004 fake provider failure")
        return ProviderResponse(
            response_id="gap-003-fake-response",
            model="gpt-5.6-luna",
            api_status="completed",
            output_text=os.environ.get("PROOFREAD_IT_FAKE_OUTPUT", json.dumps(
                {
                    "corrections": ["Fixture explanation."],
                    "final_text": "Fixture final.\\nSecond line.",
                }
            )),
            raw_response={"id": "gap-003-fake-response", **(
                {"debug": "Bearer fixture-key"} if os.environ.get("PROOFREAD_IT_FAKE_OUTPUT") else {}
            )},
        )


def mock_sdk_provider(settings, api_key, **kwargs):
    case = os.environ["PROOFREAD_IT_FAKE_ERROR_CASE"]
    def handler(request):
        with Path(os.environ["PROOFREAD_IT_CALLS"]).with_name("http-attempts.txt").open("a", encoding="utf-8") as attempts:
            attempts.write("attempt\\n")
        if request.headers["authorization"] != "Bearer fixture-key":
            raise AssertionError("Synthetic authorization was not received by transport")
        if case == "timeout":
            raise httpx2.ReadTimeout("Bearer fixture-key", request=request)
        if case == "connection":
            raise httpx2.ConnectError("Bearer fixture-key", request=request)
        if case == "empty":
            return httpx2.Response(200, request=request, json={
                "id": "resp_empty", "object": "response", "created_at": 0, "status": "completed",
                "model": "gpt-5.6-luna", "output": [], "parallel_tool_calls": True,
                "tool_choice": "auto", "tools": [], "debug": "Bearer fixture-key",
            })
        status = {"authentication": 401, "rate_limit": 429, "server": 500, "model": 404}[case]
        return httpx2.Response(status, request=request, headers={"x-request-id": "req_fixture_fixture-key"}, json={
            "error": {"message": "Bearer fixture-key", "code": "model_not_found" if case == "model" else "failure"}
        })
    def client_factory(**options):
        return OpenAI(api_key=options["api_key"], timeout=options["timeout"], max_retries=options["max_retries"],
                      base_url="https://api.openai.test/v1/", http_client=options["http_client"])
    provider = OpenAIProvider(settings, api_key, client_factory=client_factory,
        http_client_factory=lambda **options: httpx2.Client(transport=httpx2.MockTransport(handler), **options), **kwargs)
    class ObservedProvider:
        def send(self, request):
            record_call("provider")
            return provider.send(request)
    return ObservedProvider()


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
    with open(os.environ["PROOFREAD_IT_DISPATCH_OBSERVATIONS"], "a", encoding="utf-8") as output:
        output.write(json.dumps({"command": command, "arguments": arguments,
                                 "pid": os.getpid(), "monotonic_ns": time.monotonic_ns()}) + "\\n")
    if command == "source-check":
        source_check.load_settings = observe_loader(source_check.load_settings, "source_settings")
        return source_check.main(arguments)
    if command == "invocation-failure":
        return invocation_failure.main(arguments)
    if command == "cli":
        record_call("cli")
        cli.load_settings = observe_loader(cli.load_settings, "cli_settings")
        cli.load_profile = observe_loader(cli.load_profile, "cli_profile")
        original_show_result = cli.show_result

        def observe_result(*args, **kwargs):
            with open(os.environ["PROOFREAD_IT_PRESENTATION_CALLS"], "a", encoding="utf-8") as output:
                output.write("show_result\\n")
            return original_show_result(*args, **kwargs)

        cli.show_result = observe_result
        with open(os.environ["PROOFREAD_IT_FAKE_CLI_PID"], "w", encoding="utf-8") as pid_file:
            pid_file.write(str(os.getpid()))
        hook_ready = os.environ.get("PROOFREAD_IT_WINDOW_HOOK_READY")
        if hook_ready:
            deadline = time.monotonic() + 15
            while not Path(hook_ready).exists() and time.monotonic() < deadline:
                time.sleep(0.01)
            if not Path(hook_ready).exists():
                raise TimeoutError("PID-filtered window hook did not become ready")
            if os.environ.get("PROOFREAD_IT_TEST_FLASH_WINDOW") == "1":
                window_event_probe(flash=True)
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
            if os.environ.get("PROOFREAD_IT_FAKE_ERROR_CASE") == "credential":
                raise CredentialError("The configured API credential is unavailable")
            return "fixture-key"

        cli.resolve_api_key = resolve_key
        cli.OpenAIProvider = mock_sdk_provider if os.environ.get("PROOFREAD_IT_FAKE_ERROR_CASE") else FakeProvider
        result = cli.main(arguments)
        if hook_ready:
            send_window_event_barrier()
        return result
    raise ValueError(f"Unknown fake uv command: {command}")


raise SystemExit(main())
""",
        encoding="utf-8",
    )
