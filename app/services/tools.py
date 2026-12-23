"""The agent's six tools: a form for each one's arguments, and the code that runs it."""
import json
import time
from dataclasses import dataclass
from datetime import date

import structlog
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.schemas.enrollments import GROUP_PATTERN, NO_NUL_PATTERN, PHONE_PATTERN, REFERENCE_PATTERN
from app.core.config import Settings
from app.core.enums import ChangeAction, ToolName
from app.core.errors import AppError
from app.db.models import Course, Group
from app.providers.llm.openai_compatible import ToolCall
from app.services.answer import source_label
from app.services.enrollment import EnrollmentService
from app.services.matching import best_matches
from app.services.search import SearchService

logger = structlog.get_logger()

GROUP = "A group code from check_groups, like PY-1"


# ===== The contracts: one form per tool. The docstring and the descriptions are what the model reads =====

class SearchCenterDocs(BaseModel):
    """Search the center's documents: what each course teaches, payment, refunds, certificates, address, rules."""
    question: str = Field(min_length=2, max_length=300, description="What to look for, in the student's words")


class ListCourses(BaseModel):
    """List all the center's courses: name, track and fee in EGP."""


class CheckGroups(BaseModel):
    """The coming groups of one course: start date, days, time and free seats."""
    course: str = Field(min_length=2, max_length=80,
                        description="The course in the student's own words, Arabic or English, like python or بايثون")


class Enroll(BaseModel):
    """Take a seat for the student in a group. The student is asked to confirm before anything is saved."""
    group: str = Field(pattern=GROUP_PATTERN, description=GROUP)
    student_name: str = Field(min_length=2, max_length=80, pattern=NO_NUL_PATTERN, description="The student's full name")
    phone: str = Field(pattern=PHONE_PATTERN, description="Egyptian mobile number, 11 digits, like 01012345678")


class GetEnrollment(BaseModel):
    """Look up an enrollment by its reference and the phone number that made it."""
    reference: str = Field(pattern=REFERENCE_PATTERN, description="Like CC-3F9A1C")
    phone: str = Field(pattern=PHONE_PATTERN, description="The phone number used to enroll")


class CancelOrTransfer(BaseModel):
    """Cancel an enrollment, or move it to another group of the same course. The student confirms first."""
    reference: str = Field(pattern=REFERENCE_PATTERN, description="Like CC-3F9A1C")
    phone: str = Field(pattern=PHONE_PATTERN, description="The phone number used to enroll")
    action: ChangeAction = Field(description="cancel, or transfer")
    new_group: str | None = Field(default=None, pattern=GROUP_PATTERN, description="For transfer only. " + GROUP)


def without_refs(schema: dict) -> dict:
    """Put each shared definition ("$defs") where it is used ("$ref"). Not every server follows references."""
    definitions = schema.pop("$defs", {})

    def resolve(node):
        if isinstance(node, dict):
            if "$ref" in node:
                return resolve(definitions[node["$ref"].split("/")[-1]])
            return {key: resolve(value) for key, value in node.items()}
        if isinstance(node, list):
            return [resolve(item) for item in node]
        return node

    return resolve(schema)


@dataclass(frozen=True)
class Tool:
    """One thing the model may ask for: its name, the form for its arguments, and whether it changes anything."""
    name: ToolName
    form: type[BaseModel]
    writes: bool = False  # True: it runs only after the student says yes

    def spec(self) -> dict:
        return {"type": "function", "function": {
            "name": self.name, "description": self.form.__doc__,
            "parameters": without_refs(self.form.model_json_schema())}}


TOOLS = {
    tool.name: tool
    for tool in [
        Tool(ToolName.SEARCH_CENTER_DOCS, SearchCenterDocs),
        Tool(ToolName.LIST_COURSES, ListCourses),
        Tool(ToolName.CHECK_GROUPS, CheckGroups),
        Tool(ToolName.ENROLL, Enroll, writes=True),
        Tool(ToolName.GET_ENROLLMENT, GetEnrollment),
        Tool(ToolName.CANCEL_OR_TRANSFER, CancelOrTransfer, writes=True),
    ]
}
SPECS = [tool.spec() for tool in TOOLS.values()]


