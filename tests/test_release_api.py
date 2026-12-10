import base64

import rfc8785
from conftest import create_catalogue
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from fastapi.testclient import TestClient


def create_validated_version(client: TestClient, headers: dict[str, str]) -> tuple[str, str]:
    catalogue_id = create_catalogue(client, headers)
    version_response = client.post(
        f"/v1/admin/catalogues/{catalogue_id}/versions",
        headers=headers,
        json={"version": "2026.03.01.1"},
    )
    version_id = version_response.json()["id"]
    rules_response = client.put(
        f"/v1/admin/catalogue-versions/{version_id}/rules:batch",
        headers=headers,
        json={
            "rules": [],
            "imports": [
                {
                    "rule_key": "core-ads:network-1",
                    "value": "||ads.example^$script,image",
                    "category": "ads",
                    "provenance": {"source": "unit-test", "license": "test"},
                },
                {
                    "rule_key": "core-ads:cosmetic-1",
                    "value": "news.example##.sponsored-slot",
                    "category": "ads",
                    "provenance": {"source": "unit-test", "license": "test"},
                },
            ],
        },
    )
    assert rules_response.status_code == 200, rules_response.text
    validation = client.post(f"/v1/admin/catalogue-versions/{version_id}:validate", headers=headers)
    assert validation.status_code == 200, validation.text
    assert validation.json()["state"] == "validated"
    return catalogue_id, version_id


def publish_release(client: TestClient, headers: dict[str, str], version_id: str) -> dict:
    response = client.post(
        "/v1/admin/releases",
        headers=headers,
        json={
            "catalogue_version_id": version_id,
            "channel": "stable",
            "rollout_percentage": 100,
            "target_spec": {"tenant_ids": ["tenant-a"], "platforms": ["chromium", "ios"]},
            "idempotency_key": "release-1",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_signed_release_manifest_etag_and_artifact_download(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    _, version_id = create_validated_version(client, admin_headers)
    release = publish_release(client, admin_headers, version_id)
    assert release["state"] == "active"

    response = client.get(
        "/v1/client/catalogues/core-ads/manifest?channel=stable&platform=chromium&current_version=0",
        headers=admin_headers,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["manifest"]["version"] == "2026.03.01.1"
    assert body["manifest"]["platform"] == "chromium"
    assert body["manifest"]["tenant_id"] == "tenant-a"
    canonical = base64.b64decode(body["canonical_manifest"])
    assert canonical == rfc8785.dumps(body["manifest"])
    assert response.headers["etag"]

    key_response = client.get(
        f"/v1/client/signing-keys/{body['signature']['key_id']}", headers=admin_headers
    )
    assert key_response.status_code == 200
    public_key = Ed25519PublicKey.from_public_bytes(
        base64.b64decode(key_response.json()["public_key"])
    )
    public_key.verify(
        base64.b64decode(body["signature"]["value"]),
        canonical,
    )

    artifacts = body["artifacts"]
    assert {artifact["kind"] for artifact in artifacts} == {
        "network_ruleset",
        "cosmetic_rules",
    }
    artifact_response = client.get(artifacts[0]["download_url"], headers=admin_headers)
    assert artifact_response.status_code == 200
    assert artifact_response.json()["catalogue_id"] == "core-ads"

    not_modified = client.get(
        "/v1/client/catalogues/core-ads/manifest?channel=stable&platform=chromium&current_version=0",
        headers={**admin_headers, "If-None-Match": response.headers["etag"]},
    )
    assert not_modified.status_code == 304

    immutable = client.put(
        f"/v1/admin/catalogue-versions/{version_id}/rules:batch",
        headers=admin_headers,
        json={"rules": [], "imports": []},
    )
    assert immutable.status_code == 409
    assert immutable.json()["error"]["code"] == "VERSION_IMMUTABLE"


def test_release_requires_release_manager_role(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    _, version_id = create_validated_version(client, admin_headers)
    response = client.post(
        "/v1/admin/releases",
        headers={"X-Demo-Tenant": "tenant-a", "X-Demo-Role": "rule-author"},
        json={
            "catalogue_version_id": version_id,
            "channel": "stable",
            "rollout_percentage": 100,
            "target_spec": {"tenant_ids": ["tenant-a"]},
            "idempotency_key": "forbidden-release",
        },
    )
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "ROLE_FORBIDDEN"


def test_cannot_publish_unvalidated_version_and_published_version_is_immutable(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    catalogue_id = create_catalogue(client, admin_headers)
    version_id = client.post(
        f"/v1/admin/catalogues/{catalogue_id}/versions",
        headers=admin_headers,
        json={"version": "1.0.0"},
    ).json()["id"]

    rejected = client.post(
        "/v1/admin/releases",
        headers=admin_headers,
        json={
            "catalogue_version_id": version_id,
            "channel": "stable",
            "rollout_percentage": 100,
            "target_spec": {"tenant_ids": ["tenant-a"]},
            "idempotency_key": "invalid-release",
        },
    )
    assert rejected.status_code == 409
    assert rejected.json()["error"]["code"] == "VERSION_NOT_VALIDATED"

    create_validated = client.post(
        f"/v1/admin/catalogue-versions/{version_id}:validate", headers=admin_headers
    )
    assert create_validated.status_code == 422
    assert create_validated.json()["error"]["code"] == "EMPTY_CATALOGUE"


def test_manifest_is_tenant_scoped(client: TestClient, admin_headers: dict[str, str]) -> None:
    _, version_id = create_validated_version(client, admin_headers)
    publish_release(client, admin_headers, version_id)

    response = client.get(
        "/v1/client/catalogues/core-ads/manifest?channel=stable&platform=chromium",
        headers={"X-Demo-Tenant": "tenant-b", "X-Demo-Role": "viewer"},
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "RELEASE_NOT_FOUND"
