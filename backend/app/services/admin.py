"""Admin area: who uses Stockiser, what the Adviser is doing, which listings are
offered, and the switches to manage them. Every change is written to the
admin_actions audit trail."""

from datetime import date, datetime, time, timedelta

from app.contracts.repositories import ICatalogRepository, IAdminRepository, IUnitOfWork, IUserRepository
from app.contracts.services import IAdminService, IMarketBoard, IPushService
from app.domain.errors import ConflictError, NotFoundError, ValidationError
from app.models import AdminAction
from app.models.base import iso, utcnow
from app.models.pipeline import SESSION_STATUSES
from app.models.user import PLANS


class AdminService(IAdminService):
    MAX_PAGE_SIZE = 100
    USER_FLAGS = ("is_admin", "is_active", "is_verified")
    PLAN_FIELDS = ("plan", "plan_expires_at")

    def __init__(
        self,
        admin: IAdminRepository,
        users: IUserRepository,
        catalog: ICatalogRepository,
        push: IPushService,
        uow: IUnitOfWork,
        *,
        board: IMarketBoard | None = None,
        market_data_mode: str,
        email_enabled: bool,
        adviser_worker: bool,
    ):
        self._admin = admin
        self._users = users
        self._catalog = catalog
        self._push = push
        self._uow = uow
        self._board = board
        self._system = {"market_data_mode": market_data_mode, "email_enabled": email_enabled, "adviser_worker": adviser_worker}

    # ---- overview ------------------------------------------------------------------------

    def overview(self) -> dict:
        now = utcnow()
        users, _ = self._admin.list_users(None, 0, 5)
        return {
            "users": self._admin.user_stats(now - timedelta(days=7)),
            "pipeline": self._admin.pipeline_stats(now - timedelta(hours=24)),
            "system": {**self._system, "push_enabled": self._push.enabled},
            "recent_users": [u.to_dict() for u in users],
            "recent_signals": [{**s.to_dict(), "user_email": email} for s, email in self._admin.recent_signals(8)],
            "recent_actions": [a.to_dict() for a in self._admin.recent_actions(8)],
        }

    # ---- users ---------------------------------------------------------------------------

    def list_users(self, *, query: str | None, page: int, page_size: int) -> dict:
        page_size = max(1, min(page_size, self.MAX_PAGE_SIZE))
        page = max(1, page)
        users, total = self._admin.list_users(query, (page - 1) * page_size, page_size)
        activity = self._admin.user_activity([u.id for u in users])
        return {
            "users": [{**u.to_dict(), "activity": activity[u.id], "access": self._access_summary(u)} for u in users],
            "total": total,
            "page": page,
            "page_size": page_size,
        }

    @staticmethod
    def _access_summary(user) -> dict:
        return {"signup_ip": user.signup_ip, "last_ip": user.last_ip, "last_seen_at": iso(user.last_seen_at)}

    def user_access(self, user_id: str, limit: int = 20) -> list[dict]:
        if self._users.get_by_id(user_id) is None:
            raise NotFoundError("User not found")
        return [entry.to_dict() for entry in self._users.recent_access(user_id, max(1, min(limit, 50)))]

    def update_user(self, admin_id: str, user_id: str, changes: dict) -> dict:
        user = self._users.get_by_id(user_id)
        if user is None:
            raise NotFoundError("User not found")
        unknown = set(changes) - set(self.USER_FLAGS) - set(self.PLAN_FIELDS)
        if unknown:
            raise ValidationError(f"Only {', '.join((*self.USER_FLAGS, *self.PLAN_FIELDS))} can be changed")
        if any(not isinstance(changes[f], bool) for f in self.USER_FLAGS if f in changes):
            raise ValidationError("Values must be true or false")
        changes = self._plan_changes(changes)
        if user_id == admin_id and (changes.get("is_admin") is False or changes.get("is_active") is False):
            raise ValidationError("You can't remove your own admin access or disable your own account")
        losing_admin = user.is_admin and user.is_active and (changes.get("is_admin") is False or changes.get("is_active") is False)
        if losing_admin and self._admin.count_admins() <= 1:
            raise ConflictError("Stockiser needs at least one active admin")

        before = {field: self._audit_value(getattr(user, field)) for field in changes}
        self._users.update(user_id, **changes)
        stopped = 0
        if changes.get("is_active") is False:
            stopped = self._admin.stop_sessions_for_user(user_id, utcnow())
        self._audit(admin_id, "user.update", "user", user_id, {"email": user.email, "before": before, "after": {k: self._audit_value(v) for k, v in changes.items()}, "sessions_stopped": stopped})
        self._uow.commit()
        return user.to_dict()

    @staticmethod
    def _plan_changes(changes: dict) -> dict:
        """plan: "free" | "investor"; plan_expires_at: "YYYY-MM-DD" (end of that
        day, UTC) or null for no expiry. Moving to Free clears the expiry."""
        out = dict(changes)
        if "plan" in out and out["plan"] not in PLANS:
            raise ValidationError(f"plan must be one of {', '.join(PLANS)}")
        if "plan_expires_at" in out:
            raw = out["plan_expires_at"]
            if raw in (None, ""):
                out["plan_expires_at"] = None
            else:
                try:
                    out["plan_expires_at"] = datetime.combine(date.fromisoformat(str(raw)[:10]), time(23, 59, 59))
                except ValueError:
                    raise ValidationError("plan_expires_at must be a date (YYYY-MM-DD) or null") from None
        if out.get("plan") == "free":
            out["plan_expires_at"] = None
        return out

    @staticmethod
    def _audit_value(value):
        if isinstance(value, datetime):
            return value.date().isoformat()
        return bool(value) if isinstance(value, bool) else value

    # ---- adviser sessions ----------------------------------------------------------------

    def list_sessions(self, *, status: str | None, limit: int = 200) -> list[dict]:
        if status and status not in SESSION_STATUSES:
            raise ValidationError(f"status must be one of {', '.join(SESSION_STATUSES)}")
        return [{**s.to_dict(), "user_email": email} for s, email in self._admin.list_sessions(status, limit)]

    def set_session_status(self, admin_id: str, session_id: str, status: str) -> dict:
        if status not in SESSION_STATUSES:
            raise ValidationError(f"status must be one of {', '.join(SESSION_STATUSES)}")
        session = self._admin.get_session(session_id)
        if session is None:
            raise NotFoundError("Session not found")
        before = session.status
        session.status = status
        session.stopped_at = utcnow() if status == "stopped" else None
        self._audit(admin_id, "session.status", "session", session_id,
                    {"symbol": session.ticker.symbol, "before": before, "after": status})
        self._uow.commit()
        return session.to_dict()

    # ---- catalog -------------------------------------------------------------------------

    def exchanges(self) -> list[dict]:
        return [
            {**e.to_dict(), "active_stocks": active, "total_stocks": total}
            for e, active, total in self._admin.exchanges_with_counts()
        ]

    def tickers(self, exchange_code: str) -> list[dict]:
        if self._catalog.exchange(exchange_code or "") is None:
            raise NotFoundError("Exchange not found")
        return [{**t.to_dict(), "active": bool(t.active)} for t in self._admin.tickers_for_exchange(exchange_code)]

    def set_ticker_active(self, admin_id: str, symbol: str, active: bool) -> dict:
        if not isinstance(active, bool):
            raise ValidationError("active must be true or false")
        ticker = self._catalog.ticker(symbol or "")
        if ticker is None:
            raise NotFoundError("Symbol not found")
        before = bool(ticker.active)
        ticker.active = active
        self._audit(admin_id, "ticker.active", "ticker", ticker.symbol, {"before": before, "after": active})
        self._uow.commit()
        if self._board is not None:
            self._board.invalidate()  # market pages must stop (or start) listing it now
        return {**ticker.to_dict(), "active": active}

    # ---- audit ---------------------------------------------------------------------------

    def audit_log(self, limit: int = 100) -> list[dict]:
        return [a.to_dict() for a in self._admin.recent_actions(min(max(limit, 1), 500))]

    def _audit(self, admin_id: str, action: str, target_type: str, target_id: str, detail: dict) -> None:
        self._admin.add_action(AdminAction(admin_id=admin_id, action=action, target_type=target_type, target_id=target_id, detail=detail))
