"""Unit tests for interactive Windows credential management."""

import ctypes
import getpass
import io
import json
import os
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from proofread_it.credential_cli import main
from proofread_it.providers.credentials import (
    Win32CredentialApi,
    WindowsCredentialStore,
    _CredentialW,
)


class FakeCredentialStore:
    def __init__(self) -> None:
        self.writes: list[tuple[str, str]] = []
        self.deleted_targets: list[str] = []

    def read(self, target: str) -> str:
        raise AssertionError("read must not be called")

    def write(self, target: str, api_key: str) -> None:
        self.writes.append((target, api_key))

    def delete(self, target: str) -> None:
        self.deleted_targets.append(target)


def _write_settings(path: Path, source: str = "windows_credential_manager") -> None:
    credential = (
        {"source": source, "target": "ProofreadIt/Test"}
        if source == "windows_credential_manager"
        else {"source": source}
    )
    path.write_text(
        json.dumps(
            {
                "schema_version": 2,
                "api": {
                    "model": "gpt-5.6-luna",
                    "timeout_seconds": 30,
                    "max_output_tokens": 2048,
                    "retry_count": 2,
                },
                "credential": credential,
                "default_profile": "proofread",
                "context": {
                    "fields": [],
                    "exclusions": {"process_names": [], "window_title_words": []},
                },
                "concurrency": {"lock_path": "request.lock"},
                "logging": {"path": "events.jsonl"},
            }
        ),
        encoding="utf-8",
    )


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-073",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-072",
)
def test_set_prompts_for_and_writes_the_key_without_printing_it(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    settings_path = tmp_path / "settings.json"
    _write_settings(settings_path)
    store = FakeCredentialStore()
    sentinel = "management-sentinel-must-not-appear"

    exit_code = main(
        ["--settings", str(settings_path), "set"],
        store=store,
        prompt=lambda _message: sentinel,
    )

    captured = capsys.readouterr()
    assert exit_code == 0
    assert store.writes == [("ProofreadIt/Test", sentinel)]
    assert sentinel not in captured.out + captured.err


@pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-066")
def test_set_uses_local_machine_persistence_in_native_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings_path = tmp_path / "settings.json"
    _write_settings(settings_path)
    library = MagicMock()
    writes: list[tuple[int, int, str, str, bytes, int, int]] = []

    def capture_write(pointer: object, flags: int) -> int:
        credential = ctypes.cast(pointer, ctypes.POINTER(_CredentialW)).contents
        writes.append(
            (
                credential.Flags,
                credential.Type,
                credential.TargetName,
                credential.UserName,
                ctypes.string_at(credential.CredentialBlob, credential.CredentialBlobSize),
                credential.Persist,
                flags,
            )
        )
        return 1

    library.CredWriteW.side_effect = capture_write
    loader = MagicMock(return_value=library)
    monkeypatch.setattr(ctypes, "WinDLL", loader, raising=False)
    store = WindowsCredentialStore(Win32CredentialApi())

    result = main(
        ["--settings", str(settings_path), "set"],
        store=store,
        prompt=lambda _message: "  key-юникод  ",
    )

    assert result == 0
    loader.assert_called_once_with("Advapi32.dll", use_last_error=True)
    assert library.CredWriteW.call_count == 1
    assert writes == [
        (0, 1, "ProofreadIt/Test", "OPENAI_API_KEY", "key-юникод".encode("utf-16-le"), 2, 0)
    ]
    library.CredReadW.assert_not_called()
    library.CredDeleteW.assert_not_called()
    library.CredFree.assert_not_called()


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-073",
)
def test_remove_deletes_only_the_configured_target(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    settings_path = tmp_path / "settings.json"
    _write_settings(settings_path)
    store = FakeCredentialStore()

    exit_code = main(["--settings", str(settings_path), "remove"], store=store)

    assert exit_code == 0
    assert store.deleted_targets == ["ProofreadIt/Test"]
    assert "ProofreadIt/Test" in capsys.readouterr().out


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-063",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-073",
)
def test_file_source_cannot_be_managed_as_a_windows_credential(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    settings_path = tmp_path / "settings.json"
    _write_settings(settings_path, source="file")

    exit_code = main(
        ["--settings", str(settings_path), "set"],
        store=FakeCredentialStore(),
        prompt=lambda _message: "must-not-be-read",
    )

    captured = capsys.readouterr()
    assert exit_code == 1
    assert "windows_credential_manager" in captured.err
    assert "must-not-be-read" not in captured.out + captured.err


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-059",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-073",
)
def test_powershell_management_wrapper_never_accepts_or_reads_the_key() -> None:
    wrapper = Path("scripts/manage-credential.ps1").read_text(encoding="utf-8")

    assert "ApiKey" not in wrapper
    assert "Read-Host" not in wrapper
    assert "Get-Content" not in wrapper
    assert "credential_cli" in wrapper


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-061",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-073",
)
@pytest.mark.parametrize("form", ["positional", "option", "invalid_action"])
def test_command_line_secret_is_rejected_before_prompt_or_store(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], form: str,
) -> None:
    settings_path = tmp_path / "settings.json"
    _write_settings(settings_path)
    store = FakeCredentialStore()
    sentinel = "command-line-sentinel"
    argument = {"positional": sentinel, "option": f"--api-key={sentinel}"}.get(form)
    args = ["--settings", str(settings_path), sentinel if form == "invalid_action" else "set"]
    if argument is not None:
        args.append(argument)
    with pytest.raises(SystemExit) as result:
        main(
            args,
            store=store,
            prompt=lambda _message: pytest.fail("prompt must not be reached"),
        )
    assert result.value.code == 2
    assert not store.writes
    assert not store.deleted_targets
    captured = capsys.readouterr()
    assert sentinel not in captured.out + captured.err


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-061",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-073",
)
def test_insecure_prompt_fallback_does_not_read_or_store_the_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    settings_path = tmp_path / "settings.json"
    _write_settings(settings_path)
    store = FakeCredentialStore()
    sentinel = "insecure-input-sentinel"
    input_stream = io.StringIO(sentinel + "\n")
    monkeypatch.setattr(sys, "stdin", input_stream)

    exit_code = main(
        ["--settings", str(settings_path), "set"],
        store=store,
        prompt=getpass.fallback_getpass,
    )

    captured = capsys.readouterr()
    assert exit_code != 0
    assert input_stream.tell() == 0
    assert not store.writes
    assert sentinel not in captured.out + captured.err
    assert "hidden" in captured.err.lower()


@pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-073")
def test_redirected_standard_input_is_rejected_before_prompt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    settings_path = tmp_path / "settings.json"
    _write_settings(settings_path)
    store = FakeCredentialStore()
    input_stream = io.StringIO("redirected-synthetic-key\n")
    monkeypatch.setattr(sys, "stdin", input_stream)

    def unexpected_prompt(_message: str) -> str:
        pytest.fail("redirected input must not reach the hidden prompt")

    monkeypatch.setattr(getpass, "getpass", unexpected_prompt)
    assert main(["--settings", str(settings_path), "set"], store=store, prompt=unexpected_prompt) == 1
    assert input_stream.tell() == 0
    assert not store.writes
    assert "hidden" in capsys.readouterr().err.lower()


@pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-073")
def test_missing_standard_input_is_rejected_before_prompt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    settings_path = tmp_path / "settings.json"
    _write_settings(settings_path)
    store = FakeCredentialStore()
    monkeypatch.setattr(sys, "stdin", None)

    assert main(["--settings", str(settings_path), "set"], store=store) == 1
    assert not store.writes
    assert "hidden" in capsys.readouterr().err.lower()


@pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-073")
@pytest.mark.skipif(sys.platform != "win32", reason="Windows NUL console detection")
def test_windows_nul_input_is_rejected_before_prompt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    settings_path = tmp_path / "settings.json"
    _write_settings(settings_path)
    store = FakeCredentialStore()

    def unexpected_prompt(_message: str) -> str:
        pytest.fail("NUL input must not reach the hidden prompt")

    monkeypatch.setattr(getpass, "getpass", unexpected_prompt)
    with open(os.devnull, encoding="utf-8") as input_stream:
        assert input_stream.isatty()  # Windows NUL is a character device, not a console.
        monkeypatch.setattr(sys, "stdin", input_stream)
        assert main(
            ["--settings", str(settings_path), "set"], store=store, prompt=unexpected_prompt,
        ) == 1

    assert not store.writes
    assert "hidden" in capsys.readouterr().err.lower()


@pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-061")
def test_invalid_settings_path_does_not_echo_argument(
    tmp_path: Path, capsys: pytest.CaptureFixture[str],
) -> None:
    sentinel = "settings-path-secret-sentinel"
    store = FakeCredentialStore()

    assert main(
        ["--settings", str(tmp_path / sentinel), "set"],
        store=store,
        prompt=lambda _message: pytest.fail("prompt must not be reached"),
    ) == 1
    captured = capsys.readouterr()
    assert sentinel not in captured.out + captured.err
    assert not store.writes
    assert not store.deleted_targets


@pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-073")
@pytest.mark.parametrize("error", [OSError("console unavailable"), EOFError("no input")])
def test_unavailable_hidden_prompt_does_not_store_key(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], error: Exception,
) -> None:
    settings_path = tmp_path / "settings.json"
    _write_settings(settings_path)
    store = FakeCredentialStore()

    def unavailable(_message: str) -> str:
        raise error

    assert main(["--settings", str(settings_path), "set"], store=store, prompt=unavailable) == 1
    assert not store.writes
    assert "hidden" in capsys.readouterr().err.lower()
