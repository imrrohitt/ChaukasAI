"""Tenant-scoped operations for Chaukas Deps. Every query filters by account_id."""

from __future__ import annotations

import time
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.models.account import Account
from app.models.deps import AuditLog, DepsFinding, DepsRepository, DepsScan, GithubConnection
from app.services.deps import dispatcher, github_client

DEFAULT_COOLDOWN_DAYS = 7
STALE_AFTER = timedelta(minutes=15)
MAX_CONNECTIONS = 10
LIST_CACHE_SECONDS = 120
# Public repository lists by login, to stay within GitHub's hourly limit.
_list_cache: dict[str, tuple[float, list[dict], bool]] = {}


def clear_list_cache() -> None:
    _list_cache.clear()


def _list_repositories(http, login: str, refresh: bool) -> tuple[list[dict], bool]:
    hit = _list_cache.get(login)
    if hit and not refresh and time.monotonic() - hit[0] < LIST_CACHE_SECONDS:
        return hit[1], hit[2]
    repos, truncated = github_client.GithubClient(http).list_repositories(login)
    _list_cache[login] = (time.monotonic(), repos, truncated)
    return repos, truncated


def _repo_item(data: dict, **extra: Any) -> dict:
    return {
        "full_name": data["full_name"],
        "description": data.get("description"),
        "language": data.get("language"),
        "html_url": data["html_url"],
        "fork": data.get("fork", False),
        "archived": data.get("archived", False),
        "pushed_at": data.get("pushed_at"),
        "added_id": None,
        "account": None,
        "latest_scan": None,
        **extra,
    }


class DepsError(Exception):
    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.status = status


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    return (value if value.tzinfo else value.replace(tzinfo=timezone.utc)).isoformat()


