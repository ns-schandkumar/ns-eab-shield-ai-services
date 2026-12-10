from dataclasses import dataclass

from fastapi import Depends, Request

from shield_api.config import settings
from shield_api.errors import ShieldAPIError

_ROLES = {
    "viewer",
    "rule-author",
    "policy-editor",
    "report-triage",
    "release-manager",
    "tenant-admin",
}
_WRITE_ROLES = {"rule-author", "policy-editor", "release-manager", "tenant-admin"}


@dataclass(frozen=True)
class Actor:
    tenant_id: str
    role: str
    subject: str


def get_actor(request: Request) -> Actor:
    if not settings.demo_auth_enabled:
        raise ShieldAPIError(
            503,
            "OIDC_NOT_CONFIGURED",
            "Configure the production OIDC validator before disabling demo auth",
        )
    tenant_id = request.headers.get("X-Demo-Tenant", "demo-tenant")
    role = request.headers.get("X-Demo-Role", "tenant-admin")
    subject = request.headers.get("X-Demo-Subject", "local-demo@example.com")
    if role not in _ROLES:
        raise ShieldAPIError(403, "ROLE_FORBIDDEN", "The supplied demo role is not recognized")
    return Actor(tenant_id=tenant_id, role=role, subject=subject)


def require_write(actor: Actor = Depends(get_actor)) -> Actor:
    if actor.role not in _WRITE_ROLES:
        raise ShieldAPIError(403, "ROLE_FORBIDDEN", "This role cannot modify Shield resources")
    return actor


def require_policy(actor: Actor = Depends(get_actor)) -> Actor:
    if actor.role not in {"policy-editor", "tenant-admin"}:
        raise ShieldAPIError(403, "ROLE_FORBIDDEN", "Only policy editors can modify policies")
    return actor


def require_release(actor: Actor = Depends(get_actor)) -> Actor:
    if actor.role not in {"release-manager", "tenant-admin"}:
        raise ShieldAPIError(403, "ROLE_FORBIDDEN", "Only release managers can publish releases")
    return actor
