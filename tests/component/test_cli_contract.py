"""Tests for the automation-to-backend CLI contract."""

import json
import sys
import weakref
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import httpx2
import pytest
from openai import OpenAI

from proofread_it.cli import main
from proofread_it.concurrency import (
    CONCURRENT_EXIT_CODE,
    CONCURRENT_MESSAGE,
    SingleRequestLock,
)
from proofread_it.errors import (
    ProviderAuthenticationError,
    ProviderConnectionError,
    ProviderRateLimitError,
    ProviderServerError,
    ProviderTimeoutError,
    UnsupportedModelError,
)
from proofread_it.models import LogicalRequest
from proofread_it.providers.base import ProviderResponse
from proofread_it.providers.credentials import (
    CredentialError,
    WindowsCredentialStore,
    resolve_api_key,
)
from proofread_it.providers.openai import OpenAIProvider
from proofread_it.source_check import BLOCKED_EXIT_CODE

_SENTINEL_KEY = "cli-sentinel-key-must-not-appear"


@dataclass
class _FakeProvider:
    final_text: str = "She goes to the library."
    requests: list[LogicalRequest] = field(default_factory=list)

    def send(self, request: LogicalRequest) -> ProviderResponse:
        self.requests.append(request)
        return ProviderResponse(
            response_id="resp_cli",
            model="gpt-5.6-luna",
            api_status="completed",
            output_text=json.dumps(
                {"corrections": ["Fix agreement."], "final_text": self.final_text},
                ensure_ascii=False,
            ),
            raw_response={"id": "resp_cli", "status": "completed"},
        )


