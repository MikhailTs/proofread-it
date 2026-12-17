"""Executable entry-mode coverage for the shipped AutoHotkey automation."""

import ctypes
import json
import os
import subprocess
import sys
import time
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest
from ahk_contract import autohotkey_executable as _autohotkey_executable
from entry_mode_helpers import (
    ScratchLayout,
    prepare_scratch_layout,
    write_clipboard_guard,
    write_concurrency_controller,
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
    binary_clipboard: bool = False
    prevent_copy: bool = False
    provider_output: str | None = None
    error_case: str | None = None


_ERROR_EXPECTATIONS = {
    "credential": ("credential", "CredentialError", "The configured API credential is unavailable"),
    "configuration": ("configuration", "ConfigurationError", "settings.api.retry_count must be a non-negative integer"),
    "authentication": (None, "ProviderAuthenticationError", "API authentication failed."),
    "timeout": (None, "ProviderTimeoutError", "The model request timed out."),
    "connection": (None, "ProviderConnectionError", "Could not connect to the model service."),
    "rate_limit": (None, "ProviderRateLimitError", "The model service rate limit was reached."),
    "server": (None, "ProviderServerError", "The model service is temporarily unavailable."),
    "model": (None, "UnsupportedModelError", "The configured model is unavailable."),
    "empty": (None, "EmptyResponseError", "The model returned an empty response."),
}


_GAP_004_SCENARIOS = (
    pytest.param(
        EntryScenario("show_full", "show_full", _SELECTION),
        marks=(
            pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-129"),
            pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-122"),
            pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-125"),
            pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-130"),
            pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-132"),
            pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-119"),
            pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-159"),
        ),
        id="show_full",
    ),
    pytest.param(
        EntryScenario("copy_final", "copy_final", _SELECTION),
        marks=(
            pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-129"),
            pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-122"),
            pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-126"),
            pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-132"),
            pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-119"),
            pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-159"),
        ),
        id="copy_final",
    ),
    pytest.param(
        EntryScenario("show_full", "show_full", _SELECTION, binary_clipboard=True),
        marks=pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-125"),
        id="show_full_dib",
    ),
    *(pytest.param(
        EntryScenario("process_exclusion", action, _SELECTION, exclusion="process"),
        marks=pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-090"),
    )
      for action in ("show_full", "copy_final")),
    *(pytest.param(
        EntryScenario("title_exclusion", action, _SELECTION, exclusion="title"),
        marks=pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-090"),
    )
      for action in ("show_full", "copy_final")),
    *(pytest.param(
        EntryScenario("no_selection", action, ""),
        marks=pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-124"),
    ) for action in ("show_full", "copy_final")),
    *(pytest.param(
        EntryScenario("prevent_copy", action, _SELECTION, prevent_copy=True),
        marks=(
            pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-122"),
            pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-123"),
        ),
    ) for action in ("show_full", "copy_final")),
    *(EntryScenario("backend_failure", action, _SELECTION, provider_failure=True)
      for action in ("show_full", "copy_final")),
    *(pytest.param(
        EntryScenario("failure_category", "show_full", _SELECTION, error_case=case),
        marks=(
            pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-138"),
            pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-139"),
        ),
        id=f"failure-{case}",
    ) for case in _ERROR_EXPECTATIONS),
    *(pytest.param(
        EntryScenario("malformed_response", action, _SELECTION, provider_output=output),
        marks=(
            pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-119"),
            pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-120"),
            pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-138"),
            pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-139"),
        ),
        id=f"malformed-{kind}-{action}",
    ) for kind, output in (
        ("missing", '{"corrections":[]}'),
        ("wrong-type", '{"corrections":"bad","final_text":"x"}'),
        ("invalid-json", '{"corrections":'),
        ("empty-final", '{"corrections":[],"final_text":""}'),
    ) for action in ("show_full", "copy_final")),
)


def _test_environment(
    layout: ScratchLayout,
    *,
    provider_failure: bool = False,
    provider_output: str | None = None,
    error_case: str | None = None,
) -> dict[str, str]:
    environment = os.environ.copy()
    environment["PATH"] = f"{layout.fake_bin}{os.pathsep}{environment['PATH']}"
    environment["PROOFREAD_IT_TEST_PYTHON"] = sys.executable
    environment["PROOFREAD_IT_FAKE_RUNNER"] = str(layout.fake_runner)
    environment["PROOFREAD_IT_FAKE_CLI_PID"] = str(layout.cli_pid)
    environment["PROOFREAD_IT_WIDGET_PREFIX"] = str(layout.widget_prefix)
    environment["PROOFREAD_IT_CALLS"] = str(layout.root / "calls.txt")
    environment["PROOFREAD_IT_CONFIG_OBSERVATIONS"] = str(layout.root / "config-observations.jsonl")
    environment["PROOFREAD_IT_DISPATCH_OBSERVATIONS"] = str(layout.root / "dispatch-observations.jsonl")
    environment["PROOFREAD_IT_PRESENTATION_CALLS"] = str(layout.root / "presentation-calls.txt")
    if error_case is None:
        environment.pop("PROOFREAD_IT_FAKE_ERROR_CASE", None)
    else:
        environment["PROOFREAD_IT_FAKE_ERROR_CASE"] = error_case
    if provider_failure:
        environment["PROOFREAD_IT_FAKE_PROVIDER_FAILURE"] = "1"
    else:
        environment.pop("PROOFREAD_IT_FAKE_PROVIDER_FAILURE", None)
    if provider_output is None:
        environment.pop("PROOFREAD_IT_FAKE_OUTPUT", None)
    else:
        environment["PROOFREAD_IT_FAKE_OUTPUT"] = provider_output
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


class _JobBasicLimits(ctypes.Structure):
    _fields_ = [
        ("per_process_user_time", ctypes.c_int64),
        ("per_job_user_time", ctypes.c_int64),
        ("limit_flags", ctypes.c_uint32),
        ("minimum_working_set", ctypes.c_size_t),
        ("maximum_working_set", ctypes.c_size_t),
        ("active_process_limit", ctypes.c_uint32),
        ("affinity", ctypes.c_size_t),
        ("priority_class", ctypes.c_uint32),
        ("scheduling_class", ctypes.c_uint32),
    ]


class _JobIoCounters(ctypes.Structure):
    _fields_ = [(name, ctypes.c_uint64) for name in (
        "read_operations", "write_operations", "other_operations",
        "read_bytes", "write_bytes", "other_bytes",
    )]


class _JobExtendedLimits(ctypes.Structure):
    _fields_ = [
        ("basic", _JobBasicLimits),
        ("io", _JobIoCounters),
        ("process_memory_limit", ctypes.c_size_t),
        ("job_memory_limit", ctypes.c_size_t),
        ("peak_process_memory", ctypes.c_size_t),
        ("peak_job_memory", ctypes.c_size_t),
    ]


class _JobAccounting(ctypes.Structure):
    _fields_ = [
        ("total_user_time", ctypes.c_int64),
        ("total_kernel_time", ctypes.c_int64),
        ("period_user_time", ctypes.c_int64),
        ("period_kernel_time", ctypes.c_int64),
        ("total_page_faults", ctypes.c_uint32),
        ("total_processes", ctypes.c_uint32),
        ("active_processes", ctypes.c_uint32),
        ("terminated_processes", ctypes.c_uint32),
    ]


class _OwnedProcessJob:
    """Contain the scratch entry and descendants so abnormal cleanup cannot orphan them."""

    def __init__(self, process: subprocess.Popen[str]) -> None:
        self.kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self.kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
        self.kernel32.CreateJobObjectW.restype = ctypes.c_void_p
        self.kernel32.SetInformationJobObject.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
        self.kernel32.SetInformationJobObject.restype = ctypes.c_int
        self.kernel32.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        self.kernel32.AssignProcessToJobObject.restype = ctypes.c_int
        self.kernel32.QueryInformationJobObject.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p]
        self.kernel32.QueryInformationJobObject.restype = ctypes.c_int
        self.kernel32.TerminateJobObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        self.kernel32.TerminateJobObject.restype = ctypes.c_int
        self.kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        self.kernel32.CloseHandle.restype = ctypes.c_int
        self.name = f"Local\\ProofreadStage5-{uuid.uuid4().hex}"
        self.handle = self.kernel32.CreateJobObjectW(None, self.name)
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            limits = _JobExtendedLimits()
            limits.basic.limit_flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            if not self.kernel32.SetInformationJobObject(self.handle, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
                raise ctypes.WinError(ctypes.get_last_error())
            if not self.kernel32.AssignProcessToJobObject(self.handle, int(process._handle)):
                raise ctypes.WinError(ctypes.get_last_error())
        except BaseException:
            self.close()
            raise

    def active_processes(self) -> int:
        accounting = _JobAccounting()
        if not self.kernel32.QueryInformationJobObject(self.handle, 1, ctypes.byref(accounting), ctypes.sizeof(accounting), None):
            raise ctypes.WinError(ctypes.get_last_error())
        return int(accounting.active_processes)

    def attach(self, process: subprocess.Popen[str]) -> None:
        if not self.kernel32.AssignProcessToJobObject(self.handle, int(process._handle)):
            raise ctypes.WinError(ctypes.get_last_error())

    def terminate_and_wait(self) -> None:
        if not self.kernel32.TerminateJobObject(self.handle, 1):
            raise ctypes.WinError(ctypes.get_last_error())
        deadline = time.monotonic() + 15
        while self.active_processes() and time.monotonic() < deadline:
            time.sleep(0.05)
        assert self.active_processes() == 0, "Owned job did not terminate"

    def close(self) -> None:
        if self.handle:
            self.kernel32.CloseHandle(self.handle)
            self.handle = None


def _attach_owned_job(process: subprocess.Popen[str]) -> _OwnedProcessJob:
    try:
        return _OwnedProcessJob(process)
    except BaseException:
        _stop_owned_process(process)
        raise


def _finish_owned_job(process: subprocess.Popen[str], job: _OwnedProcessJob) -> None:
    """Stop the entry, detect surviving descendants, then close the kill-on-close job."""
    try:
        _stop_owned_process(process)
        deadline = time.monotonic() + 5
        remaining = job.active_processes()
        while remaining and time.monotonic() < deadline:
            time.sleep(0.05)
            remaining = job.active_processes()
    finally:
        job.close()
    assert remaining == 0, f"{remaining} scratch descendant process(es) survived cleanup"


def _wait_for_marker(path: Path, expected: str, process: subprocess.Popen[str]) -> None:
    """Wait until a writer has closed its marker, not merely created the file."""
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        try:
            if path.read_text(encoding="utf-8-sig") == expected:
                return
        except (FileNotFoundError, PermissionError):
            pass
        if process.poll() is not None:
            break
        time.sleep(0.05)
    pytest.fail(f"Marker {path.name} did not become {expected!r}; process status {process.poll()}")


class _ClipboardGuard:
    def __init__(self, tracking_dir: Path, process: subprocess.Popen[str]) -> None:
        self.tracking_dir = tracking_dir
        self.process = process

    def register(self, process: subprocess.Popen[str]) -> None:
        path = self.tracking_dir / f"{process.pid}.pid"
        temporary = path.with_suffix(".tmp")
        temporary.write_text(str(process.pid), encoding="utf-8")
        temporary.replace(path)
        _wait_for_marker(Path(f"{path}.ack"), "ack", self.process)

    def register_job(self, job: _OwnedProcessJob) -> None:
        path = self.tracking_dir / "owned.job"
        temporary = path.with_suffix(".tmp")
        temporary.write_text(job.name, encoding="utf-8")
        temporary.replace(path)
        _wait_for_marker(Path(f"{path}.ack"), "ack", self.process)


def _resume_owned_process(process: subprocess.Popen[str], guard: _ClipboardGuard) -> None:
    guard.register(process)
    ntdll = ctypes.WinDLL("ntdll")
    ntdll.NtResumeProcess.argtypes = [ctypes.c_void_p]
    ntdll.NtResumeProcess.restype = ctypes.c_long
    status = ntdll.NtResumeProcess(int(process._handle))
    if status != 0:
        raise OSError(f"NtResumeProcess failed: {status:#x}")


def _attach_and_resume_controller(
    job: _OwnedProcessJob, process: subprocess.Popen[str], guard: _ClipboardGuard
) -> None:
    try:
        job.attach(process)
        _resume_owned_process(process, guard)
    except BaseException:
        _stop_owned_process(process)
        raise


@pytest.fixture
def clipboard_guard(tmp_path: Path) -> Iterator[_ClipboardGuard | None]:
    """Protect the pre-test clipboard even if the owned controller is terminated."""
    if os.environ.get("PROOFREAD_IT_RUN_INTERACTIVE_WINDOWS_TESTS") != "1":
        yield None
        return
    if os.environ.get("PROOFREAD_IT_TEST_HOLD_GUARD_SETUP") == "1":
        time.sleep(30)
    executable = _autohotkey_executable(Path(__file__).parents[2])
    script = tmp_path / "clipboard-guard.ahk"
    ready = tmp_path / "guard-ready.txt"
    release = tmp_path / "guard-release.txt"
    restored = tmp_path / "guard-restored.txt"
    tracking_dir = tmp_path / "guard-processes"
    tracking_dir.mkdir()
    write_clipboard_guard(script)
    process = subprocess.Popen(
        [executable, "/ErrorStdOut=UTF-8", str(script), str(ready), str(release), str(restored), str(os.getpid()), str(tracking_dir)],
        cwd=tmp_path,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        text=True,
    )
    try:
        registration = os.environ.get("PROOFREAD_IT_GUARD_REGISTRATION")
        if registration:
            registration_path = Path(registration)
            registration_temp = registration_path.with_suffix(".tmp")
            registration_temp.write_text(
                json.dumps({"pytest_pid": os.getpid(), "guard_pid": process.pid}), encoding="utf-8"
            )
            registration_temp.replace(registration_path)
        _wait_for_marker(ready, "ready", process)
        yield _ClipboardGuard(tracking_dir, process)
    finally:
        release.write_text("release", encoding="utf-8")
        try:
            process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            pytest.fail("Clipboard guard has not confirmed restoration; it remains running")
        assert process.returncode == 0
        assert restored.read_text(encoding="utf-8-sig") == "restored"


def _diagnostic_file(path: Path) -> str:
    if not path.exists():
        return "<not created>"
    return path.read_text(encoding="utf-8-sig", errors="replace")[-4000:] or "<empty>"


def _assert_dispatched_processes_exited(layout: ScratchLayout) -> None:
    """Wait for each observed scratch dispatcher process without terminating it."""
    observations = [
        json.loads(line)
        for line in (layout.root / "dispatch-observations.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
    kernel32.OpenProcess.restype = ctypes.c_void_p
    kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    kernel32.WaitForSingleObject.restype = ctypes.c_uint32
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    kernel32.CloseHandle.restype = ctypes.c_int
    for observation in observations:
        pid = observation["pid"]
        handle = kernel32.OpenProcess(0x00100000, False, pid)
        if not handle:
            assert ctypes.get_last_error() == 87, f"Cannot inspect scratch dispatcher PID {pid}"
            continue
        try:
            wait_status = kernel32.WaitForSingleObject(handle, 10000)
            if wait_status == 0xFFFFFFFF:
                pytest.fail(f"Cannot wait for scratch dispatcher PID {pid}: Win32 error {ctypes.get_last_error()}")
            assert wait_status == 0, f"Scratch dispatcher PID {pid} did not exit: wait status {wait_status:#x}"
        finally:
            kernel32.CloseHandle(handle)


@pytest.mark.spec_exempt(reason="Validates scratch-process and clipboard-guard cleanup on forced termination.")
def test_timeout_cleanup_restores_clipboard_and_terminates_owned_child(tmp_path: Path, clipboard_guard: None) -> None:
    """A killed controller cannot strand its owned child or the synthetic clipboard sentinel."""
    if os.environ.get("PROOFREAD_IT_RUN_INTERACTIVE_WINDOWS_TESTS") != "1":
        pytest.skip("Set PROOFREAD_IT_RUN_INTERACTIVE_WINDOWS_TESTS=1 on an isolated desktop")
    executable = _autohotkey_executable(Path(__file__).parents[2])
    set_clipboard = tmp_path / "set-synthetic-clipboard.ahk"
    set_clipboard.write_text(
        '#Requires AutoHotkey v2.0\n#NoTrayIcon\nA_Clipboard := "guard synthetic sentinel"\nExitApp()\n',
        encoding="utf-8",
    )
    subprocess.run([executable, "/ErrorStdOut=UTF-8", str(set_clipboard)], check=True, timeout=15)
    guard_script = tmp_path / "inner-guard.ahk"
    write_clipboard_guard(guard_script)
    inner_tracking = tmp_path / "inner-processes"
    inner_tracking.mkdir()
    ready, release, restored = (tmp_path / name for name in ("inner-ready", "inner-release", "inner-restored"))
    guard = subprocess.Popen(
        [executable, "/ErrorStdOut=UTF-8", str(guard_script), str(ready), str(release), str(restored), str(os.getpid()), str(inner_tracking)],
        cwd=tmp_path,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        text=True,
    )
    controller: subprocess.Popen[str] | None = None
    job: _OwnedProcessJob | None = None
    child_handle = None
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
    kernel32.OpenProcess.restype = ctypes.c_void_p
    kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    kernel32.WaitForSingleObject.restype = ctypes.c_uint32
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    kernel32.CloseHandle.restype = ctypes.c_int
    try:
        _wait_for_marker(ready, "ready", guard)
        child_script = tmp_path / "held-child.ahk"
        child_script.write_text(
            '#Requires AutoHotkey v2.0\n#NoTrayIcon\nFileAppend(ProcessExist(), A_Args[1], "UTF-8")\nSleep(60000)\n',
            encoding="utf-8",
        )
        controller_script = tmp_path / "held-controller.ahk"
        controller_script.write_text(
            '#Requires AutoHotkey v2.0\n#NoTrayIcon\n'
            'while !FileExist(A_Args[1])\n    Sleep(25)\n'
            'A_Clipboard := "temporary controller value"\n'
            'Run(\'"\' A_AhkPath \'" "\' A_Args[2] \'" "\' A_Args[3] \'"\', , "Hide")\n'
            'FileAppend("modified", A_Args[4], "UTF-8")\nSleep(60000)\n',
            encoding="utf-8",
        )
        start, child_pid_path, controller_ready = (tmp_path / name for name in ("start", "child-pid", "controller-ready"))
        controller = subprocess.Popen(
            [executable, "/ErrorStdOut=UTF-8", str(controller_script), str(start), str(child_script), str(child_pid_path), str(controller_ready)],
            cwd=tmp_path,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            text=True,
        )
        job = _attach_owned_job(controller)
        start.write_text("start", encoding="utf-8")
        deadline = time.monotonic() + 15
        while (not controller_ready.exists() or not child_pid_path.exists()) and time.monotonic() < deadline:
            time.sleep(0.05)
        assert controller_ready.read_text(encoding="utf-8-sig") == "modified"
        child_pid = int(child_pid_path.read_text(encoding="utf-8-sig"))
        child_handle = kernel32.OpenProcess(0x00100000, False, child_pid)
        assert child_handle, f"Cannot inspect scratch child PID {child_pid}"
        _stop_owned_process(controller)
        assert job.active_processes() >= 1
        job.close()
        assert kernel32.WaitForSingleObject(child_handle, 10000) == 0
        release.write_text("release", encoding="utf-8")
        guard.wait(timeout=15)
        assert guard.returncode == 0
        assert restored.read_text(encoding="utf-8-sig") == "restored"
        verify = tmp_path / "verify-synthetic-clipboard.ahk"
        verify.write_text(
            '#Requires AutoHotkey v2.0\n#NoTrayIcon\n'
            'if (A_Clipboard != "guard synthetic sentinel")\n    ExitApp(1)\nExitApp(0)\n',
            encoding="utf-8",
        )
        subprocess.run([executable, "/ErrorStdOut=UTF-8", str(verify)], check=True, timeout=15)
    finally:
        if controller is not None:
            _stop_owned_process(controller)
        if job is not None:
            job.close()
        if child_handle:
            kernel32.CloseHandle(child_handle)
        if guard.poll() is None:
            release.write_text("release", encoding="utf-8")
            guard.wait(timeout=15)


@pytest.mark.spec_exempt(reason="Validates retry of temporarily locked guard registration files.")
def test_clipboard_guard_waits_for_locked_registration_files(tmp_path: Path) -> None:
    executable = _autohotkey_executable(Path(__file__).parents[2])
    tracking_dir = tmp_path / "guard-processes"
    tracking_dir.mkdir()
    ready, release, restored = (tmp_path / name for name in ("ready", "release", "restored"))
    guard_script = tmp_path / "guard.ahk"
    write_clipboard_guard(guard_script, registration_test_mode=True)
    guard_process = subprocess.Popen(
        [executable, "/ErrorStdOut=UTF-8", str(guard_script), str(ready), str(release),
         str(restored), str(os.getpid()), str(tracking_dir)],
        cwd=tmp_path, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, text=True,
    )
    clipboard_guard = _ClipboardGuard(tracking_dir, guard_process)
    try:
        _wait_for_marker(ready, "ready", guard_process)
        _exercise_locked_registration_files(tmp_path, executable, clipboard_guard)
    finally:
        release.write_text("release", encoding="utf-8")
        guard_process.wait(timeout=15)
    assert guard_process.returncode == 0
    assert restored.read_text(encoding="utf-8-sig") == "restored"


def _exercise_locked_registration_files(tmp_path: Path, executable: str, clipboard_guard: _ClipboardGuard) -> None:
    script = tmp_path / "held-owned.ahk"
    script.write_text('#Requires AutoHotkey v2.0\n#NoTrayIcon\nSleep(60000)\n', encoding="utf-8")
    child = subprocess.Popen([executable, "/ErrorStdOut=UTF-8", str(script)], creationflags=0x00000004, text=True)
    job = _attach_owned_job(child)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p]
    kernel32.CreateFileW.restype = ctypes.c_void_p
    kernel32.WriteFile.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_void_p]
    kernel32.WriteFile.restype = ctypes.c_int
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    kernel32.CloseHandle.restype = ctypes.c_int
    try:
        for path, value in (
            (clipboard_guard.tracking_dir / "owned.job", job.name),
            (clipboard_guard.tracking_dir / f"{child.pid}.pid", str(child.pid)),
        ):
            handle = kernel32.CreateFileW(str(path), 0x40000000, 0, None, 1, 0x80, None)
            assert handle != ctypes.c_void_p(-1).value, f"Cannot create locked file {path}"
            try:
                data = value.encode("utf-8")
                buffer = ctypes.create_string_buffer(data)
                written = ctypes.c_uint32()
                assert kernel32.WriteFile(handle, buffer, len(data), ctypes.byref(written), None)
                assert written.value == len(data)
                _wait_for_marker(Path(f"{path}.read-failed"), "read-failed", clipboard_guard.process)
                assert clipboard_guard.process.poll() is None
                assert not Path(f"{path}.ack").exists()
            finally:
                kernel32.CloseHandle(handle)
            _wait_for_marker(Path(f"{path}.ack"), "ack", clipboard_guard.process)
    finally:
        job.terminate_and_wait()
        _stop_owned_process(child)
        job.close()


@pytest.mark.spec_exempt(reason="Validates clipboard restoration after an actual pytest process is killed.")
def test_killed_pytest_stops_owned_controller_before_restoring_clipboard(
    tmp_path: Path, clipboard_guard: _ClipboardGuard | None
) -> None:
    if os.environ.get("PROOFREAD_IT_RUN_INTERACTIVE_WINDOWS_TESTS") != "1":
        pytest.skip("Set PROOFREAD_IT_RUN_INTERACTIVE_WINDOWS_TESTS=1 on an isolated desktop")
    executable = _autohotkey_executable(Path(__file__).parents[2])
    set_clipboard = tmp_path / "set-kill-sentinel.ahk"
    set_clipboard.write_text(
        '#Requires AutoHotkey v2.0\n#NoTrayIcon\nA_Clipboard := "pytest kill sentinel"\nExitApp()\n', encoding="utf-8"
    )
    subprocess.run([executable, "/ErrorStdOut=UTF-8", str(set_clipboard)], check=True, timeout=15)
    inner_test = tmp_path / "test_killed_inner.py"
    marker = tmp_path / "inner-running.json"
    guard_registration = tmp_path / "inner-guard.json"
    base = tmp_path / "inner-pytest"
    inner_test.write_text(
        """import json, os, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, os.environ['PROOFREAD_IT_TEST_HELPERS'])
from test_entry_modes import clipboard_guard, _attach_owned_job, _resume_owned_process

def test_hold(tmp_path, clipboard_guard):
    script = tmp_path / 'held-controller.ahk'
    descendant = tmp_path / 'held-descendant.ahk'
    active = tmp_path / 'controller-active'
    descendant_pid = tmp_path / 'descendant-pid'
    descendant.write_text('#Requires AutoHotkey v2.0\\n#NoTrayIcon\\nA_Clipboard := "inner modified"\\nFileAppend(ProcessExist(), A_Args[1], "UTF-8")\\nloop {\\n    A_Clipboard := "inner modified"\\n    Sleep(100)\\n}\\n', encoding='utf-8')
    script.write_text('#Requires AutoHotkey v2.0\\n#NoTrayIcon\\nRun(Chr(34) A_AhkPath Chr(34) " " Chr(34) A_Args[2] Chr(34) " " Chr(34) A_Args[3] Chr(34), , "Hide")\\nFileAppend("active", A_Args[1], "UTF-8")\\nSleep(60000)\\n', encoding='utf-8')
    child = subprocess.Popen([os.environ['PROOFREAD_IT_TEST_AHK'], '/ErrorStdOut=UTF-8', str(script), str(active), str(descendant), str(descendant_pid)], creationflags=4)
    job = _attach_owned_job(child)
    clipboard_guard.register_job(job)
    _resume_owned_process(child, clipboard_guard)
    deadline = time.monotonic() + 20
    while (not active.exists() or not descendant_pid.exists()) and time.monotonic() < deadline:
        time.sleep(.05)
    assert active.exists() and descendant_pid.exists()
    Path(os.environ['PROOFREAD_IT_TEST_MARKER']).write_text(json.dumps({'pytest_pid': os.getpid(), 'child_pid': child.pid, 'descendant_pid': int(descendant_pid.read_text(encoding='utf-8-sig'))}), encoding='utf-8')
    while True:
        time.sleep(1)
""",
        encoding="utf-8",
    )
    environment = os.environ.copy()
    environment["PROOFREAD_IT_TEST_HELPERS"] = str(Path(__file__).parent)
    environment["PROOFREAD_IT_TEST_AHK"] = executable
    environment["PROOFREAD_IT_TEST_MARKER"] = str(marker)
    environment["PROOFREAD_IT_GUARD_REGISTRATION"] = str(guard_registration)
    if os.environ.get("PROOFREAD_IT_TEST_EARLY_ABORT") == "1":
        environment["PROOFREAD_IT_TEST_HOLD_GUARD_SETUP"] = "1"
    inner = subprocess.Popen(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-o", "addopts=", f"--basetemp={base}", str(inner_test)],
        cwd=tmp_path,
        env=environment,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        text=True,
        creationflags=0x00000004,  # CREATE_SUSPENDED
    )
    outer_job = _attach_owned_job(inner)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
    kernel32.OpenProcess.restype = ctypes.c_void_p
    kernel32.TerminateProcess.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    handles: list[int] = []
    guard_handle = None
    try:
        assert clipboard_guard is not None
        clipboard_guard.register_job(outer_job)
        _resume_owned_process(inner, clipboard_guard)
        if os.environ.get("PROOFREAD_IT_TEST_EARLY_ABORT") == "1":
            deadline = time.monotonic() + 15
            while outer_job.active_processes() < 2 and time.monotonic() < deadline:
                time.sleep(0.05)
            assert outer_job.active_processes() >= 2
            assert not guard_registration.exists()
            pytest.fail("Injected failure before inner guard registration")
        deadline = time.monotonic() + 40
        while not marker.exists() and inner.poll() is None and time.monotonic() < deadline:
            time.sleep(0.05)
        info = json.loads(marker.read_text(encoding="utf-8"))
        registration = json.loads(guard_registration.read_text(encoding="utf-8"))
        guard_handle = kernel32.OpenProcess(0x00100001, False, registration["guard_pid"])
        assert guard_handle, "Cannot inspect inner clipboard guard"
        for pid in (info["pytest_pid"], info["child_pid"], info["descendant_pid"]):
            handle = kernel32.OpenProcess(0x00100001, False, pid)
            assert handle, f"Cannot inspect owned process {pid}"
            handles.append(handle)
        assert kernel32.TerminateProcess(handles[0], 1)
        assert kernel32.WaitForSingleObject(handles[0], 10000) == 0
        restored = base / "test_hold0" / "guard-restored.txt"
        deadline = time.monotonic() + 20
        while not restored.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        assert restored.exists(), "Inner guard did not restore the clipboard"
        assert kernel32.WaitForSingleObject(handles[1], 0) == 0
        assert kernel32.WaitForSingleObject(handles[2], 0) == 0
        verify = tmp_path / "verify-kill-sentinel.ahk"
        verify.write_text(
            '#Requires AutoHotkey v2.0\n#NoTrayIcon\nif (A_Clipboard != "pytest kill sentinel")\n    ExitApp(1)\nExitApp(0)\n',
            encoding="utf-8",
        )
        subprocess.run([executable, "/ErrorStdOut=UTF-8", str(verify)], check=True, timeout=15)
    finally:
        for handle in handles:
            kernel32.CloseHandle(handle)
        if not guard_registration.exists():
            outer_job.terminate_and_wait()
        if guard_registration.exists():
            registration = json.loads(guard_registration.read_text(encoding="utf-8"))
            pytest_handle = kernel32.OpenProcess(0x00100001, False, registration["pytest_pid"])
            if pytest_handle:
                if kernel32.WaitForSingleObject(pytest_handle, 0) != 0:
                    kernel32.TerminateProcess(pytest_handle, 1)
                    kernel32.WaitForSingleObject(pytest_handle, 10000)
                kernel32.CloseHandle(pytest_handle)
            if not guard_handle:
                guard_handle = kernel32.OpenProcess(0x00100001, False, registration["guard_pid"])
        if inner.poll() is None:
            inner.terminate()
        inner.wait(timeout=15)
        try:
            if guard_handle and kernel32.WaitForSingleObject(guard_handle, 45000) != 0:
                kernel32.TerminateProcess(guard_handle, 1)
                kernel32.WaitForSingleObject(guard_handle, 10000)
                pytest.fail("Inner clipboard guard did not finish")
        finally:
            if guard_handle:
                kernel32.CloseHandle(guard_handle)
            outer_job.terminate_and_wait()
            outer_job.close()


@pytest.mark.parametrize("mode", ["direct", "included"])
@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-011",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-128",
)
def test_shipped_entry_runs_from_direct_and_include_hosts(
    tmp_path: Path,
    mode: str,
    clipboard_guard: _ClipboardGuard | None,
) -> None:
    """A real hotkey reaches the scratch backend in each supported entry mode."""
    if os.environ.get("PROOFREAD_IT_RUN_INTERACTIVE_WINDOWS_TESTS") != "1":
        pytest.skip("Set PROOFREAD_IT_RUN_INTERACTIVE_WINDOWS_TESTS=1 on an isolated desktop")
    repository_root = Path(__file__).parents[2]
    executable = _autohotkey_executable(repository_root)
    layout = prepare_scratch_layout(tmp_path, repository_root)
    settings_path = layout.root / "config" / "settings.json"
    settings = json.loads(settings_path.read_text(encoding="utf-8"))
    settings["default_profile"] = "qa_default"
    settings_path.write_text(json.dumps(settings), encoding="utf-8")
    profiles_path = layout.root / "config" / "profiles.json"
    profiles = json.loads(profiles_path.read_text(encoding="utf-8"))
    profiles["profiles"]["qa_default"] = {
        **profiles["profiles"]["proofread"],
        "instructions": "Use the configured default test profile.",
    }
    profiles_path.write_text(json.dumps(profiles), encoding="utf-8")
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
        creationflags=0x00000004,  # CREATE_SUSPENDED
    )
    job = _attach_owned_job(process)
    try:
        assert clipboard_guard is not None
        clipboard_guard.register_job(job)
        _resume_owned_process(process, clipboard_guard)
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
            creationflags=0x00000004,  # CREATE_SUSPENDED
        )
        _attach_and_resume_controller(job, controller_process, clipboard_guard)
        try:
            controller_process.wait(timeout=40)
        except subprocess.TimeoutExpired:
            _stop_owned_process(controller_process)
            if not controller_status.exists():
                pytest.fail("Controller did not signal readiness before its timeout")
            pytest.fail(
                "The controlled editor did not finish: "
                + controller_status.read_text(encoding="utf-8-sig")
            )
        controller_status_text = controller_status.read_text(encoding="utf-8-sig")
        if controller_status_text == "error: Interactive desktop unavailable.":
            pytest.skip("An interactive Windows desktop is required for real-hotkey coverage")
        assert controller_process.returncode == 0, (
            f"{controller_status_text}\nDispatch observations: "
            f"{_diagnostic_file(layout.root / 'dispatch-observations.jsonl')}\n"
            f"CLI PID: {_diagnostic_file(layout.cli_pid)}\n"
            f"Entry return code: {process.poll()}"
        )
        assert controller_status_text == "readycompleted"
        event_lines = layout.event_log.read_text(encoding="utf-8").splitlines()
        assert len(event_lines) == 1
        event = json.loads(event_lines[0])
        assert event["event"] == "invocation_completed"
        assert event["profile"] == "qa_default"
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
        assert event["logical_request"]["parts"][0] == {
            "kind": "instructions", "text": "Use the configured default test profile."
        }
        assert (layout.root / "calls.txt").read_text(encoding="utf-8").splitlines() == [
            "cli", "resolver", "provider"
        ]
        observations = [
            json.loads(line)
            for line in (layout.root / "config-observations.jsonl").read_text(encoding="utf-8").splitlines()
        ]
        expected_config = layout.root / "config"
        assert observations == [
            {"loader": "source_settings", "path": str((expected_config / "settings.json").resolve())},
            {"loader": "cli_settings", "path": str((expected_config / "settings.json").resolve())},
            {"loader": "cli_profile", "path": str((expected_config / "profiles.json").resolve())},
        ]
        dispatches = [
            json.loads(line)
            for line in (layout.root / "dispatch-observations.jsonl").read_text(encoding="utf-8").splitlines()
        ]
        assert [entry["command"] for entry in dispatches] == ["source-check", "cli"]
        assert all(
            not any(arg == "--profile" or arg.startswith("--profile=") for arg in entry["arguments"])
            for entry in dispatches
        )
        _assert_dispatched_processes_exited(layout)
    finally:
        _finish_owned_job(process, job)

    assert process.poll() is not None


