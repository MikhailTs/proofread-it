"""Operational configuration loading."""

import json
from collections.abc import Mapping, Set
from pathlib import Path
from typing import Literal, cast

from proofread_it.config.schemas import (
    ApiSettings,
    ConcurrencySettings,
    ContextField,
    ContextSettings,
    CredentialSettings,
    CredentialSource,
    ExclusionSettings,
    LoggingSettings,
    Profile,
    Settings,
)

_CONTEXT_FIELDS = frozenset(("application_name", "process_name", "window_title"))
_SETTINGS_V1_ROOT_KEYS = frozenset(
    {"schema_version", "api", "default_profile", "context", "concurrency", "logging"}
)
_SETTINGS_V2_ROOT_KEYS = _SETTINGS_V1_ROOT_KEYS | {"credential"}
_SETTINGS_V2_API_KEYS = frozenset({"model", "timeout_seconds", "max_output_tokens", "retry_count"})
_SETTINGS_V1_API_KEYS = _SETTINGS_V2_API_KEYS | {"api_key_env"}
_CONTEXT_KEYS = frozenset({"fields", "exclusions"})
_EXCLUSIONS_KEYS = frozenset({"process_names", "window_title_words"})
_CONCURRENCY_KEYS = frozenset({"lock_path"})
_LOGGING_KEYS = frozenset({"path"})
_FILE_CREDENTIAL_KEYS = frozenset({"source"})
_WINDOWS_CREDENTIAL_KEYS = _FILE_CREDENTIAL_KEYS | {"target"}
_PROFILES_V1_ROOT_KEYS = frozenset({"schema_version", "profiles"})
_PROFILE_V1_KEYS = frozenset({"task", "instructions", "context_fields"})


class ConfigurationError(ValueError):
    """Raised when operational settings cannot be loaded safely."""


