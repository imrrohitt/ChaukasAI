"""Tenant-scoped operations for Chaukas Deps. Every query filters by account_id (the company)."""

from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.models.account import Account
from app.models.deps import AuditLog, DepsFinding, DepsPackage, DepsRepository, DepsScan, GithubSource, GithubToken
from app.models.user import User
from app.services.deps import dispatcher, github_client, remediation, sync_runner, token_access, token_vault

DEFAULT_COOLDOWN_DAYS = 7
QUEUE_TIMEOUT = timedelta(minutes=60)
RUN_TIMEOUT = timedelta(minutes=15)
MAX_TOKENS = 20
MAX_SOURCES = 50
MAX_SCAN_ALL = 50
MAX_HISTORY = 200
ACTIVE_SCAN = ("queued", "running")
ACTIVE_SYNC = ("queued", "syncing")
TOKEN_RE = re.compile(r"^[A-Za-z0-9_]{20,255}$")


class DepsError(Exception):
    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.status = status


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _iso(value: datetime | None) -> str | None:
    return _aware(value).isoformat() if value else None


def _expiry(value: str | None) -> datetime | None:
    """GitHub sends e.g. "2026-03-01 10:00:00 UTC" or "... +0530"."""
    for fmt in ("%Y-%m-%d %H:%M:%S UTC", "%Y-%m-%d %H:%M:%S %z"):
        try:
            return _aware(datetime.strptime(value or "", fmt))
        except ValueError:
            continue
    return None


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

    def _commit(self, conflict: str) -> None:
        try:
            self.db.commit()
        except IntegrityError:
            self.db.rollback()
            raise DepsError(conflict, 409) from None

    def _rows(self, model) -> list:
        stmt = select(model).where(model.account_id == self.account_id).order_by(model.id)
        return list(self.db.execute(stmt).scalars())

    def _own(self, model, row_id: int, missing: str):
        row = model.find_by(self.db, id=row_id, account_id=self.account_id)
        if not row:
            raise DepsError(missing, 404)
        return row

    # -- Tokens -------------------------------------------------------------
    @staticmethod
    def _token_dict(row: GithubToken, source_count: int, repo_count: int = 0) -> dict:
        # The token itself is never part of a response, only its last four characters.
        return {
            "id": row.id,
            "name": row.name,
            "hint": row.token_hint,
            "login": row.github_login,
            "avatar_url": row.avatar_url,
            "scopes": row.scopes,
            "status": row.status,
            "last_error": row.last_error,
            "expires_at": _iso(row.expires_at),
            "rate_limit": row.rate_limit,
            "rate_remaining": row.rate_remaining,
            "last_used_at": _iso(row.last_used_at),
            "created_at": _iso(row.created_at),
            "source_count": source_count,
            "repository_count": repo_count,
        }

    def tokens(self) -> list[dict]:
        used = [s.token_id for s in self._rows(GithubSource)]
        mapped = [r.token_id for r in self._connected_repos()]
        return [self._token_dict(t, used.count(t.id), mapped.count(t.id)) for t in self._rows(GithubToken)]

    def _check_name(self, name: str, own_id: int | None = None) -> str:
        name = name.strip()
        if not name:
            raise DepsError("Give the token a name", 422)
        if any(r.name.lower() == name.lower() and r.id != own_id for r in self._rows(GithubToken)):
            raise DepsError("A token with this name already exists", 409)
        return name

    @staticmethod
    def _verify(row: GithubToken, value: str) -> None:
        """Ask GitHub who the token belongs to and remember what it says about the token."""
        with github_client.build_http_client() as http:
            github = github_client.GithubClient(http, value)
            owner = github.get_token_owner()
        row.github_login = owner["login"]
        row.avatar_url = owner["avatar_url"]
        row.scopes = (owner["scopes"] or "")[:500] or None
        row.status, row.last_error = "active", None
        row.expires_at = _expiry(owner["expires"])
        row.rate_limit, row.rate_remaining = github.rate_limit, github.rate_remaining
        row.last_used_at = _now()

    @staticmethod
    def _store(row: GithubToken, value: str) -> None:
        value = value.strip()
        if not TOKEN_RE.match(value):
            raise DepsError("That does not look like a GitHub token (ghp_… or github_pat_…)", 422)
        DepsService._verify(row, value)
        row.token_encrypted = token_vault.encrypt(value)
        row.token_hint = value[-4:]

    def add_token(self, name: str, value: str) -> dict:
        name = self._check_name(name)
        if len(self._rows(GithubToken)) >= MAX_TOKENS:
            raise DepsError(f"A company can store at most {MAX_TOKENS} tokens", 409)
        row = GithubToken(account_id=self.account_id, created_by_user_id=self.user_id, name=name, created_at=_now())
        self._store(row, value)
        self.db.add(row)
        self._audit("github.token.add", f"{name} (@{row.github_login})")
        self._commit("A token with this name already exists")
        return self._token_dict(row, 0)

    def update_token(self, token_id: int, name: str | None, value: str | None) -> dict:
        """Rename and/or replace the secret. Sources and mappings keep pointing at this entry."""
        row = self._own(GithubToken, token_id, "Token not found")
        if name is not None:
            row.name = self._check_name(name, row.id)
        if value:
            self._store(row, value)
        self._audit("github.token.update", f"{row.name}{' (secret replaced)' if value else ''}")
        self._commit("A token with this name already exists")
        return next(t for t in self.tokens() if t["id"] == row.id)

    def check_token(self, token_id: int) -> dict:
        row = self._own(GithubToken, token_id, "Token not found")
        try:
            self._verify(row, token_vault.decrypt(row.token_encrypted))
        except github_client.GithubError as exc:
            if not exc.bad_token:
                raise
            row.status, row.last_error = "invalid", str(exc)[:500]
        self.db.commit()
        return next(t for t in self.tokens() if t["id"] == row.id)

    def delete_token(self, token_id: int) -> None:
        row = self._own(GithubToken, token_id, "Token not found")
        if GithubSource.find_by(self.db, account_id=self.account_id, token_id=row.id):
            raise DepsError("Delete or change the GitHub entries that use this token first", 409)
        if any(r.token_id == row.id for r in self._connected_repos()):
            raise DepsError("Some repositories are mapped to this token. Change their token first", 409)
        self._audit("github.token.delete", row.name)
        self.db.delete(row)
        self.db.commit()

    # -- Sources ------------------------------------------------------------
    def _expire_stale(self) -> None:
        changed = False
        stmt = select(DepsScan).where(DepsScan.account_id == self.account_id, DepsScan.status.in_(ACTIVE_SCAN))
        for scan in self.db.execute(stmt).scalars():
            since, limit = (scan.started_at, RUN_TIMEOUT) if scan.status == "running" else (scan.created_at, QUEUE_TIMEOUT)
            if _now() - _aware(since or scan.created_at) > limit:
                scan.status, scan.error, scan.finished_at = "failed", "The scan timed out. Run it again.", _now()
                changed = True
        stmt = select(GithubSource).where(
            GithubSource.account_id == self.account_id, GithubSource.sync_status.in_(ACTIVE_SYNC)
        )
        for source in self.db.execute(stmt).scalars():
            if _now() - _aware(source.sync_requested_at) > RUN_TIMEOUT:
                source.sync_status, source.sync_error = "failed", "The sync timed out. Run it again."
                changed = True
        if changed:
            self.db.commit()

    def sources(self) -> list[dict]:
        self._expire_stale()
        tokens = {t.id: t for t in self._rows(GithubToken)}
        latest = self._latest_scans()
        repos: dict[int, list[DepsRepository]] = {}
        for repo in self._connected_repos():
            repos.setdefault(repo.source_id, []).append(repo)

        result = []
        for source in self._rows(GithubSource):
            scans = [latest[r.id] for r in repos.get(source.id, []) if r.id in latest]
            done = [s for s in scans if s["status"] == "completed"]
            token = tokens.get(source.token_id)
            result.append(
                {
                    "id": source.id,
                    "kind": source.kind,
                    "target": source.target,
                    "url": f"https://github.com/{source.target}",
                    "account_type": source.account_type,
                    "avatar_url": source.avatar_url,
                    "token": {"id": token.id, "name": token.name, "hint": token.token_hint, "status": token.status}
                    if token
                    else None,
                    "sync_status": source.sync_status,
                    "sync_error": source.sync_error,
                    "synced_at": _iso(source.synced_at),
                    "truncated": source.truncated,
                    # While syncing, the job's running count; afterwards the repositories linked here.
                    "repo_count": source.repo_count,
                    "scanned_count": len(done),
                    "active_scans": sum(s["status"] in ACTIVE_SCAN for s in scans),
                    "vulnerabilities": sum(s["summary"].get("layers", {}).get("vulnerability", 0) for s in done),
                }
            )
        return result

    def _queue_sync(self, source: GithubSource) -> None:
        source.sync_status, source.sync_error, source.sync_requested_at = "queued", None, _now()

    def add_source(self, url: str, token_id: int | None) -> dict:
        kind, target = github_client.parse_target(url)
        token = self._own(GithubToken, token_id, "Token not found") if token_id is not None else None
        secret = token_vault.decrypt(token.token_encrypted) if token else None
        with github_client.build_http_client() as http:
            github = github_client.GithubClient(http, secret)
            # Fail on a wrong link or a token without access now, not later inside the job.
            if kind == "repository":
                target = github.get_repository(target)["full_name"]
            else:
                target = github.get_account(target)["login"]

        rows = self._rows(GithubSource)
        row = next((r for r in rows if r.kind == kind and r.target.lower() == target.lower()), None)
        if not row:
            if len(rows) >= MAX_SOURCES:
                raise DepsError(f"A company can connect at most {MAX_SOURCES} sources", 409)
            row = GithubSource(
                account_id=self.account_id, kind=kind, target=target, repo_count=0, truncated=False, created_at=_now()
            )
        elif row.sync_status == "syncing":
            raise DepsError("This source is syncing right now. Try again in a moment.", 409)
        row.token_id = token.id if token else None
        row.created_by_user_id = self.user_id
        self._queue_sync(row)
        self.db.add(row)
        self._audit("github.source.add", f"{target} via {token.name if token else 'public access'}")
        self._commit("This source is already connected")
        dispatcher.dispatch_sync(row.id)
        return self._source(row.id)

    def update_source(self, source_id: int, url: str, token_id: int | None) -> dict:
        """Point an entry at another link and/or token, then fetch again."""
        row = self._own(GithubSource, source_id, "Source not found")
        self._expire_stale()
        if row.sync_status == "syncing":
            raise DepsError("This source is syncing right now. Try again in a moment.", 409)
        kind, target = github_client.parse_target(url)
        token = self._own(GithubToken, token_id, "Token not found") if token_id is not None else None
        with github_client.build_http_client() as http:
            github = github_client.GithubClient(http, token_vault.decrypt(token.token_encrypted) if token else None)
            if kind == "repository":
                target = github.get_repository(target)["full_name"]
            else:
                target = github.get_account(target)["login"]
        if any(
            s.id != row.id and s.kind == kind and s.target.lower() == target.lower() for s in self._rows(GithubSource)
        ):
            raise DepsError("Another entry already connects this link", 409)
        if (kind, target.lower()) != (row.kind, row.target.lower()):
            self._unlink(row)
            row.repo_count, row.synced_at, row.account_type, row.avatar_url = 0, None, None, None
        row.kind, row.target, row.token_id = kind, target, token.id if token else None
        self._queue_sync(row)
        self._audit("github.source.update", f"{target} via {token.name if token else 'public access'}")
        self._commit("Another entry already connects this link")
        dispatcher.dispatch_sync(row.id)
        return self._source(row.id)

    def _unlink(self, source: GithubSource) -> set[str]:
        """Take the source's repositories off the list (history stays). Returns their owners."""
        linked = DepsRepository.where(self.db, account_id=self.account_id, source_id=source.id)
        for repo in linked:
            repo.source_id, repo.token_id = None, None
        return {r.full_name.split("/")[0].lower() for r in linked}

    def _source(self, source_id: int) -> dict:
        self.db.expire_all()  # a fast job may already have updated the row
        return next(s for s in self.sources() if s["id"] == source_id)

    def sync_source(self, source_id: int) -> dict:
        self._expire_stale()
        row = self._own(GithubSource, source_id, "Source not found")
        if row.sync_status in ACTIVE_SYNC:
            raise DepsError("This source is already syncing", 409)
        self._queue_sync(row)
        self._audit("github.source.sync", row.target)
        self.db.commit()
        dispatcher.dispatch_sync(row.id)
        return self._source(row.id)

    def delete_source(self, source_id: int) -> None:
        row = self._own(GithubSource, source_id, "Source not found")
        owners = self._unlink(row)
        self._audit("github.source.delete", row.target)
        self.db.delete(row)
        # Another source may also cover some of these repositories: let it pick them up again.
        others = [
            s for s in self._rows(GithubSource)
            if s.id != source_id and s.target.split("/")[0].lower() in owners and s.sync_status not in ACTIVE_SYNC
        ]
        for other in others:
            self._queue_sync(other)
        self.db.commit()
        for other in others:
            dispatcher.dispatch_sync(other.id)

    # -- Repositories -------------------------------------------------------
    def _connected_repos(self) -> list[DepsRepository]:
        stmt = select(DepsRepository).where(
            DepsRepository.account_id == self.account_id, DepsRepository.source_id.is_not(None)
        )
        return list(self.db.execute(stmt.order_by(DepsRepository.pushed_at.desc(), DepsRepository.id)).scalars())

    def _scan_counts(self) -> dict[int, int]:
        stmt = (
            select(DepsScan.repository_id, func.count())
            .where(DepsScan.account_id == self.account_id)
            .group_by(DepsScan.repository_id)
        )
        return dict(self.db.execute(stmt).all())

    def repositories(self) -> list[dict]:
        self._expire_stale()
        tokens = {t.id: t for t in self._rows(GithubToken)}
        sources = {s.id: s for s in self._rows(GithubSource)}
        latest = self._latest_scans()
        counts = self._scan_counts()
        items = []
        for repo in self._connected_repos():
            source = sources.get(repo.source_id)
            if not source:
                continue
            token = tokens.get(repo.token_id or source.token_id)
            items.append(
                {
                    "id": repo.id,
                    "full_name": repo.full_name,
                    "description": repo.description,
                    "language": repo.language,
                    "html_url": repo.html_url,
                    "private": repo.is_private,
                    "fork": repo.is_fork,
                    "archived": repo.is_archived,
                    "pushed_at": _iso(repo.pushed_at),
                    "synced_at": _iso(repo.synced_at),
                    "source_id": source.id,
                    "source": source.target,
                    "token_name": token.name if token else None,
                    "token_id": token.id if token else None,
                    "mapped": repo.token_id is not None,
                    "latest_scan": latest.get(repo.id),
                    "scan_count": counts.get(repo.id, 0),
                }
            )
        return items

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

    # -- Scans ---------------------------------------------------------------
    def _new_scan(self, repo: DepsRepository, cooldown_days: int) -> DepsScan:
        return DepsScan(
            account_id=self.account_id,
            repository_id=repo.id,
            triggered_by_user_id=self.user_id,
            status="queued",
            cooldown_days=cooldown_days,
            summary={},
            created_at=_now(),
        )

    def start_scan(self, repository_id: int) -> dict:
        self._expire_stale()
        repo = self._own(DepsRepository, repository_id, "Repository not found")
        if repo.source_id is None:
            raise DepsError("This repository is no longer connected. Connect its source again.", 409)
        scan = self._new_scan(repo, self.settings()["cooldown_days"])
        self.db.add(scan)
        self._audit("deps.scan", repo.full_name)
        self._commit("A scan is already running for this repository")
        dispatcher.dispatch_scans([scan.id])
        self.db.expire_all()
        return self._scan_dict(scan, repo)

    def scan_source(self, source_id: int) -> dict:
        """Queue a scan for every repository of a source that is not already being scanned."""
        self._expire_stale()
        source = self._own(GithubSource, source_id, "Source not found")
        busy = {
            row for row in self.db.execute(
                select(DepsScan.repository_id).where(
                    DepsScan.account_id == self.account_id, DepsScan.status.in_(ACTIVE_SCAN)
                )
            ).scalars()
        }
        waiting = [r for r in self._connected_repos() if r.source_id == source.id and r.id not in busy]
        cooldown = self.settings()["cooldown_days"]
        scans = [self._new_scan(repo, cooldown) for repo in waiting[:MAX_SCAN_ALL]]
        if not scans:
            raise DepsError("There is no repository waiting to be scanned here", 409)
        self.db.add_all(scans)
        self._audit("deps.scan_all", f"{source.target}: {len(scans)} repositories")
        self._commit("A scan just started for one of these repositories. Try again.")
        dispatcher.dispatch_scans([s.id for s in scans])
        return {"queued": len(scans), "left_out": len(waiting) - len(scans)}

    def _scan_dict(self, scan: DepsScan, repo: DepsRepository) -> dict[str, Any]:
        return {
            "id": scan.id,
            "repository": repo.full_name,
            "repository_id": repo.id,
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

    def _latest_scans(self) -> dict[int, dict]:
        return {repo.id: self._scan_dict(scan, repo) for scan, repo in self._latest_rows()}

    def scans(self, limit: int = 50) -> list[dict]:
        self._expire_stale()
        rows = self.db.execute(self._scan_rows().order_by(DepsScan.id.desc()).limit(limit)).all()
        return [self._scan_dict(scan, repo) for scan, repo in rows]

    # -- Mapping -------------------------------------------------------------
    def token_repositories(self, token_id: int) -> dict:
        """What GitHub says this token can reach, marked with what is already connected."""
        token = self._own(GithubToken, token_id, "Token not found")
        secret = token_vault.decrypt(token.token_encrypted)
        found: list[dict] = []
        truncated = False
        with github_client.build_http_client() as http:
            for repos, _truncated in github_client.GithubClient(http, secret).iter_accessible():
                found.extend(repos)
        connected = {r.full_name.lower(): r for r in self._connected_repos()}
        sources = {s.id: s for s in self._rows(GithubSource)}
        items = []
        for data in found:
            repo = connected.get(data["full_name"].lower())
            effective = (repo.token_id or sources[repo.source_id].token_id) if repo else None
            items.append(
                {
                    "full_name": data["full_name"],
                    "private": bool(data.get("private")),
                    "language": data.get("language"),
                    "connected": repo is not None,
                    "uses_this_token": effective == token.id,
                }
            )
        return {"repositories": items, "truncated": truncated}

    def map_repositories(self, token_id: int | None, full_names: list[str]) -> dict:
        """Read these repositories with `token_id` from now on (None: back to the source's token).

        A repository that was not connected yet is added as its own GitHub entry.
        """
        token = self._own(GithubToken, token_id, "Token not found") if token_id is not None else None
        names = list(dict.fromkeys(github_client.parse_repository(n) for n in full_names))
        connected = {r.full_name.lower(): r for r in self._connected_repos()}
        if token is None:
            for name in names:
                if name.lower() in connected:
                    connected[name.lower()].token_id = None
            self._audit("deps.repository.unmap", ", ".join(names))
            self.db.commit()
            return {"mapped": len(names), "failed": []}

        secret = token_vault.decrypt(token.token_encrypted)
        sources = self._rows(GithubSource)
        mapped, failed = 0, []
        with github_client.build_http_client() as http:
            github = github_client.GithubClient(http, secret)
            for name in names:
                try:
                    data = github.get_repository(name)  # proves the token can read it
                except github_client.GithubError as exc:
                    if exc.bad_token:
                        raise
                    failed.append(f"{name}: {exc}")
                    continue
                repo = connected.get(data["full_name"].lower())
                if repo is None:
                    source = next(
                        (s for s in sources if s.kind == "repository" and s.target.lower() == name.lower()), None
                    )
                    if source is None:
                        if len(sources) >= MAX_SOURCES:
                            failed.append(f"{name}: the limit of {MAX_SOURCES} GitHub entries is reached")
                            continue
                        source = GithubSource(
                            account_id=self.account_id, created_by_user_id=self.user_id, kind="repository",
                            target=data["full_name"], token_id=token.id, sync_status="completed", repo_count=1,
                            truncated=False, sync_requested_at=_now(), synced_at=_now(), created_at=_now(),
                            avatar_url=(data.get("owner") or {}).get("avatar_url"),
                        )
                        self.db.add(source)
                        self.db.flush()
                        sources.append(source)
                    repo = self.db.get(DepsRepository, sync_runner.save_repository(self.db, source, data))
                    repo.source_id = source.id
                repo.token_id = token.id
                mapped += 1
        self._audit("deps.repository.map", f"{token.name}: {', '.join(names)}")
        self._commit("These repositories were just changed. Try again.")
        return {"mapped": mapped, "failed": failed}

    # -- History -------------------------------------------------------------
    def _history(self, repository_id: int) -> tuple[list[dict], dict[int, dict]]:
        """Every run of one repository, oldest first, each compared with the last run that produced a score.

        Returns the runs and, per scored scan id, its findings keyed by what makes them "the same issue".
        """
        stmt = select(DepsScan).where(DepsScan.account_id == self.account_id, DepsScan.repository_id == repository_id)
        scans = list(self.db.execute(stmt.order_by(DepsScan.id)).scalars())
        total = len(scans)
        first_number = max(0, total - MAX_HISTORY) + 1
        scans = scans[-MAX_HISTORY:]

        scored = [s.id for s in scans if s.status == "completed" and s.score is not None]
        issues: dict[int, dict] = {scan_id: {} for scan_id in scored}
        columns = (
            DepsFinding.scan_id, DepsFinding.layer, DepsFinding.package, DepsFinding.version,
            DepsFinding.vuln_id, DepsFinding.file_path, DepsFinding.severity, DepsFinding.title,
        )
        if scored:
            query = select(*columns).where(DepsFinding.account_id == self.account_id, DepsFinding.scan_id.in_(scored))
            for row in self.db.execute(query):
                issues[row.scan_id][(row.layer, row.package, row.vuln_id, row.file_path)] = row

        user_ids = {s.triggered_by_user_id for s in scans if s.triggered_by_user_id}
        names = dict(self.db.execute(select(User.id, User.name).where(User.id.in_(user_ids))).all()) if user_ids else {}

        runs: list[dict] = []
        previous: dict | None = None
        repo = self.db.get(DepsRepository, repository_id)
        for number, scan in enumerate(scans, start=first_number):
            run = self._scan_dict(scan, repo)
            run.update(
                number=number,
                triggered_by=names.get(scan.triggered_by_user_id),
                duration_seconds=round((_aware(scan.finished_at) - _aware(scan.started_at)).total_seconds(), 1)
                if scan.finished_at and scan.started_at else None,
                previous=None,
                score_change=None,
                new_count=None,
                fixed_count=None,
            )
            if scan.id in issues:
                if previous:
                    before, now = issues[previous["id"]], issues[scan.id]
                    run.update(
                        previous={k: previous[k] for k in ("id", "number", "score")},
                        score_change=scan.score - previous["score"],
                        new_count=len(now.keys() - before.keys()),
                        fixed_count=len(before.keys() - now.keys()),
                    )
                previous = run
            runs.append(run)
        return runs, issues

    def repository_history(self, repository_id: int) -> dict:
        self._expire_stale()
        repo = self._own(DepsRepository, repository_id, "Repository not found")
        source = self.db.get(GithubSource, repo.source_id) if repo.source_id else None
        token_id = repo.token_id or (source.token_id if source else None)
        token = self.db.get(GithubToken, token_id) if token_id else None
        runs, _ = self._history(repo.id)
        return {
            "repository": {
                "id": repo.id,
                "full_name": repo.full_name,
                "html_url": repo.html_url,
                "description": repo.description,
                "language": repo.language,
                "private": repo.is_private,
                "connected": source is not None,
                "source": source.target if source else None,
                "token_name": token.name if token else None,
            },
            "total_runs": self._scan_counts().get(repo.id, 0),
            "runs": runs[::-1],  # newest first
        }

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
        scan, repo = row
        runs, issues = self._history(repo.id)
        run = next((r for r in runs if r["id"] == scan.id), None)
        previous = run and run["previous"]
        before = issues[previous["id"]] if previous else None

        findings = []
        for finding in self.db.execute(stmt).scalars():
            data = finding.to_dict()
            data.pop("account_id")
            key = (finding.layer, finding.package, finding.vuln_id, finding.file_path)
            data["is_new"] = before is not None and key not in before
            findings.append(data)
        fixed = [
            {"package": f.package, "version": f.version, "vuln_id": f.vuln_id, "severity": f.severity, "title": f.title}
            for key, f in (before or {}).items() if key not in issues[scan.id]
        ]
        fixed.sort(key=lambda f: (f["package"] or "", f["vuln_id"] or ""))
        packages = self.db.execute(
            select(DepsPackage)
            .where(DepsPackage.scan_id == scan_id, DepsPackage.account_id == self.account_id)
            .order_by(DepsPackage.relation, DepsPackage.name, DepsPackage.id)
        ).scalars()
        details = scan.details or {}
        return {
            **self._scan_dict(scan, repo),
            "packages": [
                {
                    "id": p.id, "name": p.name, "specifier": p.specifier, "version": p.resolved_version,
                    "file_path": p.file_path, "line": p.line or None, "pinned": p.pinned, "hashed": p.hashed,
                    "relation": p.relation, **(p.meta or {}),
                }
                for p in packages
            ],
            # False for runs made before the dependency tree was recorded.
            "detailed": scan.details is not None,
            "edges": details.get("edges", []),
            "scorecards": details.get("scorecards", {}),
            "repository_scorecard": details.get("repository_scorecard"),
            "remediation": details.get("remediation", []),
            "findings": findings,
            "fixed": fixed,
            "previous": previous,
            "run_number": run["number"] if run else None,
        }

    def fixed_requirements(self, scan_id: int, path: str) -> dict:
        """Read one requirements file again at the scanned commit and apply the recommended versions.

        The file is rewritten in memory and returned; it is not stored.
        """
        row = self.db.execute(self._scan_rows().where(DepsScan.id == scan_id)).first()
        if not row:
            raise DepsError("Scan not found", 404)
        scan, repo = row
        if scan.status != "completed" or not scan.details or path not in (scan.summary or {}).get("files", []):
            raise DepsError("No fix is available for that file. Scan the repository again.", 404)
        source = self.db.get(GithubSource, repo.source_id) if repo.source_id else None
        if not source or source.account_id != self.account_id:
            raise DepsError("This repository is no longer connected", 409)
        token = token_access.token_for_repository(self.db, repo, source)
        with github_client.build_http_client() as http:
            github = github_client.GithubClient(http, token_access.secret(token))
            content = github.get_file(repo.full_name, scan.commit_sha, path)
        items = [i for i in scan.details.get("remediation", []) if i["file_path"] == path]
        fixed, changes, skipped = remediation.apply(content, items)
        warnings = []
        if changes and "--hash" in content:
            warnings.append("This file uses hashes. Regenerate them before installing (pip-compile --generate-hashes).")
        self._audit("deps.requirements.fix", f"{repo.full_name}:{path}")
        self.db.commit()
        return {
            "path": path, "commit_sha": scan.commit_sha, "original": content, "content": fixed,
            "changes": changes, "skipped": skipped, "warnings": warnings,
        }

    def status(self) -> dict:
        """Is the background worker listening? (Without one, jobs run inside the web process.)"""
        return {"worker": dispatcher.worker_ready()}

    def overview(self) -> dict:
        self._expire_stale()
        # Disconnected repositories keep their reports but drop out of the totals.
        connected = {r.id for r in self._connected_repos()}
        latest = [scan for repo_id, scan in self._latest_scans().items() if repo_id in connected]
        done = [s for s in latest if s["status"] == "completed" and s["score"] is not None]
        return {
            "sources": len(self._rows(GithubSource)),
            "tokens": len(self._rows(GithubToken)),
            "repositories": len(connected),
            "repositories_scanned": len(latest),
            "average_score": round(sum(s["score"] for s in done) / len(done)) if done else None,
            "critical": sum(s["summary"].get("severity", {}).get("critical", 0) for s in done),
            "high": sum(s["summary"].get("severity", {}).get("high", 0) for s in done),
            "recent_scans": self.scans(limit=5),
        }