@pytest.mark.parametrize("mode", ["direct", "included"])
@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-135",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-136",
)
def test_hotkeys_reject_duplicates_during_held_request(tmp_path: Path, mode: str, clipboard_guard: _ClipboardGuard | None) -> None:
    """Both real hotkeys reject overlapping requests without another capture."""
    if os.environ.get("PROOFREAD_IT_RUN_INTERACTIVE_WINDOWS_TESTS") != "1":
        pytest.skip("Set PROOFREAD_IT_RUN_INTERACTIVE_WINDOWS_TESTS=1 on an isolated desktop")
    repository_root = Path(__file__).parents[2]
    executable = _autohotkey_executable(repository_root)
    layout = prepare_scratch_layout(tmp_path, repository_root)
    assert layout.entry_script.read_bytes() == (
        repository_root / "automation" / "windows" / "proofread-it.ahk"
    ).read_bytes()
    source = layout.entry_script.read_text(encoding="utf-8")
    needle = '        activeWindow := WinExist("A")'
    assert source.count(needle) == 1
    observations_path = tmp_path / "window-observations.txt"
    tooltip_calls_path = tmp_path / "tooltip-calls.txt"
    source = source.replace(
        needle,
        f'        FileAppend("observed`n", "{observations_path}", "UTF-8")\n' + needle,
    )
    tooltip_call = '    ToolTip("Proofreading is already in progress.", , , 20)'
    assert source.count(tooltip_call) == 1
    source = source.replace(tooltip_call, '    ObserveConcurrentTooltip("Proofreading is already in progress.")')
    source += (
        '\nObserveConcurrentTooltip(message) {\n'
        '    ToolTip(message, , , 20)\n'
        f'    FileAppend(message "`n", "{tooltip_calls_path}", "UTF-8")\n'
        '}\n'
    )
    layout.entry_script.write_text(source, encoding="utf-8")
    hold_path = tmp_path / "provider-ready.txt"
    release_path = tmp_path / "provider-release.txt"
    abort_path = tmp_path / "provider-abort.txt"
    status_path = tmp_path / "controller-status.txt"
    trace_path = tmp_path / "notifications.txt"
    controller = tmp_path / "concurrency-editor.ahk"
    write_concurrency_controller(controller)
    environment = _test_environment(layout)
    environment["PROOFREAD_IT_PROVIDER_HOLD"] = str(hold_path)
    environment["PROOFREAD_IT_PROVIDER_RELEASE"] = str(release_path)
    environment["PROOFREAD_IT_PROVIDER_ABORT"] = str(abort_path)
    ready = tmp_path / "include-ready.txt"
    entry = layout.entry_script
    if mode == "included":
        entry = tmp_path / "concurrency-include-host.ahk"
        write_include_host(entry, layout.entry_script, ready)
    process = subprocess.Popen(
        [executable, "/ErrorStdOut=UTF-8", str(entry), str(ready)],
        cwd=tmp_path,
        env=environment,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        text=True,
        creationflags=0x00000004,  # CREATE_SUSPENDED
    )
    job = _attach_owned_job(process)
    try:
        assert clipboard_guard is not None
        clipboard_guard.register_job(job)
        _resume_owned_process(process, clipboard_guard)
        _wait_for_running(process)
        if mode == "included":
            deadline = time.monotonic() + 3
            while not ready.exists() and time.monotonic() < deadline:
                time.sleep(0.05)
            assert ready.read_text(encoding="utf-8-sig") == "ready"
        controller_process = subprocess.Popen(
            [
                executable, "/ErrorStdOut=UTF-8", str(controller), str(status_path),
                str(hold_path), str(release_path), str(abort_path), str(layout.cli_pid),
                str(process.pid), str(trace_path),
            ],
            cwd=tmp_path,
            env=environment,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            text=True,
            creationflags=0x00000004,  # CREATE_SUSPENDED
        )
        _attach_and_resume_controller(job, controller_process, clipboard_guard)
        try:
            controller_process.wait(timeout=120)
        except subprocess.TimeoutExpired:
            abort_path.write_text("abort", encoding="utf-8")
            try:
                controller_process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                _stop_owned_process(controller_process)
            pytest.fail(f"Concurrency controller timed out: {_diagnostic_file(status_path)}")
        status = _diagnostic_file(status_path)
        if status == "error: Interactive desktop unavailable.":
            pytest.skip("An interactive Windows desktop is required for real-hotkey coverage")
        assert controller_process.returncode == 0, f"{status}\n{_diagnostic_file(trace_path)}"
        assert status == "completed"
        assert observations_path.read_text(encoding="utf-8-sig").splitlines() == ["observed"]
        assert trace_path.read_text(encoding="utf-8-sig").splitlines() == [
            "show_full:visible",
            "copy_final:visible",
        ]
        assert tooltip_calls_path.read_text(encoding="utf-8-sig").splitlines() == [
            "Proofreading is already in progress.",
            "Proofreading is already in progress.",
        ]
        assert (layout.root / "calls.txt").read_text(encoding="utf-8").splitlines() == [
            "cli", "resolver", "provider"
        ]
        dispatches = [
            json.loads(line)
            for line in (layout.root / "dispatch-observations.jsonl").read_text(encoding="utf-8").splitlines()
        ]
        assert [entry["command"] for entry in dispatches] == ["source-check", "cli"]
        events = [json.loads(line) for line in layout.event_log.read_text(encoding="utf-8").splitlines()]
        assert len(events) == 1
        assert events[0]["event"] == "invocation_completed"
        assert events[0]["action"] == "show_full"
        assert events[0]["source_text"] == "Selection for held request."
    finally:
        try:
            if not release_path.exists() and not abort_path.exists():
                abort_path.write_text("abort", encoding="utf-8")
        finally:
            _finish_owned_job(process, job)


