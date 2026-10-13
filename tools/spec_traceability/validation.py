"""Validate links, manual procedures and the shrinking initial gap allowance."""

from __future__ import annotations

import json
import tomllib
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from .evidence import git
from .model import ANCHOR, InvalidSpec, Requirement, resolve, without_fences

REGISTRY = "specs/verification.toml"


def validate_published_addresses(root: Path) -> None:
    paths = git(root, "ls-tree", "-r", "--name-only", "HEAD", "--", "specs/common", "specs/modules")
    for name in paths.splitlines():
        if not name.endswith(".md"):
            continue
        original = git(root, "show", f"HEAD:{name}")
        parts = Path(name).parts
        module = "common" if parts[1] == "common" else parts[2]
        for anchor in ANCHOR.findall(without_fences(original)):
            resolve(root, f"spec://{module}/{Path(name).stem}#{anchor}")


def required_text(record: dict[str, Any], *names: str) -> None:
    for name in names:
        if not isinstance(record.get(name), str) or not record[name].strip():
            raise InvalidSpec(f"{record.get('id', 'record')}: missing text field {name}")


def rows(registry: dict[str, Any], key: str) -> list[dict[str, Any]]:
    value = registry.get(key, [])
    if not isinstance(value, list) or any(not isinstance(row, dict) for row in value):
        raise InvalidSpec(f"{key} must be an array of tables")
    return value


def shrinking_baseline(current: list[dict[str, Any]], previous: list[dict[str, Any]]) -> None:
    allowed = {row["id"]: row for row in previous}
    for row in current:
        if allowed.get(row["id"]) != row:
            raise InvalidSpec(
                f"initial gap allowance cannot expand/change: {row['id']}; owner decision required"
            )


def load_registry(root: Path, requirements: dict[str, Requirement]) -> dict[str, Any]:
    path = root / REGISTRY
    registry = tomllib.loads(path.read_text(encoding="utf-8"))
    if registry.get("schema_version") != 1:
        raise InvalidSpec("verification registry schema_version must be 1")
    if (
        not isinstance(registry.get("baseline_authority"), str)
        or not registry["baseline_authority"].strip()
    ):
        raise InvalidSpec("initial gap inventory needs a baseline_authority")
    for key in ("manual_cases", "manual_results", "baseline", "gaps"):
        seen: set[str] = set()
        for row in rows(registry, key):
            required_text(row, "id")
            if row["id"] in seen:
                raise InvalidSpec(f"duplicate {key} ID: {row['id']}")
            seen.add(row["id"])
    baseline = {row["id"]: row for row in rows(registry, "baseline")}
    for row in baseline.values():
        required_text(row, "requirement", "fingerprint", "missing")
        if row["requirement"] not in requirements or row["missing"] not in {
            "auto",
            "manual",
            "partial",
        }:
            raise InvalidSpec(f"invalid initial gap: {row['id']}")
    # HEAD is the local ratchet. Hooks enforce this before commit; human review remains authoritative.
    if git(root, "ls-tree", "--name-only", "HEAD", "--", REGISTRY):
        committed = tomllib.loads(git(root, "show", f"HEAD:{REGISTRY}"))
        shrinking_baseline(rows(registry, "baseline"), rows(committed, "baseline"))
    for gap in rows(registry, "gaps"):
        required_text(gap, "owner", "reason", "close_when")
        original = baseline.get(gap["id"])
        if original is None:
            raise InvalidSpec(f"new gap not in the initial allowance: {gap['id']}")
        requirement = requirements[original["requirement"]]
        if requirement.fingerprint != original["fingerprint"]:
            raise InvalidSpec(
                f"{gap['id']}: changed requirement/verification invalidates gap allowance"
            )
    if set(baseline) != {gap["id"] for gap in rows(registry, "gaps")}:
        raise InvalidSpec("remove a closed gap and its baseline allowance together")
    for case in rows(registry, "manual_cases"):
        required_text(case, "title", "reason", "expected", "owner")
        if (
            not isinstance(case.get("steps"), list)
            or not case["steps"]
            or any(not isinstance(step, str) or not step.strip() for step in case["steps"])
        ):
            raise InvalidSpec(f"{case['id']}: reproducible steps are required")
        addresses = case.get("requirements")
        if (
            not isinstance(addresses, list)
            or not addresses
            or any(not isinstance(a, str) or a not in requirements for a in addresses)
        ):
            raise InvalidSpec(f"{case['id']}: manual cases must reference atomic requirements")
    case_ids = {case["id"] for case in rows(registry, "manual_cases")}
    for result in rows(registry, "manual_results"):
        required_text(
            result, "case", "result", "timestamp", "reviewer", "head", "fingerprint", "evidence"
        )
        if result["case"] not in case_ids or result["result"] not in {
            "PASS",
            "FAIL",
            "BLOCKED",
            "NOT_RUN",
        }:
            raise InvalidSpec(f"{result['id']}: invalid manual result")
        try:
            timestamp = datetime.fromisoformat(result["timestamp"])
        except ValueError as error:
            raise InvalidSpec(f"{result['id']}: invalid UTC timestamp") from error
        if timestamp.utcoffset() != timedelta(0):
            raise InvalidSpec(f"{result['id']}: timestamp must include UTC timezone")
    return registry


def validate_inventory(
    root: Path,
    requirements: dict[str, Requirement],
    registry: dict[str, Any],
    inventory: dict[str, Any],
) -> list[str]:
    errors = list(inventory["errors"])
    automated: set[str] = set()
    for test in inventory["tests"]:
        for address in test["requirements"]:
            try:
                resolve(root, address)
                if address not in requirements:
                    raise InvalidSpec("test target must be an atomic requirement, not a group")
                automated.add(address)
            except InvalidSpec as error:
                errors.append(f"{test['nodeid']}: {address}: {error}")
    manual = {a for case in rows(registry, "manual_cases") for a in case["requirements"]}
    open_ids = {gap["id"] for gap in rows(registry, "gaps")}
    waived = {
        (gap["requirement"], gap["missing"])
        for gap in rows(registry, "baseline")
        if gap["id"] in open_ids
    }
    for address, requirement in requirements.items():
        if requirement.applies != "current" or requirement.status != "APPROVED":
            continue
        needed = {"auto", "manual"} if requirement.mode == "mixed" else {requirement.mode}
        for method, present in (("auto", address in automated), ("manual", address in manual)):
            if method in needed and not present and (address, method) not in waived:
                errors.append(
                    f"{address}: missing {method} verification outside initial gap allowance"
                )
    return errors


def read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise InvalidSpec(f"expected JSON object: {path}")
    return value
