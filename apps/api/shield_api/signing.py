import base64
import os
from pathlib import Path

import rfc8785
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey


class SigningService:
    """Ed25519 signing with an ephemeral/generated local key or configured key."""

    def __init__(self, key_path: Path, key_id: str) -> None:
        self.key_id = key_id
        self._private_key = self._load_or_create(key_path)

    @staticmethod
    def _load_or_create(key_path: Path) -> Ed25519PrivateKey:
        encoded = os.getenv("SHIELD_SIGNING_PRIVATE_KEY_BASE64")
        if encoded:
            return Ed25519PrivateKey.from_private_bytes(base64.b64decode(encoded))
        if key_path.exists():
            return serialization.load_pem_private_key(key_path.read_bytes(), password=None)
        key_path.parent.mkdir(parents=True, exist_ok=True)
        private_key = Ed25519PrivateKey.generate()
        key_path.write_bytes(
            private_key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
        )
        key_path.chmod(0o600)
        return private_key

    def sign(self, manifest: dict) -> dict:
        signature = self._private_key.sign(rfc8785.dumps(manifest))
        return {
            "algorithm": "Ed25519",
            "canonicalization": "RFC8785",
            "key_id": self.key_id,
            "value": base64.b64encode(signature).decode("ascii"),
        }

    def public_key(self) -> dict:
        raw = self._private_key.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )
        return {
            "key_id": self.key_id,
            "algorithm": "Ed25519",
            "public_key": base64.b64encode(raw).decode("ascii"),
        }


def create_signing_service() -> SigningService:
    return SigningService(
        Path(os.getenv("SHIELD_SIGNING_KEY_PATH", ".data/keys/local-demo-ed25519.pem")),
        os.getenv("SHIELD_SIGNING_KEY_ID", "local-demo-ed25519"),
    )
