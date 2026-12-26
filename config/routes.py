"""
Central route definitions. Rails equivalent: config/routes.rb
Single file where all routes are registered. Uses resources() and namespace().
Add your controllers and routes here.
"""

import asyncio
from contextlib import contextmanager
from typing import Callable, Iterator

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from sqlalchemy.orm import Session

from app.helpers.response_helper import error_response
from config.database import get_db


def _wrap(
    controller_cls: type,
    action: str,
    handler: Callable,
    run_before: bool = True,
) -> Callable:
    """Run before_actions then call controller action. Return response."""

    async def _async_wrapper(
        request: Request,
        db: Session = Depends(get_db),
    ):
        request.state.path_params = getattr(request, "path_params", None) or {}
        ctrl = controller_cls(request=request, db=db)
        try:
            if run_before:
                controller_cls._run_before_actions(ctrl, action)
        except HTTPException as e:
            return error_response(str(e.detail), code=e.status_code)
        except Exception as e:
            return error_response(str(e), code=500)
        try:
            result = handler(ctrl)
            if asyncio.iscoroutine(result):
                result = await result
        except HTTPException as e:
            return error_response(str(e.detail), code=e.status_code)
        return result

    return _async_wrapper


def resources(
    app_or_router: "APIRouter | FastAPI",
    path: str,
    controller_cls: type,
    only: list[str] | None = None,
) -> None:
    """
    Register REST resource routes: index, show, create, update, destroy.
    GET path -> index, POST path -> create, GET path/{id} -> show, PUT path/{id} -> update, DELETE path/{id} -> destroy.
    """
    only = only or ["index", "show", "create", "update", "destroy"]
    if "index" in only:
        app_or_router.add_api_route(
            path,
            _wrap(controller_cls, "index", lambda c: c.index()),
            methods=["GET"],
        )
    if "create" in only:
        app_or_router.add_api_route(
            path,
            _wrap(controller_cls, "create", lambda c: c.create()),
            methods=["POST"],
        )
    if "show" in only:
        app_or_router.add_api_route(
            f"{path}/{{id:int}}",
            _wrap(controller_cls, "show", lambda c: c.show()),
            methods=["GET"],
        )
    if "update" in only:
        app_or_router.add_api_route(
            f"{path}/{{id:int}}",
            _wrap(controller_cls, "update", lambda c: c.update()),
            methods=["PUT"],
        )
    if "destroy" in only:
        app_or_router.add_api_route(
            f"{path}/{{id:int}}",
            _wrap(controller_cls, "destroy", lambda c: c.destroy()),
            methods=["DELETE"],
        )


@contextmanager
def namespace(app: "FastAPI", prefix: str) -> Iterator[APIRouter]:
    """Context manager: yield a router with prefix, then include it in app."""
    router = APIRouter(prefix=prefix)
    yield router
    app.include_router(router)


def draw_routes(app: "FastAPI") -> None:
    """Register all application routes (Rails: config/routes.rb)."""
    from app.controllers.account_members_controller import AccountMembersController
    from app.controllers.account_organization_settings_controller import AccountOrganizationSettingsController
    from app.controllers.auth_controller import AuthController
    from app.controllers.deps_controller import DepsController
    from app.controllers.profile_controller import ProfileController
    from app.controllers.reference_controller import ReferenceController

    with namespace(app, "/api/v1") as router:
        router.add_api_route("/auth/login", _wrap(AuthController, "login", lambda c: c.login()), methods=["POST"])
        router.add_api_route("/auth/refresh", _wrap(AuthController, "refresh", lambda c: c.refresh()), methods=["POST"])
        router.add_api_route("/profile", _wrap(ProfileController, "show", lambda c: c.show()), methods=["GET"])
        router.add_api_route("/account/members", _wrap(AccountMembersController, "index", lambda c: c.index()), methods=["GET"])
        router.add_api_route(
            "/account/organization_settings",
            _wrap(AccountOrganizationSettingsController, "show", lambda c: c.show()),
            methods=["GET"],
        )
        router.add_api_route(
            "/account/organization_settings",
            _wrap(AccountOrganizationSettingsController, "update", lambda c: c.update()),
            methods=["PATCH"],
        )
        router.add_api_route(
            "/reference/countries",
            _wrap(ReferenceController, "countries", lambda c: c.countries()),
            methods=["GET"],
        )

        for method, path, action in (
            ("GET", "/deps/overview", "overview"),
            ("GET", "/deps/status", "status"),
            ("GET", "/deps/tokens", "tokens"),
            ("POST", "/deps/tokens", "add_token"),
            ("DELETE", "/deps/tokens/{id:int}", "delete_token"),
            ("PATCH", "/deps/tokens/{id:int}", "update_token"),
            ("POST", "/deps/tokens/{id:int}/check", "check_token"),
            ("GET", "/deps/tokens/{id:int}/repositories", "token_repositories"),
            ("POST", "/deps/mapping", "map_repositories"),
            ("PATCH", "/deps/sources/{id:int}", "update_source"),
            ("GET", "/deps/sources", "sources"),
            ("POST", "/deps/sources", "add_source"),
            ("POST", "/deps/sources/{id:int}/sync", "sync_source"),
            ("POST", "/deps/sources/{id:int}/scan", "scan_source"),
            ("DELETE", "/deps/sources/{id:int}", "delete_source"),
            ("GET", "/deps/repositories", "repositories"),
            ("GET", "/deps/repositories/{id:int}", "repository_history"),
            ("GET", "/deps/settings", "settings"),
            ("PATCH", "/deps/settings", "update_settings"),
            ("GET", "/deps/scans", "scans"),
            ("POST", "/deps/scans", "start_scan"),
            ("GET", "/deps/scans/{id:int}", "scan"),
            ("GET", "/deps/scans/{id:int}/fixed-requirements", "fixed_requirements"),
        ):
            router.add_api_route(
                path, _wrap(DepsController, action, lambda c, a=action: getattr(c, a)()), methods=[method]
            )