class ToolError(AppError):
    """The model called a tool the wrong way. The message goes back to the model, so it can fix the call."""

    code = "tool_error"


PRIVATE = {"student_name", "phone"}  # never in the log


def masked(arguments: str) -> str:
    try:
        values = json.loads(arguments)
    except json.JSONDecodeError:
        return "(not JSON)"
    return json.dumps({k: "***" if k in PRIVATE else v for k, v in values.items()}, ensure_ascii=False)


def parse(call: ToolCall) -> BaseModel:
    """Check the model's arguments with the tool's form, like FastAPI checks a request body."""
    tool = TOOLS.get(call.name)
    if tool is None:
        raise ToolError(f"There is no tool called {call.name}. The tools are: {', '.join(TOOLS)}.")
    try:
        return tool.form.model_validate_json(call.arguments or "{}")
    except ValidationError as error:
        problems = "; ".join(f"{'.'.join(map(str, p['loc'])) or 'arguments'}: {p['msg']}" for p in error.errors())
        raise ToolError(f"Wrong arguments for {call.name}: {problems}") from error


def as_json(result: dict) -> str:
    return json.dumps(result, ensure_ascii=False, default=str)


def group_text(course: Course, group: Group, language: str = "en") -> str:
    """A group as a person reads it: 'Python Basics · PY-1 · starts 2026-12-28 · 18:00'."""
    name, starts = (course.name_ar, "تبدأ") if language == "ar" else (course.name, "starts")
    return f"{name} · {group.code} · {starts} {group.start_date.isoformat()} · {group.start_time:%H:%M}"


CONFIRM = {
    "en": 'Please confirm: {change}. Reply "yes" to go ahead, or tell me what to change.',
    "ar": 'من فضلك أكّد: {change}. اكتب "نعم" للمتابعة، أو أخبرني بما تريد تغييره.',
}
VERBS = {"en": {"enroll": "enroll", "cancel": "cancel", "move": "move"},
         "ar": {"enroll": "تسجيل", "cancel": "إلغاء", "move": "نقل"}}
LABELS = {
    "en": {"action": "Change", "group": "Group", "from": "From", "to": "To", "student": "Student",
           "phone": "Phone", "reference": "Reference", "fee": "Fee (EGP)"},
    "ar": {"action": "التغيير", "group": "المجموعة", "from": "من", "to": "إلى", "student": "الطالب",
           "phone": "الهاتف", "reference": "رقم التسجيل", "fee": "المصاريف (جنيه)"},
}


