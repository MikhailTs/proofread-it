"""Unit tests for operational settings."""

import json
from itertools import combinations
from pathlib import Path

import pytest

from proofread_it.config.loader import (
    ConfigurationError,
    load_default_profile,
    load_profile,
    load_settings,
)
from proofread_it.context.policy import ExclusionMatch, find_source_exclusion
from proofread_it.requests.builder import build_request


def _profiles_payload() -> dict[str, object]:
    return {"schema_version": 1, "profiles": {"proofread": {
        "task": "proofread_english", "instructions": "Original instructions",
        "context_fields": [],
    }}}


def _write_json(path: Path, value: object) -> None:
    path.write_text(json.dumps(value), encoding="utf-8")


@pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-017")
def test_profile_keyed_object_is_accepted(tmp_path: Path) -> None:
    path = tmp_path / "profiles.json"
    _write_json(path, _profiles_payload())
    assert load_profile(path, "proofread").task == "proofread_english"


@pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-017")
@pytest.mark.parametrize("container", [[], [1], "profiles", None])
def test_profiles_container_must_be_object(tmp_path: Path, container: object) -> None:
    path = tmp_path / "profiles.json"
    _write_json(path, {"schema_version": 1, "profiles": container})
    with pytest.raises(ConfigurationError, match=r"profiles\.profiles"):
        load_profile(path, "proofread")


@pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-017")
@pytest.mark.parametrize("field", ["task", "instructions", "context_fields", "extra"])
def test_profile_exact_fields(tmp_path: Path, field: str) -> None:
    path = tmp_path / "profiles.json"
    profile = {"task": "proofread_english", "instructions": "Instructions", "context_fields": []}
    if field == "extra":
        profile[field] = "unexpected"
    else:
        del profile[field]
    _write_json(path, {"schema_version": 1, "profiles": {"proofread": profile}})
    with pytest.raises(ConfigurationError, match=rf"profiles\.profiles\.proofread\.{field}"):
        load_profile(path, "proofread")


@pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-020")
@pytest.mark.parametrize("fields", [list(c) for n in range(4) for c in combinations(
    ("application_name", "process_name", "window_title"), n
)])
def test_profile_accepts_all_context_subsets(tmp_path: Path, fields: list[str]) -> None:
    path = tmp_path / "profiles.json"
    _write_json(path, {"schema_version": 1, "profiles": {"proofread": {
        "task": "proofread_english", "instructions": "Instructions", "context_fields": fields,
    }}})
    assert load_profile(path, "proofread").context_fields == tuple(fields)


@pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-020")
@pytest.mark.parametrize("fields", [None, "window_title", {}, ["window_title", "window_title"], ["unknown"]])
def test_profile_rejects_invalid_context_fields(tmp_path: Path, fields: object) -> None:
    path = tmp_path / "profiles.json"
    _write_json(path, {"schema_version": 1, "profiles": {"proofread": {
        "task": "proofread_english", "instructions": "Instructions", "context_fields": fields,
    }}})
    with pytest.raises(ConfigurationError, match=r"profiles\.profiles\.proofread\.context_fields"):
        load_profile(path, "proofread")


@pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-023")
@pytest.mark.parametrize("document", ["settings", "profiles"])
@pytest.mark.parametrize("version", [True, False, None])
def test_documents_reject_boolean_or_missing_version(tmp_path: Path, document: str, version: object) -> None:
    path = tmp_path / f"{document}.json"
    payload = _settings_payload("events.jsonl") if document == "settings" else _profiles_payload()
    if version is None:
        del payload["schema_version"]
    else:
        payload["schema_version"] = version
    _write_json(path, payload)
    load = (lambda: load_settings(path)) if document == "settings" else (lambda: load_profile(path, "proofread"))
    with pytest.raises(ConfigurationError, match=rf"{document}\.schema_version"):
        load()


@pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-024")
@pytest.mark.parametrize("document", ["settings", "profiles"])
def test_unsupported_version_identifies_document_field(tmp_path: Path, document: str) -> None:
    path = tmp_path / f"{document}.json"
    payload = _settings_payload("events.jsonl") if document == "settings" else _profiles_payload()
    payload["schema_version"] = 99
    _write_json(path, payload)
    load = (lambda: load_settings(path)) if document == "settings" else (lambda: load_profile(path, "proofread"))
    with pytest.raises(ConfigurationError, match=rf"{document}\.schema_version"):
        load()


