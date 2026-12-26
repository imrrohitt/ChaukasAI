"""Execute one queued scan. Shared by the Celery job and the in-process fallback."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.helpers.logger import get_logger
from app.models.deps import DepsFinding, DepsPackage, DepsRepository, DepsScan, GithubSource
from app.services.deps import depsdev, github_client, token_access
from app.services.deps.advisories import AdvisoryError
from app.services.deps.analyzer import analyze
from app.services.deps.requirements_parser import is_requirements_path, parse_requirements
from app.services.deps.token_vault import VaultError

logger = get_logger(__name__)

MAX_FILES = 25


def run_scan(db: Session, scan_id: int) -> None:
    # Claim atomically so a redelivered task cannot run the same scan twice.
    claimed = db.execute(
        update(DepsScan)
        .where(DepsScan.id == scan_id, DepsScan.status == "queued")
        .values(status="running", started_at=datetime.now(timezone.utc))
    ).rowcount
    db.commit()
    if not claimed:
        return

    scan = db.get(DepsScan, scan_id)
    repo = db.get(DepsRepository, scan.repository_id)
    token = None
    try:
        source = db.get(GithubSource, repo.source_id) if repo.source_id else None
        if not source or source.account_id != scan.account_id:
            raise github_client.GithubError("This repository is no longer connected", 409)
        token = token_access.token_for_repository(db, repo, source)
        with github_client.build_http_client() as http:
            github = github_client.GithubClient(http, token_access.secret(token))
            result, sha = _collect_and_analyze(github, http, repo, scan.cooldown_days)
            token_access.record_use(token, github)
        for row in result["packages"]:
            db.add(DepsPackage(account_id=scan.account_id, scan_id=scan.id, **row))
        for row in result["findings"]:
            row["title"] = row["title"][:500]
            db.add(DepsFinding(account_id=scan.account_id, scan_id=scan.id, **row))
        scan.commit_sha = sha
        scan.score = result["score"]
        scan.summary = result["summary"]
        scan.details = result.get("details")
        scan.status = "completed"
        scan.finished_at = datetime.now(timezone.utc)
        db.commit()
    except Exception as exc:
        db.rollback()
        known = isinstance(exc, (github_client.GithubError, AdvisoryError, VaultError))
        if getattr(exc, "bad_token", False) and token:
            token_access.mark_invalid(token, str(exc))
        logger.exception("Scan %s failed", scan_id)
        scan = db.get(DepsScan, scan_id)
        scan.status = "failed"
        scan.error = str(exc) if known else "The scan failed unexpectedly. Please try again."
        scan.finished_at = datetime.now(timezone.utc)
        db.commit()


def _collect_and_analyze(github, http, repo: DepsRepository, cooldown_days: int) -> tuple[dict, str]:
    github.get_repository(repo.full_name)  # still exists and is still readable
    sha = github.get_commit_sha(repo.full_name, repo.default_branch)
    tree, truncated = github.get_tree(repo.full_name, sha)

    paths = sorted((e["path"] for e in tree if is_requirements_path(e["path"])), key=lambda p: (p.count("/"), p))
    workflows = [
        e["path"] for e in tree
        if e["path"].startswith(".github/workflows/") and e["path"].endswith((".yml", ".yaml"))
    ]
    notes = []
    if truncated:
        notes.append("The repository is very large; GitHub returned only part of its file list.")
    if len(paths) > MAX_FILES:
        notes.append(f"Only {MAX_FILES} of {len(paths)} requirements files were checked.")

    files = {p: parse_requirements(github.get_file(repo.full_name, sha, p)) for p in paths[:MAX_FILES]}
    if not files:
        summary = {"files": [], "package_count": 0, "notes": notes + ["No requirements.txt file was found."]}
        return {"findings": [], "packages": [], "score": None, "summary": summary}, sha

    ci = [github.get_file(repo.full_name, sha, p) for p in workflows[:15]]
    result = analyze(http, files, cooldown_days=cooldown_days, ci_workflows=ci)
    result["summary"]["notes"] = notes + result["summary"]["notes"]
    # The scanned repository's own practices. A private repository's name is never sent out.
    if repo.is_private:
        result["details"]["repository_scorecard"] = {"status": "private", "data": None}
    else:
        status, card = depsdev.fetch_repo_scorecard(http, repo.full_name)
        result["details"]["repository_scorecard"] = {"status": status, "data": card}
    return result, sha
