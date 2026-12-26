"""What to change to clear the known flaws, and a rewritten requirements file. Text only."""

from __future__ import annotations

import re

from packaging.requirements import InvalidRequirement, Requirement
from packaging.specifiers import InvalidSpecifier, SpecifierSet
from packaging.utils import canonicalize_name

from app.services.deps.advisories import parse_version


def change_kind(current: str, target: str) -> str:
    old, new = parse_version(current), parse_version(target)
    if not old or not new:
        return "unknown"
    if new.major != old.major or (old.major == 0 and new.minor != old.minor):
        return "major"
    return "minor" if new.minor != old.minor else "patch"


def constraint_conflicts(name: str, target: str, edges: list[dict], versions: dict[str, str | None]) -> list[str]:
    """Parents whose published requirement does not allow the recommended version."""
    conflicts = []
    for edge in edges:
        if edge["to"] != name:
            continue
        for requirement in edge["requirements"]:
            try:
                allowed = SpecifierSet(requirement).contains(target, prereleases=True)
            except InvalidSpecifier:
                continue
            if not allowed:
                parent = edge["from"]
                conflicts.append(f"{parent} {versions.get(parent) or ''} requires {name}{requirement}".replace("  ", " "))
    return conflicts


def warnings_for(item: dict) -> list[str]:
    notes = []
    if not item["recommended"]:
        notes.append("No fixed release is listed yet. Consider removing or replacing the package.")
        return notes
    if item["change"] == "major":
        notes.append("Major version change: it can break your code. Read the release notes and run your tests.")
    elif item["change"] == "minor":
        notes.append("Minor version change: usually compatible, run your tests.")
    if not item["verified"]:
        notes.append("The recommended version still has other advisories.")
    notes.extend(f"Constraint conflict: {c}. Upgrade that package too." for c in item["conflicts"])
    if item["relation"] == "transitive":
        notes.append("Installed by another package: add a pin, or upgrade the package that brings it in.")
    if item["hashed"]:
        notes.append("This line has hashes. Regenerate them after changing the version.")
    return notes


def apply(content: str, items: list[dict]) -> tuple[str, list[dict], list[str]]:
    """Rewrite one requirements file. Returns the new text, the changes made and what was left alone."""
    lines = content.splitlines()
    changes: list[dict] = []
    skipped: list[str] = []
    additions: list[str] = []
    drop: set[int] = set()

    for item in items:
        name, target = item["package"], item["recommended"]
        if not target or item["conflicts"]:
            reason = "no fixed release is listed" if not target else item["conflicts"][0]
            skipped.append(f"{name}: not changed ({reason})")
            continue
        if item["relation"] == "transitive":
            additions.append(f"{name}=={target}  # security pin; was {item['current']} through another package")
            changes.append({"package": name, "from": item["current"], "to": target, "line": None})
            continue
        index = (item["line"] or 0) - 1
        rewritten = _rewrite(lines, index, name, target)
        if rewritten is None:
            skipped.append(f"{name}: line {item['line']} could not be rewritten")
            continue
        last = index
        while lines[last].rstrip().endswith("\\") and last + 1 < len(lines):
            last += 1
        drop.update(range(index + 1, last + 1))  # continuation lines hold the old hashes
        lines[index] = rewritten
        changes.append({"package": name, "from": item["current"], "to": target, "line": item["line"]})

    kept = [line for number, line in enumerate(lines) if number not in drop]
    if additions:
        kept += ["", "# Added by Chaukas AI: pins for packages installed by your dependencies", *additions]
    return "\n".join(kept) + "\n", changes, skipped


def _rewrite(lines: list[str], index: int, name: str, target: str) -> str | None:
    if not 0 <= index < len(lines):
        return None
    line = lines[index].rstrip().removesuffix("\\")
    comment = re.search(r"\s+#.*$", line)
    body = line[: comment.start()] if comment else line
    body = re.split(r"\s+--?[A-Za-z]", body.strip(), maxsplit=1)[0].strip()
    try:
        requirement = Requirement(body)
    except InvalidRequirement:
        return None
    if canonicalize_name(requirement.name) != name or requirement.url:
        return None
    extras = f"[{','.join(sorted(requirement.extras))}]" if requirement.extras else ""
    marker = f"; {requirement.marker}" if requirement.marker else ""
    return f"{requirement.name}{extras}=={target}{marker}{comment.group() if comment else ''}"
