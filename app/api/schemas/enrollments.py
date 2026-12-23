from datetime import date

from pydantic import BaseModel, Field

from app.core.enums import EnrollmentStatus

# An Egyptian mobile number: 010, 011, 012 or 015, then 8 digits
PHONE_PATTERN = r"^01[0125][0-9]{8}$"
REFERENCE_PATTERN = r"^CC-[0-9A-F]{6}$"
GROUP_PATTERN = r"^[A-Za-z]{2,4}-[0-9]{1,2}$"
IDEMPOTENCY_KEY_PATTERN = r"^[A-Za-z0-9-]{8,64}$"
# PostgreSQL text can't hold the zero byte, so refuse it here (422) instead of crashing on insert (500)
NO_NUL_PATTERN = r"^[^\x00]*$"


class EnrollmentCreate(BaseModel):
    group: str = Field(pattern=GROUP_PATTERN, examples=["PY-1"])
    student_name: str = Field(min_length=2, max_length=80, pattern=NO_NUL_PATTERN, examples=["Ahmed Hassan"])
    phone: str = Field(pattern=PHONE_PATTERN, examples=["01012345678"])


class TransferRequest(BaseModel):
    group: str = Field(pattern=GROUP_PATTERN, examples=["PY-2"])


class EnrollmentOut(BaseModel):
    """What the student gets back. The phone number is never sent back."""
    reference: str
    status: EnrollmentStatus
    course: str
    group: str
    start_date: date
    student_name: str
