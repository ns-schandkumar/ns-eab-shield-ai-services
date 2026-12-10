import os
import uuid
from pathlib import Path
from typing import Protocol

import boto3
from botocore.exceptions import ClientError
from fastapi import Request


class ArtifactStore(Protocol):
    def put(self, object_key: str, content: bytes) -> None: ...

    def read(self, object_key: str) -> bytes: ...


class LocalArtifactStore:
    """Atomic local artifact storage for development and unit tests."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _validate_key(object_key: str) -> None:
        if not object_key or object_key.startswith(("/", "\\")) or ".." in Path(object_key).parts:
            raise ValueError("Invalid artifact object key")

    def put(self, object_key: str, content: bytes) -> None:
        self._validate_key(object_key)
        destination = self.root / object_key
        destination.parent.mkdir(parents=True, exist_ok=True)
        temporary = destination.with_name(f".{uuid.uuid4()}.download")
        try:
            with temporary.open("wb") as handle:
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            temporary.replace(destination)
        finally:
            temporary.unlink(missing_ok=True)

    def read(self, object_key: str) -> bytes:
        self._validate_key(object_key)
        return (self.root / object_key).read_bytes()


class S3ArtifactStore:
    """S3-compatible artifact storage used by the containerized demo."""

    def __init__(self) -> None:
        self.bucket = os.getenv("SHIELD_S3_BUCKET", "shield-artifacts")
        self.client = boto3.client(
            "s3",
            endpoint_url=os.getenv("SHIELD_S3_ENDPOINT"),
            aws_access_key_id=os.getenv("SHIELD_S3_ACCESS_KEY"),
            aws_secret_access_key=os.getenv("SHIELD_S3_SECRET_KEY"),
            region_name=os.getenv("SHIELD_S3_REGION", "us-east-1"),
        )
        try:
            self.client.head_bucket(Bucket=self.bucket)
        except ClientError as error:
            if error.response.get("Error", {}).get("Code") not in {"404", "NoSuchBucket"}:
                raise
            self.client.create_bucket(Bucket=self.bucket)

    def put(self, object_key: str, content: bytes) -> None:
        self.client.put_object(
            Bucket=self.bucket,
            Key=object_key,
            Body=content,
            ContentType="application/json",
        )

    def read(self, object_key: str) -> bytes:
        return self.client.get_object(Bucket=self.bucket, Key=object_key)["Body"].read()


def create_default_store() -> ArtifactStore:
    if os.getenv("SHIELD_ARTIFACT_BACKEND", "local") == "s3":
        return S3ArtifactStore()
    return LocalArtifactStore(Path(os.getenv("SHIELD_ARTIFACT_DIR", ".data/artifacts")))


def get_artifact_store(request: Request) -> ArtifactStore:
    return request.app.state.artifact_store


def configure_artifact_store(app, store: ArtifactStore) -> None:
    app.state.artifact_store = store


_default_store = create_default_store()
