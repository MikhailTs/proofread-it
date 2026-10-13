"""Integration coverage for failures before request construction."""

import json
from pathlib import Path

import pytest

from proofread_it.config.loader import ConfigurationError
from proofread_it.invocation_failure import log_preflight_failure, main
from proofread_it.providers.credentials import CredentialError


def _write_settings(path: Path) -> None:
    path.write_text(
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


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-124",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-144",
)
def test_empty_selection_logs_source_but_never_stale_text(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings_path = tmp_path / "settings.json"
    _write_settings(settings_path)
    monkeypatch.setenv("PROOFREAD_IT_SOURCE_PROCESS_NAME", "firefox.exe")
    monkeypatch.setenv("PROOFREAD_IT_SOURCE_WINDOW_TITLE", "Draft")
    monkeypatch.setenv("PROOFREAD_IT_SOURCE_TEXT", "stale clipboard text")

    exit_code = main(
        ["--settings", str(settings_path), "--action", "show_full", "--reason", "no_selection"]
    )

    event = json.loads((tmp_path / "events.jsonl").read_text(encoding="utf-8"))
    assert exit_code == 0
    assert event["event"] == "invocation_failed"
    assert event["stage"] == "selection"
    assert event["profile"] == "proofread"
    assert event["source"]["process_name"] == "firefox.exe"
    assert event["source_text"] is None
    assert event["logical_request"] is None
    assert event["api"] is None
    assert event["error"]["type"] == "SelectionError"
    assert "stale clipboard text" not in (tmp_path / "events.jsonl").read_text(encoding="utf-8")


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-139",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-145",
)
def test_credential_failure_logs_captured_text_but_redacts_a_known_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings_path = tmp_path / "settings.json"
    _write_settings(settings_path)
    sentinel = "failure-log-sentinel-key"
    monkeypatch.setenv("PROOFREAD_IT_SOURCE_TEXT", f"Draft {sentinel}")

    logged = log_preflight_failure(
        settings_path,
        profile_name=None,
        action="copy_final",
        stage="credential",
        error=CredentialError("The configured API credential is unavailable"),
        include_source_text=True,
        sensitive_values=(sentinel,),
    )

    raw_log = (tmp_path / "events.jsonl").read_text(encoding="utf-8")
    event = json.loads(raw_log)
    assert logged
    assert event["stage"] == "credential"
    assert event["source_text"] == "Draft [REDACTED]"
    assert event["error"]["type"] == "CredentialError"
    assert sentinel not in raw_log


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-138",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-144",
)
def test_invalid_settings_use_recoverable_log_path(tmp_path: Path) -> None:
    settings_path = tmp_path / "settings.json"
    settings_path.write_text(
        json.dumps({"schema_version": 2, "logging": {"path": "events.jsonl"}}),
        encoding="utf-8",
    )

    logged = log_preflight_failure(
        settings_path,
        profile_name=None,
        action="show_full",
        stage="configuration",
        error=ConfigurationError("The application settings are invalid"),
        include_source_text=False,
    )

    event = json.loads((tmp_path / "events.jsonl").read_text(encoding="utf-8"))
    assert logged
    assert event["stage"] == "configuration"
    assert event["model"] is None
    assert event["logical_request"] is None


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-146",
)
def test_excluded_source_text_is_not_logged_by_credential_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings_path = tmp_path / "settings.json"
    _write_settings(settings_path)
    settings = json.loads(settings_path.read_text(encoding="utf-8"))
    settings["context"]["exclusions"]["process_names"] = ["KeePass.exe"]
    settings_path.write_text(json.dumps(settings), encoding="utf-8")
    monkeypatch.setenv("PROOFREAD_IT_SOURCE_PROCESS_NAME", "keepass.exe")
    monkeypatch.setenv("PROOFREAD_IT_SOURCE_TEXT", "private selection")

    logged = log_preflight_failure(
        settings_path,
        profile_name=None,
        action="show_full",
        stage="credential",
        error=CredentialError("The configured API credential is unavailable"),
        include_source_text=True,
    )

    raw_log = (tmp_path / "events.jsonl").read_text(encoding="utf-8")
    event = json.loads(raw_log)
    assert logged
    assert event["source_text"] is None
    assert event["context_policy"]["matched_exclusion"] == {
        "kind": "process_name", "value": "KeePass.exe"
    }
    assert "private selection" not in raw_log


@pytest.mark.spec_exempt(
    reason='Best-effort logging when no path is recoverable; implementation boundary beyond the logging contract.',
)
def test_unreadable_settings_without_log_path_cannot_log(tmp_path: Path) -> None:
    logged = log_preflight_failure(
        tmp_path / "missing.json",
        profile_name=None,
        action="show_full",
        stage="configuration",
        error=ConfigurationError("The application settings are invalid"),
        include_source_text=False,
    )

    assert not logged
    assert not (tmp_path / "events.jsonl").exists()
