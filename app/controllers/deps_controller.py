"""Chaukas Deps API: /api/v1/deps/*"""

from typing import Any, Callable

from fastapi import HTTPException
from pydantic import BaseModel, Field, ValidationError
from starlette.concurrency import run_in_threadpool

from app.controllers.base_controller import BaseController, before_action
from app.controllers.concerns.authenticatable import Authenticatable
from app.models.account_user import AccountUser
from app.models.user import User
from app.services.deps.deps_service import DepsError, DepsService
from app.services.deps.github_client import GithubError


class ConnectRequest(BaseModel):
    username: str = Field(min_length=1, max_length=200)


class RepositoryRequest(BaseModel):
    url: str = Field(min_length=3, max_length=300)


class ScanRequest(BaseModel):
    full_name: str = Field(min_length=3, max_length=300)


class SettingsRequest(BaseModel):
    cooldown_days: int = Field(ge=0, le=90, strict=True)


class DepsController(BaseController, Authenticatable):

    @before_action
    def require_auth(self):
        self.authenticate_user()

    def _service(self, action: str) -> DepsService:
        """Check the user and membership are still active, then the permission (read from the DB)."""
        user_id = self._user_id()
        user = User.find_by(self.db, id=user_id)
        membership = AccountUser.find_by(self.db, user_id=user_id, status="active")
        if not user or user.status != "active" or not membership:
            raise HTTPException(status_code=403, detail="No active workspace membership")
        self.require_permission("deps", action, account_id=membership.account_id)
        return DepsService(self.db, membership.account_id, user_id)

    async def _run(self, permission: str, work: Callable[[DepsService], Any], status: int = 200):
        service = self._service(permission)
        try:
            # GitHub calls block, so keep them off the event loop.
            data = await run_in_threadpool(work, service)
        except (DepsError, GithubError) as exc:
            return self.render_error(str(exc), status=exc.status)
        return self.render_json(data, status=status)

    async def _body(self, schema: type[BaseModel]):
        try:
            return schema.model_validate(await self._get_body_json())
        except ValidationError as exc:
            error = exc.errors()[0]
            field = ".".join(str(p) for p in error["loc"]) or "body"
            raise HTTPException(status_code=422, detail=f"{field}: {error['msg']}") from None

    async def overview(self):
        return await self._run("view", lambda s: s.overview())

    async def connections(self):
        return await self._run("view", lambda s: s.connections())

    async def connect(self):
        body = await self._body(ConnectRequest)
        return await self._run("manage", lambda s: s.connect(body.username))

    async def disconnect(self):
        connection_id = self.request.path_params["id"]
        return await self._run("manage", lambda s: s.disconnect(connection_id))

    async def repositories(self):
        refresh = self.request.query_params.get("refresh") == "1"
        return await self._run("view", lambda s: s.repositories(refresh))

    async def add_repository(self):
        body = await self._body(RepositoryRequest)
        return await self._run("manage", lambda s: s.add_repository(body.url), status=201)

    async def remove_repository(self):
        repository_id = self.request.path_params["id"]
        return await self._run("manage", lambda s: s.remove_repository(repository_id))

    async def settings(self):
        return await self._run("view", lambda s: s.settings())

    async def update_settings(self):
        body = await self._body(SettingsRequest)
        return await self._run("manage", lambda s: s.update_settings(body.cooldown_days))

    async def start_scan(self):
        body = await self._body(ScanRequest)
        return await self._run("scan", lambda s: s.start_scan(body.full_name), status=202)

    async def scans(self):
        return await self._run("view", lambda s: s.scans())

    async def scan(self):
        scan_id = self.request.path_params["id"]
        return await self._run("view", lambda s: s.scan_report(scan_id))
