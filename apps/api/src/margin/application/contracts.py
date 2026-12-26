from datetime import datetime
from typing import Annotated
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, field_validator, model_validator

from margin.domain.statements import (
    Basis,
    Bridge,
    Category,
    Cents,
    Convention,
    Inputs,
    Key,
    Label,
    Model,
    Month,
    Review,
    Totals,
)


class Setup(Model):
    name: Annotated[Label, Field(min_length=1)]
    basis: Basis
    zone: str = Field(max_length=64)

    @field_validator("zone")
    @classmethod
    def valid_zone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("Choose an IANA time zone") from exc
        return value


class Business(Setup):
    id: UUID
    version: int


class Mapping(Model):
    id: UUID
    key: str
    label: str
    version: int
    category: Category
    convention: Convention


class Settings(Model):
    business: Business
    mappings: list[Mapping]


class Rule(Model):
    id: UUID
    key: Key
    label: Annotated[Label, Field(min_length=1)]
    category: Category
    cents: Cents
    starts: Month
    ends: Month | None = None


class Rules(Model):
    version: int
    items: list[Rule] = Field(max_length=100)

    @model_validator(mode="after")
    def valid(self) -> "Rules":
        if any(r.ends and r.ends < r.starts for r in self.items) or len(
            {r.id for r in self.items}
        ) != len(self.items):
            raise ValueError("Check IDs and month ranges.")
        return self


class Create(Model):
    month: Month
    inputs: Inputs
    base: UUID | None = None


class Publish(Model):
    base: UUID | None
    save_mappings: bool


class Draft(Create):
    expires_at: datetime | None = Field(None, exclude_if=lambda value: value is None)
    id: UUID
    version: int
    imported: bool
    review: Review
    delta: Bridge | None


class Report(Create):
    id: UUID
    sequence: int
    imported: bool
    totals: Totals
    zone: str
    engine: str
    normalized: list[str | None]
    warnings: list[str]
    gaps: dict[str, str | None]
    source: Totals


class Created(Model):
    draft: Draft | None = None
    duplicate_revision: UUID | None = None
    repeated: bool = False


class Published(Model):
    id: UUID
    totals: Totals
    saved: list[Mapping]
    status: str = "published"


class Period(Model):
    engine: str | None
    zone: str | None
    month: Month
    current: UUID | None
    draft: UUID | None
    draft_version: int | None
    draft_expiry: datetime | None = None
    history: list[UUID]
    basis: Basis | None
    profit: str | None


class Trend(Model):
    engine: str
    zone: str
    month: str
    revision: UUID
    profit: str
    basis: Basis


class Overview(Model):
    report: Report | None
    prior: Report | None
    reason: str | None
    bridge: Bridge | None
    trend: list[Trend]
