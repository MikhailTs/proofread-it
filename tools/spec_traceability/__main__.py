"""uv run python -m tools.spec_traceability check|report."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .evidence import collect_inventory, evidence_basis
from .model import InvalidSpec, load_requirements, validate_references
from .reporting import build_report, write_report
from .validation import load_registry, read_json, validate_inventory, validate_published_addresses


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("check", "report"))
    parser.add_argument("--requirement", help="short requirement ID or full address")
    parser.add_argument("--output", type=Path, default=Path("artifacts/spec-traceability"))
    arguments = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    try:
        basis = evidence_basis(root)
        requirements = load_requirements(root)
        validate_references(root)
        validate_published_addresses(root)
        registry = load_registry(root, requirements)
        inventory = collect_inventory(root)
        errors = validate_inventory(root, requirements, registry, inventory)
        if evidence_basis(root) != basis:
            raise InvalidSpec(
                "verification inputs changed during collection; rerun on a stable checkout"
            )
        if errors:
            raise InvalidSpec("\n".join(errors))
        if arguments.requirement and not any(
            arguments.requirement in {r.identifier, r.address} for r in requirements.values()
        ):
            raise InvalidSpec(f"unknown requirement: {arguments.requirement}")
        if arguments.command == "report":
            directory = (
                arguments.output if arguments.output.is_absolute() else root / arguments.output
            )
            run_path = directory / "run.json"
            run = read_json(run_path) if run_path.is_file() else None
            report = build_report(
                requirements, registry, inventory, basis, run, arguments.requirement
            )
            write_report(report, directory)
            print(f"Report: {directory / 'report.md'}")
        print(
            f"Traceability OK: {len(requirements)} requirements, {len(inventory['tests'])} collected cases; no tests executed."
        )
        return 0
    except (InvalidSpec, OSError, ValueError) as error:
        print(str(error), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
