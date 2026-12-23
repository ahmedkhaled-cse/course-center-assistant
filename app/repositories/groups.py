from datetime import date

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.core.enums import EnrollmentStatus
from app.db.models import Enrollment, Group


class GroupRepository:
    """Every database question about groups and their seats."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def upcoming(self, course_id: int, today: date) -> list[tuple[Group, int]]:
        """The course's groups that haven't started, each with the number of seats taken."""
        # LEFT OUTER JOIN keeps the empty groups too: their count is 0
        query = (
            select(Group, func.count(Enrollment.id))
            .outerjoin(
                Enrollment,
                (Enrollment.group_id == Group.id) & (Enrollment.status == EnrollmentStatus.BOOKED),
            )
            .where(Group.course_id == course_id, Group.start_date > today)
            .group_by(Group.id)
            .order_by(Group.start_date, Group.start_time)
        )
        return [(group, taken) for group, taken in await self.session.execute(query)]

    async def by_code(self, code: str) -> Group | None:
        query = select(Group).where(Group.code == code.upper()).options(joinedload(Group.course))
        return await self.session.scalar(query)

    async def lock(self, group_id: int) -> Group | None:
        # SELECT ... FOR UPDATE: everyone who wants a seat in this group waits here, one at a time
        return await self.session.scalar(select(Group).where(Group.id == group_id).with_for_update())

    async def seats_taken(self, group_id: int) -> int:
        query = select(func.count(Enrollment.id)).where(
            Enrollment.group_id == group_id, Enrollment.status == EnrollmentStatus.BOOKED
        )
        return await self.session.scalar(query)
