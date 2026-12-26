"""Run the four protection layers over parsed files and compute the health score."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from packaging.specifiers import SpecifierSet
from packaging.version import Version

from app.services.deps import advisories as adv
from app.services.deps import depsdev, graph, remediation, risk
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
        "advisory": None,
        "fixed_version": None,
        "epss": None,
        "kev": False,
        **values,
    }


def _advisory(item: dict, relation: str) -> dict:
    keys = ("aliases", "cvss_score", "cvss_vector", "cwes", "references", "published", "details", "affected_ranges")
    return {**{k: item[k] for k in keys}, "fixes": [str(v) for v in item["fixes"]], "summary": item["summary"][:500], "relation": relation}


def _package_meta(
    row: dict, info: dict | None, extra: dict | None, project: dict | None, findings: list[dict]
) -> dict[str, Any]:
    """Everything the report shows about one package beyond the line in the file."""
    version = adv.parse_version(row["resolved_version"]) if row["resolved_version"] else None
    stable = sorted(v for v, r in info["releases"].items() if not r["yanked"] and not v.is_prerelease) if info else []
    latest = stable[-1] if stable else None
    release = info["releases"].get(version) if info and version else None
    newest = info["releases"][latest] if latest else None
    own = [f for f in findings if f["package"] == row["name"] and f["version"] == row["resolved_version"]]
    flaws = [f for f in own if f["layer"] == "vulnerability" and f["vuln_id"]]
    outdated = bool(version and latest and (latest.major, latest.minor) > (version.major, version.minor))
    if any(f["layer"] == "malware" for f in findings if f["package"] == row["name"]):
        status = "malicious"
    elif flaws:
        status = "vulnerable"
    elif not info or not version:
        status = "unchecked"
    else:
        status = "outdated" if outdated else "secure"
    worst = max((f["severity"] for f in flaws), key=adv.SEVERITY_ORDER.get, default=None)
    card = (project or {}).get("scorecard")
    return {
        "status": status,
        "outdated": outdated,
        "vulnerability_count": len(flaws),
        "worst_severity": "critical" if status == "malicious" else worst,
        "latest_version": newest["raw"] if newest else None,
        "latest_released_at": newest["uploaded"].isoformat() if newest and newest["uploaded"] else None,
        "released_at": release["uploaded"].isoformat() if release and release["uploaded"] else None,
        "yanked": bool(release and release["yanked"]),
        "license": (extra or {}).get("license"),
        "repository": (extra or {}).get("repo"),
        "deprecated": bool((extra or {}).get("deprecated")),
        "scorecard_score": card["score"] if card else None,
        "stars": (project or {}).get("stars"),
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

        # What each listed package pulls in (deps.dev), then look those up like any other package.
        roots = [(req.name, v, path) for (path, req), v in zip(entries, resolved) if not req.url and v and pypi.get(req.name)]
        root_keys = sorted({(name, version) for name, version, _ in roots})
        answers = dict(zip(root_keys, pool.map(lambda k: depsdev.fetch_graph(http, *k), root_keys)))
        graphs = {key: data for key, (status, data) in answers.items() if status == "ok"}
        transitive, edges = graph.combine(roots, graphs)
        direct_count = len(entries)
        for name, item in transitive.items():
            entries.append((item["file_path"], ParsedRequirement(name, "", 0, item["version"], False)))
            resolved.append(item["version"])
        extra = sorted(set(transitive) - set(pypi))
        pypi.update(zip(extra, pool.map(lambda n: adv.fetch_pypi(http, n), extra)))

        keys = sorted({(req.name, v) for (_, req), v in zip(entries, resolved) if not req.url}, key=str)
        raw_vulns = dict(zip(keys, pool.map(lambda k: adv.query_osv(http, *k), keys)))
        versioned = [k for k in keys if k[1]]
        info_by_key = dict(zip(versioned, pool.map(lambda k: depsdev.fetch_version(http, *k), versioned)))
        repos = sorted({i["repo"] for i in info_by_key.values() if i and i["repo"]})
        projects = dict(zip(repos, pool.map(lambda r: depsdev.fetch_project(http, r), repos)))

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

    for index, ((path, req), version) in enumerate(zip(entries, resolved)):
        relation = "direct" if index < direct_count else "transitive"
        packages.append(
            {
                "name": req.name,
                "specifier": req.specifier,
                "resolved_version": version,
                "file_path": path,
                "line": req.line,
                "pinned": bool(req.pinned_version),
                "hashed": req.hashed,
                "relation": relation,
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

        if relation == "direct" and not req.pinned_version:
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
                        advisory=_advisory(item, relation),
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
                    advisory=_advisory(item, relation),
                    explanation=explanation,
                    fix=fix,
                )
            )

        release = info["releases"].get(current) if info and current else None
        if relation == "direct" and release and release["uploaded"] and cooldown_days > 0:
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
    direct_packages = [p for p in packages if p["relation"] == "direct"]
    score, deductions = score_findings(findings, direct_packages)

    direct_names = {p["name"] for p in direct_packages}
    scorecards: dict[str, dict] = {}
    for package in packages:
        key = (package["name"], package["resolved_version"])
        extra_info = info_by_key.get(key)
        project = projects.get(extra_info["repo"]) if extra_info and extra_info["repo"] else None
        meta = _package_meta(package, pypi.get(package["name"]), extra_info, project, findings)
        chains, path_count = graph.paths_to(package["name"], direct_names, edges)
        if package["relation"] == "direct":
            chains = [[package["name"]], *[c for c in chains if len(c) > 1]][: graph.MAX_PATHS]
            path_count = max(1, path_count)
        meta.update(paths=chains, path_count=path_count)
        package["meta"] = meta
        if meta["repository"] and project and project["scorecard"]:
            scorecards[meta["repository"]] = project["scorecard"]

    plan = _remediation_plan(packages, findings, edges, upgrades)
    graph_failed = sum(1 for status, _ in answers.values() if status != "ok")
    unresolved = sum(1 for (_, req), v in zip(entries[:direct_count], resolved[:direct_count]) if req.url or not v)
    sources["depsdev"] = {
        "status": "not_needed" if not root_keys else "unavailable" if graph_failed == len(root_keys) else "ok",
        "checked": len(root_keys), "found": len(root_keys) - graph_failed,
    }
    if graph_failed or unresolved:
        notes.append(
            f"The dependency tree is incomplete: deps.dev had no data for {graph_failed} listed package(s) "
            f"and {unresolved} had no version to look up."
        )
    notes.append(
        "Transitive packages and their versions are estimated from published metadata. "
        "A real install can pick different versions; scan a fully pinned lock file for exact results."
    )
    return {
        "findings": findings,
        "packages": packages,
        "details": {"edges": edges, "scorecards": scorecards, "remediation": plan},
        "score": score,
        "summary": {
            "files": sorted(files),
            "package_count": len(packages),
            "direct_count": len(direct_packages),
            "status_counts": {
                s: sum(1 for p in packages if p["meta"]["status"] == s)
                for s in ("malicious", "vulnerable", "outdated", "secure", "unchecked")
            },
            "risk": {
                "vulnerability": risk.vulnerability_risk(findings),
                "supply_chain": risk.supply_chain_risk([p["meta"] for p in packages]),
                "dependency": risk.dependency_risk(plan),
            },
            "deductions": deductions,
            "severity": {s: sum(1 for f in findings if f["severity"] == s) for s in adv.SEVERITY_ORDER},
            "layers": {name: sum(1 for f in findings if f["layer"] == name) for name in _LAYER_BASE},
            "notes": notes,
            "sources": sources,
        },
    }


def _remediation_plan(
    packages: list[dict], findings: list[dict], edges: list[dict], upgrades: dict
) -> list[dict[str, Any]]:
    versions = {p["name"]: p["resolved_version"] for p in packages}
    plan = []
    seen = set()
    for package in packages:
        meta = package["meta"]
        key = (package["name"], package["resolved_version"], package["file_path"], package["line"])
        if meta["status"] not in ("vulnerable", "malicious") or key in seen:
            continue
        seen.add(key)
        malicious = meta["status"] == "malicious"
        target, verified = upgrades.get((package["name"], package["resolved_version"]), (None, False))
        item = {
            "package": package["name"],
            "current": package["resolved_version"],
            "recommended": None if malicious else target,
            "verified": verified,
            "change": remediation.change_kind(package["resolved_version"], target) if target else None,
            "relation": package["relation"],
            "file_path": package["file_path"],
            "line": package["line"] or None,
            "hashed": package["hashed"],
            "severity": meta["worst_severity"],
            "exploited": any(f["kev"] for f in findings if f["package"] == package["name"]),
            "fixes_count": meta["vulnerability_count"],
            "path_count": meta["path_count"],
            "via": [c[0] for c in meta["paths"] if len(c) > 1],
            "conflicts": [],
        }
        if target and package["relation"] == "transitive":
            item["conflicts"] = remediation.constraint_conflicts(package["name"], target, edges, versions)
        item["warnings"] = remediation.warnings_for(item)
        if malicious:
            item["warnings"] = ["Remove this package now and rotate secrets on machines that installed it."]
        plan.append(item)
    plan.sort(key=lambda i: (not i["exploited"], -adv.SEVERITY_ORDER.get(i["severity"] or "info", 0), i["package"]))
    return plan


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
