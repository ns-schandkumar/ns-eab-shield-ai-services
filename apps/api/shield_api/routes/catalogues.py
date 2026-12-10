import hashlib
import json

from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from shield_api.audit import record_audit
from shield_api.auth import Actor, get_actor, require_write
from shield_api.database import get_db
from shield_api.errors import ShieldAPIError
from shield_api.models import Catalogue, CatalogueVersion, RuleRecord
from shield_api.schemas import (
    CatalogueCreate,
    CatalogueResponse,
    RuleBatchRequest,
    VersionCreate,
    VersionResponse,
)
from shield_rules.errors import RuleValidationError
from shield_rules.models import Rule
from shield_rules.parser import parse_filter_rule

router = APIRouter(prefix="/v1/admin", tags=["catalogues"])


def _catalogue_for_actor(db: Session, catalogue_id: str, actor: Actor) -> Catalogue:
    catalogue = db.scalar(
        select(Catalogue).where(
            Catalogue.id == catalogue_id,
            Catalogue.tenant_id == actor.tenant_id,
        )
    )
    if catalogue is None:
        raise ShieldAPIError(404, "CATALOGUE_NOT_FOUND", "Catalogue was not found")
    return catalogue


def _version_for_actor(db: Session, version_id: str, actor: Actor) -> CatalogueVersion:
    version = db.scalar(
        select(CatalogueVersion)
        .join(Catalogue)
        .where(
            CatalogueVersion.id == version_id,
            Catalogue.tenant_id == actor.tenant_id,
        )
    )
    if version is None:
        raise ShieldAPIError(404, "VERSION_NOT_FOUND", "Catalogue version was not found")
    return version


def _version_response(version: CatalogueVersion) -> dict:
    return {
        "id": version.id,
        "catalogue_id": version.catalogue_id,
        "version": version.version,
        "state": version.state,
        "created_by": version.created_by,
        "created_at": version.created_at,
        "rules": [rule.normalized_json for rule in version.rules],
    }


@router.post("/catalogues", response_model=CatalogueResponse, status_code=201)
def create_catalogue(
    payload: CatalogueCreate,
    request: Request,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_write),
) -> Catalogue:
    catalogue = Catalogue(
        tenant_id=actor.tenant_id,
        created_by=actor.subject,
        **payload.model_dump(),
    )
    db.add(catalogue)
    try:
        db.flush()
        record_audit(
            db,
            actor,
            request.state.request_id,
            "catalogue.created",
            "catalogue",
            catalogue.id,
            payload.model_dump(mode="json"),
        )
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise ShieldAPIError(
            409, "CATALOGUE_EXISTS", "A catalogue with this slug already exists"
        ) from error
    db.refresh(catalogue)
    return catalogue


@router.get("/catalogues", response_model=list[CatalogueResponse])
def list_catalogues(
    db: Session = Depends(get_db), actor: Actor = Depends(get_actor)
) -> list[Catalogue]:
    return list(
        db.scalars(
            select(Catalogue)
            .where(Catalogue.tenant_id == actor.tenant_id)
            .order_by(Catalogue.created_at)
        ).all()
    )


@router.get("/catalogues/{catalogue_id}/versions", response_model=list[VersionResponse])
def list_versions(
    catalogue_id: str,
    db: Session = Depends(get_db),
    actor: Actor = Depends(get_actor),
) -> list[dict]:
    catalogue = _catalogue_for_actor(db, catalogue_id, actor)
    versions = db.scalars(
        select(CatalogueVersion)
        .where(CatalogueVersion.catalogue_id == catalogue.id)
        .order_by(CatalogueVersion.created_at)
    ).all()
    return [_version_response(version) for version in versions]


@router.post("/catalogues/{catalogue_id}/versions", response_model=VersionResponse, status_code=201)
def create_version(
    catalogue_id: str,
    payload: VersionCreate,
    request: Request,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_write),
) -> dict:
    catalogue = _catalogue_for_actor(db, catalogue_id, actor)
    version = CatalogueVersion(
        catalogue_id=catalogue.id,
        version=payload.version,
        created_by=actor.subject,
    )
    db.add(version)
    try:
        db.flush()
        record_audit(
            db,
            actor,
            request.state.request_id,
            "catalogue_version.created",
            "catalogue_version",
            version.id,
            {"version": version.version},
        )
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise ShieldAPIError(
            409, "VERSION_EXISTS", "This catalogue version already exists"
        ) from error
    db.refresh(version)
    return _version_response(version)


@router.get("/catalogue-versions/{version_id}", response_model=VersionResponse)
def get_version(
    version_id: str,
    db: Session = Depends(get_db),
    actor: Actor = Depends(get_actor),
) -> dict:
    return _version_response(_version_for_actor(db, version_id, actor))


@router.put("/catalogue-versions/{version_id}/rules:batch")
def replace_rule_batch(
    version_id: str,
    payload: RuleBatchRequest,
    request: Request,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_write),
) -> dict:
    version = _version_for_actor(db, version_id, actor)
    if version.state != "draft":
        raise ShieldAPIError(
            409, "VERSION_IMMUTABLE", "Only draft catalogue versions can be modified"
        )

    parsed_rules: list[Rule] = list(payload.rules)
    for imported in payload.imports:
        try:
            parsed_rules.append(
                parse_filter_rule(
                    imported.value,
                    imported.rule_key,
                    imported.category,
                    imported.provenance,
                )
            )
        except RuleValidationError as error:
            raise ShieldAPIError(
                422,
                error.code,
                error.message,
                [{"rule_key": imported.rule_key, "field": error.field}],
            ) from error

    request_keys = [rule.rule_key for rule in parsed_rules]
    if len(request_keys) != len(set(request_keys)):
        raise ShieldAPIError(409, "DUPLICATE_RULE", "The batch contains a duplicate rule key")
    existing_keys = (
        set(
            db.scalars(
                select(RuleRecord.rule_key).where(
                    RuleRecord.catalogue_version_id == version.id,
                    RuleRecord.rule_key.in_(request_keys),
                )
            ).all()
        )
        if request_keys
        else set()
    )
    if existing_keys:
        raise ShieldAPIError(
            409,
            "DUPLICATE_RULE",
            "One or more rule keys already exist in this version",
            [{"rule_keys": sorted(existing_keys)}],
        )

    for rule in parsed_rules:
        db.add(
            RuleRecord(
                catalogue_version_id=version.id,
                rule_key=rule.rule_key,
                rule_type=rule.rule_type,
                action=rule.action,
                category=rule.category,
                priority=rule.priority,
                enabled=rule.enabled,
                normalized_json=rule.model_dump(mode="json"),
            )
        )
    db.flush()
    canonical_rules = [
        rule.normalized_json for rule in sorted(version.rules, key=lambda item: item.rule_key)
    ]
    version.source_sha256 = hashlib.sha256(
        json.dumps(
            canonical_rules, sort_keys=True, separators=(",", ":"), ensure_ascii=True
        ).encode("utf-8")
    ).hexdigest()
    record_audit(
        db,
        actor,
        request.state.request_id,
        "catalogue_rules.added",
        "catalogue_version",
        version.id,
        {"added_rule_keys": request_keys, "source_sha256": version.source_sha256},
    )
    db.commit()
    return {"version_id": version.id, "rule_count": len(version.rules)}
