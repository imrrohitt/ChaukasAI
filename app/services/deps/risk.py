"""Three risk dimensions, 0 to 100, higher is worse. Keep the text in web/src/pages/deps/report/Summary.tsx in step."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

_VULN_WEIGHT = {"critical": 40, "high": 25, "medium": 10, "low": 4, "info": 0}
STALE_AFTER = timedelta(days=730)


def vulnerability_risk(findings: list[dict]) -> int:
    """Worst advisory of each vulnerable package, +20 if it is being exploited. Malware is 100."""
    if any(f["layer"] == "malware" for f in findings):
        return 100
    worst: dict[str, int] = {}
    for f in findings:
        if f["layer"] == "vulnerability" and f["vuln_id"]:
            points = _VULN_WEIGHT[f["severity"]] + (20 if f["kev"] else 0)
            worst[f["package"]] = max(worst.get(f["package"], 0), points)
    return min(100, sum(worst.values()))


def package_supply_risk(meta: dict, now: datetime | None = None) -> int:
    """How much to trust a package's upkeep: Scorecard, deprecation, age of its last release, yanked."""
    now = now or datetime.now(timezone.utc)
    score = meta.get("scorecard_score")
    points = 30 if score is None else round((10 - score) * 6)
    if meta.get("deprecated"):
        points += 30
    if meta.get("yanked"):
        points += 30
    latest = meta.get("latest_released_at")
    if latest and now - datetime.fromisoformat(latest) > STALE_AFTER:
        points += 25
    return min(100, points)


def supply_chain_risk(metas: list[dict]) -> int:
    return round(sum(package_supply_risk(m) for m in metas) / len(metas)) if metas else 0


def dependency_risk(fixes: list[dict]) -> int:
    """How hard the vulnerable packages are to fix, averaged over them."""
    if not fixes:
        return 0
    totals = []
    for fix in fixes:
        points = 30
        points += 20 if fix["relation"] == "transitive" else 0
        points += min(20, 5 * max(0, fix["path_count"] - 1))
        points += 20 if fix["change"] == "major" else 0
        points += 30 if not fix["recommended"] or fix["conflicts"] else 0
        totals.append(min(100, points))
    return round(sum(totals) / len(totals))
