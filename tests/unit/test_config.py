"""Unit tests for operational settings."""

import json
from pathlib import Path

import pytest

from proofread_it.config.loader import (
    ConfigurationError,
    load_default_profile,
    load_profile,
    load_settings,
)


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
