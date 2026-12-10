import base64
from datetime import UTC, datetime

import rfc8785
from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from shield_api.audit import record_audit
from shield_api.auth import Actor, get_actor, require_policy
from shield_api.database import get_db
from shield_api.errors import ShieldAPIError
from shield_api.models import ListEntry, PolicyRevision
from shield_api.policy_schemas import PolicyUpdate
from shield_rules.errors import RuleValidationError
from shield_rules.policy import normalize_policy_value

router = APIRouter(prefix="/v1/admin", tags=["policies"])


def _entry_dict(entry: ListEntry) -> dict:
    return {
        "id": entry.id,
        "entry_type": entry.entry_type,
        "value": entry.normalized_value,
        "normalized_value": entry.normalized_value,
        "action": entry.action,
        "category": entry.category,
        "mandatory": entry.mandatory,
        "reason": entry.reason,
        "ticket": entry.ticket,
        "owner": entry.owner,
        "expires_at": entry.expires_at.isoformat() if entry.expires_at else None,
        "enabled": entry.enabled,
        "keyword_spec": entry.keyword_spec,
    }


def _response(revision: PolicyRevision) -> dict:
    return {
        "id": revision.id,
        "tenant_id": revision.tenant_id,
        "revision": revision.revision,
        "state": revision.state,
        "document": revision.document,
        "entries": [_entry_dict(entry) for entry in revision.entries],
        "signature": revision.signature,
        "canonical_policy": revision.canonical_policy,
        "created_by": revision.created_by,
        "created_at": revision.created_at.isoformat(),
        "published_by": revision.published_by,
        "published_at": revision.published_at.isoformat() if revision.published_at else None,
    }


def _latest(db: Session, tenant_id: str, state: str) -> PolicyRevision | None:
    return db.scalar(
        select(PolicyRevision)
        .where(PolicyRevision.tenant_id == tenant_id, PolicyRevision.state == state)
        .order_by(PolicyRevision.revision.desc())
        .limit(1)
    )


@router.put("/policies/draft")
def put_policy_draft(
    payload: PolicyUpdate,
    request: Request,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_policy),
) -> dict:
    next_revision = (
        db.scalar(
            select(func.max(PolicyRevision.revision)).where(
                PolicyRevision.tenant_id == actor.tenant_id
            )
        )
        or 0
    ) + 1
    revision = PolicyRevision(
        tenant_id=actor.tenant_id,
        revision=next_revision,
        document=payload.document,
        created_by=actor.subject,
    )
    db.add(revision)
    db.flush()
    for item in payload.entries:
        try:
            normalized = normalize_policy_value(item.entry_type, item.value)
        except RuleValidationError as error:
            db.rollback()
            raise ShieldAPIError(422, error.code, error.message) from error
        db.add(
            ListEntry(
                tenant_id=actor.tenant_id,
                policy_revision_id=revision.id,
                entry_type=item.entry_type,
                normalized_value=normalized,
                action=item.action,
                category=item.category,
                mandatory=item.mandatory,
                reason=item.reason,
                ticket=item.ticket,
                owner=item.owner,
                expires_at=item.expires_at,
                enabled=item.enabled,
                keyword_spec=item.keyword_spec,
            )
        )
    record_audit(
        db,
        actor,
        request.state.request_id,
        "policy.draft_created",
        "policy_revision",
        revision.id,
        {"revision": revision.revision, "entry_count": len(payload.entries)},
    )
    db.commit()
    db.refresh(revision)
    return _response(revision)


@router.get("/policies/draft")
def get_policy_draft(db: Session = Depends(get_db), actor: Actor = Depends(get_actor)) -> dict:
    revision = _latest(db, actor.tenant_id, "draft")
    if revision is None:
        raise ShieldAPIError(404, "POLICY_DRAFT_NOT_FOUND", "No draft policy exists")
    return _response(revision)


@router.post("/policies/draft:publish")
def publish_policy_draft(
    request: Request,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_policy),
) -> dict:
    revision = _latest(db, actor.tenant_id, "draft")
    if revision is None:
        raise ShieldAPIError(404, "POLICY_DRAFT_NOT_FOUND", "No draft policy exists")
    previous = _latest(db, actor.tenant_id, "published")
    if previous:
        previous.state = "retired"

    signed_payload = {
        "schema_version": 1,
        "tenant_id": revision.tenant_id,
        "revision": revision.revision,
        "document": revision.document,
        "entries": [_entry_dict(entry) for entry in revision.entries],
    }
    canonical = rfc8785.dumps(signed_payload)
    revision.signature = request.app.state.signing_service.sign(signed_payload)
    revision.canonical_policy = base64.b64encode(canonical).decode("ascii")
    revision.state = "published"
    revision.published_by = actor.subject
    revision.published_at = datetime.now(UTC)
    record_audit(
        db,
        actor,
        request.state.request_id,
        "policy.published",
        "policy_revision",
        revision.id,
        {"revision": revision.revision, "key_id": revision.signature["key_id"]},
    )
    db.commit()
    return _response(revision)


@router.get("/policies/current")
def get_current_policy(db: Session = Depends(get_db), actor: Actor = Depends(get_actor)) -> dict:
    revision = _latest(db, actor.tenant_id, "published")
    if revision is None:
        raise ShieldAPIError(404, "POLICY_NOT_FOUND", "No published policy exists")
    return _response(revision)


@router.get("/list-entries")
def get_list_entries(
    db: Session = Depends(get_db), actor: Actor = Depends(get_actor)
) -> list[dict]:
    revision = _latest(db, actor.tenant_id, "draft") or _latest(db, actor.tenant_id, "published")
    if revision is None:
        return []
    return [_entry_dict(entry) for entry in revision.entries]
