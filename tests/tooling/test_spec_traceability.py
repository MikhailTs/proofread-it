"""Regression tests for the development-only traceability contract."""

import json
import os
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from tools.spec_traceability.evidence import evidence_basis, outcome
from tools.spec_traceability.model import (
    InvalidSpec,
    load_requirements,
    resolve,
    spec_path,
)
from tools.spec_traceability.reporting import build_report, write_report
from tools.spec_traceability.validation import (
    load_registry,
    shrinking_baseline,
    validate_inventory,
    validate_published_addresses,
)

ADDRESS = "spec://sample/CONTRACT#XX-001"
SPEC = """# Contract
- Status: `APPROVED`
- Owner: `Project owner`
- Approval authority: `Project owner`
- Supersedes: `NONE`
- Superseded by: `NONE`

## Decision {#decision}

**Rationale:** Stable reason.

**Alternatives:** NONE

**Reconsider when:** Product changes.

**Traceability:** Derived from per-test markers.

### XX-001 — Reject empty input {#XX-001}

**Normative:** Empty input MUST be rejected before network access.

**Verification:** Pass empty input; assert an error and zero network calls.

**Method:** auto

**Applies:** current

## Semantic changelog {#changelog}

- Initial contract.
"""


@pytest.fixture
def repository(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "specs/modules/sample/CONTRACT.md"
    path.parent.mkdir(parents=True)
    path.write_text(SPEC, encoding="utf-8")
    (tmp_path / "specs/verification.toml").write_text(
        'schema_version = 1\nbaseline_authority = "Project owner initial inventory"\n',
        encoding="utf-8",
    )
    monkeypatch.setattr("tools.spec_traceability.evidence.git", lambda *_args: "head")
    monkeypatch.setattr("tools.spec_traceability.validation.git", lambda *_args: "")
    return tmp_path


def inventory(*addresses: str) -> dict:
    return {
        "errors": [],
        "tests": [
            {
                "nodeid": "tests/test_rule.py::test_rule",
                "requirements": list(addresses),
                "markers": [],
            },
        ],
    }


@pytest.mark.spec_exempt(reason="Development checker structure contract.")
def test_atomic_fields_inherit_and_code_examples_do_not_define_anchors(repository: Path) -> None:
    path = spec_path(repository, ADDRESS)
    path.write_text(SPEC + "\n```markdown\n## Example {#XX-001}\n```\n", encoding="utf-8")
    requirement = load_requirements(repository)[ADDRESS]
    assert requirement.rationale == "Stable reason."
    assert requirement.fields["Alternatives"] == "NONE"
    resolve(repository, ADDRESS)


@pytest.mark.spec_exempt(reason="Development checker rejects malformed addresses.")
@pytest.mark.parametrize(
    "address",
    [
        "spec://sample/CONTRACT#missing",
        "spec://sample/contract#XX-001",
        "spec://Sample/CONTRACT#XX-001",
        "spec://sample/../CONTRACT#XX-001",
        "CONTRACT#XX-001",
    ],
)
def test_invalid_addresses_are_rejected(repository: Path, address: str) -> None:
    with pytest.raises(InvalidSpec):
        resolve(repository, address)


@pytest.mark.spec_exempt(reason="Development checker rejects malformed requirement records.")
@pytest.mark.parametrize(
    ("old", "new", "error"),
    [
        ("**Method:** auto", "", "missing Method"),
        ("**Method:** auto", "**Method:** magic", "invalid Method"),
        ("**Applies:** current", "**Applies:** implemented", "invalid Applies"),
        ("**Rationale:** Stable reason.", "", "inherited Rationale"),
        ("**Method:** auto", "**Method:** manual", "Manual rationale"),
        ("{#decision}", "{#XX-001}", "duplicate anchors"),
    ],
)
def test_bad_requirement_structure_fails(repository: Path, old: str, new: str, error: str) -> None:
    spec_path(repository, ADDRESS).write_text(SPEC.replace(old, new), encoding="utf-8")
    with pytest.raises(InvalidSpec, match=error):
        load_requirements(repository)


@pytest.mark.spec_exempt(reason="Development checker gap policy.")
def test_missing_verification_needs_the_matching_initial_allowance(repository: Path) -> None:
    requirements = load_requirements(repository)
    assert "missing auto" in validate_inventory(repository, requirements, {}, inventory())[0]
    registry = {
        "baseline": [{"id": "G-1", "requirement": ADDRESS, "missing": "auto"}],
        "gaps": [{"id": "G-1"}],
    }
    assert not validate_inventory(repository, requirements, registry, inventory())
    registry["baseline"][0]["missing"] = "partial"
    assert validate_inventory(repository, requirements, registry, inventory())
    assert not validate_inventory(repository, requirements, {}, inventory(ADDRESS))


@pytest.mark.spec_exempt(reason="Development checker atomic-link policy.")
def test_group_links_do_not_establish_requirement_coverage(repository: Path) -> None:
    errors = validate_inventory(
        repository, load_requirements(repository), {}, inventory("spec://sample/CONTRACT#decision")
    )
    assert any("atomic requirement" in error for error in errors)
    assert any("missing auto" in error for error in errors)


@pytest.mark.spec_exempt(reason="Development checker immutable initial gap allowance.")
def test_baseline_can_shrink_but_cannot_expand_or_change() -> None:
    old = [{"id": "G-1", "missing": "auto"}]
    shrinking_baseline([], old)
    shrinking_baseline(old, old)
    with pytest.raises(InvalidSpec, match="cannot expand/change"):
        shrinking_baseline([*old, {"id": "G-2"}], old)
    with pytest.raises(InvalidSpec, match="cannot expand/change"):
        shrinking_baseline([{"id": "G-1", "missing": "manual"}], old)


@pytest.mark.spec_exempt(reason="Development checker treats specification whitespace as editorial.")
def test_gap_fingerprint_ignores_leading_normative_whitespace(repository: Path) -> None:
    requirement = load_requirements(repository)[ADDRESS]
    reflowed = replace(requirement, normative="  " + requirement.normative)
    assert reflowed.fingerprint == requirement.fingerprint


@pytest.mark.spec_exempt(reason="Development checker invalidates allowances on contract changes.")
@pytest.mark.parametrize("field", ["normative", "verification"])
def test_gap_fingerprint_changes_with_normative_or_acceptance_text(
    repository: Path, field: str
) -> None:
    requirements = load_requirements(repository)
    requirement = requirements[ADDRESS]
    registry_path = repository / "specs/verification.toml"
    registry_path.write_text(
        registry_path.read_text()
        + f'''
[[baseline]]
id = "G-1"
requirement = "{ADDRESS}"
fingerprint = "{requirement.fingerprint}"
missing = "auto"
[[gaps]]
id = "G-1"
owner = "Project owner"
reason = "No test yet"
close_when = "Add test"
''',
        encoding="utf-8",
    )
    assert load_registry(repository, requirements)["gaps"]
    changed = replace(requirement, **{field: getattr(requirement, field) + " Changed."})
    with pytest.raises(InvalidSpec, match="invalidates gap allowance"):
        load_registry(repository, {ADDRESS: changed})


@pytest.mark.spec_exempt(reason="Development checker manual/mixed verification policy.")
def test_mixed_requires_both_methods_and_manual_records_are_validated(repository: Path) -> None:
    req = replace(load_requirements(repository)[ADDRESS], mode="mixed")
    assert (
        "missing manual"
        in validate_inventory(repository, {ADDRESS: req}, {}, inventory(ADDRESS))[0]
    )
    registry_path = repository / "specs/verification.toml"
    registry_path.write_text(
        registry_path.read_text()
        + f'''
[[manual_cases]]
id = "M-1"
title = "Empty input"
requirements = ["{ADDRESS}"]
owner = "Project owner"
reason = "Desktop observation"
steps = ["Invoke with no selection", "Observe error and no request"]
expected = "Error, no request"
''',
        encoding="utf-8",
    )
    registry = load_registry(repository, {ADDRESS: req})
    assert not validate_inventory(repository, {ADDRESS: req}, registry, inventory(ADDRESS))
    registry_path.write_text(
        registry_path.read_text().replace(
            'steps = ["Invoke with no selection", "Observe error and no request"]', "steps = []"
        ),
        encoding="utf-8",
    )
    with pytest.raises(InvalidSpec, match="reproducible steps"):
        load_registry(repository, {ADDRESS: req})


@pytest.mark.spec_exempt(reason="Development report outcome aggregation.")
@pytest.mark.parametrize(
    ("reports", "expected"),
    [
        ([], "NOT_RUN"),
        ([{"when": "call", "outcome": "passed"}], "NOT_RUN"),
        ([{"when": stage, "outcome": "passed"} for stage in ("setup", "call", "teardown")], "PASS"),
        ([{"when": "call", "outcome": "failed"}], "FAIL"),
        ([{"when": "setup", "outcome": "failed"}], "ERROR"),
        (
            [{"when": "call", "outcome": "passed"}, {"when": "teardown", "outcome": "failed"}],
            "ERROR",
        ),
        ([{"when": "setup", "outcome": "skipped"}], "SKIP"),
        ([{"when": "call", "outcome": "skipped", "wasxfail": "known"}], "XFAIL"),
        ([{"when": "call", "outcome": "passed", "wasxfail": "known"}], "XPASS"),
    ],
)
def test_nonpassing_or_incomplete_runs_never_become_pass(
    reports: list[dict], expected: str
) -> None:
    assert outcome(reports) == expected


@pytest.mark.spec_exempt(reason="Development report separates freshness, execution and links.")
def test_partial_and_stale_reports_preserve_unexecuted_cases(repository: Path) -> None:
    requirements = load_requirements(repository)
    data = inventory(ADDRESS)
    data["tests"].append(data["tests"][0] | {"nodeid": "tests/test_rule.py::test_other"})
    basis = evidence_basis(repository)
    run = {
        "schema_version": 1,
        "basis": basis,
        "basis_unchanged": True,
        "results": {data["tests"][0]["nodeid"]: "PASS"},
    }
    report = build_report(requirements, {}, data, basis, run)
    assert [t["result"] for t in report["requirements"][0]["tests"]] == ["PASS", "NOT_RUN"]
    stale = build_report(requirements, {}, data, basis | {"head": "new"}, run)
    assert [t["result"] for t in stale["requirements"][0]["tests"]] == ["STALE", "NOT_RUN"]
    run["basis_unchanged"] = False
    assert build_report(requirements, {}, data, basis, run)["run_fresh"] is False
    write_report(stale, repository / "report")
    assert "STALE" in (repository / "report/report.md").read_text()
    assert json.loads((repository / "report/report.json").read_text())["schema_version"] == 1


@pytest.mark.spec_exempt(
    reason="Development evidence fingerprint excludes evidence/WAL, includes inputs."
)
def test_evidence_fingerprint_tracks_relevant_inputs_without_self_invalidation(
    repository: Path,
) -> None:
    before = evidence_basis(repository)
    (repository / "specs/WAL.md").write_text("Checkpoint changed", encoding="utf-8")
    registry = repository / "specs/verification.toml"
    registry.write_text(
        registry.read_text() + '\n[[manual_results]]\nid = "R-1"\n', encoding="utf-8"
    )
    assert evidence_basis(repository) == before
    spec_path(repository, ADDRESS).write_text(
        SPEC.replace("Empty input MUST", "Blank input MUST"), encoding="utf-8"
    )
    assert evidence_basis(repository) != before


@pytest.mark.spec_exempt(reason="Development manual evidence freshness.")
def test_manual_evidence_requires_the_current_revision(repository: Path) -> None:
    req = load_requirements(repository)
    basis = evidence_basis(repository)
    registry = {
        "manual_cases": [{"id": "M-1", "requirements": [ADDRESS]}],
        "manual_results": [
            {
                "id": "R-1",
                "case": "M-1",
                "result": "PASS",
                "timestamp": "2026-10-13T00:00:00Z",
                **basis,
            }
        ],
    }
    assert (
        build_report(req, registry, inventory(), basis)["requirements"][0]["manual"][0]["result"]
        == "PASS"
    )
    assert (
        build_report(req, registry, inventory(), basis | {"head": "new"})["requirements"][0][
            "manual"
        ][0]["result"]
        == "STALE"
    )


@pytest.mark.spec_exempt(reason="Development pytest plugin collection contract.")
def test_plugin_collects_parameter_links_and_rejects_blanket_or_missing_marks(
    pytester: pytest.Pytester,
) -> None:
    pytester.makepyfile("""
import pytest
@pytest.mark.parametrize("value", [pytest.param(1, marks=pytest.mark.spec("spec://sample/CONTRACT#XX-001")), pytest.param(2, marks=pytest.mark.spec("spec://sample/CONTRACT#XX-002"))])
def test_parameter(value):
    raise AssertionError("collection must not run tests")
@pytest.mark.spec_exempt(reason="packaging")
def test_exempt(): pass
def test_missing(): pass
@pytest.mark.spec("spec://sample/CONTRACT#XX-001")
class TestBlanket:
    def test_rule(self): pass
""")
    target = pytester.path / "inventory.json"
    result = pytester.runpytest(
        "--collect-only",
        "-q",
        "-p",
        "tools.spec_traceability.pytest_plugin",
        "--spec-inventory",
        str(target),
    )
    assert result.ret == 0
    data = json.loads(target.read_text())
    assert len(data["tests"]) == 5
    assert data["tests"][0]["requirements"] == [ADDRESS]
    assert data["tests"][1]["requirements"] == [ADDRESS.replace("001", "002")]
    assert any("no spec link" in error for error in data["errors"])
    assert any("function/parameter" in error for error in data["errors"])


@pytest.mark.spec_exempt(reason="Development pytest plugin actual report stages.")
def test_plugin_captures_setup_teardown_skip_xfail_and_partial_selection(
    pytester: pytest.Pytester,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "tools.spec_traceability.pytest_plugin.evidence_basis",
        lambda _root: {"head": "synthetic", "fingerprint": "synthetic"},
    )
    pytester.makepyfile("""
import pytest
@pytest.fixture
def setup_error(): raise RuntimeError("setup")
@pytest.fixture
def teardown_error():
    yield
    raise RuntimeError("teardown")
def test_pass(): pass
def test_setup(setup_error): pass
def test_teardown(teardown_error): pass
@pytest.mark.skip(reason="environment")
def test_skip(): pass
@pytest.mark.xfail(reason="known")
def test_xfail(): assert False
@pytest.mark.xfail(reason="unexpected")
def test_xpass(): pass
def test_not_selected(): pass
""")
    directory = pytester.path / "evidence"
    result = pytester.runpytest(
        "-q",
        "-k",
        "not not_selected",
        "-p",
        "tools.spec_traceability.pytest_plugin",
        "--spec-report",
        str(directory),
    )
    assert result.ret == 1
    run = json.loads((directory / "run.json").read_text())
    outcomes = {key.split("::")[-1]: value for key, value in run["results"].items()}
    assert outcomes == {
        "test_pass": "PASS",
        "test_setup": "ERROR",
        "test_teardown": "ERROR",
        "test_skip": "SKIP",
        "test_xfail": "XFAIL",
        "test_xpass": "XPASS",
    }
    assert run["basis_unchanged"]


@pytest.mark.spec_exempt(reason="Development check runner preserves failing pytest evidence.")
@pytest.mark.skipif(sys.platform != "win32", reason="PowerShell runner is Windows-specific")
def test_full_runner_reports_failed_tests_and_preserves_failure_exit(tmp_path: Path) -> None:
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    commands = tmp_path / "commands.txt"
    (fake_bin / "uv.cmd").write_text(
        '@echo off\necho %*>> "%SPEC_TRACE_COMMANDS%"\n'
        'echo %* | findstr /C:"pytest" >nul\n'
        "if not errorlevel 1 exit /b 7\nexit /b 0\n",
        encoding="utf-8",
    )
    environment = os.environ.copy()
    environment["PATH"] = str(fake_bin) + os.pathsep + environment["PATH"]
    environment["SPEC_TRACE_COMMANDS"] = str(commands)
    root = Path(__file__).resolve().parents[2]
    result = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(root / "scripts/check.ps1"),
        ],
        cwd=root,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 7, result.stdout + result.stderr
    calls = commands.read_text().splitlines()
    assert len(calls) == 3
    assert calls[0].endswith("tools.spec_traceability check")
    assert "pytest" in calls[1]
    assert "--spec-report" in calls[1]
    assert calls[2].endswith("tools.spec_traceability report")


