from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class PolicyEntryInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    entry_type: Literal["origin", "host_suffix", "url_prefix", "keyword", "rule_exception"]
    value: str = Field(min_length=1, max_length=2000)
    action: Literal["allow", "block", "hide", "candidate", "warn", "log"]
    category: str | None = None
    mandatory: bool = False
    reason: str = Field(min_length=1, max_length=1000)
    ticket: str | None = None
    owner: str = Field(min_length=1, max_length=200)
    expires_at: datetime | None = None
    enabled: bool = True
    keyword_spec: dict | None = None


class PolicyUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    document: dict
    entries: list[PolicyEntryInput] = Field(default_factory=list, max_length=5000)
