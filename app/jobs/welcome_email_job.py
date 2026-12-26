"""Example async job: welcome email (replace the body with a real mailer)."""

from app.helpers.logger import get_logger
from config.celery import celery_app
from config.database import SessionLocal

logger = get_logger(__name__)


@celery_app.task(bind=True, max_retries=3, default_retry_delay=60, name="niyam0.send_welcome_email")
def send_welcome_email(self, user_id: int) -> dict:
    from app.models.user import User

    db = SessionLocal()
    try:
        user = db.get(User, user_id)
        if not user:
            return {"sent": False, "reason": "user not found"}
        logger.info("Sending welcome email to %s", user.email)  # TODO: integrate mailer
        return {"sent": True, "user_id": user_id}
    except Exception as exc:
        raise self.retry(exc=exc) from exc
    finally:
        db.close()