class DepsService:
    def __init__(self, db: Session, account_id: int, user_id: int) -> None:
        self.db = db
        self.account_id = account_id
        self.user_id = user_id

    def _audit(self, action: str, target: str) -> None:
        self.db.add(
            AuditLog(
                account_id=self.account_id, user_id=self.user_id, action=action, target=target[:255], created_at=_now()
            )
        )

    # -- GitHub accounts ---------------------------------------------------
    def _connection_rows(self) -> list[GithubConnection]:
        stmt = select(GithubConnection).where(GithubConnection.account_id == self.account_id)
        return list(self.db.execute(stmt.order_by(GithubConnection.id)).scalars())

    @staticmethod
    def _connection_dict(row: GithubConnection) -> dict:
        return {
            "id": row.id,
            "login": row.github_login,
            "account_type": row.account_type,
            "avatar_url": row.avatar_url,
            "connected_at": _iso(row.created_at),
        }

    def connections(self) -> list[dict]:
        return [self._connection_dict(r) for r in self._connection_rows()]

    def connect(self, value: str) -> dict:
        login = github_client.parse_account(value)
        with github_client.build_http_client() as http:
            data = github_client.GithubClient(http).get_account(login)
        rows = self._connection_rows()
        row = next((r for r in rows if r.github_id == data["id"]), None)
        if not row:
            if len(rows) >= MAX_CONNECTIONS:
                raise DepsError(f"A workspace can connect at most {MAX_CONNECTIONS} GitHub accounts", 409)
            row = GithubConnection(account_id=self.account_id, created_at=_now())
        row.connected_by_user_id = self.user_id
        row.github_login = data["login"]
        row.github_id = data["id"]
        row.account_type = data.get("type", "User")
        row.avatar_url = data.get("avatar_url")
        self.db.add(row)
        self._audit("github.connect", data["login"])
        self._commit("This GitHub account is already connected")
        _list_cache.pop(data["login"], None)
        return self._connection_dict(row)

    def disconnect(self, connection_id: int) -> None:
        row = GithubConnection.find_by(self.db, id=connection_id, account_id=self.account_id)
        if not row:
            raise DepsError("GitHub account not found", 404)
        self._audit("github.disconnect", row.github_login)
        self.db.delete(row)
        self.db.commit()

    def _commit(self, conflict: str) -> None:
        try:
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            raise DepsError(conflict, 409) from None

    # -- Repositories ------------------------------------------------------
    def _added_rows(self) -> list[DepsRepository]:
        stmt = select(DepsRepository).where(
            DepsRepository.account_id == self.account_id, DepsRepository.added_at.is_not(None)
        )
        return list(self.db.execute(stmt.order_by(DepsRepository.added_at.desc())).scalars())

    def _upsert_repository(self, data: dict) -> DepsRepository:
        repo = DepsRepository.find_by(self.db, account_id=self.account_id, full_name=data["full_name"])
        if not repo:
            repo = DepsRepository(account_id=self.account_id, full_name=data["full_name"], created_at=_now())
        repo.default_branch = data["default_branch"]
        repo.html_url = data["html_url"]
        repo.description = (data.get("description") or "")[:500] or None
        repo.language = data.get("language")
        self.db.add(repo)
        return repo

    def repositories(self, refresh: bool = False) -> dict:
        """Repositories of every connected account plus those added by link."""
        items: dict[str, dict] = {}
        errors: list[str] = []
        truncated: list[str] = []
        rows = self._connection_rows()
        with github_client.build_http_client() as http:
            for conn in rows:
                try:
                    repos, more = _list_repositories(http, conn.github_login, refresh)
                except github_client.GithubError as exc:
                    # One broken account must not hide the others.
                    errors.append(f"{conn.github_login}: {exc}")
                    continue
                if more:
                    truncated.append(conn.github_login)
                for data in repos:
                    items[data["full_name"]] = _repo_item(data, account=conn.github_login)
        for repo in self._added_rows():
            item = items.get(repo.full_name) or _repo_item(
                {
                    "full_name": repo.full_name,
                    "html_url": repo.html_url,
                    "description": repo.description,
                    "language": repo.language,
                }
            )
            items[repo.full_name] = {**item, "added_id": repo.id}
        latest = self._latest_scans_by_name()
        for name, item in items.items():
            item["latest_scan"] = latest.get(name)
        ordered = sorted(items.values(), key=lambda r: r["pushed_at"] or "", reverse=True)
        ordered.sort(key=lambda r: r["added_id"] is None)  # stable: added ones first
        return {"repositories": ordered, "errors": errors, "truncated": truncated}

    def add_repository(self, value: str) -> dict:
        full_name = github_client.parse_repository(value)
        with github_client.build_http_client() as http:
            data = github_client.GithubClient(http).get_repository(full_name)
        repo = self._upsert_repository(data)
        repo.added_at = repo.added_at or _now()
        self._audit("deps.repository.add", repo.full_name)
        self._commit("This repository was just added")
        return _repo_item(data, added_id=repo.id, latest_scan=self._latest_scans_by_name().get(repo.full_name))

    def remove_repository(self, repository_id: int) -> None:
        repo = DepsRepository.find_by(self.db, id=repository_id, account_id=self.account_id)
        if not repo or repo.added_at is None:
            raise DepsError("Repository not found", 404)
        repo.added_at = None
        self._audit("deps.repository.remove", repo.full_name)
        self.db.commit()

    # -- Settings ----------------------------------------------------------
    def settings(self) -> dict:
        account = self.db.get(Account, self.account_id)
        deps = (account.settings or {}).get("deps") or {}
        return {"cooldown_days": deps.get("cooldown_days", DEFAULT_COOLDOWN_DAYS)}

    def update_settings(self, cooldown_days: int) -> dict:
        account = self.db.get(Account, self.account_id)
        settings = dict(account.settings or {})
        settings["deps"] = {**(settings.get("deps") or {}), "cooldown_days": cooldown_days}
        account.settings = settings
        flag_modified(account, "settings")
        self._audit("deps.settings", f"cooldown_days={cooldown_days}")
        self.db.commit()
        return self.settings()

    # -- Scans -------------------------------------------------------------
    def _expire_stale(self) -> None:
        stmt = select(DepsScan).where(
            DepsScan.account_id == self.account_id, DepsScan.status.in_(("queued", "running"))
        )
        changed = False
        for scan in self.db.execute(stmt).scalars():
            created = scan.created_at if scan.created_at.tzinfo else scan.created_at.replace(tzinfo=timezone.utc)
            if _now() - created > STALE_AFTER:
                scan.status, scan.error, scan.finished_at = "failed", "The scan timed out. Run it again.", _now()
                changed = True
        if changed:
            self.db.commit()

    def start_scan(self, value: str) -> dict:
        full_name = github_client.parse_repository(value)
        with github_client.build_http_client() as http:
            data = github_client.GithubClient(http).get_repository(full_name)
        owners = {r.github_login.lower() for r in self._connection_rows()}
        known = DepsRepository.find_by(self.db, account_id=self.account_id, full_name=data["full_name"])
        if data["owner"]["login"].lower() not in owners and not (known and known.added_at):
            raise DepsError("Connect this repository's GitHub account, or add the repository first", 403)

        self._expire_stale()
        repo = self._upsert_repository(data)
        self.db.flush()

        scan = DepsScan(
            account_id=self.account_id,
            repository_id=repo.id,
            triggered_by_user_id=self.user_id,
            status="queued",
            cooldown_days=self.settings()["cooldown_days"],
            summary={},
            created_at=_now(),
        )
        self.db.add(scan)
        self._audit("deps.scan", repo.full_name)
        try:
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            raise DepsError("A scan is already running for this repository", 409) from None
        dispatcher.dispatch_scan(scan.id)
        return self._scan_dict(scan, repo)

    def _scan_dict(self, scan: DepsScan, repo: DepsRepository) -> dict[str, Any]:
        return {
            "id": scan.id,
            "repository": repo.full_name,
            "repository_url": repo.html_url,
            "status": scan.status,
            "error": scan.error,
            "commit_sha": scan.commit_sha,
            "score": scan.score,
            "summary": scan.summary or {},
            "cooldown_days": scan.cooldown_days,
            "created_at": _iso(scan.created_at),
            "finished_at": _iso(scan.finished_at),
        }

    def _scan_rows(self):
        return (
            select(DepsScan, DepsRepository)
            .join(DepsRepository, DepsRepository.id == DepsScan.repository_id)
            .where(DepsScan.account_id == self.account_id, DepsRepository.account_id == self.account_id)
        )

    def _latest_rows(self) -> list:
        newest = (
            select(func.max(DepsScan.id)).where(DepsScan.account_id == self.account_id).group_by(DepsScan.repository_id)
        )
        stmt = self._scan_rows().where(DepsScan.id.in_(newest)).order_by(DepsScan.id.desc())
        return self.db.execute(stmt).all()

    def _latest_scans_by_name(self) -> dict[str, dict]:
        self._expire_stale()
        return {repo.full_name: self._scan_dict(scan, repo) for scan, repo in self._latest_rows()}

    def scans(self, limit: int = 50) -> list[dict]:
        self._expire_stale()
        rows = self.db.execute(self._scan_rows().order_by(DepsScan.id.desc()).limit(limit)).all()
        return [self._scan_dict(scan, repo) for scan, repo in rows]

    def scan_report(self, scan_id: int) -> dict:
        self._expire_stale()
        row = self.db.execute(self._scan_rows().where(DepsScan.id == scan_id)).first()
        if not row:
            raise DepsError("Scan not found", 404)
        stmt = (
            select(DepsFinding)
            .where(DepsFinding.scan_id == scan_id, DepsFinding.account_id == self.account_id)
            .order_by(DepsFinding.priority.desc(), DepsFinding.id)
        )
        findings = []
        for finding in self.db.execute(stmt).scalars():
            data = finding.to_dict()
            data.pop("account_id")
            findings.append(data)
        return {**self._scan_dict(*row), "findings": findings}

    def overview(self) -> dict:
        latest = self._latest_scans_by_name().values()
        done = [s for s in latest if s["status"] == "completed" and s["score"] is not None]
        return {
            "connections": self.connections(),
            "repositories_scanned": len(latest),
            "average_score": round(sum(s["score"] for s in done) / len(done)) if done else None,
            "critical": sum(s["summary"].get("severity", {}).get("critical", 0) for s in done),
            "high": sum(s["summary"].get("severity", {}).get("high", 0) for s in done),
            "recent_scans": self.scans(limit=5),
        }
