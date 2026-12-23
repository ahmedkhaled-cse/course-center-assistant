"""Create the tables, then add the center's courses and their groups.

    uv run python -m app.db.setup

Safe to run again: it never adds the same row twice. Start dates are counted from the first run.
"""
import asyncio
import json
from datetime import date, time, timedelta

from sqlalchemy import func, select, text

from app.core.config import get_settings
from app.db.database import check_database, make_engine, make_sessions
from app.db.models import Base, Course, Group


async def main() -> None:
    settings = get_settings()
    engine = make_engine(settings.DATABASE_URL)
    await check_database(engine)
    async with engine.begin() as connection:
        await connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await connection.run_sync(Base.metadata.create_all)

    courses = json.loads(settings.COURSES_PATH.read_text(encoding="utf-8"))
    async with make_sessions(engine)() as session:
        for c in courses:
            if await session.get(Course, c["id"]) is None:
                session.add(Course(**{k: c[k] for k in ("id", "name", "name_ar", "track", "fee_egp", "keywords")}))
        await session.flush()  # the courses must exist before their groups
        existing = set(await session.scalars(select(Group.code)))
        for c in courses:
            for g in c["groups"]:
                if g["code"] not in existing:
                    session.add(Group(code=g["code"], course_id=c["id"], days=g["days"], capacity=g["capacity"],
                                      start_date=date.today() + timedelta(days=g["starts_in_days"]),
                                      start_time=time.fromisoformat(g["time"])))
        await session.commit()
        course_count = await session.scalar(select(func.count()).select_from(Course))
        group_count = await session.scalar(select(func.count()).select_from(Group))
    await engine.dispose()
    print(f"Database ready: {course_count} courses, {group_count} groups.")


if __name__ == "__main__":
    asyncio.run(main())