@pytest.mark.parametrize("mode", ["direct", "included"])
@pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-128")
def test_entry_modes_route_explicit_profile(tmp_path: Path, mode: str, clipboard_guard: _ClipboardGuard | None) -> None:
    """A test-only binding passes a nondefault profile through the real entry chain."""
    if os.environ.get("PROOFREAD_IT_RUN_INTERACTIVE_WINDOWS_TESTS") != "1":
        pytest.skip("Set PROOFREAD_IT_RUN_INTERACTIVE_WINDOWS_TESTS=1 on an isolated desktop")
    repository_root = Path(__file__).parents[2]
    executable = _autohotkey_executable(repository_root)
    layout = prepare_scratch_layout(tmp_path, repository_root)
    profiles_path = layout.root / "config" / "profiles.json"
    profiles = json.loads(profiles_path.read_text(encoding="utf-8"))
    profiles["profiles"]["qa_explicit"] = {
        **profiles["profiles"]["proofread"],
        "instructions": "Use this explicit test profile.",
    }
    profiles_path.write_text(json.dumps(profiles), encoding="utf-8")
    ready = tmp_path / "include-ready.txt"
    assert layout.entry_script.read_bytes() == (
        repository_root / "automation" / "windows" / "proofread-it.ahk"
    ).read_bytes()
    entry = layout.entry_script
    if mode == "included":
        entry = tmp_path / "explicit-profile-host.ahk"
        write_include_host(entry, layout.entry_script, ready)
    with entry.open("a", encoding="utf-8") as output:
        output.write('\n^!q::Invoke("qa_explicit", "copy_final")\n')
    controller = tmp_path / "explicit-profile-editor.ahk"
    status = tmp_path / "controller-status.txt"
    write_editor_controller(controller, hotkey="^!q")
    process = subprocess.Popen(
        [executable, "/ErrorStdOut=UTF-8", str(entry), str(ready)],
        cwd=tmp_path,
        env=_test_environment(layout),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        text=True,
        creationflags=0x00000004,  # CREATE_SUSPENDED
    )
    job = _attach_owned_job(process)
    try:
        assert clipboard_guard is not None
        clipboard_guard.register_job(job)
        _resume_owned_process(process, clipboard_guard)
        _wait_for_running(process)
        if mode == "included":
            deadline = time.monotonic() + 3
            while not ready.exists() and time.monotonic() < deadline:
                time.sleep(0.05)
            assert ready.read_text(encoding="utf-8-sig") == "ready"
        controller_process = subprocess.Popen(
            [executable, "/ErrorStdOut=UTF-8", str(controller), str(layout.event_log), str(status)],
            cwd=tmp_path,
            env=_test_environment(layout),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            text=True,
            creationflags=0x00000004,  # CREATE_SUSPENDED
        )
        _attach_and_resume_controller(job, controller_process, clipboard_guard)
        try:
            controller_process.wait(timeout=40)
        except subprocess.TimeoutExpired:
            _stop_owned_process(controller_process)
            pytest.fail("The explicit-profile controller timed out")
        status_text = status.read_text(encoding="utf-8-sig") if status.exists() else ""
        if status_text == "error: Interactive desktop unavailable.":
            pytest.skip("An interactive Windows desktop is required for real-hotkey coverage")
        assert controller_process.returncode == 0, status_text
        assert status_text == "readycompleted"
        events = [json.loads(line) for line in layout.event_log.read_text(encoding="utf-8").splitlines()]
        assert len(events) == 1
        assert events[0]["event"] == "invocation_completed"
        assert events[0]["profile"] == "qa_explicit"
        assert events[0]["action"] == "copy_final"
        assert events[0]["source_text"] == "Selection from entry mode test."
        assert events[0]["logical_request"]["parts"][0] == {
            "kind": "instructions", "text": "Use this explicit test profile."
        }
        dispatches = [
            json.loads(line)
            for line in (layout.root / "dispatch-observations.jsonl").read_text(encoding="utf-8").splitlines()
        ]
        assert [entry["command"] for entry in dispatches] == ["source-check", "cli"]
        for entry in dispatches:
            arguments = entry["arguments"]
            assert sum(arg == "--profile" or arg.startswith("--profile=") for arg in arguments) == 1
            assert arguments[arguments.index("--profile") + 1] == "qa_explicit"
        assert (layout.root / "calls.txt").read_text(encoding="utf-8").splitlines() == [
            "cli", "resolver", "provider"
        ]
    finally:
        _finish_owned_job(process, job)
    assert process.poll() is not None


