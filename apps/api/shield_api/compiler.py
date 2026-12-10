import hashlib
import json
import re
from dataclasses import dataclass

from shield_api.models import Catalogue, CatalogueVersion

_IOS_RESOURCE_TYPES = {
    "script": "script",
    "image": "image",
    "stylesheet": "style-sheet",
    "media": "media",
    "font": "font",
    "xhr": "raw",
    "fetch": "raw",
    "sub_frame": "document",
    "websocket": "websocket",
    "other": "raw",
}


@dataclass(frozen=True)
class CompiledArtifact:
    platform: str
    kind: str
    content: bytes

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.content).hexdigest()


def _json_bytes(value: dict) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
        "utf-8"
    )


def _ios_trigger(rule: dict, host: str | None = None) -> dict:
    if host:
        url_filter = rf"^https?://([^/]*\.)?{re.escape(host)}/"
    else:
        url_filter = ".*"
    trigger = {"url-filter": url_filter}
    if rule.get("resource_types"):
        resource_types = [
            _IOS_RESOURCE_TYPES[item]
            for item in rule["resource_types"]
            if item in _IOS_RESOURCE_TYPES
        ]
        if resource_types:
            trigger["resource-type"] = sorted(set(resource_types))
    if rule.get("include_domains"):
        trigger["if-domain"] = [f"*.{domain}" for domain in rule["include_domains"]]
    if rule.get("exclude_domains"):
        trigger["unless-domain"] = [f"*.{domain}" for domain in rule["exclude_domains"]]
    return trigger


def _compile_ios(rules: list[dict]) -> list[dict]:
    compiled = []
    for rule in rules:
        if not rule.get("enabled", True):
            continue
        if rule.get("pattern") and rule["pattern"].startswith("||"):
            host = rule["pattern"][2:-1]
            action_type = "ignore-previous-rules" if rule["rule_type"] == "exception" else "block"
            compiled.append({"trigger": _ios_trigger(rule, host), "action": {"type": action_type}})
        elif rule.get("selector"):
            action_type = (
                "ignore-previous-rules" if rule["rule_type"] == "exception" else "css-display-none"
            )
            action = {"type": action_type}
            if action_type == "css-display-none":
                action["selector"] = rule["selector"]
            compiled.append({"trigger": _ios_trigger(rule), "action": action})
    return compiled


def compile_version(catalogue: Catalogue, version: CatalogueVersion) -> list[CompiledArtifact]:
    rules = [rule.normalized_json for rule in version.rules]
    groups = {
        "network_ruleset": [
            rule for rule in rules if rule.get("pattern") and rule["rule_type"] != "keyword"
        ],
        "cosmetic_rules": [
            rule for rule in rules if rule.get("selector") and rule["rule_type"] != "keyword"
        ],
        "keyword_pack": [rule for rule in rules if rule["rule_type"] == "keyword"],
    }
    artifacts: list[CompiledArtifact] = []
    for kind, group_rules in groups.items():
        if not group_rules:
            continue
        content = _json_bytes(
            {
                "schema_version": 1,
                "catalogue_id": catalogue.slug,
                "version": version.version,
                "kind": kind,
                "rules": group_rules,
            }
        )
        artifacts.append(CompiledArtifact("chromium", kind, content))

    ios_rules = _compile_ios(rules)
    artifacts.append(
        CompiledArtifact(
            "ios",
            "content_rule_list",
            _json_bytes(
                {
                    "schema_version": 1,
                    "catalogue_id": catalogue.slug,
                    "version": version.version,
                    "rules": ios_rules,
                }
            ),
        )
    )
    return artifacts
