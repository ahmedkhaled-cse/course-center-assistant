from typing import Annotated

from fastapi import APIRouter, Path

from app.api.dependencies import EnrollmentServiceDep
from app.api.schemas.courses import CourseOut, GroupOut
from app.api.schemas.errors import INVALID_INPUT, ErrorResponse
from app.core.enums import Track

router = APIRouter(prefix="/courses", tags=["courses"],
                   responses={**INVALID_INPUT, 404: {"model": ErrorResponse, "description": "No such course"}})


@router.get("")
async def list_courses(service: EnrollmentServiceDep, track: Track | None = None) -> list[CourseOut]:
    return [CourseOut(id=c.id, name=c.name, name_ar=c.name_ar, track=c.track, fee_egp=c.fee_egp)
            for c in await service.list_courses(track)]


@router.get("/{course_id}/groups")
async def groups(course_id: Annotated[int, Path(ge=1)], service: EnrollmentServiceDep) -> list[GroupOut]:
    return [GroupOut(group=g.code, start_date=g.start_date, days=g.days,
                     time=g.start_time.strftime("%H:%M"), free_seats=free)
            for g, free in await service.upcoming_groups(course_id)]
