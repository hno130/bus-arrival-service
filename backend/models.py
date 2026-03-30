from datetime import datetime
from typing import Optional, Any
from pydantic import BaseModel, Field, field_validator

class BaseResponse(BaseModel):
    success: bool = True
    message: str = "OK"

class ArrivalInfo(BaseModel):
    route_id: Optional[str] = None
    route_no: Optional[str] = None
    arrival_time: Optional[int] = None
    arrival_time_str: Optional[str] = None
    low_plate: Optional[bool] = None
    remained_stop_count: Optional[int] = None
    vehicle_no: Optional[str] = None

    # API가 숫자로 반환하는 필드를 모두 str로 강제 변환
    @field_validator("route_no", "route_id", "vehicle_no", mode="before")
    @classmethod
    def coerce_to_str(cls, v: Any) -> Optional[str]:
        if v is None:
            return None
        return str(v)

    @field_validator("arrival_time", "remained_stop_count", mode="before")
    @classmethod
    def coerce_to_int(cls, v: Any) -> Optional[int]:
        if v is None:
            return None
        try:
            return int(v)
        except (ValueError, TypeError):
            return None

class ArrivalListResponse(BaseResponse):
    station_id: str
    station_name: Optional[str] = None
    queried_at: datetime = Field(default_factory=datetime.now)
    data: list[ArrivalInfo] = []

class FavoriteStopCreate(BaseModel):
    station_id: str
    station_name: Optional[str] = None
    memo: Optional[str] = None

class FavoriteStop(FavoriteStopCreate):
    id: int
    created_at: datetime

class FavoriteListResponse(BaseResponse):
    data: list[dict] = []