@pytest.mark.parametrize("version", [
    pytest.param(1, marks=pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-029")),
    pytest.param(2, marks=pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-032")),
])
@pytest.mark.parametrize("field", ["model", "timeout_seconds", "max_output_tokens", "retry_count", "extra"])
def test_api_exact_fields(tmp_path: Path, version: int, field: str) -> None:
    path = tmp_path / "settings.json"
    payload = _legacy_settings_payload("events.jsonl") if version == 1 else _settings_payload("events.jsonl")
    api = payload["api"]
    assert isinstance(api, dict)
    if field == "extra":
        api[field] = 1
    else:
        del api[field]
    _write_json(path, payload)
    with pytest.raises(ConfigurationError, match=rf"settings\.api\.{field}"):
        load_settings(path)


@pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-029")
def test_legacy_api_requires_environment_name(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    payload = _legacy_settings_payload("events.jsonl")
    api = payload["api"]
    assert isinstance(api, dict)
    del api["api_key_env"]
    _write_json(path, payload)
    with pytest.raises(ConfigurationError, match=r"settings\.api\.api_key_env"):
        load_settings(path)


@pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-032")
def test_version_two_requires_credential_root(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    payload = _settings_payload("events.jsonl")
    del payload["credential"]
    _write_json(path, payload)
    with pytest.raises(ConfigurationError, match=r"settings\.credential"):
        load_settings(path)


@pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-034")
@pytest.mark.parametrize("credential", [
    {"source": "windows_credential_manager"},
    {"source": "windows_credential_manager", "target": ""},
    {"source": "windows_credential_manager", "target": " padded "},
    {"source": "windows_credential_manager", "target": 12},
    {"source": "windows_credential_manager", "target": "valid", "extra": 1},
])
def test_manager_credential_exact_shape(tmp_path: Path, credential: object) -> None:
    path = tmp_path / "settings.json"
    payload = _settings_payload("events.jsonl")
    payload["credential"] = credential
    _write_json(path, payload)
    with pytest.raises(ConfigurationError, match=r"settings\.credential\."):
        load_settings(path)


@pytest.mark.parametrize("version", [1, 2])
@pytest.mark.parametrize(("field", "value"), [
    pytest.param("model", "", marks=pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-037")),
    pytest.param("model", 42, marks=pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-037")),
    pytest.param("model", " model ", marks=pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-037")),
    *[pytest.param("timeout_seconds", v, marks=pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-038")) for v in (0, -1, True, 1.5)],
    *[pytest.param("max_output_tokens", v, marks=pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-039")) for v in (0, -1, True, 1.5)],
    *[pytest.param("retry_count", v, marks=pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-040")) for v in (-1, True, 1.5)],
])
def test_both_versions_validate_api_boundaries(tmp_path: Path, version: int, field: str, value: object) -> None:
    path = tmp_path / "settings.json"
    payload = _legacy_settings_payload("events.jsonl") if version == 1 else _settings_payload("events.jsonl")
    api = payload["api"]
    assert isinstance(api, dict)
    api[field] = value
    _write_json(path, payload)
    with pytest.raises(ConfigurationError, match=rf"settings\.api\.{field}"):
        load_settings(path)


@pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-040")
@pytest.mark.parametrize("version", [1, 2])
def test_zero_retries_is_accepted(tmp_path: Path, version: int) -> None:
    path = tmp_path / "settings.json"
    payload = _legacy_settings_payload("events.jsonl") if version == 1 else _settings_payload("events.jsonl")
    api = payload["api"]
    assert isinstance(api, dict)
    api["retry_count"] = 0
    _write_json(path, payload)
    assert load_settings(path).api.retry_count == 0


@pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-045")
@pytest.mark.parametrize("field", ["process_names", "window_title_words"])
@pytest.mark.parametrize("value", [None, "text", [""], ["Same", "same"]])
def test_both_exclusion_lists_reject_invalid_values(tmp_path: Path, field: str, value: object) -> None:
    path = tmp_path / "settings.json"
    payload = _settings_payload("events.jsonl")
    context = payload["context"]
    assert isinstance(context, dict)
    exclusions = context["exclusions"]
    assert isinstance(exclusions, dict)
    exclusions[field] = value
    _write_json(path, payload)
    with pytest.raises(ConfigurationError, match=rf"settings\.context\.exclusions\.{field}"):
        load_settings(path)


@pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-045")
@pytest.mark.parametrize("field", ["process_names", "window_title_words"])
def test_both_exclusion_lists_are_required(tmp_path: Path, field: str) -> None:
    path = tmp_path / "settings.json"
    payload = _settings_payload("events.jsonl")
    context = payload["context"]
    assert isinstance(context, dict)
    exclusions = context["exclusions"]
    assert isinstance(exclusions, dict)
    del exclusions[field]
    _write_json(path, payload)
    with pytest.raises(ConfigurationError, match=rf"settings\.context\.exclusions\.{field}"):
        load_settings(path)


@pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-049")
def test_editing_each_exclusion_list_changes_matching(tmp_path: Path) -> None:
    path = tmp_path / "settings.json"
    payload = _settings_payload("events.jsonl")
    _write_json(path, payload)
    before = load_settings(path).context.exclusions
    assert find_source_exclusion("KeePass.exe", "ordinary", before) is not None
    assert find_source_exclusion("editor.exe", "password", before) is not None
    context = payload["context"]
    assert isinstance(context, dict)
    context["exclusions"] = {"process_names": ["editor.exe"], "window_title_words": ["private"]}
    _write_json(path, payload)
    after = load_settings(path).context.exclusions
    assert find_source_exclusion("KeePass.exe", "password", after) is None
    assert find_source_exclusion("editor.exe", "ordinary", after) == ExclusionMatch("process_name", "editor.exe")
    assert find_source_exclusion("other.exe", "private", after) == ExclusionMatch("window_title_word", "private")


@pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-084")
def test_edited_profile_prompt_is_used_without_fallback(tmp_path: Path) -> None:
    profiles_path = tmp_path / "profiles.json"
    settings_path = tmp_path / "settings.json"
    prompt = " Edited prompt: Ω\nPreserve all whitespace. \n"
    payload = _profiles_payload()
    profiles = payload["profiles"]
    assert isinstance(profiles, dict)
    profile = profiles["proofread"]
    assert isinstance(profile, dict)
    profile["instructions"] = prompt
    _write_json(profiles_path, payload)
    _write_json(settings_path, _settings_payload("events.jsonl"))
    request = build_request("sample", load_profile(profiles_path, "proofread"), {}, load_settings(settings_path))
    assert request["parts"][0] == {"kind": "instructions", "text": prompt}
    del profile["instructions"]
    _write_json(profiles_path, payload)
    with pytest.raises(ConfigurationError, match=r"profiles\.profiles\.proofread\.instructions"):
        load_profile(profiles_path, "proofread")


def _settings_payload(log_path: str) -> dict[str, object]:
    return {
        "schema_version": 2,
        "api": {
            "model": "gpt-5.6-luna",
            "timeout_seconds": 30,
            "max_output_tokens": 2048,
            "retry_count": 2,
        },
        "credential": {
            "source": "windows_credential_manager",
            "target": "ProofreadIt/OpenAIApiKey",
        },
        "default_profile": "proofread",
        "context": {
            "fields": ["application_name", "window_title"],
            "exclusions": {
                "process_names": ["KeePass.exe"],
                "window_title_words": ["password"],
            },
        },
        "concurrency": {"lock_path": "request.lock"},
        "logging": {"path": log_path},
    }


def _legacy_settings_payload(log_path: str) -> dict[str, object]:
    payload = _settings_payload(log_path)
    payload["schema_version"] = 1
    payload.pop("credential")
    api = payload["api"]
    assert isinstance(api, dict)
    api["api_key_env"] = "OPENAI_API_KEY"
    return payload


@pytest.mark.parametrize("schema_version", [1, 2])
@pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-129")
def test_settings_load_without_hotkey_routing(tmp_path: Path, schema_version: int) -> None:
    payload = (
        _legacy_settings_payload("events.jsonl")
        if schema_version == 1
        else _settings_payload("events.jsonl")
    )
    assert not {"hotkeys", "bindings", "routing", "actions"} & payload.keys()
    settings_path = tmp_path / "settings.json"
    settings_path.write_text(json.dumps(payload), encoding="utf-8")

    settings = load_settings(settings_path)

    assert settings.schema_version == schema_version
    assert settings.default_profile == "proofread"


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-147",
)
def test_log_path_is_resolved_relative_to_settings_file(tmp_path: Path) -> None:
    settings_path = tmp_path / "config" / "settings.json"
    settings_path.parent.mkdir()
    settings_path.write_text(
        json.dumps(_settings_payload("../logs/events.jsonl")),
        encoding="utf-8",
    )

    settings = load_settings(settings_path)

    assert settings.logging.path == tmp_path / "logs" / "events.jsonl"


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-137",
)
def test_lock_path_is_resolved_relative_to_settings_file(tmp_path: Path) -> None:
    settings_path = tmp_path / "config" / "settings.json"
    settings_path.parent.mkdir()
    payload = _settings_payload("../logs/events.jsonl")
    payload["concurrency"] = {"lock_path": "../runtime/request.lock"}
    settings_path.write_text(json.dumps(payload), encoding="utf-8")

    settings = load_settings(settings_path)

    assert settings.concurrency.lock_path == tmp_path / "runtime" / "request.lock"


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-138",
)
@pytest.mark.parametrize("value", [None, "", "   "])
def test_invalid_concurrency_lock_path_is_rejected(tmp_path: Path, value: object) -> None:
    settings_path = tmp_path / "settings.json"
    payload = _settings_payload("events.jsonl")
    payload["concurrency"] = {"lock_path": value}
    settings_path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ConfigurationError, match=r"settings\.concurrency\.lock_path"):
        load_settings(settings_path)


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-023",
)
def test_boolean_schema_version_is_rejected(tmp_path: Path) -> None:
    settings_path = tmp_path / "settings.json"
    payload = _settings_payload("events.jsonl")
    payload["schema_version"] = True
    settings_path.write_text(
        json.dumps(payload),
        encoding="utf-8",
    )

    with pytest.raises(ConfigurationError, match="schema_version"):
        load_settings(settings_path)


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-030",
)
@pytest.mark.parametrize(
    "api_key_env",
    [None, "", " OPENAI_API_KEY", "OPENAI_API_KEY ", "INVALID=NAME", "INVALID\x00NAME"],
)
def test_invalid_api_key_environment_variable_name_is_rejected(
    tmp_path: Path,
    api_key_env: object,
) -> None:
    settings_path = tmp_path / "settings.json"
    payload = _legacy_settings_payload("events.jsonl")
    api = payload["api"]
    assert isinstance(api, dict)
    api["api_key_env"] = api_key_env
    settings_path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ConfigurationError, match=r"settings\.api\.api_key_env"):
        load_settings(settings_path)


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-023",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-029",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-031",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-067",
)
def test_schema_version_one_maps_to_the_legacy_file_source(tmp_path: Path) -> None:
    settings_path = tmp_path / "settings.json"
    settings_path.write_text(
        json.dumps(_legacy_settings_payload("events.jsonl")),
        encoding="utf-8",
    )

    settings = load_settings(settings_path)

    assert settings.schema_version == 1
    assert settings.credential.source == "file"
    assert settings.credential.target is None
    assert settings.api.api_key_env == "OPENAI_API_KEY"


@pytest.mark.parametrize(
    ("credential", "error_path"),
    [
        pytest.param(None, "settings.credential", marks=pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-032")),
        pytest.param({"source": "automatic"}, "settings.credential.source", marks=pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-033")),
        pytest.param({"source": "file", "target": "unused"}, "settings.credential.target", marks=pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-035")),
        pytest.param({"source": "windows_credential_manager"}, "settings.credential.target", marks=pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-034")),
        pytest.param({"source": "windows_credential_manager", "target": " ProofreadIt/Test"},
            "settings.credential.target", marks=pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-034")),
    ],
)
def test_invalid_schema_version_two_credential_is_rejected(
    tmp_path: Path,
    credential: object,
    error_path: str,
) -> None:
    settings_path = tmp_path / "settings.json"
    payload = _settings_payload("events.jsonl")
    payload["credential"] = credential
    settings_path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ConfigurationError, match=error_path):
        load_settings(settings_path)


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-023",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-035",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-063",
)
def test_schema_version_two_accepts_explicit_file_source(tmp_path: Path) -> None:
    settings_path = tmp_path / "settings.json"
    payload = _settings_payload("events.jsonl")
    payload["credential"] = {"source": "file"}
    settings_path.write_text(json.dumps(payload), encoding="utf-8")

    settings = load_settings(settings_path)

    assert settings.schema_version == 2
    assert settings.credential.source == "file"
    assert settings.api.api_key_env is None


@pytest.mark.parametrize(
    ("schema_version", "field", "value"),
    [
        pytest.param(
            1,
            "instructions",
            "Use British English.",
            marks=pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-021"),
        ),
        pytest.param(
            1,
            "editing_policy",
            {"preserve_markdown": True},
            marks=pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-021"),
        ),
        pytest.param(
            2,
            "output_policy",
            {"format": "plain_text"},
            marks=pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-021"),
        ),
        pytest.param(
            2,
            "tone_guidance",
            "Keep a formal tone.",
            marks=pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-021"),
        ),
        pytest.param(
            2,
            "register_guidance",
            "Use the academic register.",
            marks=pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-021"),
        ),
    ],
)
def test_settings_reject_root_level_proofreading_language_policy(
    tmp_path: Path,
    schema_version: int,
    field: str,
    value: object,
) -> None:
    settings_path = tmp_path / "settings.json"
    payload = (
        _legacy_settings_payload("events.jsonl")
        if schema_version == 1
        else _settings_payload("events.jsonl")
    )
    payload[field] = value
    settings_path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ConfigurationError, match=rf"settings\.{field} is not supported"):
        load_settings(settings_path)


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-021",
)
@pytest.mark.parametrize("schema_version", [1, 2])
def test_operational_settings_load_while_language_policy_remains_in_profile(
    tmp_path: Path,
    schema_version: int,
) -> None:
    settings_path = tmp_path / "settings.json"
    profiles_path = tmp_path / "profiles.json"
    settings_payload = (
        _legacy_settings_payload("events.jsonl")
        if schema_version == 1
        else _settings_payload("events.jsonl")
    )
    settings_path.write_text(json.dumps(settings_payload), encoding="utf-8")
    profiles_path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "profiles": {
                    "proofread": {
                        "task": "proofread_english",
                        "instructions": "Use British English and preserve the formal register.",
                        "context_fields": ["window_title"],
                    }
                },
            }
        ),
        encoding="utf-8",
    )

    settings = load_settings(settings_path)
    profile = load_profile(profiles_path, "proofread")

    assert settings.schema_version == schema_version
    assert profile.instructions == "Use British English and preserve the formal register."


@pytest.mark.parametrize(
    ("field", "value"),
    [
        pytest.param("model", "", marks=pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-037")),
        pytest.param("model", " gpt-5.6-luna", marks=pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-037")),
        pytest.param("timeout_seconds", 0, marks=pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-038")),
        pytest.param("timeout_seconds", True, marks=pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-038")),
        pytest.param("max_output_tokens", -1, marks=pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-039")),
        pytest.param("retry_count", -1, marks=pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-040")),
        pytest.param("retry_count", False, marks=pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-040")),
    ],
)
def test_invalid_api_settings_identify_the_failing_field(
    tmp_path: Path,
    field: str,
    value: object,
) -> None:
    settings_path = tmp_path / "settings.json"
    payload = _settings_payload("events.jsonl")
    api = payload["api"]
    assert isinstance(api, dict)
    api[field] = value
    settings_path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ConfigurationError, match=rf"settings\.api\.{field}"):
        load_settings(settings_path)


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-032",
)
def test_unknown_api_setting_is_rejected(tmp_path: Path) -> None:
    settings_path = tmp_path / "settings.json"
    payload = _settings_payload("events.jsonl")
    api = payload["api"]
    assert isinstance(api, dict)
    api["temperature"] = 0
    settings_path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ConfigurationError, match=r"settings\.api\.temperature"):
        load_settings(settings_path)


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-044",
)
def test_legacy_context_accepts_exact_required_keys(tmp_path: Path) -> None:
    settings_path = tmp_path / "settings.json"
    payload = _legacy_settings_payload("events.jsonl")
    settings_path.write_text(json.dumps(payload), encoding="utf-8")

    settings = load_settings(settings_path)

    assert settings.schema_version == 1
    assert settings.context.fields == ("application_name", "window_title")
    assert settings.context.exclusions.process_names == ("KeePass.exe",)
    assert settings.context.exclusions.window_title_words == ("password",)


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-044",
)
@pytest.mark.parametrize("field", ["fields", "exclusions"])
def test_legacy_context_rejects_missing_required_key(tmp_path: Path, field: str) -> None:
    settings_path = tmp_path / "settings.json"
    payload = _legacy_settings_payload("events.jsonl")
    context = payload["context"]
    assert isinstance(context, dict)
    del context[field]
    settings_path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ConfigurationError) as error:
        load_settings(settings_path)

    assert str(error.value) == f"settings.context.{field} is required"


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-044",
)
@pytest.mark.parametrize("field", ["clipboard_policy", "extra"])
def test_legacy_context_rejects_unknown_key(tmp_path: Path, field: str) -> None:
    settings_path = tmp_path / "settings.json"
    payload = _legacy_settings_payload("events.jsonl")
    context = payload["context"]
    assert isinstance(context, dict)
    context[field] = "unexpected"
    settings_path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ConfigurationError) as error:
        load_settings(settings_path)

    assert str(error.value) == f"settings.context.{field} is not supported"


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-045",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-049",
)
def test_loads_configurable_source_exclusions(tmp_path: Path) -> None:
    settings_path = tmp_path / "settings.json"
    settings_path.write_text(json.dumps(_settings_payload("events.jsonl")), encoding="utf-8")

    settings = load_settings(settings_path)

    assert settings.context.exclusions.process_names == ("KeePass.exe",)
    assert settings.context.exclusions.window_title_words == ("password",)


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-045",
)
@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("process_names", "KeePass.exe"),
        ("process_names", [""]),
        ("process_names", ["KeePass.exe", "keepass.EXE"]),
        ("window_title_words", [" password"]),
        ("window_title_words", ["password", "PASSWORD"]),
    ],
)
def test_invalid_exclusions_identify_the_failing_field(
    tmp_path: Path,
    field: str,
    value: object,
) -> None:
    settings_path = tmp_path / "settings.json"
    payload = _settings_payload("events.jsonl")
    context = payload["context"]
    assert isinstance(context, dict)
    exclusions = context["exclusions"]
    assert isinstance(exclusions, dict)
    exclusions[field] = value
    settings_path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ConfigurationError, match=rf"settings\.context\.exclusions\.{field}"):
        load_settings(settings_path)


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-014",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-075",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-084",
    "spec://proofreader/DESKTOP-ASSISTANT#PR-128",
)
def test_default_profile_name_from_settings_selects_profile(tmp_path: Path) -> None:
    settings_path = tmp_path / "settings.json"
    profiles_path = tmp_path / "profiles.json"
    settings_path.write_text(json.dumps(_settings_payload("events.jsonl")), encoding="utf-8")
    profiles_path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "profiles": {
                    "proofread": {
                        "task": "proofread_english",
                        "instructions": "Keep this prompt verbatim.\n",
                        "context_fields": ["window_title"],
                    }
                },
            }
        ),
        encoding="utf-8",
    )

    profile = load_default_profile(profiles_path, load_settings(settings_path))

    assert profile.name == "proofread"
    assert profile.task == "proofread_english"
    assert profile.instructions == "Keep this prompt verbatim.\n"
    assert profile.context_fields == ("window_title",)


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-018",
)
@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("task", ""),
        ("task", " \t\n"),
        ("task", None),
        ("task", True),
        ("task", 17),
        ("task", []),
        ("task", {}),
        ("instructions", ""),
        ("instructions", " \t\n"),
        ("instructions", None),
        ("instructions", True),
        ("instructions", 17),
        ("instructions", []),
        ("instructions", {}),
    ],
)
def test_profile_task_and_instructions_must_be_nonempty_strings(
    tmp_path: Path,
    field: str,
    value: object,
) -> None:
    profile: dict[str, object] = {
        "task": "proofread_english",
        "instructions": "Proofread the input.",
        "context_fields": ["window_title"],
    }
    profile[field] = value
    profiles_path = tmp_path / "profiles.json"
    profiles_path.write_text(
        json.dumps({"schema_version": 1, "profiles": {"proofread": profile}}),
        encoding="utf-8",
    )

    with pytest.raises(ConfigurationError) as error:
        load_profile(profiles_path, "proofread")

    assert str(error.value) == (
        f"profiles.profiles.proofread.{field} must be a non-empty string"
    )


