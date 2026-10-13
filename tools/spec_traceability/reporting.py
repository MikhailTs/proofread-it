"""Derived reports distinguish links, outcomes, gaps and semantic acceptance."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .model import Requirement
from .validation import rows


def build_report(
    requirements: dict[str, Requirement],
    registry: dict[str, Any],
    inventory: dict[str, Any],
    basis: dict[str, str],
    run: dict[str, Any] | None = None,
    identifier: str | None = None,
) -> dict[str, Any]:
    run = run or {}
    fresh = (
        run.get("schema_version") == 1
        and run.get("basis") == basis
        and run.get("basis_unchanged") is True
    )
    results = run.get("results", {})
    baseline = {gap["id"]: gap for gap in rows(registry, "baseline")}
    output = []
    for address, requirement in requirements.items():
        if identifier and identifier not in {address, requirement.identifier}:
            continue
        tests = []
        for test in inventory["tests"]:
            if address in test["requirements"]:
                observed = results.get(test["nodeid"], "NOT_RUN")
                tests.append(
                    {
                        "nodeid": test["nodeid"],
                        "markers": test["markers"],
                        "result": observed if fresh or observed == "NOT_RUN" else "STALE",
                        "observed_result": observed,
                    }
                )
        manual = []
        for case in rows(registry, "manual_cases"):
            if address not in case["requirements"]:
                continue
            recorded = [r for r in rows(registry, "manual_results") if r["case"] == case["id"]]
            latest = max(recorded, key=lambda r: r["timestamp"], default=None)
            status = "NOT_RUN"
            if latest:
                status = (
                    latest["result"] if all(latest[k] == v for k, v in basis.items()) else "STALE"
                )
            manual.append(case | {"result": status, "latest_evidence": latest})
        gaps = [
            baseline[g["id"]] | g
            for g in rows(registry, "gaps")
            if baseline[g["id"]]["requirement"] == address
        ]
        output.append(
            {
                "id": requirement.identifier,
                "address": address,
                "title": requirement.title,
                "normative": requirement.normative,
                "verification": requirement.verification,
                "method": requirement.mode,
                "applies": requirement.applies,
                "spec_status": requirement.status,
                "tests": tests,
                "manual": manual,
                "gaps": gaps,
                "automated_links": "LINKED" if tests else "NONE",
                "manual_links": "LINKED" if manual else "NONE",
                "known_incompleteness": bool(gaps),
            }
        )
    active = [r for r in output if r["applies"] == "current" and r["spec_status"] == "APPROVED"]
    return {
        "schema_version": 1,
        "generated_at": datetime.now(UTC).isoformat(),
        "basis": basis,
        "run_fresh": fresh,
        "run_timestamp": run.get("timestamp"),
        "filter": identifier,
        "run_exitstatus": run.get("exitstatus"),
        "exempt_tests": [
            {"nodeid": t["nodeid"], "reason": t["exempt"]}
            for t in inventory["tests"]
            if t.get("exempt")
        ],
        "meaning": "Links are claims of verification, not proof of complete semantic coverage or human acceptance.",
        "summary": {
            "current_requirements": len(active),
            "with_automated_links": sum(bool(r["tests"]) for r in active),
            "with_manual_scenarios": sum(bool(r["manual"]) for r in active),
            "with_known_gaps": sum(bool(r["gaps"]) for r in active),
        },
        "requirements": output,
    }


def write_report(report: dict[str, Any], directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    lines = [
        "# Specification verification",
        "",
        report["meaning"],
        "",
        f"Basis: `{report['basis']['head']}` / `{report['basis']['fingerprint']}`.",
        "",
        " | ".join(f"{key}: **{value}**" for key, value in report["summary"].items()),
        "",
        "Outcomes belong to the recorded run. SKIP, XFAIL, XPASS, NOT_RUN and STALE are not PASS.",
        "",
    ]
    for requirement in report["requirements"]:
        lines.extend(
            [
                f"## {requirement['title']}",
                "",
                f"`{requirement['address']}`",
                "",
                f"Method: {requirement['method']}; applies: {requirement['applies']}; spec: {requirement['spec_status']}.",
                "",
                requirement["normative"],
                "",
                "Verification: " + requirement["verification"],
                "",
                "Automated links: " + requirement["automated_links"],
                "",
            ]
        )
        for test in requirement["tests"]:
            lines.append(f"- `{test['nodeid']}` — **{test['result']}**")
        lines.extend(["", "Manual scenarios: " + requirement["manual_links"], ""])
        for case in requirement["manual"]:
            lines.append(f"- **{case['id']}** {case['title']} — **{case['result']}**")
        if requirement["gaps"]:
            lines.extend(["", "Known gaps:", ""])
            for gap in requirement["gaps"]:
                lines.append(
                    f"- **{gap['id']}** ({gap['missing']}): {gap['reason']} Owner: {gap['owner']}. Close when: {gap['close_when']}"
                )
        lines.append("")
    (directory / "report.md").write_text("\n".join(lines), encoding="utf-8")
