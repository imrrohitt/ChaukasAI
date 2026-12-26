"""Public data sources: OSV (vulnerabilities and MAL- malware), PyPI, CISA KEV, EPSS."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import httpx
from cvss import CVSS3, CVSS4
from cvss.exceptions import CVSSError
from packaging.utils import canonicalize_name
from packaging.version import InvalidVersion, Version

from app.helpers.logger import get_logger

logger = get_logger(__name__)

OSV_QUERY = "https://api.osv.dev/v1/query"
PYPI = "https://pypi.org/pypi"
KEV_URL = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"
EPSS_URL = "https://api.first.org/data/v1/epss"
_SEVERITY = {"CRITICAL": "critical", "HIGH": "high", "MODERATE": "medium", "MEDIUM": "medium", "LOW": "low"}
SEVERITY_ORDER = {"critical": 4, "high": 3, "medium": 2, "low": 1, "info": 0}


class AdvisoryError(Exception):
    """A required source failed; the scan must not report a package as clean."""


def parse_version(value: str) -> Version | None:
    try:
        return Version(value)
    except InvalidVersion:
        return None


def query_osv(http: httpx.Client, name: str, version: str | None) -> list[dict[str, Any]]:
    payload: dict[str, Any] = {"package": {"ecosystem": "PyPI", "name": name}}
    if version:
        payload["version"] = version
    vulns: list[dict[str, Any]] = []
    try:
        while True:
            res = http.post(OSV_QUERY, json=payload)
            res.raise_for_status()
            data = res.json()
            vulns.extend(v for v in data.get("vulns", []) if not v.get("withdrawn"))
            token = data.get("next_page_token")
            if not token:
                return vulns
            payload["page_token"] = token
    except (httpx.HTTPError, ValueError) as exc:
        raise AdvisoryError("Could not get vulnerability data from OSV.dev") from exc


def fetch_pypi(http: httpx.Client, name: str) -> dict[str, Any] | None:
    """Release list for a package, or None if PyPI has no such package."""
    try:
        res = http.get(f"{PYPI}/{name}/json")
        if res.status_code == 404:
            return None
        res.raise_for_status()
        data = res.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise AdvisoryError("Could not get package data from PyPI") from exc

    releases: dict[Version, dict[str, Any]] = {}
    for raw, files in (data.get("releases") or {}).items():
        version = parse_version(raw)
        if version is None or not files:
            continue
        uploads = [f["upload_time_iso_8601"] for f in files if f.get("upload_time_iso_8601")]
        releases[version] = {
            "raw": raw,
            "yanked": all(f.get("yanked") for f in files),
            "uploaded": datetime.fromisoformat(min(uploads).replace("Z", "+00:00")) if uploads else None,
        }
    return {"releases": releases}


def cvss_of(members: list[dict[str, Any]]) -> tuple[float | None, str | None]:
    """Base score and vector. CVSS 3 is preferred, being what most tools show; otherwise CVSS 4."""
    vectors = {s.get("type"): s.get("score") for m in members for s in m.get("severity", [])}
    for kind, parser in (("CVSS_V3", CVSS3), ("CVSS_V4", CVSS4)):
        if vectors.get(kind):
            try:
                return float(parser(vectors[kind]).base_score), vectors[kind]
            except (CVSSError, ValueError, KeyError):
                continue
    return None, None


def merge_advisories(name: str, vulns: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """OSV lists one flaw under several IDs (GHSA, PYSEC, CVE). Merge them by alias."""
    groups: list[tuple[set[str], list[dict[str, Any]]]] = []
    for vuln in vulns:
        ids = {vuln["id"], *vuln.get("aliases", [])}
        members = [vuln]
        for group in [g for g in groups if g[0] & ids]:
            ids |= group[0]
            members = group[1] + members
            groups.remove(group)
        groups.append((ids, members))

    merged = []
    for ids, members in groups:
        severities = [_SEVERITY.get(str((m.get("database_specific") or {}).get("severity", "")).upper()) for m in members]
        severities = [s for s in severities if s]
        summary = next((m["summary"] for m in members if m.get("summary")), None)
        details = next((m["details"] for m in members if m.get("details")), "")
        fixes: set[Version] = set()
        ranges: list[str] = []
        for member in members:
            for affected in member.get("affected", []):
                package = affected.get("package", {})
                if package.get("ecosystem") != "PyPI" or canonicalize_name(package.get("name", "")) != name:
                    continue
                for rng in affected.get("ranges", []):
                    if rng.get("type") != "ECOSYSTEM":
                        continue
                    introduced = None
                    for event in rng.get("events", []):
                        if "introduced" in event:
                            introduced = event["introduced"]
                        end = event.get("fixed") or event.get("last_affected")
                        if end:
                            start = f">= {introduced}, " if introduced not in (None, "0") else ""
                            text = f"{start}{'<' if event.get('fixed') else '<='} {end}"
                            if text not in ranges:
                                ranges.append(text)
                        fixed = parse_version(event.get("fixed", "")) if event.get("fixed") else None
                        if fixed:
                            fixes.add(fixed)
        cves = sorted(i for i in ids if i.startswith("CVE-"))
        primary = next((i for i in sorted(ids) if i.startswith("MAL-")), None) or (
            cves[0] if cves else members[0]["id"]
        )
        score, vector = cvss_of(members)
        if not severities and score is not None:
            severities = ["critical" if score >= 9 else "high" if score >= 7 else "medium" if score >= 4 else "low"]
        references = [r["url"] for m in members for r in m.get("references", []) if str(r.get("url", "")).startswith("https://")]
        published = sorted(m["published"] for m in members if m.get("published"))
        merged.append(
            {
                "aliases": sorted(i for i in ids if i != primary),
                "cvss_score": score,
                "cvss_vector": vector,
                "cwes": sorted({c for m in members for c in (m.get("database_specific") or {}).get("cwe_ids", [])}),
                "references": list(dict.fromkeys(references))[:8],
                "published": published[0] if published else None,
                "details": details.strip()[:4000],
                "affected_ranges": ranges[:6],
                "id": primary,
                "cves": cves,
                "malware": any(i.startswith("MAL-") for i in ids),
                "severity": max(severities, key=SEVERITY_ORDER.get) if severities else "medium",
                "severity_known": bool(severities),
                "summary": summary or (details.strip().splitlines()[0] if details.strip() else "No description"),
                "fixes": sorted(fixes),
            }
        )
    return merged


def fetch_kev(http: httpx.Client) -> set[str] | None:
    try:
        res = http.get(KEV_URL)
        res.raise_for_status()
        return {v["cveID"] for v in res.json()["vulnerabilities"]}
    except Exception:
        logger.warning("CISA KEV unavailable", exc_info=True)
        return None


def fetch_epss(http: httpx.Client, cves: list[str]) -> dict[str, float] | None:
    scores: dict[str, float] = {}
    try:
        for start in range(0, len(cves), 80):
            res = http.get(EPSS_URL, params={"cve": ",".join(cves[start : start + 80])})
            res.raise_for_status()
            scores.update({row["cve"]: float(row["epss"]) for row in res.json().get("data", [])})
        return scores
    except Exception:
        logger.warning("EPSS unavailable", exc_info=True)
        return None
