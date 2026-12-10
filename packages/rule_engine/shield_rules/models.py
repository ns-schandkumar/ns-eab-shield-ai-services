from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Provenance(BaseModel):
    model_config = ConfigDict(extra="allow")

    source: str = Field(min_length=1, max_length=200)
    license: str = Field(min_length=1, max_length=200)


class Rule(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rule_key: str = Field(pattern=r"^[A-Za-z0-9_.:-]+$", max_length=160)
    rule_type: Literal["network", "cosmetic", "keyword", "exception"]
    action: Literal[
        "block_request", "block_navigation", "allow", "hide", "candidate", "warn", "log"
    ]
    category: str = Field(pattern=r"^[a-z][a-z0-9_:-]*$", max_length=80)
    pattern: str | None = None
    selector: str | None = None
    keyword_spec: dict | None = None
    resource_types: list[str] = Field(default_factory=list)
    load_types: list[str] = Field(default_factory=list)
    include_domains: list[str] = Field(default_factory=list)
    exclude_domains: list[str] = Field(default_factory=list)
    priority: int = Field(default=0, ge=-10000, le=10000)
    enabled: bool = True
    target_rule_key: str | None = None
    provenance: Provenance

    @model_validator(mode="after")
    def validate_required_rule_fields(self) -> "Rule":
        if self.rule_type == "network" and not self.pattern:
            raise ValueError("Network rules require a pattern")
        if self.rule_type == "cosmetic" and not self.selector:
            raise ValueError("Cosmetic rules require a selector")
        if self.rule_type == "keyword" and not self.keyword_spec:
            raise ValueError("Keyword rules require keyword_spec")
        if self.rule_type == "exception" and not (
            self.pattern or self.selector or self.target_rule_key
        ):
            raise ValueError("Exception rules require a pattern, selector, or target_rule_key")
        return self
