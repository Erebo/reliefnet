from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, ConfigDict, Field
from backend.app.models.enums import ProviderType, ResourceCategory


class ResourceBase(BaseModel):
    category: ResourceCategory
    item_name: str
    available_qty: int = 0
    reserved_qty: int = 0
    delivered_qty: int = 0
    unit: str = "units"


class ResourceCreate(ResourceBase):
    available_qty: int = Field(default=0, ge=0)
    reserved_qty: int = Field(default=0, ge=0)
    delivered_qty: int = Field(default=0, ge=0)


class ResourceUpdate(BaseModel):
    # Reject reserved_qty / delivered_qty rather than silently ignoring them:
    # only assignments and deliveries may move those.
    model_config = ConfigDict(extra="forbid")

    category: Optional[ResourceCategory] = None
    item_name: Optional[str] = None
    available_qty: Optional[int] = Field(default=None, ge=0)
    unit: Optional[str] = None


class ResourceOut(ResourceBase):
    id: int
    provider_id: int
    last_updated: datetime

    model_config = ConfigDict(from_attributes=True)


class ProviderBase(BaseModel):
    name: str
    bangla_name: Optional[str] = None
    type: ProviderType
    contact_person: str
    phone: str
    email: Optional[str] = None
    website: Optional[str] = None
    address: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    operating_upazilas: Optional[str] = "[]"  # JSON list of upazila names
    is_available: bool = True
    notes: Optional[str] = None
    is_demo_data: bool = False


class ProviderCreate(ProviderBase):
    pass


class ProviderUpdate(BaseModel):
    name: Optional[str] = None
    bangla_name: Optional[str] = None
    type: Optional[ProviderType] = None
    contact_person: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    website: Optional[str] = None
    address: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    operating_upazilas: Optional[str] = None
    is_available: Optional[bool] = None
    notes: Optional[str] = None


class ProviderOut(ProviderBase):
    id: int
    is_verified: bool
    created_at: datetime
    updated_at: datetime
    resources: List[ResourceOut] = []

    model_config = ConfigDict(from_attributes=True)
