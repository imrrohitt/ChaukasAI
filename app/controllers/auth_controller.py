"""
AuthController: login and token refresh.
Routes: POST /api/v1/auth/login, POST /api/v1/auth/refresh
"""

from app.controllers.base_controller import BaseController
from app.helpers.logger import get_logger
from app.helpers.rate_limit import clear_rate_limit, client_ip, rate_limit
from app.schemas import LoginRequest, RefreshRequest
from app.services.auth_service import AuthService
from config.settings import get_settings

logger = get_logger(__name__)

# Per email and address: slows password guessing.
LOGIN_ATTEMPTS = 10
LOGIN_WINDOW_SECONDS = 900


class AuthController(BaseController):

    async def login(self):
        body = await self._get_body_json()
        logger.info(f"AuthController#login — {self.request.method} {self.request.url.path}")
        try:
            req = LoginRequest(**body)
        except Exception:
            # The validation error holds the submitted password: do not log or return it.
            logger.warning("AuthController#login — invalid request body")
            return self.render_error("Enter a valid email address and password", status=422)

        settings = get_settings()
        throttle = f"login:{req.email.lower()}:{client_ip(self.request)}"
        if settings.RATE_LIMIT_ENABLED:
            limit = rate_limit(throttle, LOGIN_ATTEMPTS, window_seconds=LOGIN_WINDOW_SECONDS)
            if not limit.allowed:
                minutes = limit.retry_after_seconds // 60 + 1
                return self.render_error(f"Too many sign-in attempts. Try again in {minutes} minutes.", status=429)

        result = AuthService(self.db).login(req.email, req.password)
        if not result["ok"]:
            logger.warning(f"AuthController#login — failed: {result['error']}")
            return self.render_error(result["error"], status=401)

        if settings.RATE_LIMIT_ENABLED:
            clear_rate_limit(throttle)
        logger.info("AuthController#login — responded 200")
        return self.render_json(result["data"])

    async def refresh(self):
        body = await self._get_body_json()
        logger.info(f"AuthController#refresh — {self.request.method} {self.request.url.path}")
        try:
            req = RefreshRequest(**body)
        except Exception:
            logger.warning("AuthController#refresh — invalid request body")
            return self.render_error("refresh_token is required", status=422)

        result = AuthService(self.db).refresh(req.refresh_token)
        if not result["ok"]:
            logger.warning(f"AuthController#refresh — failed: {result['error']}")
            return self.render_error(result["error"], status=401)

        logger.info("AuthController#refresh — responded 200")
        return self.render_json(result["data"])
