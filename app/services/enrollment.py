import secrets
from datetime import date

import structlog
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.enums import EnrollmentStatus, Track
from app.core.errors import ConflictError, NotFoundError
from app.db.models import Course, Enrollment, Group
from app.repositories.courses import CourseRepository
from app.repositories.enrollments import EnrollmentRepository
from app.repositories.groups import GroupRepository

logger = structlog.get_logger()

FULL = "This group is full. Please choose another one."
TWICE = "This phone number already has a seat in this group."


class EnrollmentService:
    """Courses, groups and enrollments: the center's rules live here.

    Every method that writes starts its transaction first: `async with self.session.begin():`.
    Inside it, everything is saved together at the end, or nothing is.
    """

    def __init__(self, session: AsyncSession, courses: CourseRepository, groups: GroupRepository,
                 enrollments: EnrollmentRepository):
        self.session = session
        self.courses = courses
        self.groups = groups
        self.enrollments = enrollments

    async def list_courses(self, track: Track | None = None) -> list[Course]:
        return await self.courses.list(track)

    async def upcoming_groups(self, course_id: int) -> list[tuple[Group, int]]:
        """Each group that hasn't started, with its free seats (0 means full)."""
        if await self.courses.get(course_id) is None:
            raise NotFoundError(f"There is no course with id {course_id}.")
        rows = await self.groups.upcoming(course_id, date.today())
        return [(group, max(group.capacity - taken, 0)) for group, taken in rows]

    async def find_group(self, code: str) -> Group:
        group = await self.groups.by_code(code)
        if group is None:
            raise NotFoundError(f"There is no group {code}.")
        return group

    async def check_seat(self, group: Group) -> None:
        """Can someone still join this group? Raises if not."""
        if group.start_date <= date.today():
            raise ConflictError("This group has already started. Please choose another one.")
        if await self.groups.seats_taken(group.id) >= group.capacity:
            raise ConflictError(FULL)

    async def enroll(self, code: str, student_name: str, phone: str, idempotency_key: str) -> Enrollment:
        try:
            async with self.session.begin():
                found = await self.find_group(code)
                # 1. Lock the group. Anyone else taking a seat in it waits here until we commit
                group = await self.groups.lock(found.id)

                # 2. A retry of a request we already handled? Give back the same enrollment
                earlier = await self.enrollments.get_by_key(idempotency_key)
                if earlier is not None:
                    return self._same_request(earlier, group.id, phone)

                # 3. Now counting is safe: nobody can take a seat between our count and our insert
                await self.check_seat(group)
                enrollment = Enrollment(
                    reference=f"CC-{secrets.token_hex(3).upper()}",
                    group_id=group.id,
                    student_name=student_name,
                    phone=phone,
                    idempotency_key=idempotency_key,
                )
                self.enrollments.add(enrollment)
        except IntegrityError as error:
            # Either the same key arrived twice at once, or this phone already has a seat here
            earlier = await self.enrollments.get_by_key(idempotency_key)
            if earlier is None:
                raise ConflictError(TWICE) from error
            return self._same_request(earlier, earlier.group_id, phone)

        # Log the reference only: never the student's name or phone
        logger.info("enrolled", reference=enrollment.reference)
        return await self.enrollments.get(enrollment.reference)

    def _same_request(self, earlier: Enrollment, group_id: int, phone: str) -> Enrollment:
        if earlier.group_id != group_id or earlier.phone != phone:
            raise ConflictError("This Idempotency-Key was already used for a different enrollment.")
        return earlier

    async def get_enrollment(self, reference: str, phone: str) -> Enrollment:
        enrollment = await self.enrollments.get(reference)
        # Same answer for "doesn't exist" and "not yours", so nobody can guess references
        if enrollment is None or enrollment.phone != phone:
            raise NotFoundError(f"There is no enrollment {reference} for this phone number.")
        return enrollment

    async def cancel(self, reference: str, phone: str) -> None:
        async with self.session.begin():
            enrollment = await self.enrollments.lock(reference)
            if enrollment is None or enrollment.phone != phone:
                raise NotFoundError(f"There is no enrollment {reference} for this phone number.")
            enrollment.status = EnrollmentStatus.CANCELLED  # cancelling twice is harmless
        logger.info("enrollment_cancelled", reference=reference)

    async def check_transfer(self, enrollment: Enrollment, new_group: Group) -> None:
        if enrollment.status != EnrollmentStatus.BOOKED:
            raise ConflictError("This enrollment was cancelled; please enroll again.")
        old_group = await self.session.get(Group, enrollment.group_id)
        if new_group.course_id != old_group.course_id:
            raise ConflictError("You can only move to another group of the same course.")
        if new_group.id != old_group.id:
            await self.check_seat(new_group)

    async def transfer(self, reference: str, phone: str, code: str) -> Enrollment:
        try:
            async with self.session.begin():
                # 1. Lock the enrollment, then the new group (always in this order)
                enrollment = await self.enrollments.lock(reference)
                if enrollment is None or enrollment.phone != phone:
                    raise NotFoundError(f"There is no enrollment {reference} for this phone number.")
                found = await self.find_group(code)
                new_group = await self.groups.lock(found.id)
                await self.check_transfer(enrollment, new_group)
                # 2. One UPDATE: the old seat is freed and the new one taken at the same moment
                enrollment.group_id = new_group.id
        except IntegrityError as error:
            raise ConflictError(TWICE) from error
        logger.info("enrollment_moved", reference=reference, group=code)
        self.session.expunge_all()  # forget the old copy, so the next line reads the new group
        return await self.enrollments.get(reference)
