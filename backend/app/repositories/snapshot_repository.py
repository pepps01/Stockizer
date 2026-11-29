import json
import logging

from app.contracts.repositories import IMarketSnapshotRepository
from app.extensions import db
from app.models import MarketSnapshot
from app.models.base import utcnow

logger = logging.getLogger(__name__)


class SqlAlchemyMarketSnapshotRepository(IMarketSnapshotRepository):
    """Stores payloads as JSON text (NaN allowed, unlike a JSON column). A failed
    read or write is logged and ignored: the snapshot is only a cache."""

    def get(self, key: str):
        try:
            row = db.session.get(MarketSnapshot, key)
            return (row.computed_at, json.loads(row.payload)) if row else None
        except Exception:
            db.session.rollback()
            logger.warning("snapshot read failed for %s", key, exc_info=True)
            return None

    def put(self, key: str, payload: dict) -> None:
        try:
            db.session.merge(MarketSnapshot(key=key, payload=json.dumps(payload, default=str), computed_at=utcnow()))
            db.session.commit()
        except Exception:
            db.session.rollback()
            logger.warning("snapshot write failed for %s", key, exc_info=True)

    def clear(self) -> None:
        try:
            MarketSnapshot.query.delete()
            db.session.commit()
        except Exception:
            db.session.rollback()
            logger.warning("snapshot clear failed", exc_info=True)