def load_settings(path: Path) -> Settings:
    """Load one supported operational-settings schema."""
    payload = _load_json_object(path, document_name="settings")

    schema_version = payload.get("schema_version")
    if type(schema_version) is not int or schema_version not in (1, 2):
        raise ConfigurationError("settings.schema_version must be 1 or 2")

    root_keys = _SETTINGS_V1_ROOT_KEYS if schema_version == 1 else _SETTINGS_V2_ROOT_KEYS
    _require_exact_keys(payload, root_keys, "settings")

    default_profile = payload.get("default_profile")
    if not isinstance(default_profile, str) or not default_profile.strip():
        raise ConfigurationError("settings.default_profile must be a non-empty string")

    api_payload = payload.get("api")
    if not isinstance(api_payload, dict):
        raise ConfigurationError("settings.api must be an object")
    api_key_env: str | None = None
    if schema_version == 1:
        _require_exact_keys(
            api_payload,
            _SETTINGS_V1_API_KEYS,
            "settings.api",
        )
        api_key_env_value = api_payload.get("api_key_env")
        if (
            not isinstance(api_key_env_value, str)
            or not api_key_env_value
            or api_key_env_value.strip() != api_key_env_value
            or "=" in api_key_env_value
            or "\x00" in api_key_env_value
        ):
            raise ConfigurationError(
                "settings.api.api_key_env must be a valid environment variable name"
            )
        api_key_env = api_key_env_value
        credential = CredentialSettings(source="file")
    else:
        _require_exact_keys(
            api_payload,
            _SETTINGS_V2_API_KEYS,
            "settings.api",
        )
        credential = _load_credential_settings(payload.get("credential"))

    model = api_payload.get("model")
    if not isinstance(model, str) or not model.strip() or model.strip() != model:
        raise ConfigurationError("settings.api.model must be a non-empty model name")

    timeout_seconds = _load_integer(
        api_payload.get("timeout_seconds"),
        "settings.api.timeout_seconds",
        minimum=1,
    )
    max_output_tokens = _load_integer(
        api_payload.get("max_output_tokens"),
        "settings.api.max_output_tokens",
        minimum=1,
    )
    retry_count = _load_integer(
        api_payload.get("retry_count"),
        "settings.api.retry_count",
        minimum=0,
    )

    context_payload = payload.get("context")
    if not isinstance(context_payload, dict):
        raise ConfigurationError("settings.context must be an object")
    _require_exact_keys(context_payload, _CONTEXT_KEYS, "settings.context")
    context_fields = _load_context_fields(context_payload.get("fields"), "settings.context.fields")
    exclusions_payload = context_payload.get("exclusions")
    if not isinstance(exclusions_payload, dict):
        raise ConfigurationError("settings.context.exclusions must be an object")
    _require_exact_keys(
        exclusions_payload,
        _EXCLUSIONS_KEYS,
        "settings.context.exclusions",
    )
    process_names = _load_unique_strings(
        exclusions_payload.get("process_names"),
        "settings.context.exclusions.process_names",
    )
    window_title_words = _load_unique_strings(
        exclusions_payload.get("window_title_words"),
        "settings.context.exclusions.window_title_words",
    )

    concurrency_payload = payload.get("concurrency")
    if not isinstance(concurrency_payload, dict):
        raise ConfigurationError("settings.concurrency must be an object")
    _require_exact_keys(concurrency_payload, _CONCURRENCY_KEYS, "settings.concurrency")
    lock_path = _load_path(
        concurrency_payload.get("lock_path"),
        "settings.concurrency.lock_path",
        settings_path=path,
    )

    logging_payload = payload.get("logging")
    if not isinstance(logging_payload, dict):
        raise ConfigurationError("settings.logging must be an object")
    _require_exact_keys(logging_payload, _LOGGING_KEYS, "settings.logging")
    log_path = _load_path(
        logging_payload.get("path"),
        "settings.logging.path",
        settings_path=path,
    )

    return Settings(
        schema_version=cast(Literal[1, 2], schema_version),
        api=ApiSettings(
            model=model,
            api_key_env=api_key_env,
            timeout_seconds=timeout_seconds,
            max_output_tokens=max_output_tokens,
            retry_count=retry_count,
        ),
        default_profile=default_profile,
        context=ContextSettings(
            fields=context_fields,
            exclusions=ExclusionSettings(
                process_names=process_names,
                window_title_words=window_title_words,
            ),
        ),
        concurrency=ConcurrencySettings(lock_path=lock_path),
        logging=LoggingSettings(path=log_path),
        credential=credential,
    )


def _load_credential_settings(value: object) -> CredentialSettings:
    if not isinstance(value, dict):
        raise ConfigurationError("settings.credential must be an object")

    source = value.get("source")
    if source == "file":
        _require_exact_keys(value, _FILE_CREDENTIAL_KEYS, "settings.credential")
        return CredentialSettings(source="file")
    if source == "windows_credential_manager":
        _require_exact_keys(value, _WINDOWS_CREDENTIAL_KEYS, "settings.credential")
        target = value.get("target")
        if (
            not isinstance(target, str)
            or not target
            or target.strip() != target
            or "\x00" in target
        ):
            raise ConfigurationError(
                "settings.credential.target must be a non-empty credential target"
            )
        return CredentialSettings(
            source=cast(CredentialSource, source),
            target=target,
        )
    raise ConfigurationError(
        "settings.credential.source must be 'file' or 'windows_credential_manager'"
    )