class CenterTools:
    """Runs the model's tool calls with our own services. Every result, good or bad, is JSON the model can read."""

    def __init__(self, session: AsyncSession, enrollment: EnrollmentService, search: SearchService,
                 settings: Settings):
        self.session = session
        self.enrollment = enrollment
        self.search = search
        self.settings = settings

    async def run(self, call: ToolCall) -> str:
        """Run one tool call. A mistake becomes {"error": ...} for the model to read, never a crash."""
        start = time.perf_counter()
        try:
            args = parse(call)
            result = await getattr(self, call.name)(args, call.id)
        except AppError as error:
            result = {"error": error.message}
        finally:
            await self.end_reads()
        outcome = f"error: {result['error']}" if "error" in result else "ok"
        logger.info("tool_run", tool=call.name, arguments=masked(call.arguments), outcome=outcome,
                    seconds=round(time.perf_counter() - start, 2))
        return as_json(result)

    async def end_reads(self) -> None:
        # A read leaves a transaction open. A write must start its own, so we end the reads first
        await self.session.commit()

    async def search_center_docs(self, args: SearchCenterDocs, call_id: str) -> dict:
        result = await self.search.search(args.question, self.settings.SEARCH_TOP_K)
        if not result.hits:
            return {"found": False, "message": "No center document answers this."}
        evidence = [{"source": source_label(hit.chunk), "text": hit.chunk.text} for hit in result.hits]
        return {"found": True, "evidence": evidence}

    async def list_courses(self, args: ListCourses, call_id: str) -> dict:
        courses = await self.enrollment.list_courses()
        return {"courses": [
            {"name": c.name, "name_ar": c.name_ar, "track": c.track, "fee_egp": c.fee_egp} for c in courses
        ]}

    async def check_groups(self, args: CheckGroups, call_id: str) -> dict:
        courses = await self.enrollment.list_courses()
        found = best_matches(courses, args.course)
        if len(found) != 1:
            names = "; ".join(c.name for c in courses)
            raise ToolError(f"No single course matches {args.course!r}. The courses are: {names}. "
                            "This is not the same as 'full': ask the student which course they mean.")
        course = found[0]
        rows = await self.enrollment.upcoming_groups(course.id)
        groups = [{"group": g.code, "start_date": g.start_date.isoformat(), "days": g.days,
                   "time": f"{g.start_time:%H:%M}", "free_seats": free} for g, free in rows]
        return {"course": course.name, "fee_egp": course.fee_egp, "groups": groups}

    async def enroll(self, args: Enroll, call_id: str) -> dict:
        await self.end_reads()
        done = await self.enrollment.enroll(args.group, args.student_name, args.phone, idempotency_key=call_id)
        return {"enrolled": True, "reference": done.reference,
                "group": group_text(done.group.course, done.group)}

    async def get_enrollment(self, args: GetEnrollment, call_id: str) -> dict:
        found = await self.enrollment.get_enrollment(args.reference, args.phone)
        return {"reference": found.reference, "status": found.status, "student_name": found.student_name,
                "group": group_text(found.group.course, found.group)}

    async def cancel_or_transfer(self, args: CancelOrTransfer, call_id: str) -> dict:
        if args.action == ChangeAction.CANCEL:
            await self.enrollment.cancel(args.reference, args.phone)
            return {"cancelled": True, "reference": args.reference}
        if args.new_group is None:
            raise ToolError("To transfer, give new_group (from check_groups).")
        await self.end_reads()
        moved = await self.enrollment.transfer(args.reference, args.phone, args.new_group)
        return {"moved": True, "reference": moved.reference,
                "group": group_text(moved.group.course, moved.group)}

    # ===== Before a change: what exactly will happen, read from the database, not from the model's words =====

    async def preview(self, call: ToolCall, language: str) -> dict:
        """The change in the student's language, its rows for the confirmation card, and the exact arguments."""
        verb, label = VERBS[language], LABELS[language]
        try:
            args = parse(call)
            if call.name == ToolName.ENROLL:
                group = await self.enrollment.find_group(args.group)
                await self.enrollment.check_seat(group)
                text = group_text(group.course, group, language)
                change = f"{verb['enroll']} {text} · {args.student_name} · {args.phone}"
                rows = [[label["action"], verb["enroll"]], [label["group"], text],
                        [label["fee"], str(group.course.fee_egp)],
                        [label["student"], args.student_name], [label["phone"], args.phone]]
            else:
                current = await self.enrollment.get_enrollment(args.reference, args.phone)
                old = group_text(current.group.course, current.group, language)
                if args.action == ChangeAction.CANCEL:
                    change = f"{verb['cancel']} {args.reference} ({old})"
                    rows = [[label["action"], verb["cancel"]], [label["reference"], args.reference],
                            [label["group"], old]]
                else:
                    if args.new_group is None:
                        raise ToolError("To transfer, give new_group (from check_groups).")
                    group = await self.enrollment.find_group(args.new_group)
                    await self.enrollment.check_transfer(current, group)
                    new = group_text(group.course, group, language)
                    change = f"{verb['move']} {args.reference}: {old} → {new}"
                    rows = [[label["action"], verb["move"]], [label["reference"], args.reference],
                            [label["from"], old], [label["to"], new]]
        except AppError as error:
            logger.info("tool_error", tool=call.name, arguments=masked(call.arguments), error=error.message)
            return {"error": error.message}
        finally:
            await self.end_reads()
        logger.info("tool_waiting_for_yes", tool=call.name, arguments=masked(call.arguments))
        return {"confirm": CONFIRM[language].format(change=change), "details": rows,
                "arguments": args.model_dump_json()}
