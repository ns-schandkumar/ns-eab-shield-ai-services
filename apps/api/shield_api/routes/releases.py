import base64
import hashlib
import json
from datetime import UTC, datetime, timedelta

import rfc8785
from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from shield_api.audit import record_audit
from shield_api.auth import Actor, get_actor, require_release, require_write
from shield_api.compiler import compile_version
from shield_api.database import get_db
from shield_api.errors import ShieldAPIError
from shield_api.models import Artifact, Catalogue, CatalogueVersion, Release
from shield_api.release_schemas import ReleaseCreate
from shield_api.storage import ArtifactStore, get_artifact_store

router = APIRouter(tags=["releases"])


def _version_for_actor(
    db: Session, version_id: str, actor: Actor
) -> tuple[CatalogueVersion, Catalogue]:
    row = db.execute(
        select(CatalogueVersion, Catalogue)
        .join(Catalogue)
        .where(
            CatalogueVersion.id == version_id,
            Catalogue.tenant_id == actor.tenant_id,
        )
    ).first()
    if row is None:
        raise ShieldAPIError(404, "VERSION_NOT_FOUND", "Catalogue version was not found")
    return row


def _release_response(release: Release) -> dict:
    return {
        "id": release.release_uuid,
        "release_sequence": release.id,
        "catalogue_version_id": release.catalogue_version_id,
        "channel": release.channel,
        "state": release.state,
        "rollout_percentage": release.rollout_percentage,
        "target_spec": release.target_spec,
        "created_at": release.created_at.isoformat(),
    }


@router.post("/v1/admin/catalogue-versions/{version_id}:validate")
def validate_version(
    version_id: str,
    request: Request,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_write),
    store: ArtifactStore = Depends(get_artifact_store),
) -> dict:
    version, catalogue = _version_for_actor(db, version_id, actor)
    if version.state != "draft":
        raise ShieldAPIError(409, "VERSION_NOT_DRAFT", "Only draft versions can be validated")
    if not version.rules:
        raise ShieldAPIError(422, "EMPTY_CATALOGUE", "Add at least one rule before validation")

    compiled = compile_version(catalogue, version)
    artifact_ids = []
    for item in compiled:
        artifact = Artifact(
            catalogue_version_id=version.id,
            platform=item.platform,
            artifact_kind=item.kind,
            object_key=(
                f"{catalogue.slug}/{version.version}/{item.platform}-{item.kind}-{version.id}.json"
            ),
            sha256=item.sha256,
            size_bytes=len(item.content),
        )
        store.put(artifact.object_key, item.content)
        db.add(artifact)
        db.flush()
        artifact_ids.append(artifact.id)
    version.state = "validated"
    record_audit(
        db,
        actor,
        request.state.request_id,
        "catalogue_version.validated",
        "catalogue_version",
        version.id,
        {"artifact_ids": artifact_ids, "source_sha256": version.source_sha256},
    )
    db.commit()
    return {
        "version_id": version.id,
        "state": version.state,
        "artifact_ids": artifact_ids,
        "errors": [],
    }


@router.post("/v1/admin/releases", status_code=201)
def create_release(
    payload: ReleaseCreate,
    request: Request,
    db: Session = Depends(get_db),
    actor: Actor = Depends(require_release),
) -> dict:
    existing = db.scalar(
        select(Release).where(
            Release.tenant_id == actor.tenant_id,
            Release.idempotency_key == payload.idempotency_key,
        )
    )
    if existing:
        return _release_response(existing)

    target_tenants = payload.target_spec.get("tenant_ids", [actor.tenant_id])
    if target_tenants != [actor.tenant_id]:
        raise ShieldAPIError(
            403,
            "TENANT_FORBIDDEN",
            "A tenant release manager can target only the current tenant",
        )
    version, catalogue = _version_for_actor(db, payload.catalogue_version_id, actor)
    if version.state != "validated":
        raise ShieldAPIError(
            409,
            "VERSION_NOT_VALIDATED",
            "Validate the catalogue version before publishing",
        )

    platforms = payload.target_spec.get("platforms", ["chromium", "ios"])
    release = Release(
        tenant_id=actor.tenant_id,
        catalogue_version_id=version.id,
        channel=payload.channel,
        rollout_percentage=payload.rollout_percentage,
        target_spec=payload.target_spec,
        idempotency_key=payload.idempotency_key,
        created_by=actor.subject,
        manifests={},
    )
    db.add(release)
    db.flush()

    manifests = {}
    for platform in platforms:
        artifacts = list(
            db.scalars(
                select(Artifact).where(
                    Artifact.catalogue_version_id == version.id,
                    Artifact.platform == platform,
                )
            ).all()
        )
        if not artifacts:
            raise ShieldAPIError(
                422,
                "PLATFORM_ARTIFACT_MISSING",
                f"No compiled artifact exists for platform {platform}",
            )
        manifest = {
            "schema_version": 1,
            "tenant_id": actor.tenant_id,
            "catalogue_id": catalogue.slug,
            "catalogue_version_id": version.id,
            "version": version.version,
            "release_sequence": release.id,
            "channel": release.channel,
            "platform": platform,
            "issued_at": datetime.now(UTC).isoformat(),
            "expires_at": (datetime.now(UTC) + timedelta(days=90)).isoformat(),
            "minimum_client_version": "0.1.0",
            "artifacts": [
                {
                    "artifact_id": artifact.id,
                    "kind": artifact.artifact_kind,
                    "sha256": artifact.sha256,
                    "size_bytes": artifact.size_bytes,
                }
                for artifact in artifacts
            ],
        }
        signature = request.app.state.signing_service.sign(manifest)
        canonical_manifest = base64.b64encode(rfc8785.dumps(manifest)).decode("ascii")
        canonical = f"{release.id}:{platform}:{signature['value']}".encode()
        manifests[platform] = {
            "manifest": manifest,
            "signature": signature,
            "canonical_manifest": canonical_manifest,
            "artifact_ids": [artifact.id for artifact in artifacts],
            "etag": f'"{hashlib.sha256(canonical).hexdigest()}"',
        }
    release.manifests = manifests
    version.state = "published"
    version.published_at = datetime.now(UTC)
    record_audit(
        db,
        actor,
        request.state.request_id,
        "release.published",
        "release",
        release.release_uuid,
        _release_response(release),
    )
    db.commit()
    return _release_response(release)


