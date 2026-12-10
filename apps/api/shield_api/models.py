import uuid
from datetime import UTC, datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from shield_api.database import Base


def new_id() -> str:
    return str(uuid.uuid4())


def utc_now() -> datetime:
    return datetime.now(UTC)


class Catalogue(Base):
    __tablename__ = "catalogues"
    __table_args__ = (UniqueConstraint("tenant_id", "slug", name="uq_catalogue_tenant_slug"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(String(100), index=True)
    slug: Mapped[str] = mapped_column(String(100))
    display_name: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(80))
    description: Mapped[str] = mapped_column(Text, default="")
    license_id: Mapped[str] = mapped_column(String(200))
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="active")
    created_by: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)

    versions: Mapped[list["CatalogueVersion"]] = relationship(back_populates="catalogue")


class CatalogueVersion(Base):
    __tablename__ = "catalogue_versions"
    __table_args__ = (UniqueConstraint("catalogue_id", "version", name="uq_catalogue_version"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    catalogue_id: Mapped[str] = mapped_column(ForeignKey("catalogues.id"), index=True)
    version: Mapped[str] = mapped_column(String(50))
    state: Mapped[str] = mapped_column(String(30), default="draft")
    source_sha256: Mapped[str] = mapped_column(String(64), default="")
    created_by: Mapped[str] = mapped_column(String(200))
    approved_by: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    catalogue: Mapped[Catalogue] = relationship(back_populates="versions")
    rules: Mapped[list["RuleRecord"]] = relationship(back_populates="catalogue_version")


class RuleRecord(Base):
    __tablename__ = "rules"
    __table_args__ = (
        UniqueConstraint("catalogue_version_id", "rule_key", name="uq_version_rule_key"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    catalogue_version_id: Mapped[str] = mapped_column(
        ForeignKey("catalogue_versions.id"), index=True
    )
    rule_key: Mapped[str] = mapped_column(String(160))
    rule_type: Mapped[str] = mapped_column(String(30))
    action: Mapped[str] = mapped_column(String(40))
    category: Mapped[str] = mapped_column(String(80))
    priority: Mapped[int] = mapped_column(Integer, default=0)
    enabled: Mapped[bool] = mapped_column(default=True)
    normalized_json: Mapped[dict] = mapped_column(JSON)

    catalogue_version: Mapped[CatalogueVersion] = relationship(back_populates="rules")


class PolicyRevision(Base):
    __tablename__ = "policy_revisions"
    __table_args__ = (UniqueConstraint("tenant_id", "revision", name="uq_policy_revision"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(String(100), index=True)
    revision: Mapped[int] = mapped_column(Integer)
    state: Mapped[str] = mapped_column(String(30), default="draft")
    document: Mapped[dict] = mapped_column(JSON)
    signature: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    canonical_policy: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[str] = mapped_column(String(200))
    published_by: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    entries: Mapped[list["ListEntry"]] = relationship(back_populates="policy_revision")


class ListEntry(Base):
    __tablename__ = "list_entries"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(String(100), index=True)
    policy_revision_id: Mapped[str] = mapped_column(ForeignKey("policy_revisions.id"))
    entry_type: Mapped[str] = mapped_column(String(30))
    normalized_value: Mapped[str] = mapped_column(Text)
    action: Mapped[str] = mapped_column(String(30))
    category: Mapped[str | None] = mapped_column(String(80), nullable=True)
    mandatory: Mapped[bool] = mapped_column(default=False)
    reason: Mapped[str] = mapped_column(Text)
    ticket: Mapped[str | None] = mapped_column(String(100), nullable=True)
    owner: Mapped[str] = mapped_column(String(200))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    enabled: Mapped[bool] = mapped_column(default=True)
    keyword_spec: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    policy_revision: Mapped[PolicyRevision] = relationship(back_populates="entries")


class Artifact(Base):
    __tablename__ = "artifacts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    catalogue_version_id: Mapped[str] = mapped_column(
        ForeignKey("catalogue_versions.id"), index=True
    )
    platform: Mapped[str] = mapped_column(String(30))
    artifact_kind: Mapped[str] = mapped_column(String(50))
    object_key: Mapped[str] = mapped_column(Text, unique=True)
    sha256: Mapped[str] = mapped_column(String(64))
    size_bytes: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class Release(Base):
    __tablename__ = "releases"
    __table_args__ = (
        UniqueConstraint("tenant_id", "idempotency_key", name="uq_release_idempotency"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    release_uuid: Mapped[str] = mapped_column(String(36), unique=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(String(100), index=True)
    catalogue_version_id: Mapped[str] = mapped_column(ForeignKey("catalogue_versions.id"))
    channel: Mapped[str] = mapped_column(String(30))
    state: Mapped[str] = mapped_column(String(30), default="active")
    rollout_percentage: Mapped[int] = mapped_column(Integer)
    target_spec: Mapped[dict] = mapped_column(JSON)
    manifests: Mapped[dict] = mapped_column(JSON)
    idempotency_key: Mapped[str] = mapped_column(String(200))
    created_by: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tenant_id: Mapped[str] = mapped_column(String(100), index=True)
    actor: Mapped[str] = mapped_column(String(200))
    action: Mapped[str] = mapped_column(String(100))
    resource_type: Mapped[str] = mapped_column(String(80))
    resource_id: Mapped[str] = mapped_column(String(100))
    after_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    request_id: Mapped[str] = mapped_column(String(36))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
