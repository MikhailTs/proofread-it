"""Component evidence that profile loading is independent of text capture."""

import ctypes
import json
import os
import subprocess
import tkinter
from dataclasses import dataclass
from pathlib import Path

import pytest

from proofread_it.config.loader import load_profile, load_settings
from proofread_it.context.normalize import normalize_source_context
from proofread_it.requests.builder import build_request


@dataclass
class _AlternateCaptureAdapter:
    """Test-only adapter representing a second capture mechanism."""

    text: str
    calls: int = 0

    def capture_text(self) -> str:
        self.calls += 1
        return self.text


def _forbid_system_access(label: str):
    def forbidden(*_args: object, **_kwargs: object) -> None:
        raise AssertionError(f"{label} must not be called while loading profiles or building requests")

    return forbidden


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-009",
)
def test_profile_and_request_are_independent_of_the_capture_mechanism(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Direct text and a fake adapter produce the same profile and logical request."""
    profiles_path = tmp_path / "profiles.json"
    profiles_path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "profiles": {
                    "proofread": {
                        "task": "proofread_english",
                        "instructions": "Correct grammar while preserving the author's meaning.",
                        "context_fields": ["application_name", "window_title"],
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    settings_path = tmp_path / "settings.json"
    settings_path.write_text(
        json.dumps(
            {
                "schema_version": 2,
                "api": {
                    "model": "gpt-5.6-luna",
                    "timeout_seconds": 30,
                    "max_output_tokens": 2048,
                    "retry_count": 2,
                },
                "credential": {"source": "file"},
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

    monkeypatch.setattr(subprocess, "run", _forbid_system_access("subprocess.run"))
    monkeypatch.setattr(subprocess, "Popen", _forbid_system_access("subprocess.Popen"))
    monkeypatch.setattr(os, "system", _forbid_system_access("os.system"))
    monkeypatch.setattr(ctypes, "WinDLL", _forbid_system_access("ctypes.WinDLL"), raising=False)
    monkeypatch.setattr(tkinter, "Tk", _forbid_system_access("tkinter.Tk"))

    settings = load_settings(settings_path)
    direct_profile = load_profile(profiles_path, "proofread")
    adapter_profile = load_profile(profiles_path, "proofread")
    direct_text = "This sentence need correction."
    adapter = _AlternateCaptureAdapter(direct_text)
    source_context = normalize_source_context("C:/Tools/Editor.exe", "Untitled document")

    direct_request = build_request(direct_text, direct_profile, source_context, settings)
    adapter_request = build_request(
        adapter.capture_text(), adapter_profile, source_context, settings
    )

    assert adapter.calls == 1
    assert direct_profile == adapter_profile
    assert direct_profile.instructions == "Correct grammar while preserving the author's meaning."
    assert tuple(direct_profile.__dataclass_fields__) == (
        "name",
        "task",
        "instructions",
        "context_fields",
    )
    assert direct_request == adapter_request
    assert json.loads(direct_request["parts"][2]["text"]) == {
        "source_context": {
            "application_name": "Editor",
            "window_title": "Untitled document",
        },
        "selected_text": direct_text,
    }
