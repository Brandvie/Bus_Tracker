
from pydantic import BaseModel, Field
from typing import Literal, Optional


class MovementRequest(BaseModel):
    direction: Literal["in", "out"]
    quantity: int = Field(default=1, ge=1, le=25)


class CapacityRequest(BaseModel):
    capacity: int = Field(ge=1, le=200)


class PassengerCountRequest(BaseModel):
    current_passengers: int = Field(ge=0, le=25)


class BusResponse(BaseModel):
    bus_id: str
    capacity: int
    current_passengers: int
    crowd_status: str
    motion_detected: bool
    active: bool


class SensorReading(BaseModel):
    bus_id: str
    sensor_id: str = "TOF_8X8_01"
    sensor_type: str = "VL53L8CX_8X8_TOF"
    motion_detected: bool = False

    # Optional: 64 distance measurements, one for each sensor zone.
    distances_mm: Optional[list[int]] = None

    timestamp: Optional[str] = None
