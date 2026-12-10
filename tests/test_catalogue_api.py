from conftest import create_catalogue
from fastapi.testclient import TestClient


def test_health_is_public(client: TestClient) -> None:
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_catalogue_version_and_filter_rules_end_to_end(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    catalogue_id = create_catalogue(client, admin_headers)
    version_response = client.post(
        f"/v1/admin/catalogues/{catalogue_id}/versions",
        headers=admin_headers,
        json={"version": "2026.03.01.1"},
    )
    assert version_response.status_code == 201, version_response.text
    version_id = version_response.json()["id"]
    assert version_response.json()["state"] == "draft"

    versions = client.get(f"/v1/admin/catalogues/{catalogue_id}/versions", headers=admin_headers)
    assert versions.status_code == 200
    assert [item["id"] for item in versions.json()] == [version_id]

    batch_response = client.put(
        f"/v1/admin/catalogue-versions/{version_id}/rules:batch",
        headers=admin_headers,
        json={
            "rules": [
                {
                    "rule_key": "core-ads:network-1",
                    "rule_type": "network",
                    "action": "block_request",
                    "category": "ads",
                    "pattern": "||ads.example^",
                    "resource_types": ["script"],
                    "provenance": {"source": "unit-test", "license": "test"},
                }
            ],
            "imports": [
                {
                    "rule_key": "core-ads:cosmetic-1",
                    "value": "news.example##.sponsored-slot",
                    "category": "ads",
                    "provenance": {"source": "unit-test", "license": "test"},
                }
            ],
        },
    )
    assert batch_response.status_code == 200, batch_response.text
    assert batch_response.json()["rule_count"] == 2

    version = client.get(f"/v1/admin/catalogue-versions/{version_id}", headers=admin_headers)
    assert version.status_code == 200
    body = version.json()
    assert body["catalogue_id"] == catalogue_id
    assert len(body["rules"]) == 2
    assert {rule["rule_key"] for rule in body["rules"]} == {
        "core-ads:network-1",
        "core-ads:cosmetic-1",
    }


def test_invalid_import_returns_structured_error(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    catalogue_id = create_catalogue(client, admin_headers)
    version_id = client.post(
        f"/v1/admin/catalogues/{catalogue_id}/versions",
        headers=admin_headers,
        json={"version": "1.0.0"},
    ).json()["id"]

    response = client.put(
        f"/v1/admin/catalogue-versions/{version_id}/rules:batch",
        headers=admin_headers,
        json={
            "rules": [],
            "imports": [
                {
                    "rule_key": "bad:1",
                    "value": "example.com##+js(alert)",
                    "category": "ads",
                    "provenance": {"source": "unit-test", "license": "test"},
                }
            ],
        },
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "UNSUPPORTED_RULE"
    assert response.json()["error"]["request_id"]


def test_duplicate_rule_key_is_rejected(client: TestClient, admin_headers: dict[str, str]) -> None:
    catalogue_id = create_catalogue(client, admin_headers)
    version_id = client.post(
        f"/v1/admin/catalogues/{catalogue_id}/versions",
        headers=admin_headers,
        json={"version": "1.0.0"},
    ).json()["id"]
    payload = {
        "rules": [
            {
                "rule_key": "duplicate:1",
                "rule_type": "network",
                "action": "block_request",
                "category": "ads",
                "pattern": "||ads.example^",
                "provenance": {"source": "unit-test", "license": "test"},
            }
        ],
        "imports": [],
    }
    first = client.put(
        f"/v1/admin/catalogue-versions/{version_id}/rules:batch",
        headers=admin_headers,
        json=payload,
    )
    second = client.put(
        f"/v1/admin/catalogue-versions/{version_id}/rules:batch",
        headers=admin_headers,
        json=payload,
    )
    assert first.status_code == 200
    assert second.status_code == 409
    assert second.json()["error"]["code"] == "DUPLICATE_RULE"


def test_tenant_isolation_and_write_role(client: TestClient, admin_headers: dict[str, str]) -> None:
    create_catalogue(client, admin_headers)

    other_tenant = client.get(
        "/v1/admin/catalogues",
        headers={"X-Demo-Tenant": "tenant-b", "X-Demo-Role": "tenant-admin"},
    )
    assert other_tenant.status_code == 200
    assert other_tenant.json() == []

    forbidden = client.post(
        "/v1/admin/catalogues",
        headers={"X-Demo-Tenant": "tenant-a", "X-Demo-Role": "viewer"},
        json={
            "slug": "forbidden",
            "display_name": "Forbidden",
            "category": "ads",
            "license_id": "test",
        },
    )
    assert forbidden.status_code == 403
    assert forbidden.json()["error"]["code"] == "ROLE_FORBIDDEN"
