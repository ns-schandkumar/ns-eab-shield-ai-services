from sqlalchemy.orm import Session

from shield_api.auth import Actor
from shield_api.models import AuditEvent


def record_audit(
    db: Session,
    actor: Actor,
    request_id: str,
    action: str,
    resource_type: str,
    resource_id: str,
    after: dict | None = None,
) -> None:
    db.add(
        AuditEvent(
            tenant_id=actor.tenant_id,
            actor=actor.subject,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            after_json=after,
            request_id=request_id,
        )
    )
