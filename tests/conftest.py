from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from shield_api.database import Base, get_db
from shield_api.main import app
from shield_api.storage import LocalArtifactStore, get_artifact_store


@pytest.fixture()
def client(tmp_path) -> Generator[TestClient, None, None]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    testing_session = sessionmaker(bind=engine, expire_on_commit=False)
    Base.metadata.create_all(engine)

    def override_get_db() -> Generator[Session, None, None]:
        with testing_session() as session:
            yield session

    store = LocalArtifactStore(tmp_path / "artifacts")
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_artifact_store] = lambda: store
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture()
def admin_headers() -> dict[str, str]:
    return {"X-Demo-Tenant": "tenant-a", "X-Demo-Role": "tenant-admin"}


def create_catalogue(client: TestClient, headers: dict[str, str]) -> str:
    response = client.post(
        "/v1/admin/catalogues",
        headers=headers,
        json={
            "slug": "core-ads",
            "display_name": "Core Ads",
            "category": "ads",
            "description": "Test advertisement rules",
            "license_id": "Netskope-original",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]
