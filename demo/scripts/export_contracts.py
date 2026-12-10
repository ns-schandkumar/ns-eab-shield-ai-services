"""Export public API and data contracts without starting a server."""

import json
from pathlib import Path

from shield_api.main import app
from shield_rules.models import Rule

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "packages" / "contracts"


def write(name: str, value: dict) -> None:
    (OUTPUT / name).write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")


def main() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    write("openapi.json", app.openapi())
    write("rule.schema.json", Rule.model_json_schema())
    write(
        "manifest.schema.json",
        {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "title": "ShieldSignedManifestResponse",
            "type": "object",
            "required": ["manifest", "signature", "canonical_manifest", "artifacts"],
            "properties": {
                "manifest": {"type": "object"},
                "signature": {"type": "object"},
                "canonical_manifest": {"type": "string", "contentEncoding": "base64"},
                "artifacts": {"type": "array", "items": {"type": "object"}},
            },
        },
    )
    write(
        "policy.schema.json",
        {
            "$schema": "https://json-schema.org/draft/2020-12/schema",
            "title": "ShieldPolicyUpdate",
            "type": "object",
            "required": ["document", "entries"],
            "properties": {
                "document": {"type": "object"},
                "entries": {"type": "array", "items": {"type": "object"}},
            },
        },
    )
    print(f"Exported contracts to {OUTPUT}")


if __name__ == "__main__":
    main()
