from pydantic import BaseModel, ConfigDict, Field


class ReleaseCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    catalogue_version_id: str
    channel: str = Field(pattern=r"^(beta|stable|tenant-test)$")
    rollout_percentage: int = Field(ge=1, le=100)
    target_spec: dict
    idempotency_key: str = Field(min_length=1, max_length=200)
