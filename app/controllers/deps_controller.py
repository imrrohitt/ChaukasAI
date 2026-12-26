"""Chaukas Deps API: /api/v1/deps/*"""

from typing import Any, Callable

from fastapi import HTTPException
from pydantic import BaseModel, Field, SecretStr, ValidationError
from starlette.concurrency import run_in_threadpool

from app.controllers.base_controller import BaseController, before_action
from app.controllers.concerns.authenticatable import Authenticatable
from app.models.account_user import AccountUser
from app.models.user import User
from app.services.deps.deps_service import DepsError, DepsService
from app.services.deps.github_client import GithubError
from app.services.deps.token_vault import VaultError


class TokenRequest(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    token: SecretStr  # never appears in logs or reprs


class SourceRequest(BaseModel):
    url: str = Field(min_length=1, max_length=300)
    token_id: int | None = None


class TokenUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    token: SecretStr | None = None


class MappingRequest(BaseModel):
    token_id: int | None
    repositories: list[str] = Field(min_length=1, max_length=50)


class ScanRequest(BaseModel):
    repository_id: int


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
        except (DepsError, GithubError, VaultError) as exc:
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

    async def status(self):
        return await self._run("view", lambda s: s.status())

    async def tokens(self):
        return await self._run("view", lambda s: s.tokens())

    async def add_token(self):
        self._service("manage")  # refuse before reading a secret from the body
        body = await self._body(TokenRequest)
        return await self._run("manage", lambda s: s.add_token(body.name, body.token.get_secret_value()), status=201)

    async def update_token(self):
        self._service("manage")  # refuse before reading a secret from the body
        token_id = self.request.path_params["id"]
        body = await self._body(TokenUpdateRequest)
        secret = body.token.get_secret_value() if body.token else None
        return await self._run("manage", lambda s: s.update_token(token_id, body.name, secret))

    async def check_token(self):
        token_id = self.request.path_params["id"]
        return await self._run("manage", lambda s: s.check_token(token_id))

    async def token_repositories(self):
        token_id = self.request.path_params["id"]
        return await self._run("manage", lambda s: s.token_repositories(token_id))

    async def map_repositories(self):
        body = await self._body(MappingRequest)
        return await self._run("manage", lambda s: s.map_repositories(body.token_id, body.repositories))

    async def update_source(self):
        source_id = self.request.path_params["id"]
        body = await self._body(SourceRequest)
        return await self._run("manage", lambda s: s.update_source(source_id, body.url, body.token_id))

    async def delete_token(self):
        token_id = self.request.path_params["id"]
        return await self._run("manage", lambda s: s.delete_token(token_id))

    async def sources(self):
        return await self._run("view", lambda s: s.sources())

    async def add_source(self):
        body = await self._body(SourceRequest)
        return await self._run("manage", lambda s: s.add_source(body.url, body.token_id), status=201)

    async def sync_source(self):
        source_id = self.request.path_params["id"]
        return await self._run("scan", lambda s: s.sync_source(source_id), status=202)

    async def scan_source(self):
        source_id = self.request.path_params["id"]
        return await self._run("scan", lambda s: s.scan_source(source_id), status=202)

    async def delete_source(self):
        source_id = self.request.path_params["id"]
        return await self._run("manage", lambda s: s.delete_source(source_id))

    async def repositories(self):
        return await self._run("view", lambda s: s.repositories())

    async def repository_history(self):
        repository_id = self.request.path_params["id"]
        return await self._run("view", lambda s: s.repository_history(repository_id))

    async def settings(self):
        return await self._run("view", lambda s: s.settings())

    async def update_settings(self):
        body = await self._body(SettingsRequest)
        return await self._run("manage", lambda s: s.update_settings(body.cooldown_days))

    async def start_scan(self):
        body = await self._body(ScanRequest)
        return await self._run("scan", lambda s: s.start_scan(body.repository_id), status=202)

    async def scans(self):
        return await self._run("view", lambda s: s.scans())

    async def fixed_requirements(self):
        scan_id = self.request.path_params["id"]
        path = self.request.query_params.get("file", "")[:512]
        # Reads repository content with the company token, so it needs more than view access.
        return await self._run("scan", lambda s: s.fixed_requirements(scan_id, path))

    async def scan(self):
        scan_id = self.request.path_params["id"]
        return await self._run("view", lambda s: s.scan_report(scan_id))