@pytest.mark.spec_exempt(reason="Development checker preserves published addresses.")
def test_published_anchors_cannot_disappear(
    repository: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "tools.spec_traceability.validation.git",
        lambda _root, command, *_args: (
            "specs/modules/sample/CONTRACT.md" if command == "ls-tree" else SPEC
        ),
    )
    validate_published_addresses(repository)
    spec_path(repository, ADDRESS).write_text(
        SPEC.replace("{#decision}", "{#renamed}"), encoding="utf-8"
    )
    with pytest.raises(InvalidSpec, match="exactly once"):
        validate_published_addresses(repository)


@pytest.mark.spec_exempt(reason="Development report respects non-normative draft status.")
@pytest.mark.parametrize(
    "changes",
    [pytest.param({"status": "DRAFT"}, id="draft"),
     pytest.param({"applies": "historical"}, id="historical")],
)
def test_draft_or_historical_obligations_do_not_count_as_current(
    repository: Path, changes: dict[str, str],
) -> None:
    req = load_requirements(repository)[ADDRESS]
    item = replace(req, **changes)
    assert not validate_inventory(repository, {ADDRESS: item}, {}, inventory())
    report = build_report({ADDRESS: item}, {}, inventory(), {"head": "h", "fingerprint": "f"})
    assert report["summary"]["current_requirements"] == 0
    assert len(report["requirements"]) == 1


@pytest.mark.spec_exempt(reason="Development pytest option must work when report directory exists.")
def test_existing_report_directory_does_not_prevent_plugin_loading(
    pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("tools.spec_traceability.pytest_plugin.evidence_basis",
                        lambda _root: {"head": "synthetic", "fingerprint": "synthetic"})
    pytester.makeini("[pytest]\naddopts = -p tools.spec_traceability.pytest_plugin\ntestpaths = tests\n")
    test_directory = pytester.path / "tests"
    test_directory.mkdir()
    (test_directory / "test_example.py").write_text("def test_example(): pass\n", encoding="utf-8")
    output = pytester.path / "artifacts/spec-traceability"
    output.mkdir(parents=True)
    result = pytester.runpytest("-q", "--spec-report", str(output))
    result.assert_outcomes(passed=1)
    run = json.loads((output / "run.json").read_text())
    assert list(run["results"].values()) == ["PASS"]
