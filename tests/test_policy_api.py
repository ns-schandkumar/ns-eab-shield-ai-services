from fastapi.testclient import TestClient


def policy_payload() -> dict:
    return {
        "document": {
            "mode": "custom",
            "categories": {
                "ads": {"enabled": True, "action": "block"},
                "sponsored_content": {"enabled": True, "action": "hide"},
            },
            "ml": {"enabled": True, "minimum_confidence": 0.92},
            "ai": {"enabled": True, "local_first": True, "cloud_fallback": False},
        },
        "entries": [
            {
                "entry_type": "keyword",
                "value": "Sponsored Content",
                "action": "candidate",
                "category": "sponsored_content",
                "keyword_spec": {
                    "language": "en",
                    "match": "phrase",
                    "scopes": ["element_label"],
                },
                "reason": "Detect sponsored widgets",
                "owner": "admin@example.com",
            },
            {
                "entry_type": "origin",
                "value": "https://Approved.Example:443",
                "action": "allow",
                "category": "ads",
                "mandatory": False,
                "reason": "Approved business application",
                "owner": "admin@example.com",
            },
        ],
    }


def test_policy_draft_publish_and_current(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    draft = client.put("/v1/admin/policies/draft", headers=admin_headers, json=policy_payload())
    assert draft.status_code == 200, draft.text
    assert draft.json()["revision"] == 1
    assert draft.json()["state"] == "draft"
    assert len(draft.json()["entries"]) == 2

    published = client.post("/v1/admin/policies/draft:publish", headers=admin_headers)
    assert published.status_code == 200, published.text
    assert published.json()["state"] == "published"

    current = client.get("/v1/admin/policies/current", headers=admin_headers)
    assert current.status_code == 200
    entries = current.json()["entries"]
    keyword = next(item for item in entries if item["entry_type"] == "keyword")
    origin = next(item for item in entries if item["entry_type"] == "origin")
    assert keyword["normalized_value"] == "sponsored content"
    assert origin["normalized_value"] == "https://approved.example"


def test_policy_rejects_credentials_in_origin(
    client: TestClient, admin_headers: dict[str, str]
) -> None:
    payload = policy_payload()
    payload["entries"][1]["value"] = "https://user:secret@approved.example"
    response = client.put("/v1/admin/policies/draft", headers=admin_headers, json=payload)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_ORIGIN"


def test_policy_current_is_tenant_scoped(client: TestClient, admin_headers: dict[str, str]) -> None:
    client.put("/v1/admin/policies/draft", headers=admin_headers, json=policy_payload())
    client.post("/v1/admin/policies/draft:publish", headers=admin_headers)

    response = client.get(
        "/v1/admin/policies/current",
        headers={"X-Demo-Tenant": "tenant-b", "X-Demo-Role": "viewer"},
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "POLICY_NOT_FOUND"
