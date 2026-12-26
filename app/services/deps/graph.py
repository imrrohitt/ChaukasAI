"""Turn per-package dependency graphs into one tree: who pulls in what, and through which paths."""

from __future__ import annotations

from packaging.version import Version

from app.services.deps.advisories import parse_version

MAX_TRANSITIVE = 400
MAX_PATHS = 5
MAX_PATH_COUNT = 20
MAX_DEPTH = 8


def combine(direct: list[tuple[str, str, str]], graphs: dict[tuple[str, str], dict]) -> tuple[dict[str, dict], list[dict]]:
    """direct: (name, version, file_path). Returns transitive packages by name and the name-to-name edges.

    Each graph is what one package would pull in on its own, so a version chosen here is an estimate.
    When graphs disagree the lowest version wins: it usually comes from the tightest constraint.
    A package the file lists itself keeps the file's version.
    """
    listed = {name for name, _, _ in direct}
    transitive: dict[str, dict] = {}
    edges: dict[tuple[str, str], dict] = {}
    for name, version, file_path in direct:
        graph = graphs.get((name, version))
        if not graph:
            continue
        nodes = graph["nodes"]
        for source, target, requirement in graph["edges"]:
            parent, child = nodes[source][0], nodes[target][0]
            if parent == child:
                continue
            edge = edges.setdefault((parent, child), {"from": parent, "to": child, "requirements": []})
            if requirement and requirement not in edge["requirements"]:
                edge["requirements"].append(requirement)
        for child, child_version in nodes[1:]:
            if child in listed:
                continue
            found = transitive.get(child)
            if not found:
                transitive[child] = {"version": child_version, "file_path": file_path}
            elif _lower(child_version, found["version"]):
                found["version"] = child_version
    kept = dict(sorted(transitive.items())[:MAX_TRANSITIVE])
    known = listed | set(kept)
    return kept, [e for key, e in sorted(edges.items()) if key[0] in known and key[1] in known]


def _lower(a: str, b: str) -> bool:
    left, right = parse_version(a), parse_version(b)
    return isinstance(left, Version) and isinstance(right, Version) and left < right


def paths_to(target: str, direct: set[str], edges: list[dict]) -> tuple[list[list[str]], int]:
    """Chains from a listed package down to target, shortest first, plus how many there are (capped)."""
    parents: dict[str, list[str]] = {}
    for edge in edges:
        parents.setdefault(edge["to"], []).append(edge["from"])
    found: list[list[str]] = []
    queue: list[list[str]] = [[target]]
    steps = 0
    while queue and len(found) < MAX_PATH_COUNT and steps < 2000:
        chain = queue.pop(0)
        steps += 1
        head = chain[0]
        if head in direct and (len(chain) > 1 or head == target):
            found.append(chain)
        if len(chain) >= MAX_DEPTH:
            continue
        queue.extend([parent, *chain] for parent in parents.get(head, []) if parent not in chain)
    return found[:MAX_PATHS], len(found)
