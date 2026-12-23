# app/core/enums.py
from enum import StrEnum


class LogFormat(StrEnum):
    """How each log line looks."""
    CONSOLE = "console"  # coloured and easy to read, for development
    JSON = "json"        # one JSON object per line, for log tools in production


class LogLevel(StrEnum):
    """How much the app writes to its log."""
    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"


class Role(StrEnum):
    """Who is speaking in a conversation with the model."""
    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"  # a tool's result, sent back to the model (Session 9)


class Track(StrEnum):
    """The center's study tracks."""
    PROGRAMMING = "programming"
    DATA = "data"
    DESIGN = "design"
    LANGUAGES = "languages"


class DocumentType(StrEnum):
    """The only kinds of file the center may upload (an allowlist)."""
    PDF = "pdf"
    TXT = "txt"
    MD = "md"


class EnrollmentStatus(StrEnum):
    """Where an enrollment stands. A cancelled one stays in the table, so its history is kept."""
    BOOKED = "booked"
    CANCELLED = "cancelled"


class ToolName(StrEnum):
    """The six things the agent may ask our code to do."""
    SEARCH_CENTER_DOCS = "search_center_docs"
    LIST_COURSES = "list_courses"
    CHECK_GROUPS = "check_groups"
    ENROLL = "enroll"
    GET_ENROLLMENT = "get_enrollment"
    CANCEL_OR_TRANSFER = "cancel_or_transfer"


class ChangeAction(StrEnum):
    """What cancel_or_transfer should do with an enrollment."""
    CANCEL = "cancel"
    TRANSFER = "transfer"


class EventKind(StrEnum):
    """What the agent tells the student while it works (Session 10). Each one is an SSE event name."""
    STATUS = "status"  # what it is doing now: "Looking up free times..."
    TOKEN = "token"  # a piece of the answer, as the model writes it
    SOURCES = "sources"  # the center documents it read
    CONFIRM = "confirm"  # a change waiting for the student's yes, with its details
    CHANGED = "changed"  # a change that was made: booked, cancelled, moved
    DONE = "done"  # the whole reply: the last event
    ERROR = "error"  # something went wrong: the last event
