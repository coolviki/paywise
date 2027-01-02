"""Active users for the admin dashboard. Emails are masked here, on the server, so the
full address never reaches the browser."""
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from ..models.card import Card, PaymentMethod
from ..models.mcp_key import McpApiKey
from ..models.user import User

MASK = "•••••"  # fixed length, so it doesn't give away how long the address is


def mask_email(email: str) -> str:
    """vikram@gmail.com -> vi•••••@gmail.com (very short names show less)."""
    local, _, domain = email.rpartition("@")
    shown = 2 if len(local) > 4 else 1 if len(local) > 1 else 0
    return f"{local[:shown]}{MASK}@{domain}"


def _safe_name(user: User) -> Optional[str]:
    """Sign-in falls back to the email's first part when Google sends no name: hide that."""
    name = (user.name or "").strip()
    local = user.email.rpartition("@")[0]
    if not name or "@" in name or name.lower() == local.lower():
        return None
    return name


def _utc(value: Optional[datetime]) -> Optional[datetime]:
    return value.replace(tzinfo=timezone.utc) if value else None


def _card(pm: PaymentMethod) -> dict:
    # No nickname or last four digits: admins don't need them
    bank = pm.card.bank if pm.card else pm.bank
    return {
        "name": pm.card.name if pm.card else None,
        "bank": bank.name if bank else None,
        "type": pm.payment_type,
    }


def list_active_users(db: Session, days: int) -> dict:
    """Users who signed in, or used the Claude connector, in the last `days` days.
    0 means every user, including any with no recorded activity (listed last)."""
    since = datetime.utcnow() - timedelta(days=days) if days else None
    connector_use = dict(
        db.query(McpApiKey.user_id, func.max(McpApiKey.last_used_at))
        .filter(McpApiKey.last_used_at.isnot(None))
        .group_by(McpApiKey.user_id)
        .all()
    )
    users = []
    for user in db.query(User).all():
        connector_at = connector_use.get(user.id)
        last_active = max((t for t in (user.last_login, connector_at) if t), default=None)
        if since is None or (last_active and last_active >= since):
            users.append((last_active, connector_at, user))
    users.sort(key=lambda row: row[0] or datetime.min, reverse=True)

    cards: dict = {}
    methods = (
        db.query(PaymentMethod)
        .options(joinedload(PaymentMethod.card).joinedload(Card.bank), joinedload(PaymentMethod.bank))
        .filter(
            PaymentMethod.user_id.in_([u.id for _, _, u in users]),
            PaymentMethod.is_active.isnot(False),
        )
        .order_by(PaymentMethod.created_at)
    )
    for pm in methods:
        cards.setdefault(pm.user_id, []).append(_card(pm))

    return {
        "days": days,
        "total_users": db.query(func.count(User.id)).scalar(),
        "users": [
            {
                "id": user.id,
                "name": _safe_name(user),
                "email_masked": mask_email(user.email),
                "is_admin": user.is_admin,
                "joined_at": _utc(user.created_at),
                "last_login": _utc(user.last_login),
                "connector_last_used": _utc(connector_at),
                "last_active": _utc(last_active),
                "cards": cards.get(user.id, []),
            }
            for last_active, connector_at, user in users
        ],
    }
