import re

from pydantic import ValidationError

from shield_rules.errors import RuleValidationError
from shield_rules.models import Provenance, Rule

_HOST_LABEL = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
_RULE_KEY = re.compile(r"^[A-Za-z0-9_.:-]+$")
_RESOURCE_TYPES = {
    "script": "script",
    "image": "image",
    "stylesheet": "stylesheet",
    "media": "media",
    "font": "font",
    "xhr": "xhr",
    "fetch": "fetch",
    "subdocument": "sub_frame",
    "sub_frame": "sub_frame",
    "websocket": "websocket",
    "other": "other",
}
_UNSUPPORTED_OPTIONS = {"redirect", "redirect-rule", "replace", "rewrite", "csp", "removeparam"}
_UNSAFE_SELECTOR_TOKENS = (
    "url(",
    "expression",
    "javascript:",
    "@import",
    "+js(",
    "<",
    ">",
    "{",
    "}",
)


def normalize_host(value: str) -> str:
    host = value.strip().rstrip(".").lower()
    if not host or len(host) > 253 or any(char in host for char in "/:@\\"):
        raise RuleValidationError(
            "INVALID_HOST", "Enter a valid host without scheme, path, port, or credentials", "host"
        )
    if any(char.isspace() for char in host):
        raise RuleValidationError("INVALID_HOST", "Host cannot contain whitespace", "host")
    try:
        ascii_host = host.encode("idna").decode("ascii")
    except UnicodeError as error:
        raise RuleValidationError("INVALID_HOST", "Host is not a valid IDN", "host") from error
    labels = ascii_host.split(".")
    if any(not _HOST_LABEL.fullmatch(label) for label in labels):
        raise RuleValidationError("INVALID_HOST", "Host contains an invalid DNS label", "host")
    return ascii_host


def validate_selector(selector: str) -> str:
    value = selector.strip()
    lowered = value.lower()
    if not value or len(value) > 512:
        raise RuleValidationError(
            "INVALID_SELECTOR", "Selector must contain 1 to 512 characters", "selector"
        )
    if any(token in lowered for token in _UNSAFE_SELECTOR_TOKENS):
        raise RuleValidationError(
            "UNSAFE_SELECTOR", "Selector contains an unsupported or unsafe construct", "selector"
        )
    return value


def _base_rule(rule_key: str, category: str, provenance: dict) -> dict:
    if not _RULE_KEY.fullmatch(rule_key):
        raise RuleValidationError(
            "INVALID_RULE_KEY", "Rule key contains unsupported characters", "rule_key"
        )
    return {
        "rule_key": rule_key,
        "category": category,
        "provenance": Provenance.model_validate(provenance),
    }


def _parse_cosmetic(value: str, rule_key: str, category: str, provenance: dict) -> Rule:
    delimiter = "#@#" if "#@#" in value else "##"
    domain, selector = value.split(delimiter, 1)
    is_exception = delimiter == "#@#"
    data = _base_rule(rule_key, category, provenance)
    data.update(
        rule_type="exception" if is_exception else "cosmetic",
        action="allow" if is_exception else "hide",
        selector=validate_selector(selector),
        include_domains=[normalize_host(domain)],
    )
    return Rule.model_validate(data)


def _parse_network_options(
    options: str,
) -> tuple[list[str], list[str], list[str]]:
    resource_types: list[str] = []
    include_domains: list[str] = []
    exclude_domains: list[str] = []
    if not options:
        return resource_types, include_domains, exclude_domains

    for raw_option in options.split(","):
        option = raw_option.strip()
        if not option:
            raise RuleValidationError("INVALID_OPTION", "Rule contains an empty option", "options")
        name, separator, option_value = option.partition("=")
        if name in _UNSUPPORTED_OPTIONS:
            raise RuleValidationError(
                "UNSUPPORTED_RULE", f"Option '{name}' is not supported", "options"
            )
        if name == "domain" and separator:
            for raw_domain in option_value.split("|"):
                excluded = raw_domain.startswith("~")
                domain = normalize_host(raw_domain[1:] if excluded else raw_domain)
                (exclude_domains if excluded else include_domains).append(domain)
            continue
        if separator or name not in _RESOURCE_TYPES:
            raise RuleValidationError(
                "UNSUPPORTED_RULE", f"Option '{name}' is not supported", "options"
            )
        resource_types.append(_RESOURCE_TYPES[name])

    return resource_types, include_domains, exclude_domains


def _parse_network(value: str, rule_key: str, category: str, provenance: dict) -> Rule:
    is_exception = value.startswith("@@")
    network = value[2:] if is_exception else value
    pattern_and_options = network.split("$", 1)
    pattern = pattern_and_options[0]
    options = pattern_and_options[1] if len(pattern_and_options) == 2 else ""

    if not pattern.startswith("||") or not pattern.endswith("^"):
        raise RuleValidationError(
            "UNSUPPORTED_RULE",
            "Only ||host^ network rules are supported by the initial importer",
            "pattern",
        )
    host = normalize_host(pattern[2:-1])
    normalized_pattern = f"||{host}^"
    resource_types, include_domains, exclude_domains = _parse_network_options(options)

    data = _base_rule(rule_key, category, provenance)
    data.update(
        rule_type="exception" if is_exception else "network",
        action="allow" if is_exception else "block_request",
        pattern=normalized_pattern,
        resource_types=resource_types,
        include_domains=include_domains,
        exclude_domains=exclude_domains,
    )
    return Rule.model_validate(data)


def parse_filter_rule(value: str, rule_key: str, category: str, provenance: dict) -> Rule:
    """Parse one explicitly supported filter-list rule into the internal schema."""
    stripped = value.strip()
    if not stripped:
        raise RuleValidationError("EMPTY_RULE", "Rule cannot be empty")
    if stripped.startswith("/") or "##+js" in stripped or "#@#+js" in stripped:
        raise RuleValidationError("UNSUPPORTED_RULE", "Regex and scriptlet rules are not supported")
    try:
        if "##" in stripped or "#@#" in stripped:
            return _parse_cosmetic(stripped, rule_key, category, provenance)
        return _parse_network(stripped, rule_key, category, provenance)
    except ValidationError as error:
        raise RuleValidationError("SCHEMA_VALIDATION_FAILED", str(error)) from error
