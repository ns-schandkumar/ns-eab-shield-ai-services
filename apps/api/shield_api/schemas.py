from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from shield_rules.models import Rule


class CatalogueCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slug: str = Field(pattern=r"^[a-z][a-z0-9-]*$", max_length=100)
    display_name: str = Field(min_length=1, max_length=200)
    category: str = Field(pattern=r"^[a-z][a-z0-9_:-]*$", max_length=80)
    description: str = Field(default="", max_length=2000)
    license_id: str = Field(min_length=1, max_length=200)
    source_url: str | None = Field(default=None, max_length=2000)


class CatalogueResponse(BaseModel):
    id: str
    tenant_id: str
    slug: str
    display_name: str
    category: str
    description: str
    license_id: str
    source_url: str | None
    status: str
    created_by: str
    created_at: datetime


class VersionCreate(BaseModel):
    version: str = Field(pattern=r"^[0-9A-Za-z.-]+$", max_length=50)


class FilterImport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rule_key: str
    value: str = Field(min_length=1, max_length=5000)
    category: str
    provenance: dict


class RuleBatchRequest(BaseModel):
    rules: list[Rule] = Field(default_factory=list, max_length=5000)
    imports: list[FilterImport] = Field(default_factory=list, max_length=5000)


class VersionResponse(BaseModel):
    id: str
    catalogue_id: str
    version: str
    state: str
    created_by: str
    created_at: datetime
    rules: list[dict]
