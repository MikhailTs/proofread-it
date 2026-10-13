"""Parse the deliberately small specification format without a Markdown dependency."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

ADDRESS = re.compile(r"spec://([A-Za-z0-9_-]+)/([A-Za-z0-9_-]+)#([A-Za-z0-9_-]+)")
ANCHOR = re.compile(r"\{#([A-Za-z0-9_-]+)\}")
REQUIREMENT_ID = re.compile(r"[A-Z][A-Z0-9]*-[0-9]{3,}")
FIELD = re.compile(r"^\*\*([A-Za-z ]+):\*\*\s*(.*)", re.MULTILINE)
HEADING = re.compile(r"^(#{1,6}) (.+?)\s+\{#([^}]+)\}\s*$", re.MULTILINE)


class InvalidSpec(ValueError):
    """Human-actionable invalid specification or verification metadata."""


@dataclass(frozen=True)
class Requirement:
    address: str
    identifier: str
    title: str
    group: str
    normative: str
    verification: str
    mode: str
    applies: str
    rationale: str
    fields: dict[str, str]
    status: str = "APPROVED"

    @property
    def fingerprint(self) -> str:
        # Whitespace reflow is editorial; punctuation and normative wording are significant.
        parts = (self.normative, self.verification, self.mode, self.applies)
        value = "\0".join(" ".join(part.split()) for part in parts)
        return hashlib.sha256(value.encode("utf-8")).hexdigest()


def without_fences(text: str) -> str:
    """Keep line positions but exclude illustrative anchors/addresses inside fenced examples."""
    output = []
    fence = ""
    for line in text.splitlines(keepends=True):
        stripped = line.lstrip()
        if not fence and stripped.startswith(("```", "~~~")):
            fence = stripped[:3]
            output.append(re.sub(r"[^\r\n]", " ", line))
        elif fence:
            if stripped.startswith(fence):
                fence = ""
            output.append(re.sub(r"[^\r\n]", " ", line))
        else:
            output.append(line)
    return "".join(output)


def fields_in(text: str) -> dict[str, str]:
    matches = list(FIELD.finditer(without_fences(text)))
    result: dict[str, str] = {}
    for index, match in enumerate(matches):
        name = match[1]
        if name in result:
            raise InvalidSpec(f"duplicate field: {name}")
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        result[name] = text[match.start(2) : end].strip()
    return result


def spec_path(root: Path, address: str) -> Path:
    match = ADDRESS.fullmatch(address)
    if not match:
        raise InvalidSpec(f"invalid full specification address: {address}")
    module, document, _ = match.groups()
    directory = root / "specs" / ("common" if module == "common" else f"modules/{module}")
    return directory / f"{document}.md"


def resolve(root: Path, address: str) -> None:
    path = spec_path(root, address)
    # Windows path lookup is case-insensitive; canonical addresses are not.
    relative = path.relative_to(root).as_posix()
    if relative not in {p.relative_to(root).as_posix() for p in (root / "specs").rglob("*.md")}:
        raise InvalidSpec(f"missing or case-mismatched target: {address}")
    fragment = address.partition("#")[2]
    anchors = ANCHOR.findall(without_fences(path.read_text(encoding="utf-8")))
    if anchors.count(fragment) != 1:
        raise InvalidSpec(f"anchor must occur exactly once: {address}")


def load_requirements(root: Path) -> dict[str, Requirement]:
    result: dict[str, Requirement] = {}
    paths = sorted((root / "specs" / "common").glob("*.md"))
    paths += sorted((root / "specs" / "modules").glob("*/*.md"))
    for path in paths:
        text = path.read_text(encoding="utf-8")
        plain = without_fences(text)
        anchors = ANCHOR.findall(plain)
        if len(anchors) != len(set(anchors)):
            raise InvalidSpec(f"duplicate anchors in {path.relative_to(root)}")
        status_match = re.search(r"^- Status: `(DRAFT|APPROVED|SUPERSEDED)`$", text, re.MULTILINE)
        if not status_match:
            raise InvalidSpec(f"missing specification status: {path}")
        for field in ("Owner", "Approval authority", "Supersedes", "Superseded by"):
            if not re.search(rf"^- {field}: `[^`]+`$", text, re.MULTILINE):
                raise InvalidSpec(f"missing specification {field}: {path}")
        # Parse original text to preserve schemas inside requirement bodies.
        headings = list(HEADING.finditer(plain))
        group = ""
        inherited: dict[str, str] = {}
        for index, heading in enumerate(headings):
            level, title, identifier = heading.groups()
            end = headings[index + 1].start() if index + 1 < len(headings) else len(text)
            body = text[heading.end() : end]
            if level == "##":
                group = identifier
                inherited = fields_in(body)
                if "Normative" in inherited:
                    raise InvalidSpec(
                        f"normative text must be in atomic requirements: {path}#{group}"
                    )
                continue
            if not REQUIREMENT_ID.fullmatch(identifier):
                if "Normative" in fields_in(body):
                    raise InvalidSpec(
                        f"normative leaf needs a permanent requirement ID: {identifier}"
                    )
                continue
            own = fields_in(body)
            for field in ("Normative", "Verification", "Method", "Applies"):
                if not own.get(field):
                    raise InvalidSpec(f"{identifier}: missing {field}")
            for field in ("Rationale", "Alternatives", "Reconsider when", "Traceability"):
                if not own.get(field, inherited.get(field)):
                    raise InvalidSpec(f"{identifier}: missing own or inherited {field}")
            mode = own["Method"]
            applies = own["Applies"]
            if mode not in {"auto", "manual", "mixed"}:
                raise InvalidSpec(f"{identifier}: invalid Method {mode}")
            if applies not in {"current", "historical", "deferred"}:
                raise InvalidSpec(f"{identifier}: invalid Applies {applies}")
            if mode in {"manual", "mixed"} and not own.get("Manual rationale"):
                raise InvalidSpec(f"{identifier}: missing Manual rationale")
            module = "common" if path.parent.name == "common" else path.parent.name
            address = f"spec://{module}/{path.stem}#{identifier}"
            result[address] = Requirement(
                address,
                identifier,
                title,
                group,
                own["Normative"],
                own["Verification"],
                mode,
                applies,
                own.get("Rationale") or inherited["Rationale"],
                inherited | own,
                status_match[1],
            )
    if not result:
        raise InvalidSpec("no atomic requirements found")
    return result


def validate_references(root: Path) -> None:
    """Validate concrete persisted references, leaving protocol/template placeholders alone."""
    candidates = [
        *root.glob("*.md"),
        *root.glob("specs/**/*.md"),
        *root.glob("docs/**/*.md"),
        *root.glob("src/**/*.py"),
    ]
    for path in candidates:
        relative = path.relative_to(root)
        if any(part.startswith(".") for part in relative.parts):
            continue
        if relative.parts[0] in {"artifacts", "build", "dist"}:
            continue
        for address in ADDRESS.findall(without_fences(path.read_text(encoding="utf-8"))):
            resolve(root, "spec://" + address[0] + "/" + address[1] + "#" + address[2])
