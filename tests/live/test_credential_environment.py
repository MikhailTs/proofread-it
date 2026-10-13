"""Explicit live verification of direct credential resolution."""

import os
from pathlib import Path

import pytest

from proofread_it.config.loader import load_settings
from proofread_it.providers.credentials import resolve_api_key

_LIVE_SETTINGS_ENV = "PROOFREAD_IT_LIVE_SETTINGS_PATH"


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-161",
)
@pytest.mark.live
def test_configured_api_key_is_available_to_the_live_python_process() -> None:
    settings_path = os.environ.get(_LIVE_SETTINGS_ENV)
    assert settings_path is not None, "Run live checks through scripts/test-live.ps1"
    settings = load_settings(Path(settings_path))

    api_key = resolve_api_key(settings.credential)

    assert api_key
