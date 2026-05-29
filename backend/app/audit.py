from sqlalchemy.orm import Session

from app.models import AuditLog, User


def write_audit_log(
    db: Session,
    user: User | None,
    action: str,
    status: str,
    target_type: str | None = None,
    target_id: str | None = None,
    detail: str | None = None,
):
    log = AuditLog(
        user_id=user.id if user else None,
        action=action,
        target_type=target_type,
        target_id=target_id,
        status=status,
        detail=detail,
    )

    db.add(log)
    db.commit()