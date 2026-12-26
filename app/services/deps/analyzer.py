"""Run the four protection layers over parsed files and compute the health score."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from packaging.specifiers import SpecifierSet
from packaging.version import Version

from app.services.deps import advisories as adv
from app.services.deps.requirements_parser import ParsedFile, ParsedRequirement

MAX_PACKAGES = 400
_LAYER_BASE = {"malware": 1000, "vulnerability": 500, "cooldown": 150, "hash": 100, "pin": 120}
_VULN_PENALTY = {"critical": 20, "high": 12, "medium": 6, "low": 2}


def _resolve(req: ParsedRequirement, info: dict[str, Any] | None) -> str | None:
    """Pinned version, otherwise the newest release pip would pick today."""
    if req.pinned_version:
        return req.pinned_version
    if not info:
        return None
    candidates = [v for v, r in info["releases"].items() if not r["yanked"]]
    matching = list(SpecifierSet(req.specifier).filter(candidates))
    return info["releases"][max(matching)]["raw"] if matching else None


def _safe_upgrade(
    http: httpx.Client, name: str, current: Version, merged: list[dict], info: dict[str, Any] | None
) -> tuple[str | None, bool]:
    """Smallest release that fixes every fixable advisory and has none of its own."""
    floors = [min(f for f in a["fixes"] if f > current) for a in merged if any(f > current for f in a["fixes"])]
    if not floors or not info:
        return None, False
    target = max(floors)
    usable = sorted(
        v for v, r in info["releases"].items() if v >= target and not r["yanked"] and not v.is_prerelease
    )
    for candidate in usable[:4]:
        raw = info["releases"][candidate]["raw"]
        if not adv.query_osv(http, name, raw):
            return raw, True
    return (info["releases"][usable[0]]["raw"], False) if usable else (None, False)


def _finding(layer: str, severity: str, req: ParsedRequirement | None, path: str, **values: Any) -> dict[str, Any]:
    priority = _LAYER_BASE[layer] + adv.SEVERITY_ORDER[severity] * 10
    if values.get("kev"):
        priority += 300
    priority += int((values.get("epss") or 0) * 9)
    return {
        "layer": layer,
        "severity": severity,
        "priority": priority,
        "package": req.name if req else None,
        "line": req.line if req else None,
        "file_path": path,
        "version": None,
        "vuln_id": None,
        "fixed_version": None,
        "epss": None,
        "kev": False,
        **values,
    }


def analyze(
    http: httpx.Client,
    files: dict[str, ParsedFile],
    *,
    cooldown_days: int,
    ci_workflows: list[str],
    now: datetime | None = None,
) -> dict[str, Any]:
    now = now or datetime.now(timezone.utc)
    entries = [(path, req) for path, parsed in files.items() for req in parsed.requirements]
    notes: list[str] = []
    if len(entries) > MAX_PACKAGES:
        notes.append(f"Only the first {MAX_PACKAGES} of {len(entries)} requirements were checked.")
        entries = entries[:MAX_PACKAGES]

    with ThreadPoolExecutor(max_workers=8) as pool:
        names = sorted({req.name for _, req in entries if not req.url})
        pypi = dict(zip(names, pool.map(lambda n: adv.fetch_pypi(http, n), names)))
        resolved = [None if req.url else _resolve(req, pypi.get(req.name)) for _, req in entries]
        keys = sorted({(req.name, v) for (_, req), v in zip(entries, resolved) if not req.url}, key=str)
        raw_vulns = dict(zip(keys, pool.map(lambda k: adv.query_osv(http, *k), keys)))

    merged = {}
    for (name, version), vulns in raw_vulns.items():
        items = adv.merge_advisories(name, vulns)
        # Without a version OSV returns all history; only malware is meaningful then.
        merged[(name, version)] = items if version else [a for a in items if a["malware"]]

    cves = sorted({c for items in merged.values() for a in items for c in a["cves"]})
    kev = adv.fetch_kev(http) if cves else set()
    epss = adv.fetch_epss(http, cves) if cves else {}
    if kev is None:
        notes.append("CISA KEV list was unavailable, so actively exploited flaws are not marked.")
    if epss is None:
        notes.append("EPSS scores were unavailable.")

    # What this run was actually checked against, shown with the report.
    matched_kev = set(cves) & (kev or set())
    sources = {
        "osv": {"status": "ok", "checked": len(raw_vulns), "records": sum(len(v) for v in raw_vulns.values())},
        "pypi": {"status": "ok", "checked": len(pypi), "found": sum(info is not None for info in pypi.values())},
        "kev": {
            "status": "not_needed" if not cves else "unavailable" if kev is None else "ok",
            "list_size": len(kev or ()), "checked": len(cves), "matched": len(matched_kev),
        },
        "epss": {
            "status": "not_needed" if not cves else "unavailable" if epss is None else "ok",
            "checked": len(cves), "scored": len(epss or {}),
        },
    }

    findings: list[dict[str, Any]] = []
    packages: list[dict[str, Any]] = []
    upgrades: dict[tuple[str, str | None], tuple[str | None, bool]] = {}

    for (path, req), version in zip(entries, resolved):
        packages.append(
            {
                "name": req.name,
                "specifier": req.specifier,
                "resolved_version": version,
                "file_path": path,
                "line": req.line,
                "pinned": bool(req.pinned_version),
                "hashed": req.hashed,
            }
        )
        if req.url:
            findings.append(
                _finding(
                    "pin", "medium", req, path,
                    title=f"{req.name} is installed from a direct URL",
                    explanation="This package does not come from PyPI, so it cannot be checked for known flaws.",
                    fix="Use a PyPI release, or pin the URL to a full commit SHA and review that code.",
                )
            )
            continue

        info = pypi.get(req.name)
        if info is None:
            findings.append(
                _finding(
                    "vulnerability", "medium", req, path,
                    title=f"{req.name} was not found on public PyPI",
                    explanation="It may be a private or misspelled package. If private, someone could publish "
                    "the same name publicly and pip might install theirs (dependency confusion).",
                    fix="Check the spelling. For private packages, use a single trusted index.",
                )
            )

        if not req.pinned_version:
            range_text = f"allows a range ({req.specifier})" if req.specifier else "has no version at all"
            findings.append(
                _finding(
                    "pin", "low" if req.specifier else "medium", req, path,
                    version=version,
                    title=f"{req.name} {range_text}",
                    explanation="A new release can be installed without anyone reviewing it, so two installs "
                    "of the same code can differ."
                    + (f" Today it would install {version}; that version was checked." if version else ""),
                    fix=f"Pin it: {req.name}=={version}" if version else "Pin an exact version with ==.",
                )
            )

        current = adv.parse_version(version) if version else None
        items = merged.get((req.name, version), [])
        if items and current and (req.name, version) not in upgrades:
            upgrades[(req.name, version)] = _safe_upgrade(http, req.name, current, items, info)
        target, verified = upgrades.get((req.name, version), (None, False))

        for item in items:
            if item["malware"]:
                findings.append(
                    _finding(
                        "malware", "critical", req, path,
                        version=version, vuln_id=item["id"],
                        title=f"{req.name} is reported as malicious",
                        explanation=item["summary"][:1000],
                        fix="Remove this package now, then rotate any secrets on machines that installed it.",
                    )
                )
                continue
            own = [f for f in item["fixes"] if current and f > current]
            if target:
                fix = f"Upgrade to {req.name}=={target}"
                fix += "." if verified else " (other advisories still apply to it; check the release notes)."
                new_version = adv.parse_version(target)
                if current and new_version and new_version.major > current.major:
                    fix += " This is a major version jump, so test your app after upgrading."
                if not own:
                    fix = f"No fixed release is listed for this flaw. {fix}"
            elif own:
                fix = f"Upgrade to {req.name}=={min(own)}."
            else:
                fix = "No fixed release is listed yet. Consider an alternative package."
            item_epss = max((epss or {}).get(c, 0.0) for c in item["cves"]) if item["cves"] else None
            exploited = any(c in (kev or set()) for c in item["cves"])
            explanation = item["summary"][:1000]
            if exploited:
                explanation += " Attackers are already exploiting this (CISA KEV)."
            if not item["severity_known"]:
                explanation += " No severity rating is published; treated as medium."
            findings.append(
                _finding(
                    "vulnerability", item["severity"], req, path,
                    version=version, vuln_id=item["id"], fixed_version=target,
                    epss=item_epss, kev=exploited,
                    title=f"{req.name} {version} has a known vulnerability",
                    explanation=explanation,
                    fix=fix,
                )
            )

        release = info["releases"].get(current) if info and current else None
        if release and release["uploaded"] and cooldown_days > 0:
            age = now - release["uploaded"]
            if age < timedelta(days=cooldown_days):
                findings.append(
                    _finding(
                        "cooldown", "low", req, path,
                        version=version,
                        title=f"{req.name} {version} is only {max(age.days, 0)} day(s) old",
                        explanation=f"Very new releases are where hijacked packages show up first. Your waiting "
                        f"period is {cooldown_days} days. If this release is a security fix, keep it.",
                        fix=f"Use pip 26.1+ with --uploaded-prior-to P{cooldown_days}D, or uv with "
                        f"--exclude-newer P{cooldown_days}D.",
                    )
                )

    ci_enforces = any("--require-hashes" in w for w in ci_workflows)
    for path, parsed in files.items():
        missing = [r for r in parsed.requirements if not r.hashed]
        if missing:
            if not ci_workflows:
                ci = "No GitHub Actions workflow was found to check this."
            elif ci_enforces:
                ci = "A workflow uses --require-hashes, but this file has no hashes for it to verify."
            else:
                ci = "No GitHub Actions workflow uses --require-hashes."
            findings.append(
                _finding(
                    "hash", "medium", None, path,
                    title=f"{len(missing)} of {len(parsed.requirements)} packages in {path} have no hash",
                    explanation="Without hashes, pip cannot tell if a downloaded file was swapped. " + ci,
                    fix="Generate hashes with `pip-compile --generate-hashes` or `uv pip compile "
                    "--generate-hashes`, then install in CI with `pip install --require-hashes -r <file>`.",
                )
            )
        if parsed.custom_index:
            notes.append(f"{path} uses a custom package index; packages were checked against public PyPI data.")
        if parsed.skipped:
            notes.append(f"{path}: not checked — " + "; ".join(parsed.skipped[:10]))

    findings.sort(key=lambda f: (-f["priority"], f["package"] or "", f["vuln_id"] or ""))
    score, deductions = score_findings(findings, packages)
    notes.append("Only packages listed in these files were checked, not the packages they pull in.")
    return {
        "findings": findings,
        "packages": packages,
        "score": score,
        "summary": {
            "files": sorted(files),
            "package_count": len(packages),
            "deductions": deductions,
            "severity": {s: sum(1 for f in findings if f["severity"] == s) for s in adv.SEVERITY_ORDER},
            "layers": {name: sum(1 for f in findings if f["layer"] == name) for name in _LAYER_BASE},
            "notes": notes,
            "sources": sources,
        },
    }


def score_findings(findings: list[dict], packages: list[dict]) -> tuple[int, dict[str, int]]:
    """100 minus capped penalties per layer. Malware caps the score at 10."""
    total = len(packages) or 1
    worst: dict[str, int] = {}
    for f in findings:
        if f["layer"] == "vulnerability":
            penalty = _VULN_PENALTY.get(f["severity"], 2) + (10 if f["kev"] else 0)
            worst[f["package"]] = max(worst.get(f["package"], 0), penalty)
    deductions = {
        "vulnerability": min(60, sum(worst.values())),
        "pin": round(20 * sum(1 for p in packages if not p["pinned"]) / total),
        "hash": round(10 * sum(1 for p in packages if not p["hashed"]) / total),
        "cooldown": min(9, 3 * sum(1 for f in findings if f["layer"] == "cooldown")),
    }
    score = max(0, 100 - sum(deductions.values()))
    if any(f["layer"] == "malware" for f in findings):
        deductions["malware"] = max(0, score - 10)
        score = min(score, 10)
    return score, deductions
