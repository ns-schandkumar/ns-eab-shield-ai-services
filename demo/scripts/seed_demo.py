"""Seed a real signed demo release through the public Shield API."""

import os
from datetime import UTC, datetime

import httpx

API = os.getenv("SHIELD_API_URL", "http://127.0.0.1:8080")
HEADERS = {
    "X-Demo-Tenant": "demo-tenant",
    "X-Demo-Role": "tenant-admin",
    "X-Demo-Subject": "hackathon-admin@example.com",
}


def main() -> None:
    with httpx.Client(base_url=API, headers=HEADERS, timeout=20) as client:
        client.get("/healthz").raise_for_status()
        catalogues = client.get("/v1/admin/catalogues").raise_for_status().json()
        catalogue = next((item for item in catalogues if item["slug"] == "core-ads"), None)
        if catalogue is None:
            catalogue = (
                client.post(
                    "/v1/admin/catalogues",
                    json={
                        "slug": "core-ads",
                        "display_name": "Core Ads",
                        "category": "ads",
                        "description": "Signed local demo network and cosmetic rules",
                        "license_id": "Netskope-original",
                    },
                )
                .raise_for_status()
                .json()
            )

        version = datetime.now(UTC).strftime("%Y.%m.%d.%H%M%S")
        draft = (
            client.post(
                f"/v1/admin/catalogues/{catalogue['id']}/versions", json={"version": version}
            )
            .raise_for_status()
            .json()
        )
        imports = [
            {
                "rule_key": "core-ads:network-demo",
                "value": "||ads.example^$script,image",
                "category": "ads",
                "provenance": {"source": "hackathon-demo", "license": "Netskope-original"},
            },
            {
                "rule_key": "core-ads:cosmetic-demo",
                "value": "127.0.0.1##.sponsored-slot",
                "category": "ads",
                "provenance": {"source": "hackathon-demo", "license": "Netskope-original"},
            },
        ]
        client.put(
            f"/v1/admin/catalogue-versions/{draft['id']}/rules:batch",
            json={"rules": [], "imports": imports},
        ).raise_for_status()
        client.post(f"/v1/admin/catalogue-versions/{draft['id']}:validate").raise_for_status()
        release = (
            client.post(
                "/v1/admin/releases",
                json={
                    "catalogue_version_id": draft["id"],
                    "channel": "stable",
                    "rollout_percentage": 100,
                    "target_spec": {
                        "tenant_ids": ["demo-tenant"],
                        "platforms": ["chromium", "ios"],
                    },
                    "idempotency_key": f"demo-{version}",
                },
            )
            .raise_for_status()
            .json()
        )
        manifest = (
            client.get(
                "/v1/client/catalogues/core-ads/manifest",
                params={"channel": "stable", "platform": "chromium", "current_version": "0"},
            )
            .raise_for_status()
            .json()
        )
        print(f"Published release: {release['release_sequence']}")
        print(f"Catalogue version: {manifest['manifest']['version']}")
        print(f"Signing key: {manifest['signature']['key_id']}")
        print(f"Artifacts: {len(manifest['artifacts'])}")


if __name__ == "__main__":
    main()
