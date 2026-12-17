"""Exercise the real AutoHotkey mutex from independent host processes."""

import subprocess
import time
import uuid
from pathlib import Path

import pytest
from ahk_contract import autohotkey_executable as _autohotkey_executable


@pytest.fixture
def isolated_invocation_script(tmp_path: Path) -> tuple[Path, str]:
    source = Path(__file__).parents[2] / "automation" / "windows" / "proofread-it.ahk"
    script = source.read_text(encoding="utf-8")
    shared_name = r"Local\ProofreadIt.Invocation"
    assert shared_name in script
    mutex_name = f"{shared_name}.test-{uuid.uuid4().hex}"
    included_script = tmp_path / source.name
    included_script.write_text(script.replace(shared_name, mutex_name), encoding="utf-8")
    return included_script, mutex_name


@pytest.mark.spec_exempt(reason="Test infrastructure must distinguish launcher errors from missing AHK.")
def test_discovery_reports_launcher_errors_instead_of_skipping(tmp_path: Path) -> None:
    launcher = tmp_path / "scripts" / "start.ps1"
    launcher.parent.mkdir()
    launcher.write_text('throw "launcher probe failed"', encoding="utf-8")

    try:
        with pytest.raises(pytest.fail.Exception, match="launcher probe failed"):
            _autohotkey_executable(tmp_path)
    except pytest.skip.Exception as error:
        pytest.fail(f"Launcher error incorrectly skipped: {error}")


def _host_script(path: Path, included_script: Path, *, hold_ms: int) -> None:
    path.write_text(
        "\n".join(
            (
                "#Requires AutoHotkey v2.0",
                "mutexHandle := TryAcquireInvocationMutex()",
                'FileAppend(mutexHandle ? "acquired" : "busy", A_Args[1], "UTF-8")',
                "if mutexHandle {",
                f"    Sleep({hold_ms})",
                "    ReleaseInvocationMutex(mutexHandle)",
                "}",
                "ExitApp",
                f'#Include "{included_script}"',
            )
        )
        + "\n",
        encoding="utf-8",
    )


