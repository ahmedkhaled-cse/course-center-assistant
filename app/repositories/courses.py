from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import Track
from app.db.models import Course


class CourseRepository:
    """Every database question about courses."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def list(self, track: Track | None = None) -> list[Course]:
        query = select(Course).order_by(Course.id)
        if track is not None:
            query = query.where(Course.track == track)
        return list(await self.session.scalars(query))

    async def get(self, course_id: int) -> Course | None:
        return await self.session.get(Course, course_id)
