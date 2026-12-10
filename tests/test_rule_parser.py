import pytest

from shield_rules.errors import RuleValidationError
from shield_rules.parser import parse_filter_rule


def test_parse_network_rule_with_resource_types_and_domain() -> None:
    rule = parse_filter_rule(
        "||ads.example^$script,image,domain=news.example",
        rule_key="core-ads:1",
        category="ads",
        provenance={"source": "unit-test", "license": "test"},
    )

    assert rule.rule_type == "network"
    assert rule.action == "block_request"
    assert rule.pattern == "||ads.example^"
    assert rule.resource_types == ["script", "image"]
    assert rule.include_domains == ["news.example"]


def test_parse_network_exception() -> None:
    rule = parse_filter_rule(
        "@@||cdn.example^",
        rule_key="core-ads:exception-1",
        category="ads",
        provenance={"source": "unit-test", "license": "test"},
    )

    assert rule.rule_type == "exception"
    assert rule.action == "allow"


def test_parse_cosmetic_rule_and_exception() -> None:
    hide = parse_filter_rule(
        "news.example##.sponsored-slot",
        rule_key="core-ads:2",
        category="ads",
        provenance={"source": "unit-test", "license": "test"},
    )
    allow = parse_filter_rule(
        "news.example#@#.sponsored-slot",
        rule_key="core-ads:3",
        category="ads",
        provenance={"source": "unit-test", "license": "test"},
    )

    assert hide.rule_type == "cosmetic"
    assert hide.action == "hide"
    assert hide.selector == ".sponsored-slot"
    assert hide.include_domains == ["news.example"]
    assert allow.rule_type == "exception"
    assert allow.action == "allow"


def test_internationalized_domain_is_normalized() -> None:
    rule = parse_filter_rule(
        "||münich.example^",
        rule_key="core-ads:idn",
        category="ads",
        provenance={"source": "unit-test", "license": "test"},
    )

    assert rule.pattern == "||xn--mnich-kva.example^"


@pytest.mark.parametrize(
    "value",
    [
        "/ads.*example/",
        "||ads.example^$redirect=https://elsewhere.example",
        "||ads.example^$replace=bad",
        "example.com##+js(alert)",
        "example.com##.ad{background:url(https://tracker.example)}",
        "||not a valid host^",
        "",
    ],
)
def test_reject_unsupported_or_unsafe_rules(value: str) -> None:
    with pytest.raises(RuleValidationError):
        parse_filter_rule(
            value,
            rule_key="invalid:1",
            category="ads",
            provenance={"source": "unit-test", "license": "test"},
        )
