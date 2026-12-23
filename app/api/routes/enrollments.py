from typing import Annotated

from fastapi import APIRouter, Header, Path, status

from app.api.dependencies import EnrollmentServiceDep
from app.api.schemas.enrollments import (
    IDEMPOTENCY_KEY_PATTERN,
    PHONE_PATTERN,
    REFERENCE_PATTERN,
    EnrollmentCreate,
    EnrollmentOut,
    TransferRequest,
)
from app.api.schemas.errors import INVALID_INPUT, ErrorResponse
from app.db.models import Enrollment

router = APIRouter(prefix="/enrollments", tags=["enrollments"], responses={
    **INVALID_INPUT, 404: {"model": ErrorResponse, "description": "No such group or enrollment"}})

Reference = Annotated[str, Path(pattern=REFERENCE_PATTERN)]
# The phone travels in a header, not in the URL: URLs end up in server logs
StudentPhone = Annotated[str, Header(alias="X-Student-Phone", pattern=PHONE_PATTERN)]
IdempotencyKey = Annotated[str, Header(alias="Idempotency-Key", pattern=IDEMPOTENCY_KEY_PATTERN)]
CONFLICT = {409: {"model": ErrorResponse, "description": "The group is full or the phone already has a seat"}}


def to_out(e: Enrollment) -> EnrollmentOut:
    return EnrollmentOut(reference=e.reference, status=e.status, course=e.group.course.name, group=e.group.code,
                         start_date=e.group.start_date, student_name=e.student_name)


@router.post("", status_code=status.HTTP_201_CREATED, responses=CONFLICT)
async def enroll(request: EnrollmentCreate, key: IdempotencyKey, service: EnrollmentServiceDep) -> EnrollmentOut:
    """Take a seat. Retrying with the same Idempotency-Key gives back the same enrollment."""
    return to_out(await service.enroll(request.group, request.student_name, request.phone, key))


@router.get("/{reference}")
async def get_enrollment(reference: Reference, phone: StudentPhone, service: EnrollmentServiceDep) -> EnrollmentOut:
    return to_out(await service.get_enrollment(reference, phone))


@router.delete("/{reference}", status_code=status.HTTP_204_NO_CONTENT)
async def cancel(reference: Reference, phone: StudentPhone, service: EnrollmentServiceDep) -> None:
    await service.cancel(reference, phone)


@router.post("/{reference}/transfer", responses=CONFLICT)
async def transfer(reference: Reference, request: TransferRequest, phone: StudentPhone,
                   service: EnrollmentServiceDep) -> EnrollmentOut:
    return to_out(await service.transfer(reference, phone, request.group))
