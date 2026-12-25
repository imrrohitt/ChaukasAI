"""Text-only parser for requirements files. Nothing is installed or executed."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from packaging.requirements import InvalidRequirement, Requirement
from packaging.utils import canonicalize_name

_FILE_RE = re.compile(r"(^|/)(requirements([-_.][\w.-]+)?\.txt|requirements/[\w.-]+\.txt)$", re.IGNORECASE)
_SKIP_DIRS = ("node_modules/", "site-packages/", ".venv/", "venv/", "vendor/")


def is_requirements_path(path: str) -> bool:
    if any(path.startswith(d) or f"/{d}" in path for d in _SKIP_DIRS):
        return False
    return bool(_FILE_RE.search(path))


@dataclass
class ParsedRequirement:
    name: str
    specifier: str
    line: int
    pinned_version: str | None
    hashed: bool
    url: str | None = None


@dataclass
class ParsedFile:
    requirements: list[ParsedRequirement] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)  # lines that cannot be checked
    custom_index: bool = False


def _logical_lines(text: str):
    buffer, start = "", 0
    for number, raw in enumerate(text.splitlines(), start=1):
        line = re.sub(r"(^|\s)#.*$", "", raw).rstrip()
        if not buffer:
            start = number
        if line.endswith("\\"):
            buffer += line[:-1] + " "
            continue
        buffer += line
        if buffer.strip():
            yield start, buffer.strip()
        buffer = ""
    if buffer.strip():
        yield start, buffer.strip()


def parse_requirements(text: str) -> ParsedFile:
    parsed = ParsedFile()
    for number, line in _logical_lines(text):
        if line.startswith("-"):
            if line.startswith(("--index-url", "--extra-index-url", "-i ")):
                parsed.custom_index = True
            elif line.startswith(("-e", "--editable")):
                parsed.skipped.append(f"line {number}: editable/VCS install")
            # -r / -c includes are picked up because every requirements file is scanned.
            continue
        hashed = "--hash" in line
        body = re.split(r"\s+--?[A-Za-z]", line, maxsplit=1)[0].strip()
        try:
            req = Requirement(body)
        except InvalidRequirement:
            # Never echo the line: URLs can carry credentials.
            parsed.skipped.append(f"line {number}: not a PyPI requirement")
            continue
        specs = list(req.specifier)
        pinned = None
        if len(specs) == 1 and specs[0].operator in ("==", "===") and "*" not in specs[0].version:
            pinned = specs[0].version
        parsed.requirements.append(
            ParsedRequirement(
                name=canonicalize_name(req.name),
                specifier=str(req.specifier),
                line=number,
                pinned_version=pinned,
                hashed=hashed,
                url=req.url,
            )
        )
    return parsed
