from sqlalchemy.orm import Session

from app.models import AuditLog


def log(db: Session, action: str, actor_id: int | None = None, target_type: str | None = None,
        target_id: int | None = None, ip: str | None = None, **data) -> None:
    db.add(AuditLog(actor_id=actor_id, action=action, target_type=target_type,
                    target_id=target_id, ip=ip, data=data or None))
