from datetime import date

from pydantic import BaseModel

from app.core.enums import Track


class CourseOut(BaseModel):
    id: int
    name: str
    name_ar: str
    track: Track
    fee_egp: int


class GroupOut(BaseModel):
    group: str
    start_date: date
    days: str
    time: str
    free_seats: int