@pytest.mark.spec(
    "spec://proofreader/DESKTOP-ASSISTANT#PR-018",
)
@pytest.mark.parametrize(
    ("task", "instructions"),
    [
        ("proofread_english", "Proofread the input."),
        (
            "rewrite_for_clarity",
            "Preserve the meaning.\n\nUse concise language and keep Markdown unchanged.\n",
        ),
    ],
)
def test_profile_task_and_instructions_preserve_nonempty_prompt_content(
    tmp_path: Path,
    task: str,
    instructions: str,
) -> None:
    profiles_path = tmp_path / "profiles.json"
    profiles_path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "profiles": {
                    "proofread": {
                        "task": task,
                        "instructions": instructions,
                        "context_fields": ["window_title"],
                    }
                },
            }
        ),
        encoding="utf-8",
    )

    profile = load_profile(profiles_path, "proofread")

    assert profile.task == task
    assert profile.instructions == instructions


@pytest.mark.parametrize(
    ("profile_change", "error_path"),
    [
        pytest.param({"schema_version": 2}, "profiles.schema_version", marks=pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-024")),
        pytest.param({"remove": "task"}, "profiles.profiles.proofread.task", marks=pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-017")),
        pytest.param({"extra": {"temperature": 0}}, "profiles.profiles.proofread.temperature", marks=pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-017")),
        pytest.param({"context_fields": ["window_title", "window_title"]},
            "profiles.profiles.proofread.context_fields", marks=pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-020")),
        pytest.param({"context_fields": ["window_title", "clipboard_text"]},
            "profiles.profiles.proofread.context_fields", marks=pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-020")),
    ],
)
def test_invalid_profile_documents_identify_the_failing_field(
    tmp_path: Path,
    profile_change: dict[str, object],
    error_path: str,
) -> None:
    profile: dict[str, object] = {
        "task": "proofread_english",
        "instructions": "Proofread the input.",
        "context_fields": ["window_title"],
    }
    payload: dict[str, object] = {"schema_version": 1, "profiles": {"proofread": profile}}
    if "schema_version" in profile_change:
        payload["schema_version"] = profile_change["schema_version"]
    if "remove" in profile_change:
        profile.pop(str(profile_change["remove"]))
    if "extra" in profile_change:
        extra = profile_change["extra"]
        assert isinstance(extra, dict)
        profile.update(extra)
    if "context_fields" in profile_change:
        profile["context_fields"] = profile_change["context_fields"]
    profiles_path = tmp_path / "profiles.json"
    profiles_path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ConfigurationError, match=error_path):
        load_profile(profiles_path, "proofread")


@pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-022")
@pytest.mark.parametrize(
    ("field", "value"),
    [
        pytest.param("capture", {"method": "clipboard"}, id="capture"),
        pytest.param("credential", {"source": "file"}, id="credential"),
        pytest.param("concurrency", {"lock_path": "request.lock"}, id="concurrency"),
        pytest.param("paths", {"config_dir": "config"}, id="paths"),
        pytest.param("logging", {"path": "events.jsonl"}, id="logging"),
    ],
)
def test_profile_rejects_operational_mechanics(
    tmp_path: Path, field: str, value: object
) -> None:
    profile = {
        "task": "proofread_english",
        "instructions": "Proofread the input.",
        "context_fields": ["window_title"],
        field: value,
    }
    path = tmp_path / "profiles.json"
    path.write_text(
        json.dumps({"schema_version": 1, "profiles": {"proofread": profile}}),
        encoding="utf-8",
    )

    with pytest.raises(ConfigurationError) as error:
        load_profile(path, "proofread")

    assert str(error.value) == f"profiles.profiles.proofread.{field} is not supported"


@pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-022")
def test_operational_settings_do_not_change_valid_profile(tmp_path: Path) -> None:
    profiles_path = tmp_path / "profiles.json"
    profiles_path.write_text(
        json.dumps({"schema_version": 1, "profiles": {"proofread": {
            "task": "proofread_english",
            "instructions": "Proofread the input.\n",
            "context_fields": ["window_title"],
        }}}),
        encoding="utf-8",
    )
    settings_path = tmp_path / "settings.json"
    first = _settings_payload("first.jsonl")
    second = _settings_payload("second.jsonl")
    second["credential"] = {"source": "file"}
    second["concurrency"] = {"lock_path": "other.lock"}
    settings_path.write_text(json.dumps(first), encoding="utf-8")
    first_settings = load_settings(settings_path)
    first_profile = load_default_profile(profiles_path, first_settings)
    settings_path.write_text(json.dumps(second), encoding="utf-8")
    second_settings = load_settings(settings_path)
    second_profile = load_default_profile(profiles_path, second_settings)

    assert first_settings != second_settings
    assert first_profile == second_profile
    assert first_profile.name == "proofread"
    assert first_profile.task == "proofread_english"
    assert first_profile.instructions == "Proofread the input.\n"
    assert first_profile.context_fields == ("window_title",)


@pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-168")
@pytest.mark.parametrize("version", [1, 2])
@pytest.mark.parametrize("section", ["root", "logging"])
def test_settings_reject_arbitrary_unknown_fields(
    tmp_path: Path, version: int, section: str
) -> None:
    payload = _legacy_settings_payload("events.jsonl") if version == 1 else _settings_payload("events.jsonl")
    target = payload if section == "root" else payload["logging"]
    assert isinstance(target, dict)
    target["unexpected_field"] = True
    path = tmp_path / "settings.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    field_path = "settings.unexpected_field" if section == "root" else "settings.logging.unexpected_field"
    with pytest.raises(ConfigurationError) as error:
        load_settings(path)
    assert str(error.value) == f"{field_path} is not supported"


@pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-168")
@pytest.mark.parametrize("version", [1, 2])
def test_logging_typo_reports_unknown_field(tmp_path: Path, version: int) -> None:
    payload = (
        _legacy_settings_payload("events.jsonl")
        if version == 1
        else _settings_payload("events.jsonl")
    )
    payload["logging"] = {"paht": "events.jsonl"}
    path = tmp_path / "settings.json"
    path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ConfigurationError) as error:
        load_settings(path)

    assert str(error.value) == "settings.logging.paht is not supported"


@pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-168")
@pytest.mark.parametrize("location", ["root", "selected", "unselected"])
def test_profiles_reject_arbitrary_unknown_fields(tmp_path: Path, location: str) -> None:
    profile = {"task": "proofread", "instructions": "Edit", "context_fields": []}
    payload = {"schema_version": 1, "profiles": {"chosen": dict(profile), "other-name": dict(profile)}}
    if location == "root":
        payload["unexpected_field"] = True
        field_path = "profiles.unexpected_field"
    else:
        name = "chosen" if location == "selected" else "other-name"
        payload["profiles"][name]["unexpected_field"] = True
        field_path = f"profiles.profiles.{name}.unexpected_field"
    path = tmp_path / "profiles.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(ConfigurationError) as error:
        load_profile(path, "chosen")
    assert str(error.value) == f"{field_path} is not supported"


@pytest.mark.spec("spec://proofreader/DESKTOP-ASSISTANT#PR-168")
@pytest.mark.parametrize("name", ["proofread", "another profile", "custom-name_42"])
def test_valid_arbitrary_profile_names_are_accepted(tmp_path: Path, name: str) -> None:
    path = tmp_path / "profiles.json"
    path.write_text(json.dumps({"schema_version": 1, "profiles": {
        name: {"task": "proofread", "instructions": "Edit", "context_fields": []}
    }}), encoding="utf-8")
    assert load_profile(path, name).name == name
