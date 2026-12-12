import json
from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, field_validator
from backend.app.models.enums import SeverityLevel


class FloodSimulationOut(BaseModel):
    """Mirrors the FloodSimulation ORM columns.

    The field names must match the model exactly, otherwise FastAPI's
    from_attributes validation fails at serialization time and the endpoint
    answers with a 500 instead of the scenario list.
    """

    id: int
    name: str
    severity: SeverityLevel = SeverityLevel.SEVERE
    affected_district: str
    affected_upazilas: List[str] = []
    source_label: str = "SIMULATION"
    water_level_m_est: float = 1.5
    geojson_polygon: str
    is_active: bool = True
    simulated_at: Optional[datetime] = None

    model_config = ConfigDict(from_attributes=True)

    @field_validator("affected_upazilas", mode="before")
    @classmethod
    def _decode_upazila_list(cls, value):
        """The column holds a JSON array as text; decode it into a real list."""
        if isinstance(value, str):
            try:
                return json.loads(value)
            except json.JSONDecodeError:
                return []
        return value

    @field_validator("geojson_polygon", mode="before")
    @classmethod
    def _decode_geojson(cls, value):
        """The column holds GeoJSON as text; expose it as a JSON string."""
        if isinstance(value, (dict, list)):
            return json.dumps(value)
        return value