def _write_config(tmp_path: Path) -> Path:
    settings_path = tmp_path / "settings.json"
    settings_path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "api": {
                    "model": "gpt-5.6-luna",
                    "api_key_env": "OPENAI_API_KEY",
                    "timeout_seconds": 30,
                    "max_output_tokens": 2048,
                    "retry_count": 2,
                },
                "default_profile": "proofread",
                "context": {
                    "fields": ["application_name", "window_title"],
                    "exclusions": {"process_names": [], "window_title_words": []},
                },
                "concurrency": {"lock_path": "request.lock"},
                "logging": {"path": "events.jsonl"},
            }
        ),
        encoding="utf-8",
    )
    settings_path.with_name("profiles.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "profiles": {
                    "proofread": {
                        "task": "proofread_english",
                        "instructions": "Proofread the selected text.",
                        "context_fields": ["application_name", "window_title"],
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    return settings_path


def _connect_fake_provider(monkeypatch: pytest.MonkeyPatch, provider: _FakeProvider) -> None:
    monkeypatch.setattr("proofread_it.cli.resolve_api_key", lambda _settings: _SENTINEL_KEY)
    monkeypatch.setattr(
        "proofread_it.cli.OpenAIProvider",
        lambda _settings, api_key, **_kwargs: provider if api_key == _SENTINEL_KEY else None,
    )


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-052",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-095",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-119",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-130",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-144",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-145",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-159",
)
def test_cli_sends_captured_text_and_shows_the_validated_result(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings_path = _write_config(tmp_path)
    provider = _FakeProvider()
    _connect_fake_provider(monkeypatch, provider)
    monkeypatch.setenv("PROOFREAD_IT_SOURCE_PROCESS_NAME", "firefox.exe")
    monkeypatch.setenv("PROOFREAD_IT_SOURCE_WINDOW_TITLE", "Draft — Mozilla Firefox")
    monkeypatch.setenv("PROOFREAD_IT_SOURCE_TEXT", "She go to the library.")
    shown_results: list[dict[str, object]] = []
    monkeypatch.setattr("proofread_it.cli.show_result", lambda **result: shown_results.append(result))

    exit_code = main(
        [
            "--settings",
            str(settings_path),
            "--profile",
            "proofread",
            "--action",
            "show_full",
        ]
    )

    event = json.loads((tmp_path / "events.jsonl").read_text(encoding="utf-8"))
    assert exit_code == 0
    assert len(provider.requests) == 1
    assert json.loads(provider.requests[0]["parts"][2]["text"]) == {
        "source_context": {
            "application_name": "Firefox",
            "window_title": "Draft — Mozilla Firefox",
        },
        "selected_text": "She go to the library.",
    }
    assert shown_results == [
        {
            "explanations": ("Fix agreement.",),
            "final_text": "She goes to the library.",
        }
    ]
    assert event["event"] == "invocation_completed"
    assert event["raw_response"] == {"id": "resp_cli", "status": "completed"}
    assert event["retry_events"] == []
    assert _SENTINEL_KEY not in (tmp_path / "events.jsonl").read_text(encoding="utf-8")


@pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-072")
def test_show_full_releases_provider_and_key_before_opening_window(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings_path = _write_config(tmp_path)
    monkeypatch.setenv("PROOFREAD_IT_SOURCE_TEXT", "She go to the library.")
    monkeypatch.setattr("proofread_it.cli.resolve_api_key", lambda _settings: _SENTINEL_KEY)
    providers: list[weakref.ReferenceType[_FakeProvider]] = []
    displayed: list[dict[str, object]] = []

    class CyclicProvider(_FakeProvider):
        def __init__(self, key: str) -> None:
            super().__init__()
            self.key = key
            self.cycle = self

    def make_provider(_settings: object, api_key: str, **_kwargs: object) -> CyclicProvider:
        provider = CyclicProvider(api_key)
        providers.append(weakref.ref(provider))
        return provider

    def observe_window(**result: object) -> None:
        assert len(providers) == 1
        assert providers[0]() is None
        assert all(value != _SENTINEL_KEY for value in sys._getframe(1).f_locals.values())
        displayed.append(result)

    monkeypatch.setattr("proofread_it.cli.OpenAIProvider", make_provider)
    monkeypatch.setattr("proofread_it.cli.show_result", observe_window)

    assert main(["--settings", str(settings_path), "--action", "show_full"]) == 0
    assert displayed == [{"explanations": ("Fix agreement.",), "final_text": "She goes to the library."}]


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-119",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-131",
)
def test_copy_final_writes_only_validated_text_to_stdout(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capfdbinary: pytest.CaptureFixture[bytes],
) -> None:
    settings_path = _write_config(tmp_path)
    final_text = "I received the café menu.\r\nIt looks great — thanks!"
    provider = _FakeProvider(final_text=final_text)
    _connect_fake_provider(monkeypatch, provider)
    monkeypatch.setenv("PROOFREAD_IT_SOURCE_TEXT", "She go to the library.")
    shown_results: list[dict[str, object]] = []
    monkeypatch.setattr("proofread_it.cli.show_result", lambda **result: shown_results.append(result))

    exit_code = main(
        [
            "--settings",
            str(settings_path),
            "--profile",
            "proofread",
            "--action",
            "copy_final",
        ]
    )

    captured = capfdbinary.readouterr()
    assert exit_code == 0
    assert captured.out == final_text.encode("utf-8")
    assert captured.err == b""
    assert shown_results == []


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-128",
)
@pytest.mark.parametrize(
    ("requested_profile", "expected_profile"),
    [(None, "alternate"), ("proofread", "proofread")],
)
def test_cli_uses_configured_default_unless_profile_is_explicit(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    requested_profile: str | None,
    expected_profile: str,
) -> None:
    settings_path = _write_config(tmp_path)
    settings = json.loads(settings_path.read_text(encoding="utf-8"))
    settings["default_profile"] = "alternate"
    settings_path.write_text(json.dumps(settings), encoding="utf-8")
    profiles_path = settings_path.with_name("profiles.json")
    profiles = json.loads(profiles_path.read_text(encoding="utf-8"))
    profiles["profiles"]["alternate"] = {
        "task": "proofread_english",
        "instructions": "Alternate profile instructions.",
        "context_fields": [],
    }
    profiles_path.write_text(json.dumps(profiles), encoding="utf-8")
    provider = _FakeProvider()
    _connect_fake_provider(monkeypatch, provider)
    monkeypatch.setenv("PROOFREAD_IT_SOURCE_TEXT", "She go to the library.")

    arguments = ["--settings", str(settings_path), "--action", "copy_final"]
    if requested_profile is not None:
        arguments += ["--profile", requested_profile]
    exit_code = main(arguments)

    event = json.loads((tmp_path / "events.jsonl").read_text(encoding="utf-8"))
    assert exit_code == 0
    assert len(provider.requests) == 1
    assert event["profile"] == expected_profile
    assert provider.requests[0]["parts"][0]["text"] == (
        "Alternate profile instructions."
        if expected_profile == "alternate"
        else "Proofread the selected text."
    )


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-069",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-138",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-139",
)
def test_missing_credential_fails_before_constructing_the_provider(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    settings_path = _write_config(tmp_path)
    monkeypatch.setenv("PROOFREAD_IT_SOURCE_TEXT", "She go to the library.")
    def missing_credential(_settings: object) -> str:
        raise CredentialError("The configured API credential is unavailable")

    monkeypatch.setattr("proofread_it.cli.resolve_api_key", missing_credential)
    constructed = False

    def provider_factory(*_args: object) -> _FakeProvider:
        nonlocal constructed
        constructed = True
        return _FakeProvider()

    monkeypatch.setattr("proofread_it.cli.OpenAIProvider", provider_factory)

    exit_code = main(
        [
            "--settings",
            str(settings_path),
            "--profile",
            "proofread",
            "--action",
            "show_full",
        ]
    )

    captured = capsys.readouterr()
    assert exit_code == 1
    assert not constructed
    assert "configured API credential" in captured.err
    assert _SENTINEL_KEY not in captured.err
    event = json.loads((tmp_path / "events.jsonl").read_text(encoding="utf-8"))
    assert event["event"] == "invocation_failed"
    assert event["stage"] == "credential"
    assert event["source_text"] == "She go to the library."
    assert event["logical_request"] is None
    assert event["error"]["type"] == "CredentialError"


@pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-069")
@pytest.mark.parametrize("state", ["missing_profile", "missing_file", "unreadable", "empty", "malformed", "native_error"])
def test_real_resolver_failures_never_construct_provider(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, state: str
) -> None:
    settings_path = _write_config(tmp_path)
    monkeypatch.setenv("PROOFREAD_IT_SOURCE_TEXT", "Draft text")
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    secret_path = tmp_path / ".secrets" / "openai_token.txt"
    if state == "missing_profile":
        monkeypatch.delenv("USERPROFILE")
    elif state in {"unreadable", "empty"}:
        secret_path.parent.mkdir()
        if state == "unreadable":
            secret_path.mkdir()
        else:
            secret_path.write_text(" \n", encoding="utf-8")

    if state in {"malformed", "native_error"}:
        payload = json.loads(settings_path.read_text(encoding="utf-8"))
        payload["schema_version"] = 2
        payload["api"].pop("api_key_env")
        payload["credential"] = {"source": "windows_credential_manager", "target": "test"}
        settings_path.write_text(json.dumps(payload), encoding="utf-8")

        class Native:
            def read_blob(self, target: str) -> bytes:
                assert target == "test"
                if state == "native_error":
                    raise CredentialError("native failure")
                return b"x"

            def write_blob(self, target: str, username: str, blob: bytes) -> None:
                pytest.fail("unexpected write")

            def delete(self, target: str) -> None:
                pytest.fail("unexpected delete")

        store = WindowsCredentialStore(Native())
        monkeypatch.setattr("proofread_it.cli.resolve_api_key", lambda settings: resolve_api_key(settings, store=store))

    monkeypatch.setattr("proofread_it.cli.OpenAIProvider", lambda *_args, **_kwargs: pytest.fail("provider constructed"))
    assert main(["--settings", str(settings_path), "--action", "copy_final"]) == 1
    event = json.loads((tmp_path / "events.jsonl").read_text(encoding="utf-8"))
    assert event["stage"] == "credential"
    assert event["logical_request"] is None


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-071",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-124",
)
@pytest.mark.parametrize("source_text", [None, " ", "\t", "\r\n", " \t\r\n"])
def test_empty_or_whitespace_selection_is_logged_without_reading_the_credential(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    source_text: str | None,
) -> None:
    settings_path = _write_config(tmp_path)
    if source_text is None:
        monkeypatch.delenv("PROOFREAD_IT_SOURCE_TEXT", raising=False)
    else:
        monkeypatch.setenv("PROOFREAD_IT_SOURCE_TEXT", source_text)
    monkeypatch.setattr(
        "proofread_it.cli.resolve_api_key",
        lambda _settings: pytest.fail("credential must not be read"),
    )

    exit_code = main(["--settings", str(settings_path), "--action", "copy_final"])

    captured = capsys.readouterr()
    event = json.loads((tmp_path / "events.jsonl").read_text(encoding="utf-8"))
    assert exit_code == 1
    assert "No selected text" in captured.err
    assert event["stage"] == "selection"
    assert event["profile"] == "proofread"
    assert event["source_text"] is None
    assert event["api"] is None


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-071",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-138",
)
def test_invalid_profile_is_logged_before_credential_access(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings_path = _write_config(tmp_path)
    monkeypatch.setenv("PROOFREAD_IT_SOURCE_TEXT", "Draft text")
    monkeypatch.setattr(
        "proofread_it.cli.resolve_api_key",
        lambda _settings: pytest.fail("credential must not be read"),
    )

    exit_code = main(
        ["--settings", str(settings_path), "--profile", "missing", "--action", "show_full"]
    )

    event = json.loads((tmp_path / "events.jsonl").read_text(encoding="utf-8"))
    assert exit_code == 1
    assert event["stage"] == "profile"
    assert event["profile"] == "missing"
    assert event["source_text"] == "Draft text"
    assert event["error"]["type"] == "ConfigurationError"


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-071",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-089",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-090",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-093",
)
def test_excluded_source_fails_before_reading_credentials_or_constructing_provider(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    settings_path = _write_config(tmp_path)
    payload = json.loads(settings_path.read_text(encoding="utf-8"))
    payload["context"]["exclusions"]["process_names"] = ["KeePass.exe"]
    settings_path.write_text(json.dumps(payload), encoding="utf-8")
    monkeypatch.setenv("PROOFREAD_IT_SOURCE_PROCESS_NAME", "keepass.exe")
    monkeypatch.setenv("PROOFREAD_IT_SOURCE_TEXT", "must-not-be-sent")
    monkeypatch.setattr(
        "proofread_it.cli.resolve_api_key",
        lambda _settings: pytest.fail("credential must not be read"),
    )
    constructed = False

    def provider_factory(*_args: object) -> _FakeProvider:
        nonlocal constructed
        constructed = True
        return _FakeProvider()

    monkeypatch.setattr("proofread_it.cli.OpenAIProvider", provider_factory)

    exit_code = main(
        [
            "--settings",
            str(settings_path),
            "--profile",
            "proofread",
            "--action",
            "show_full",
        ]
    )

    captured = capsys.readouterr()
    raw_log = (tmp_path / "events.jsonl").read_text(encoding="utf-8")
    assert exit_code == BLOCKED_EXIT_CODE
    assert not constructed
    assert "KeePass.exe" in captured.err
    assert "must-not-be-sent" not in raw_log


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-071",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-135",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-136",
)
def test_parallel_invocation_is_rejected_before_credentials_or_provider(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    settings_path = _write_config(tmp_path)
    monkeypatch.setattr(
        "proofread_it.cli.resolve_api_key",
        lambda _settings: pytest.fail("credential must not be read"),
    )
    constructed = False

    def provider_factory(*_args: object) -> _FakeProvider:
        nonlocal constructed
        constructed = True
        return _FakeProvider()

    monkeypatch.setattr("proofread_it.cli.OpenAIProvider", provider_factory)

    with SingleRequestLock(tmp_path / "request.lock"):
        exit_code = main(
            [
                "--settings",
                str(settings_path),
                "--profile",
                "proofread",
                "--action",
                "copy_final",
            ]
        )

    captured = capsys.readouterr()
    assert exit_code == CONCURRENT_EXIT_CODE
    assert captured.out == ""
    assert captured.err.strip() == CONCURRENT_MESSAGE
    assert not constructed
    assert not (tmp_path / "events.jsonl").exists()


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-168",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-071",
)
@pytest.mark.parametrize("location", ["settings", "logging", "unselected_profile"])
def test_unknown_config_field_is_reported_before_credential_access(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], location: str
) -> None:
    settings_path = _write_config(tmp_path)
    path = settings_path if location != "unselected_profile" else settings_path.with_name("profiles.json")
    payload = json.loads(path.read_text(encoding="utf-8"))
    if location == "settings":
        payload["unexpected_field"] = True
        field_path = "settings.unexpected_field"
    elif location == "logging":
        payload["logging"]["unexpected_field"] = True
        field_path = "settings.logging.unexpected_field"
    else:
        payload["profiles"]["other"] = dict(payload["profiles"]["proofread"], unexpected_field=True)
        field_path = "profiles.profiles.other.unexpected_field"
    path.write_text(json.dumps(payload), encoding="utf-8")
    monkeypatch.setenv("PROOFREAD_IT_SOURCE_TEXT", "Draft text")
    monkeypatch.setattr("proofread_it.cli.resolve_api_key", lambda _settings: pytest.fail("credential read"))

    exit_code = main(["--settings", str(settings_path), "--action", "show_full"])

    assert exit_code == 1
    assert f"{field_path} is not supported" in capsys.readouterr().err


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-138",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-139",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-145",
)
@pytest.mark.parametrize(("failure", "message"), [
    (ProviderAuthenticationError("API authentication failed."), "API authentication failed."),
    (ProviderConnectionError("Could not connect to the model service."), "Could not connect to the model service."),
    (ProviderTimeoutError("The model request timed out."), "The model request timed out."),
    (ProviderRateLimitError("The model service rate limit was reached."), "The model service rate limit was reached."),
    (ProviderServerError("The model service is temporarily unavailable."), "The model service is temporarily unavailable."),
    (UnsupportedModelError("The configured model is unavailable."), "The configured model is unavailable."),
    ("", "The model returned an empty response."),
    ('{"final_text":"incomplete"}', "The model returned a malformed response."),
])
def test_cli_failure_is_visible_logged_and_never_retried(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
    failure: Exception | str, message: str,
) -> None:
    settings_path = _write_config(tmp_path)
    monkeypatch.setenv("PROOFREAD_IT_SOURCE_TEXT", "Draft text")
    monkeypatch.setenv("UNRELATED_TEST_SECRET", "unrelated-environment-sentinel")
    requests: list[LogicalRequest] = []

    class FailingProvider:
        def send(self, request: LogicalRequest) -> ProviderResponse:
            requests.append(request)
            if isinstance(failure, Exception):
                raise failure
            return ProviderResponse(response_id="bad", model="model", api_status="completed",
                                    output_text=failure, raw_response={"output": failure})

    monkeypatch.setattr("proofread_it.cli.resolve_api_key", lambda _settings: _SENTINEL_KEY)
    monkeypatch.setattr("proofread_it.cli.OpenAIProvider", lambda *_args, **_kwargs: FailingProvider())
    monkeypatch.setattr("proofread_it.cli.show_result", lambda **_kwargs: pytest.fail("result shown"))
    assert main(["--settings", str(settings_path), "--action", "show_full"]) == 1
    captured = capsys.readouterr()
    raw_log = (tmp_path / "events.jsonl").read_text(encoding="utf-8")
    event = json.loads(raw_log)
    assert captured.out == ""
    assert captured.err.strip() == message
    assert len(requests) == 1
    assert event["event"] == "invocation_failed"
    expected_type = type(failure).__name__ if isinstance(failure, Exception) else (
        "EmptyResponseError" if not failure else "MalformedResponseError"
    )
    assert event["error"]["type"] == expected_type
    assert _SENTINEL_KEY not in captured.err + raw_log
    assert "unrelated-environment-sentinel" not in captured.err + raw_log


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-138",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-139",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-145",
)
@pytest.mark.parametrize(("failure", "expected_message", "expected_type", "expected_attempts"), [
    pytest.param(401, "API authentication failed.", "ProviderAuthenticationError", 1, marks=pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-143")),
    pytest.param(404, "The configured model is unavailable.", "UnsupportedModelError", 1, marks=pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-143")),
    pytest.param(400, "The model service rejected the request.", "ProviderRequestError", 1, marks=pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-143")),
    (429, "The model service rate limit was reached.", "ProviderRateLimitError", 3),
    (500, "The model service is temporarily unavailable.", "ProviderServerError", 3),
    ("timeout", "The model request timed out.", "ProviderTimeoutError", 3),
    ("connection", "Could not connect to the model service.", "ProviderConnectionError", 3),
    pytest.param("empty", "The model returned an empty response.", "EmptyResponseError", 1, marks=pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-143")),
    pytest.param("malformed", "The model returned a malformed response.", "MalformedResponseError", 1, marks=pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-143")),
    pytest.param("failed_response", "The model service is temporarily unavailable.", "ProviderServerError", 1, marks=pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-144")),
])
def test_sdk_failure_to_cli_and_log(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
    failure: int | str, expected_message: str, expected_type: str, expected_attempts: int,
) -> None:
    settings_path = _write_config(tmp_path)
    monkeypatch.setenv("PROOFREAD_IT_SOURCE_TEXT", "Draft text")
    monkeypatch.setenv("UNRELATED_TEST_SECRET", "unrelated-environment-sentinel")
    attempts: list[httpx2.Request] = []
    clients: list[OpenAI] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        attempts.append(request)
        assert request.headers["authorization"] == f"Bearer {_SENTINEL_KEY}"
        if failure == "timeout":
            raise httpx2.ReadTimeout(f"Bearer {_SENTINEL_KEY}", request=request)
        if failure == "connection":
            raise httpx2.ConnectError(f"Bearer {_SENTINEL_KEY}", request=request)
        if isinstance(failure, int):
            return httpx2.Response(failure, request=request, headers={"retry-after-ms": "1", "x-request-id": "req_test"},
                json={"error": {"message": f"Bearer {_SENTINEL_KEY}", "code": "model_not_found" if failure == 404 else "failure"}})
        output = "" if failure == "empty" else '{"final_text":"missing corrections"}'
        return httpx2.Response(200, request=request, json={
            "id": "resp_bad", "object": "response", "created_at": 0,
            "status": "failed" if failure == "failed_response" else "completed",
            "model": "gpt-5.6-luna", "error": {"code": "server_error", "message": f"Bearer {_SENTINEL_KEY}"} if failure == "failed_response" else None,
            "output": [{"id": "msg", "type": "message", "status": "completed", "role": "assistant",
                        "content": [{"type": "output_text", "text": output, "annotations": [], "logprobs": []}]}],
            "parallel_tool_calls": True, "tool_choice": "auto", "tools": [],
        })

    def sdk_factory(**kwargs: object) -> object:
        client = OpenAI(api_key=str(kwargs["api_key"]), timeout=float(kwargs["timeout"]),
            max_retries=int(kwargs["max_retries"]), base_url="https://api.openai.test/v1/",
            http_client=kwargs["http_client"])  # type: ignore[arg-type]
        clients.append(client)
        return client

    def provider_factory(settings: object, api_key: str, **kwargs: object) -> OpenAIProvider:
        return OpenAIProvider(settings, api_key, client_factory=sdk_factory,  # type: ignore[arg-type]
            http_client_factory=lambda **opts: httpx2.Client(transport=httpx2.MockTransport(handler), **opts),
            **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr("proofread_it.cli.resolve_api_key", lambda _settings: _SENTINEL_KEY)
    monkeypatch.setattr("proofread_it.cli.OpenAIProvider", provider_factory)
    monkeypatch.setattr("proofread_it.cli.show_result", lambda **_kwargs: pytest.fail("result shown"))
    try:
        assert main(["--settings", str(settings_path), "--action", "show_full"]) == 1
    finally:
        for client in clients:
            client.close()
    captured = capsys.readouterr()
    raw_log = (tmp_path / "events.jsonl").read_text(encoding="utf-8")
    event = json.loads(raw_log)
    assert captured.out == ""
    assert captured.err.strip() == expected_message
    assert len(attempts) == expected_attempts
    assert event["error"]["type"] == expected_type
    if isinstance(failure, int):
        assert event["error"]["diagnostics"] == {
            "provider_error_type": {400: "BadRequestError", 401: "AuthenticationError", 404: "NotFoundError", 429: "RateLimitError", 500: "InternalServerError"}[failure],
            "http_status": failure,
            "provider_code": "model_not_found" if failure == 404 else "failure",
            "request_id": "req_test",
        }
    elif failure in {"timeout", "connection"}:
        assert event["error"]["diagnostics"]["provider_error_type"] == (
            "APITimeoutError" if failure == "timeout" else "APIConnectionError"
        )
    else:
        assert event["api"]["status"] == ("failed" if failure == "failed_response" else "completed")
        assert event["raw_response"]["id"] == "resp_bad"
        assert event["model_output"] == ("" if failure == "empty" else '{"final_text":"missing corrections"}')
    assert len(event["retry_events"]) == expected_attempts - 1
    assert _SENTINEL_KEY not in captured.err + raw_log
    assert "unrelated-environment-sentinel" not in captured.err + raw_log


@pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-143")
@pytest.mark.parametrize("stage", ["configuration", "credential"])
def test_preflight_failures_do_not_construct_transport(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], stage: str,
) -> None:
    settings_path = _write_config(tmp_path)
    monkeypatch.setenv("PROOFREAD_IT_SOURCE_TEXT", "Draft text")
    if stage == "configuration":
        payload = json.loads(settings_path.read_text(encoding="utf-8"))
        payload["api"]["retry_count"] = -1
        settings_path.write_text(json.dumps(payload), encoding="utf-8")
    else:
        def missing(_settings: object) -> str:
            raise CredentialError("The configured API credential is unavailable")
        monkeypatch.setattr("proofread_it.cli.resolve_api_key", missing)
    monkeypatch.setattr("proofread_it.cli.OpenAIProvider", lambda *_a, **_kw: pytest.fail("transport constructed"))
    assert main(["--settings", str(settings_path), "--action", "show_full"]) == 1
    captured = capsys.readouterr()
    event = json.loads((tmp_path / "events.jsonl").read_text(encoding="utf-8"))
    assert event["stage"] == stage
    assert event["retry_events"] == []
    assert event["error"]["type"] == ("ConfigurationError" if stage == "configuration" else "CredentialError")
    assert captured.out == ""
    assert captured.err.strip() == event["error"]["detail"]
    assert captured.err.strip() == (
        "settings.api.retry_count must be a non-negative integer"
        if stage == "configuration" else "The configured API credential is unavailable"
    )


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-144",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-145",
)
def test_one_configured_log_records_each_invocation_path_and_redacts_secrets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    settings_path = _write_config(tmp_path)
    monkeypatch.setenv("PROOFREAD_IT_SOURCE_PROCESS_NAME", "editor.exe")
    monkeypatch.setenv("PROOFREAD_IT_SOURCE_WINDOW_TITLE", "Draft")
    monkeypatch.setenv("PROOFREAD_IT_SOURCE_TEXT", "Source text")
    monkeypatch.setenv("UNRELATED_TEST_SECRET", "unrelated-environment-sentinel")
    monkeypatch.setattr("proofread_it.cli.resolve_api_key", lambda _settings: _SENTINEL_KEY)
    monkeypatch.setattr("proofread_it.cli.show_result", lambda **_kwargs: None)
    outcomes = iter(["success", "retry", "failure"])
    requests: list[LogicalRequest] = []

    def factory(_settings: object, _key: str, **kwargs: object) -> object:
        outcome = next(outcomes)
        sink = kwargs["retry_event_sink"]

        class Provider:
            def send(self, request: LogicalRequest) -> ProviderResponse:
                requests.append(request)
                if outcome == "retry":
                    sink({"retry_number": 1, "trigger": "http_status", "status_code": 500})  # type: ignore[operator]
                if outcome == "failure":
                    raise ProviderServerError("The model service is temporarily unavailable.", diagnostics={
                        "nested": [{"authorization": "Bearer other-secret", "detail": f"key {_SENTINEL_KEY}",
                                    "diagnostic-[REDACTED]": "first-value",
                                    f"diagnostic-{_SENTINEL_KEY}": "safe-value"}],
                    })
                return ProviderResponse(response_id="resp_log", model="gpt-5.6-luna", api_status="completed",
                    output_text='{"corrections":[],"final_text":"Corrected"}',
                    raw_response={"id": "resp_log", "nested": {"api_key": _SENTINEL_KEY,
                                                               "Authorization": "Bearer header-secret"}})
        return Provider()

    monkeypatch.setattr("proofread_it.cli.OpenAIProvider", factory)
    arguments = ["--settings", str(settings_path), "--action", "show_full"]
    assert main(arguments) == 0
    payload = json.loads(settings_path.read_text(encoding="utf-8"))
    payload["context"]["exclusions"]["process_names"] = ["editor.exe"]
    settings_path.write_text(json.dumps(payload), encoding="utf-8")
    assert main(arguments) == BLOCKED_EXIT_CODE
    payload["context"]["exclusions"]["process_names"] = []
    settings_path.write_text(json.dumps(payload), encoding="utf-8")
    assert main(arguments) == 0
    assert main(arguments) == 1
    capsys.readouterr()

    raw_log = (tmp_path / "events.jsonl").read_text(encoding="utf-8")
    events = [json.loads(line) for line in raw_log.splitlines()]
    assert [event["event"] for event in events] == [
        "invocation_completed", "invocation_blocked", "invocation_completed", "invocation_failed"
    ]
    for event in events:
        assert datetime.fromisoformat(event["timestamp"]).utcoffset() == UTC.utcoffset(None)
        assert (event["profile"], event["action"]) == ("proofread", "show_full")
        assert event["source"] == {"application_name": "editor", "process_name": "editor.exe", "window_title": "Draft"}
    assert events[1]["context_policy"]["matched_exclusion"] == {"kind": "process_name", "value": "editor.exe"}
    assert "source_text" not in events[1]
    for event, request in zip((events[0], events[2], events[3]), requests, strict=True):
        assert event["model"] == "gpt-5.6-luna"
        assert event["source_text"] == "Source text"
        assert event["context_policy"] == {
            "globally_allowed_fields": ["application_name", "window_title"],
            "profile_fields": ["application_name", "window_title"],
            "transmitted_fields": ["application_name", "window_title"],
        }
        assert event["logical_request"] == request
        assert json.loads(event["logical_request"]["parts"][2]["text"])["selected_text"] == "Source text"
        assert isinstance(event["request_duration_ms"], (int, float))
    for event in (events[0], events[2]):
        assert event["api"] == {"response_id": "resp_log", "model": "gpt-5.6-luna", "status": "completed"}
        assert event["raw_response"] == {"id": "resp_log", "nested": {
            "api_key": "[REDACTED]", "Authorization": "[REDACTED]"
        }}
        assert json.loads(event["model_output"])["final_text"] == "Corrected"
        assert event["normalized_result"] == {"corrections": [], "final_text": "Corrected"}
        assert event["error"] is None
    assert events[0]["retry_events"] == []
    assert events[2]["retry_events"] == [{"retry_number": 1, "trigger": "http_status", "status_code": 500}]
    assert events[3]["retry_events"] == []
    assert events[3]["api"] is None
    assert events[3]["normalized_result"] is None
    assert events[3]["error"]["type"] == "ProviderServerError"
    assert events[3]["error"]["detail"] == "The model service is temporarily unavailable."
    for secret in (_SENTINEL_KEY, "header-secret", "other-secret", "unrelated-environment-sentinel"):
        assert secret not in raw_log
    assert events[3]["error"]["diagnostics"]["nested"][0] == {
        "authorization": "[REDACTED]", "detail": "key [REDACTED]",
        "diagnostic-[REDACTED]": "first-value", "diagnostic-[REDACTED] [2]": "safe-value"
    }
