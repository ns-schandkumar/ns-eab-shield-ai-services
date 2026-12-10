import re
from urllib.parse import urlsplit, urlunsplit

from shield_rules.errors import RuleValidationError
from shield_rules.parser import normalize_host

_RULE_KEY = re.compile(r"^[A-Za-z0-9_.:-]+$")


def _parse_http_url(value: str, error_code: str) -> tuple[str, str, int | None, str]:
    try:
        parsed = urlsplit(value.strip())
        port = parsed.port
    except ValueError as error:
        raise RuleValidationError(error_code, "URL is invalid", "value") from error
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise RuleValidationError(error_code, "Only HTTP(S) URLs are supported", "value")
    if parsed.username is not None or parsed.password is not None:
        raise RuleValidationError(error_code, "Credentials are not allowed in policy URLs", "value")
    if parsed.query or parsed.fragment:
        raise RuleValidationError(error_code, "Query and fragment are not allowed", "value")
    host = normalize_host(parsed.hostname)
    return parsed.scheme, host, port, parsed.path


def normalize_origin(value: str) -> str:
    scheme, host, port, path = _parse_http_url(value, "INVALID_ORIGIN")
    if path not in {"", "/"}:
        raise RuleValidationError("INVALID_ORIGIN", "An origin cannot contain a path", "value")
    default_port = 443 if scheme == "https" else 80
    authority = host if port is None or port == default_port else f"{host}:{port}"
    return f"{scheme}://{authority}"


def normalize_url_prefix(value: str) -> str:
    scheme, host, port, path = _parse_http_url(value, "INVALID_URL_PREFIX")
    default_port = 443 if scheme == "https" else 80
    authority = host if port is None or port == default_port else f"{host}:{port}"
    return urlunsplit((scheme, authority, path or "/", "", ""))


def normalize_policy_value(entry_type: str, value: str) -> str:
    if entry_type == "origin":
        return normalize_origin(value)
    if entry_type == "host_suffix":
        return normalize_host(value.removeprefix("."))
    if entry_type == "url_prefix":
        return normalize_url_prefix(value)
    if entry_type == "keyword":
        normalized = " ".join(value.strip().lower().split())
        if not normalized or len(normalized) > 200:
            raise RuleValidationError(
                "INVALID_KEYWORD", "Keyword must contain 1 to 200 characters", "value"
            )
        return normalized
    if entry_type == "rule_exception":
        if not _RULE_KEY.fullmatch(value):
            raise RuleValidationError("INVALID_RULE_KEY", "Rule key is invalid", "value")
        return value
    raise RuleValidationError(
        "INVALID_ENTRY_TYPE", "Managed-list entry type is not supported", "entry_type"
    )
