"""deps.dev (dependency graphs, licences, source repositories) and OpenSSF Scorecard results.

Only package names, versions and public repository names are sent. Nothing is installed or executed.
Every call here is best effort: a failure leaves a gap in the report and is never read as "safe".
"""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import quote

import httpx
from packaging.utils import canonicalize_name

from app.helpers.logger import get_logger

logger = get_logger(__name__)

API = "https://api.deps.dev/v3"
SCORECARD_API = "https://api.scorecard.dev/projects/github.com"
_REPO_RE = re.compile(r"github\.com/([\w.-]+)/([\w.-]+)", re.IGNORECASE)


def _get(http: httpx.Client, url: str) -> tuple[str, Any]:
    """("ok", data), ("missing", None) or ("error", None)."""
    try:
        res = http.get(url)
        if res.status_code == 404:
            return "missing", None
        res.raise_for_status()
        return "ok", res.json()
    except (httpx.HTTPError, ValueError):
        logger.warning("Could not read %s", url, exc_info=True)
        return "error", None


def _package_url(name: str, version: str) -> str:
    return f"{API}/systems/pypi/packages/{quote(name, safe='')}/versions/{quote(version, safe='')}"


def fetch_graph(http: httpx.Client, name: str, version: str) -> tuple[str, dict | None]:
    """What installing name==version pulls in: nodes [(name, version)] and edges [(from, to, requirement)]."""
    status, data = _get(http, _package_url(name, version) + ":dependencies")
    if status != "ok":
        return status, None
    nodes = [(canonicalize_name(n["versionKey"]["name"]), n["versionKey"]["version"]) for n in data.get("nodes", [])]
    edges = [(e.get("fromNode", 0), e.get("toNode", 0), e.get("requirement", "")) for e in data.get("edges", [])]
    return "ok", {"nodes": nodes, "edges": edges}


def repo_from_url(url: str | None) -> str | None:
    match = _REPO_RE.search(url or "")
    if not match or match.group(1).lower() == "sponsors":
        return None
    return f"{match.group(1)}/{match.group(2).removesuffix('.git')}".lower()


def fetch_version(http: httpx.Client, name: str, version: str) -> dict | None:
    status, data = _get(http, _package_url(name, version))
    if status != "ok":
        return None
    repo = next(
        (
            repo_from_url(p.get("projectKey", {}).get("id"))
            for p in data.get("relatedProjects", [])
            if p.get("relationType") == "SOURCE_REPO"
        ),
        None,
    )
    state = str((data.get("projectStatus") or {}).get("status", "")).lower()
    return {
        "license": ", ".join(data.get("licenses") or []) or None,
        "repo": repo,
        "deprecated": bool(data.get("isDeprecated")) or state in ("deprecated", "archived", "quarantined"),
        "project_status": state or None,
    }


def _scorecard(card: dict | None) -> dict | None:
    # deps.dev calls the total "overallScore"; api.scorecard.dev calls it "score".
    total = (card or {}).get("overallScore", (card or {}).get("score"))
    if total is None:
        return None
    return {
        "score": total,
        "date": card.get("date"),
        "checks": [
            {
                "name": c.get("name"),
                "score": c.get("score", -1),
                "reason": str(c.get("reason", ""))[:300],
                "about": (c.get("documentation") or {}).get("short") or (c.get("documentation") or {}).get("shortDescription"),
                "url": (c.get("documentation") or {}).get("url"),
            }
            for c in card.get("checks", [])
        ],
    }


def fetch_project(http: httpx.Client, repo: str) -> dict | None:
    """Stars and the OpenSSF Scorecard that deps.dev holds for a GitHub repository."""
    status, data = _get(http, f"{API}/projects/{quote('github.com/' + repo, safe='')}")
    if status != "ok":
        return None
    return {"stars": data.get("starsCount"), "scorecard": _scorecard(data.get("scorecard"))}


def fetch_repo_scorecard(http: httpx.Client, full_name: str) -> tuple[str, dict | None]:
    """The published Scorecard of one public repository (the one being scanned)."""
    status, data = _get(http, f"{SCORECARD_API}/{quote(full_name)}")
    return status, _scorecard(data) if status == "ok" else None
