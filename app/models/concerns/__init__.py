"""Model concerns (mixins)."""

from app.models.concerns.sluggable import Sluggable
from app.models.concerns.soft_deletable import SoftDeletable
from app.models.concerns.timestampable import Timestampable

__all__ = ["Timestampable", "SoftDeletable", "Sluggable"]
