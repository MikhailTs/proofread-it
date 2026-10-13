"""Explicit links on pytest functions/parameters and optional result capture."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from .evidence import evidence_basis, outcome

STATE = pytest.StashKey[dict[str, Any]]()


def pytest_addoption(parser: pytest.Parser) -> None:
    group = parser.getgroup("specification traceability")
    group.addoption("--spec-report", metavar="DIRECTORY", help="save revision-bound spec evidence")
    group.addoption("--spec-inventory", metavar="FILE", help="internal collection inventory output")


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "spec(*addresses): atomic full specification addresses")
    config.addinivalue_line("markers", "spec_exempt(reason): non-product test justification")
    config.stash[STATE] = {"tests": [], "errors": [], "reports": {}, "selected": []}
    if config.getoption("spec_report"):
        config.stash[STATE]["basis"] = evidence_basis(config.rootpath)


@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    state = config.stash[STATE]
    for item in items:
        addresses: list[str] = []
        exemption = ""
        for node, mark in item.iter_markers_with_node():
            if mark.name not in {"spec", "spec_exempt"}:
                continue
            if node is not item:
                state["errors"].append(
                    f"{item.nodeid}: {mark.name} must be on a function/parameter"
                )
            if mark.name == "spec":
                if mark.kwargs or not mark.args or not all(isinstance(a, str) for a in mark.args):
                    state["errors"].append(f"{item.nodeid}: spec needs full address strings")
                else:
                    addresses.extend(mark.args)
            else:
                reason = mark.kwargs.get("reason")
                if (
                    mark.args
                    or set(mark.kwargs) != {"reason"}
                    or not isinstance(reason, str)
                    or not reason.strip()
                ):
                    state["errors"].append(f"{item.nodeid}: spec_exempt needs a nonempty reason")
                else:
                    exemption = reason
        if addresses and exemption:
            state["errors"].append(f"{item.nodeid}: spec and spec_exempt are mutually exclusive")
        if not addresses and not exemption:
            state["errors"].append(f"{item.nodeid}: no spec link or justified exemption")
        state["tests"].append(
            {
                "nodeid": item.nodeid,
                "requirements": sorted(set(addresses)),
                "exempt": exemption,
                "markers": sorted({m.name for m in item.iter_markers()}),
            }
        )


def pytest_collection_finish(session: pytest.Session) -> None:
    session.config.stash[STATE]["selected"] = [item.nodeid for item in session.items]


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo[Any]) -> Any:
    result = yield
    report = result.get_result()
    state = item.config.stash[STATE]
    state["reports"].setdefault(item.nodeid, []).append(
        {
            "when": report.when,
            "outcome": report.outcome,
            "wasxfail": getattr(report, "wasxfail", None),
        }
    )


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    config = session.config
    state = config.stash[STATE]
    if destination := config.getoption("spec_inventory"):
        Path(destination).write_text(
            json.dumps({"tests": state["tests"], "errors": state["errors"]}, indent=2),
            encoding="utf-8",
        )
    if destination := config.getoption("spec_report"):
        directory = Path(destination)
        directory.mkdir(parents=True, exist_ok=True)
        evidence = {
            "schema_version": 1,
            "basis": state["basis"],
            "basis_unchanged": state["basis"] == evidence_basis(config.rootpath),
            "timestamp": datetime.now(UTC).isoformat(),
            "exitstatus": int(exitstatus),
            "selected": state["selected"],
            "results": {node: outcome(reports) for node, reports in state["reports"].items()},
        }
        (directory / "run.json").write_text(json.dumps(evidence, indent=2), encoding="utf-8")
