"""Unit tests for strict proofreading-response normalization."""

import json

import pytest

from proofread_it.errors import EmptyResponseError, MalformedResponseError
from proofread_it.requests.builder import PROOFREADING_RESULT_SCHEMA
from proofread_it.responses.parser import ProofreadingResult, parse_response


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-116",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-117",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-118",
)
@pytest.mark.parametrize(
    ("payload", "expected"),
    [
        pytest.param(
            '{"corrections":["Fix agreement."],"final_text":"She goes."}',
            ProofreadingResult(corrections=("Fix agreement.",), final_text="She goes."),
            id="populated",
        ),
        pytest.param(
            '{"corrections":[],"final_text":"Already correct."}',
            ProofreadingResult(corrections=(), final_text="Already correct."),
            id="empty",
        ),
    ],
)
def test_parses_populated_and_empty_correction_lists(
    payload: str, expected: ProofreadingResult
) -> None:
    assert parse_response(payload) == expected


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-116",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-113",
)
@pytest.mark.parametrize(
    "output_text",
    [
        "not-json",
        "[]",
        '{"corrections":[]}',
        '{"corrections":[],"final_text":"Text","extra":true}',
        '{"corrections":"none","final_text":"Text"}',
        '{"corrections":[3],"final_text":"Text"}',
        pytest.param(
            '{"corrections":[],"final_text":3}',
            marks=pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-118"),
        ),
        pytest.param(
            '{"corrections":[],"final_text":""}',
            marks=pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-118"),
        ),
    ],
)
def test_rejects_output_outside_the_canonical_shape(output_text: str) -> None:
    with pytest.raises(MalformedResponseError, match="malformed response"):
        parse_response(output_text)


@pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-138")
@pytest.mark.parametrize("output_text", ["", " \r\n\t"])
def test_distinguishes_empty_output_from_malformed_json(output_text: str) -> None:
    with pytest.raises(EmptyResponseError, match="empty response"):
        parse_response(output_text)
    with pytest.raises(MalformedResponseError, match="malformed response") as error:
        parse_response("not-json")
    assert not isinstance(error.value, EmptyResponseError)


@pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-113")
@pytest.mark.parametrize("output", [None, 0, 1])
def test_non_string_output_remains_a_malformed_response(output: object) -> None:
    with pytest.raises(MalformedResponseError, match="malformed response") as error:
        parse_response(output)  # type: ignore[arg-type]
    assert not isinstance(error.value, EmptyResponseError)


@pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-116")
@pytest.mark.parametrize(
    ("payload", "valid"),
    [
        ({"corrections": [], "final_text": "Text"}, True),
        ({"corrections": ["A", "B"], "final_text": "Text"}, True),
        ({}, False),
        ({"corrections": []}, False),
        ({"final_text": "Text"}, False),
        ({"corrections": [], "final_text": "Text", "extra": 1}, False),
        ({"corrections": None, "final_text": "Text"}, False),
        ({"corrections": [None], "final_text": "Text"}, False),
        ({"corrections": [], "final_text": None}, False),
        ({"corrections": [], "final_text": ""}, False),
        ([], False),
    ],
)
def test_result_schema_and_parser_agree_on_contract_cases(payload: object, valid: bool) -> None:
    assert PROOFREADING_RESULT_SCHEMA == {
        "type": "object",
        "properties": {
            "corrections": {"type": "array", "items": {"type": "string"}},
            "final_text": {"type": "string", "minLength": 1},
        },
        "required": ["corrections", "final_text"],
        "additionalProperties": False,
    }
    if valid:
        assert parse_response(json.dumps(payload)).final_text == "Text"
    else:
        with pytest.raises(MalformedResponseError):
            parse_response(json.dumps(payload))