def load_profile(path: Path, name: str) -> Profile:
    """Load one named profile from a schema-version-1 profiles document."""
    payload = _load_json_object(path, document_name="profiles")
    _require_exact_keys(payload, _PROFILES_V1_ROOT_KEYS, "profiles")

    schema_version = payload.get("schema_version")
    if type(schema_version) is not int or schema_version != 1:
        raise ConfigurationError("profiles.schema_version must be 1")

    profiles = payload.get("profiles")
    if not isinstance(profiles, dict):
        raise ConfigurationError("profiles.profiles must be an object")
    for profile_name, profile_value in profiles.items():
        profile_path = f"profiles.profiles.{profile_name}"
        if not isinstance(profile_value, dict):
            raise ConfigurationError(f"{profile_path} must be an object")
        _require_exact_keys(profile_value, _PROFILE_V1_KEYS, profile_path)

    raw_profile = profiles.get(name)
    if not isinstance(raw_profile, dict):
        raise ConfigurationError(f"profiles.profiles.{name} must be an object")

    field_path = f"profiles.profiles.{name}"

    task = raw_profile.get("task")
    if not isinstance(task, str) or not task.strip():
        raise ConfigurationError(f"{field_path}.task must be a non-empty string")
    instructions = raw_profile.get("instructions")
    if not isinstance(instructions, str) or not instructions.strip():
        raise ConfigurationError(f"{field_path}.instructions must be a non-empty string")
    context_fields = _load_context_fields(
        raw_profile.get("context_fields"), f"{field_path}.context_fields"
    )

    return Profile(
        name=name,
        task=task,
        instructions=instructions,
        context_fields=context_fields,
    )


def load_default_profile(path: Path, settings: Settings) -> Profile:
    """Load the profile selected by operational settings."""
    return load_profile(path, settings.default_profile)


def _load_json_object(path: Path, *, document_name: str) -> dict[str, object]:
    try:
        payload: object = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ConfigurationError(f"Cannot load {document_name} from {path}: {error}") from error

    if not isinstance(payload, dict):
        raise ConfigurationError(f"{document_name} must be a JSON object")
    return cast(dict[str, object], payload)


def _require_exact_keys(
    payload: Mapping[str, object], expected: Set[str], field_path: str
) -> None:
    actual = set(payload)
    unknown = sorted(actual - expected)
    if unknown:
        raise ConfigurationError(f"{field_path}.{unknown[0]} is not supported")
    missing = sorted(expected - actual)
    if missing:
        raise ConfigurationError(f"{field_path}.{missing[0]} is required")


def _load_context_fields(value: object, field_path: str) -> tuple[ContextField, ...]:
    if not isinstance(value, list):
        raise ConfigurationError(f"{field_path} must be an array")

    fields: list[ContextField] = []
    seen: set[str] = set()
    for index, field in enumerate(value):
        item_path = f"{field_path}[{index}]"
        if not isinstance(field, str) or field not in _CONTEXT_FIELDS:
            raise ConfigurationError(f"{item_path} is not a supported context field")
        if field in seen:
            raise ConfigurationError(f"{item_path} duplicates context field {field!r}")
        seen.add(field)
        fields.append(cast(ContextField, field))
    return tuple(fields)


def _load_integer(value: object, field_path: str, *, minimum: int) -> int:
    if type(value) is not int or value < minimum:
        qualifier = "a positive integer" if minimum == 1 else "a non-negative integer"
        raise ConfigurationError(f"{field_path} must be {qualifier}")
    return value


def _load_path(value: object, field_path: str, *, settings_path: Path) -> Path:
    if not isinstance(value, str) or not value.strip():
        raise ConfigurationError(f"{field_path} must be a non-empty string")

    loaded_path = Path(value)
    if not loaded_path.is_absolute():
        loaded_path = settings_path.parent / loaded_path
    return loaded_path.resolve()


def _load_unique_strings(value: object, field_path: str) -> tuple[str, ...]:
    if not isinstance(value, list):
        raise ConfigurationError(f"{field_path} must be an array")

    entries: list[str] = []
    seen: set[str] = set()
    for index, entry in enumerate(value):
        item_path = f"{field_path}[{index}]"
        if not isinstance(entry, str) or not entry or entry.strip() != entry:
            raise ConfigurationError(f"{item_path} must be a non-empty string")
        normalized = entry.casefold()
        if normalized in seen:
            raise ConfigurationError(f"{item_path} duplicates exclusion {entry!r}")
        seen.add(normalized)
        entries.append(entry)
    return tuple(entries)
