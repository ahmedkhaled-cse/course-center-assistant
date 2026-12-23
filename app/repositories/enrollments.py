from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.db.models import Enrollment, Group

# Load the group and its course in the same query: in async code nothing may be loaded "later, by surprise"
WITH_GROUP_AND_COURSE = joinedload(Enrollment.group).joinedload(Group.course)


class EnrollmentRepository:
    """Every database question about enrollments."""

    def __init__(self, session: AsyncSession):
        self.session = session

    def add(self, enrollment: Enrollment) -> None:
        self.session.add(enrollment)  # saved when the transaction commits

    async def get(self, reference: str) -> Enrollment | None:
        query = select(Enrollment).where(Enrollment.reference == reference).options(WITH_GROUP_AND_COURSE)
        return await self.session.scalar(query)

    async def get_by_key(self, idempotency_key: str) -> Enrollment | None:
        query = select(Enrollment).where(Enrollment.idempotency_key == idempotency_key).options(WITH_GROUP_AND_COURSE)
        return await self.session.scalar(query)

    async def lock(self, reference: str) -> Enrollment | None:
        query = select(Enrollment).where(Enrollment.reference == reference).with_for_update()
        return await self.session.scalar(query)
