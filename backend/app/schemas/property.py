"""Field-validated local property and comparable evidence records."""
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

SourceType = Literal["synthetic", "user_provided"]


class PropertyCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    id: str | None = Field(default=None, min_length=3, max_length=64, pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
    title: str = Field(min_length=3, max_length=160)
    city: str = Field(min_length=2, max_length=100)
    state: str = Field(min_length=2, max_length=2, pattern=r"^[A-Z]{2}$")
    country: Literal["USA"] = "USA"
    property_type: Literal["Single-family rental"] = "Single-family rental"
    bedrooms: int = Field(ge=0, le=20)
    bathrooms: Decimal = Field(ge=0, le=20, decimal_places=1)
    interior_sqft: int = Field(gt=0, le=100000)
    asking_price: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    estimated_monthly_rent: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)
    source_type: SourceType
    source_label: str = Field(min_length=3, max_length=500)
    source_date: date | None = None


class PropertyRead(PropertyCreate):
    id: str
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class ComparableCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    id: str | None = Field(default=None, min_length=3, max_length=64, pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
    location: str = Field(min_length=3, max_length=200)
    bedrooms: int = Field(ge=0, le=20)
    bathrooms: Decimal = Field(ge=0, le=20, decimal_places=1)
    interior_sqft: int = Field(gt=0, le=100000)
    monthly_rent: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    source_type: SourceType
    source_label: str = Field(min_length=3, max_length=500)
    source_date: date | None = None


class ComparableRead(ComparableCreate):
    id: str
    property_id: str
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)