@pytest.mark.parametrize("mode", ["direct", "included"])
@pytest.mark.parametrize("scenario", _GAP_004_SCENARIOS, ids=lambda item: f"{item.name}-{item.action}")
@pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-012")
def test_entry_modes_preserve_hotkey_boundary_behavior(
    tmp_path: Path,
    mode: str,
    scenario: EntryScenario,
    clipboard_guard: _ClipboardGuard | None,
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
    if scenario.error_case == "configuration":
        settings_document["api"]["retry_count"] = -1
        settings_path.write_text(json.dumps(settings_document), encoding="utf-8")
    controller = tmp_path / "gap-004-controlled-editor.ahk"
    status_path = tmp_path / "controller-status.txt"
    clipboard_path = tmp_path / "clipboard.txt"
    copy_count_path = tmp_path / "copy-count.txt"
    completion_path = tmp_path / "invocation-returned.txt"
    capture_duration_path = tmp_path / "capture-duration.txt"
    window_events_path = tmp_path / "window-show-events.txt"
    hook_ready_path = tmp_path / "window-hook-ready.txt"
    result_hwnd_path = tmp_path / "result-hwnd.txt"
    barrier_ack_path = tmp_path / "window-barrier-ack.txt"
    ui_path = tmp_path / "observed-ui.txt"
    trace_path = tmp_path / "controller-trace.txt"
    controller_error_path = tmp_path / "controller-stderr.txt"
    entry_error_path = tmp_path / "entry-stderr.txt"
    write_scenario_controller(controller)

    entry = layout.entry_script
    include_ready = tmp_path / "include-ready.txt"
    original = (repository_root / "automation" / "windows" / "proofread-it.ahk").read_bytes()
    assert layout.entry_script.read_bytes() == original
    source = layout.entry_script.read_text(encoding="utf-8")
    needle = '    Invoke("", action)'
    assert source.count(needle) == 1
    source = source.replace(
        needle,
        needle + f'\n    FileAppend("returned", "{completion_path}", "UTF-8")',
    )
    if scenario.name in {"show_full", "copy_final", "prevent_copy", "malformed_response"}:
        needle = '        selectedText := CaptureSelectedText()'
        assert source.count(needle) == 1
        source = source.replace(
            needle,
            '        captureStarted := A_TickCount\n' + needle
            + f'\n        FileAppend(A_TickCount - captureStarted, "{capture_duration_path}", "UTF-8")',
        )
    layout.entry_script.write_text(source, encoding="utf-8")
    if mode == "included":
        entry = tmp_path / "outside-scratch-host.ahk"
        write_include_host(entry, layout.entry_script, include_ready)

    environment = _test_environment(
        layout, provider_failure=scenario.provider_failure, provider_output=scenario.provider_output,
        error_case=scenario.error_case,
    )
    environment["PROOFREAD_IT_WINDOW_HOOK_READY"] = str(hook_ready_path)
    environment["PROOFREAD_IT_WINDOW_BARRIER_ACK"] = str(barrier_ack_path)
    with entry_error_path.open("w", encoding="utf-8") as entry_errors:
        process = subprocess.Popen(
            [executable, "/ErrorStdOut=UTF-8", str(entry), str(include_ready)],
            cwd=tmp_path,
            env=environment,
            stdout=subprocess.DEVNULL,
            stderr=entry_errors,
            text=True,
            creationflags=0x00000004,  # CREATE_SUSPENDED
        )
    job = _attach_owned_job(process)
    try:
        assert clipboard_guard is not None
        clipboard_guard.register_job(job)
        _resume_owned_process(process, clipboard_guard)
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
                    str(completion_path),
                    "1" if scenario.binary_clipboard else "0",
                    "1" if scenario.prevent_copy else "0",
                    str(window_events_path),
                    str(hook_ready_path),
                    str(result_hwnd_path),
                    str(barrier_ack_path),
                ],
                cwd=tmp_path,
                env=environment,
                stdout=subprocess.DEVNULL,
                stderr=controller_errors,
                text=True,
                creationflags=0x00000004,  # CREATE_SUSPENDED
            )
        _attach_and_resume_controller(job, controller_process, clipboard_guard)
        try:
            controller_process.wait(timeout=120)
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
        assert completion_path.read_text(encoding="utf-8-sig") == "returned"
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
        dispatches = [
            json.loads(line)
            for line in (layout.root / "dispatch-observations.jsonl").read_text(encoding="utf-8").splitlines()
        ]
        expected_dispatches = ["source-check"]
        if scenario.name in {"no_selection", "prevent_copy"}:
            expected_dispatches.append("invocation-failure")
        elif scenario.exclusion is None and scenario.error_case != "configuration":
            expected_dispatches.append("cli")
        assert [entry["command"] for entry in dispatches] == expected_dispatches
        copy_count = int(copy_count_path.read_text(encoding="utf-8-sig"))
        if scenario.name in {"show_full", "copy_final", "prevent_copy"}:
            capture_ms = int(capture_duration_path.read_text(encoding="utf-8-sig"))
            assert 0 <= capture_ms <= 5000
            if scenario.prevent_copy:
                assert capture_ms >= 800
        if scenario.name in {"show_full", "copy_final", "backend_failure", "malformed_response"}:
            assert calls == ["cli", "resolver", "provider"]
        elif scenario.error_case == "credential":
            assert calls == ["cli", "resolver"]
        elif scenario.error_case and scenario.error_case != "configuration":
            assert calls == ["cli", "resolver", "provider"]
        else:
            assert calls == []
        assert copy_count == (0 if scenario.exclusion or scenario.error_case == "configuration" else 1)
        presentation_path = layout.root / "presentation-calls.txt"
        if scenario.name == "show_full":
            assert presentation_path.read_text(encoding="utf-8").splitlines() == ["show_result"]
            assert window_events_path.exists(), "No OS window-show event was observed for the result PID"
            window_events = window_events_path.read_text(encoding="utf-8-sig").splitlines()
            assert result_hwnd_path.read_text(encoding="utf-8-sig") in window_events
        else:
            assert not presentation_path.exists()
            assert not window_events_path.exists(), "A result-process window was shown unexpectedly"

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
            assert json.loads(event["model_output"]) == event["normalized_result"]
            if scenario.name == "show_full":
                assert observed_clipboard == ("CF_DIB verified" if scenario.binary_clipboard else _SENTINEL)
                if scenario.binary_clipboard:
                    assert completion_path.read_text(encoding="utf-8-sig") == "returned"
                explanation = Path(f"{layout.widget_prefix}0.txt").read_text(encoding="utf-8")
                result = Path(f"{layout.widget_prefix}1.txt").read_text(encoding="utf-8")
                assert explanation == "Fixture explanation."
                assert result == _FINAL_TEXT
                assert result != event["model_output"]
            else:
                assert completion_path.read_text(encoding="utf-8-sig") == "returned"
                assert observed_clipboard == _FINAL_TEXT
                assert observed_clipboard != event["model_output"]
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
            if scenario.name in {"no_selection", "prevent_copy"}:
                assert event["stage"] == "selection"
                assert event["source_text"] is None
                assert observed_ui == "No selected text was detected."
            elif scenario.name == "malformed_response":
                assert completion_path.read_text(encoding="utf-8-sig") == "returned"
                assert event["error"]["type"] == "MalformedResponseError"
                assert event["error"]["detail"] == "The model returned a malformed response."
                assert event["normalized_result"] is None
                assert observed_ui == "The model returned a malformed response.\n"
                assert event["raw_response"]["debug"] == "Bearer [REDACTED]"
                assert "fixture-key" not in event_lines[0]
            elif scenario.error_case:
                expected_stage, expected_type, expected_message = _ERROR_EXPECTATIONS[scenario.error_case]
                assert event.get("stage") == expected_stage
                assert event["error"]["type"] == expected_type
                assert event["error"]["detail"] == expected_message
                assert observed_ui == expected_message + "\n"
                assert "fixture-key" not in event_lines[0]
                attempts = layout.root / "http-attempts.txt"
                if scenario.error_case in {"configuration", "credential"}:
                    assert not attempts.exists()
                else:
                    assert attempts.read_text(encoding="utf-8").splitlines() == ["attempt"]
                if scenario.error_case in {"authentication", "rate_limit", "server", "model"}:
                    diagnostics = event["error"]["diagnostics"]
                    assert diagnostics["request_id"] == "req_fixture_[REDACTED]"
                    assert diagnostics["http_status"] == {
                        "authentication": 401, "rate_limit": 429, "server": 500, "model": 404,
                    }[scenario.error_case]
                    assert diagnostics["provider_error_type"] == {
                        "authentication": "AuthenticationError", "rate_limit": "RateLimitError",
                        "server": "InternalServerError", "model": "NotFoundError",
                    }[scenario.error_case]
                    assert diagnostics["provider_code"] == (
                        "model_not_found" if scenario.error_case == "model" else "failure"
                    )
                if scenario.error_case in {"timeout", "connection"}:
                    assert event["error"]["diagnostics"]["provider_error_type"] == {
                        "timeout": "APITimeoutError", "connection": "APIConnectionError",
                    }[scenario.error_case]
                if scenario.error_case == "empty":
                    assert event["raw_response"]["debug"] == "Bearer [REDACTED]"
            else:
                assert event["error"]["type"] == "ProviderError"
                assert observed_ui == "GAP-004 fake provider failure\n"
        assert "fixture-key" not in observed_ui
        _assert_dispatched_processes_exited(layout)
    finally:
        _finish_owned_job(process, job)

    assert process.poll() is not None