@router.get("/v1/client/catalogues/{slug}/manifest")
def get_client_manifest(
    slug: str,
    request: Request,
    channel: str = "stable",
    platform: str = "chromium",
    current_version: str = "0",
    db: Session = Depends(get_db),
    actor: Actor = Depends(get_actor),
) -> Response:
    releases = db.execute(
        select(Release, Catalogue)
        .join(CatalogueVersion, Release.catalogue_version_id == CatalogueVersion.id)
        .join(Catalogue, CatalogueVersion.catalogue_id == Catalogue.id)
        .where(
            Release.tenant_id == actor.tenant_id,
            Release.channel == channel,
            Release.state == "active",
            Catalogue.slug == slug,
        )
        .order_by(Release.id.desc())
    ).all()
    selected = None
    for release, _ in releases:
        target = release.target_spec
        if actor.tenant_id not in target.get("tenant_ids", [actor.tenant_id]):
            continue
        if platform not in target.get("platforms", ["chromium", "ios"]):
            continue
        if platform in release.manifests:
            selected = release
            break
    if selected is None:
        raise ShieldAPIError(404, "RELEASE_NOT_FOUND", "No active release matches this client")

    signed = selected.manifests[platform]
    if request.headers.get("if-none-match") == signed["etag"]:
        return Response(status_code=304, headers={"ETag": signed["etag"]})
    artifacts = []
    for artifact_id in signed["artifact_ids"]:
        artifact = db.get(Artifact, artifact_id)
        if artifact is None:
            raise ShieldAPIError(500, "ARTIFACT_MISSING", "Release artifact metadata is missing")
        artifacts.append(
            {
                "artifact_id": artifact.id,
                "kind": artifact.artifact_kind,
                "download_url": f"/v1/client/artifacts/{artifact.id}",
                "sha256": artifact.sha256,
                "size_bytes": artifact.size_bytes,
            }
        )
    return Response(
        content=json.dumps(
            {
                "manifest": signed["manifest"],
                "signature": signed["signature"],
                "canonical_manifest": signed["canonical_manifest"],
                "artifacts": artifacts,
                "client_previous_version": current_version,
            }
        ),
        media_type="application/json",
        headers={"ETag": signed["etag"], "Cache-Control": "private, max-age=60"},
    )


@router.get("/v1/client/signing-keys/{key_id}")
def get_signing_key(key_id: str, request: Request, _: Actor = Depends(get_actor)) -> dict:
    signing_service = request.app.state.signing_service
    if key_id != signing_service.key_id:
        raise ShieldAPIError(404, "SIGNING_KEY_NOT_FOUND", "Signing key was not found")
    return signing_service.public_key()


@router.get("/v1/client/artifacts/{artifact_id}")
def download_artifact(
    artifact_id: str,
    db: Session = Depends(get_db),
    actor: Actor = Depends(get_actor),
    store: ArtifactStore = Depends(get_artifact_store),
) -> Response:
    row = db.execute(
        select(Artifact)
        .join(CatalogueVersion, Artifact.catalogue_version_id == CatalogueVersion.id)
        .join(Catalogue, CatalogueVersion.catalogue_id == Catalogue.id)
        .where(Artifact.id == artifact_id, Catalogue.tenant_id == actor.tenant_id)
    ).first()
    if row is None:
        raise ShieldAPIError(404, "ARTIFACT_NOT_FOUND", "Artifact was not found")
    artifact = row[0]
    content = store.read(artifact.object_key)
    if hashlib.sha256(content).hexdigest() != artifact.sha256:
        raise ShieldAPIError(500, "ARTIFACT_CORRUPT", "Artifact digest verification failed")
    return Response(content=content, media_type="application/json")