def _read_marker(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig")


def _wait_for_marker(path: Path, process: subprocess.Popen[str]) -> None:
    deadline = time.monotonic() + 5
    while (not path.exists() or path.stat().st_size == 0) and time.monotonic() < deadline:
        if process.poll() is not None:
            break
        time.sleep(0.05)
    if not path.exists() or path.stat().st_size == 0:
        pytest.fail(f"Host did not write {path}; exit code: {process.poll()}")


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-136",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-137",
)
def test_each_host_closes_mutex_handles_on_success_and_contention(
    tmp_path: Path, isolated_invocation_script: tuple[Path, str],
) -> None:
    repository_root = Path(__file__).parents[2]
    executable = _autohotkey_executable(repository_root)
    included_script, mutex_name = isolated_invocation_script
    holder_script = tmp_path / "holder.ahk"
    probe_script = tmp_path / "probe.ahk"
    holder_script.write_text(
        '\n'.join((
            '#Requires AutoHotkey v2.0',
            'handle := TryAcquireInvocationMutex()',
            'if !handle',
            '    throw Error("Holder could not acquire mutex")',
            # Keep the named object alive even if ReleaseInvocationMutex only closes its handle.
            'objectReference := DllCall("Kernel32\\OpenMutexW", "UInt", 0x100000, "Int", 0, '
            f'"Str", "{mutex_name}", "Ptr")',
            'if !objectReference',
            '    throw Error("Holder could not keep a reference to the mutex")',
            'FileAppend("ready", A_Args[1], "UTF-8")',
            'deadline := A_TickCount + 30000',
            'while !FileExist(A_Args[2]) && A_TickCount < deadline',
            '    Sleep(20)',
            'ReleaseInvocationMutex(handle)',
            'FileAppend("released", A_Args[3], "UTF-8")',
            'while !FileExist(A_Args[4]) && A_TickCount < deadline',
            '    Sleep(20)',
            'DllCall("Kernel32\\CloseHandle", "Ptr", objectReference)',
            'ExitApp',
            f'#Include "{included_script}"',
        )) + '\n', encoding="utf-8",
    )
    probe_script.write_text(
        '\n'.join((
            '#Requires AutoHotkey v2.0',
            'HandleCount() {',
            '    count := 0',
            '    if !DllCall("Kernel32\\GetProcessHandleCount", "Ptr", -1, "UInt*", &count)',
            '        throw Error("GetProcessHandleCount failed")',
            '    return count',
            '}',
            'Probe() {',
            '    handle := TryAcquireInvocationMutex()',
            '    observed := handle ? "acquired" : "busy"',
            '    if handle',
            '        ReleaseInvocationMutex(handle)',
            '    if (observed != A_Args[3]) {',
            '        FileAppend(observed, A_Args[1], "UTF-8")',
            '        ExitApp()',
            '    }',
            '}',
            'Probe()',
            'before := HandleCount()',
            'Loop 64',
            '    Probe()',
            'after := HandleCount()',
            'FileAppend(A_Args[3] "," before "," after, A_Args[1], "UTF-8")',
            'deadline := A_TickCount + 30000',
            'while !FileExist(A_Args[2]) && A_TickCount < deadline',
            '    Sleep(20)',
            'ExitApp',
            f'#Include "{included_script}"',
        )) + '\n', encoding="utf-8",
    )

    def start(script: Path, *args: str) -> subprocess.Popen[str]:
        return subprocess.Popen(
            [executable, "/ErrorStdOut=UTF-8", str(script), *args],
            cwd=repository_root, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )

    def probe(expected: str) -> None:
        marker = tmp_path / f"{expected}.txt"
        stop = tmp_path / f"{expected}.stop"
        process = start(probe_script, str(marker), str(stop), expected)
        try:
            _wait_for_marker(marker, process)
            observed, *counts = _read_marker(marker).split(",")
            assert observed == expected, f"Expected {expected}, got {observed}"
            assert process.poll() is None, "Probe exited before handle count was checked"
            before, after = map(int, counts)
            assert after == before, f"{expected}: handle count grew from {before} to {after}"
        finally:
            stop.touch()
            try:
                stdout, stderr = process.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                stdout, stderr = process.communicate(timeout=5)
            assert process.returncode == 0, stdout + stderr

    ready = tmp_path / "holder-ready.txt"
    release = tmp_path / "holder-release.txt"
    released = tmp_path / "holder-released.txt"
    stop_holder = tmp_path / "holder-stop.txt"
    holder = start(holder_script, str(ready), str(release), str(released), str(stop_holder))
    try:
        _wait_for_marker(ready, holder)
        probe("busy")
        release.touch()
        _wait_for_marker(released, holder)
        probe("acquired")
        assert holder.poll() is None, "Holder exited before the contender acquired the mutex"
    finally:
        release.touch()
        stop_holder.touch()
        try:
            stdout, stderr = holder.communicate(timeout=5)
        except subprocess.TimeoutExpired:
            holder.kill()
            stdout, stderr = holder.communicate(timeout=5)
        assert holder.returncode == 0, stdout + stderr


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-137",
)
def test_separate_hosts_reject_overlap_and_recover_after_owner_exit(
    tmp_path: Path, isolated_invocation_script: tuple[Path, str],
) -> None:
    repository_root = Path(__file__).parents[2]
    executable = _autohotkey_executable(repository_root)
    included_script, _ = isolated_invocation_script
    first_host = tmp_path / "first-host.ahk"
    second_host = tmp_path / "second-host.ahk"
    first_marker = tmp_path / "first.txt"
    second_marker = tmp_path / "second.txt"
    after_exit_marker = tmp_path / "after-exit.txt"
    after_release_marker = tmp_path / "after-release.txt"
    _host_script(first_host, included_script, hold_ms=10_000)
    _host_script(second_host, included_script, hold_ms=0)

    first = subprocess.Popen(
        [executable, "/ErrorStdOut=UTF-8", str(first_host), str(first_marker)],
        cwd=repository_root,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        deadline = time.monotonic() + 5
        while (
            (not first_marker.exists() or first_marker.stat().st_size == 0)
            and time.monotonic() < deadline
        ):
            if first.poll() is not None:
                break
            time.sleep(0.05)
        assert first_marker.exists(), first.communicate(timeout=1)
        assert _read_marker(first_marker) == "acquired"

        second = subprocess.run(
            [executable, "/ErrorStdOut=UTF-8", str(second_host), str(second_marker)],
            cwd=repository_root,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        assert second.returncode == 0, second.stdout + second.stderr
        assert _read_marker(second_marker) == "busy"
    finally:
        if first.poll() is None:
            first.terminate()
        first.communicate(timeout=5)

    after_exit = subprocess.run(
        [executable, "/ErrorStdOut=UTF-8", str(second_host), str(after_exit_marker)],
        cwd=repository_root,
        capture_output=True,
        text=True,
        timeout=5,
        check=False,
    )
    assert after_exit.returncode == 0, after_exit.stdout + after_exit.stderr
    assert _read_marker(after_exit_marker) == "acquired"

    after_release = subprocess.run(
        [executable, "/ErrorStdOut=UTF-8", str(second_host), str(after_release_marker)],
        cwd=repository_root,
        capture_output=True,
        text=True,
        timeout=5,
        check=False,
    )
    assert after_release.returncode == 0, after_release.stdout + after_release.stderr
    assert _read_marker(after_release_marker) == "acquired"
