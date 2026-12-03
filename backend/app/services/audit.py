from __future__ import annotations

from sqlalchemy.orm import Session

from ..models import AuditLog, User


def audit(db: Session, user: User | None, entity: str, entity_id: str, action: str,
          area_id: str | None = None, org_id: str | None = None, **details) -> None:
    db.add(
        AuditLog(
            org_id=org_id or (user.org_id if user else None), area_id=area_id,
            user_id=user.id if user else None, user_name=user.name if user else "sistema",
            entity=entity, entity_id=entity_id, action=action, details=_jsonable(details),
        )
    )


def _jsonable(d: dict) -> dict:
    out = {}
    for k, v in d.items():
        if hasattr(v, "isoformat"):
            v = v.isoformat()
        out[k] = v
    return out
