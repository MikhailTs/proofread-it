"""Provider abstraction component test."""

import json
from dataclasses import dataclass, field, replace
from pathlib import Path

import pytest

from proofread_it.config.loader import load_default_profile, load_settings
from proofread_it.models import LogicalRequest
from proofread_it.providers.base import ProviderResponse
from proofread_it.responses.parser import ProofreadingResult
from proofread_it.workflow import run_workflow


@dataclass
class _FakeProvider:
    requests: list[LogicalRequest] = field(default_factory=list)

    def send(self, request: LogicalRequest) -> ProviderResponse:
        self.requests.append(request)
        return ProviderResponse(
            response_id="fake-response",
            model="fake-model",
            api_status="completed",
            output_text='{"corrections":["Fix spelling."],"final_text":"The text."}',
            raw_response={"source": "fake"},
        )


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-050",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-159",
)
def test_provider_boundary_accepts_a_network_free_fake(tmp_path: Path) -> None:
    settings = load_settings(Path("config/settings.json"))
    settings = replace(settings, logging=replace(settings.logging, path=tmp_path / "events.jsonl"))
    profile = load_default_profile(Path("config/profiles.json"), settings)
    provider = _FakeProvider()

    result = run_workflow(
        settings=settings,
        profile=profile,
        provider=provider,
        selected_text="Teh text.",
        action="show_full",
        source_process_name=None,
        source_window_title=None,
    )

    (request,) = provider.requests
    assert json.loads(request["parts"][2]["text"])["selected_text"] == "Teh text."
    assert result == ProofreadingResult(corrections=("Fix spelling.",), final_text="The text.")
