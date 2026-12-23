# app/db/models.py
"""The center's seven tables, written as Python classes. SQLAlchemy turns each class into a table."""
import uuid
from datetime import date, datetime, time

from pgvector.sqlalchemy import Vector
from sqlalchemy import CheckConstraint, Computed, DateTime, ForeignKey, Index, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

# The embedding model's vector size. It must match the model in settings: the app checks at startup.
EMBEDDING_DIM = 384
# Words for keyword search, from English and Arabic: each language drops its own stop words and stems its own words
WORDS = "to_tsvector('english', text) || to_tsvector('arabic', text)"


class Base(DeclarativeBase):
    """Every table class inherits from Base, so SQLAlchemy knows all of them."""


# ===== Knowledge: the documents from Session 4, and their chunks =====

class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (CheckConstraint("type IN ('pdf', 'txt', 'md')", name="document_type"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True)
    name: Mapped[str]
    type: Mapped[str]
    stored_as: Mapped[str]  # our random file name on disk (Session 6)
    size_bytes: Mapped[int]  # (Session 6)
    sha256: Mapped[str] = mapped_column(unique=True)  # the same file can't be stored twice
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Chunk(Base):
    __tablename__ = "chunks"
    __table_args__ = (
        # HNSW: a graph index that finds the nearest vectors without comparing against every row
        Index("chunks_embedding_hnsw", "embedding", postgresql_using="hnsw",
              postgresql_ops={"embedding": "vector_cosine_ops"}),
        # GIN: an inverted index, word -> the chunks that contain it
        Index("chunks_words_gin", "words", postgresql_using="gin"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)  # the database numbers them: 1, 2, 3 ...
    document_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"))
    position: Mapped[int]  # 0, 1, 2 ... inside its document
    text: Mapped[str]
    page: Mapped[int | None]  # "| None": this column may be empty
    section: Mapped[str | None]
    looks_broken: Mapped[bool] = mapped_column(default=False)  # broken Arabic from a bad PDF (Session 6)
    # Its meaning, as 384 numbers (Session 7). deferred: not loaded unless we ask for it
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_DIM), deferred=True)
    # Its words, for keyword search. PostgreSQL computes it from `text` on every insert or update
    words: Mapped[str] = mapped_column(TSVECTOR, Computed(WORDS, persisted=True), deferred=True)

    document: Mapped[Document] = relationship()  # chunk.document: which file it came from (Session 7)


# ===== Enrollment: courses, their groups (with limited seats), and enrollments =====

class Course(Base):
    __tablename__ = "courses"
    __table_args__ = (CheckConstraint("fee_egp > 0", name="positive_fee"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)  # the ids from courses.json
    name: Mapped[str]
    name_ar: Mapped[str]
    track: Mapped[str]
    fee_egp: Mapped[int]
    keywords: Mapped[str]  # the words students use for this course, English and Arabic


class Group(Base):
    """One run of a course: when it starts, when it meets, and how many seats it has."""

    __tablename__ = "course_groups"
    __table_args__ = (CheckConstraint("capacity > 0", name="positive_capacity"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(unique=True)  # what the student sees, like PY-1
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id"))
    start_date: Mapped[date]
    days: Mapped[str]  # like "Saturday & Tuesday"
    start_time: Mapped[time]
    capacity: Mapped[int]

    course: Mapped[Course] = relationship()


class Enrollment(Base):
    __tablename__ = "enrollments"
    __table_args__ = (
        CheckConstraint("status IN ('booked', 'cancelled')", name="enrollment_status"),
        # One phone holds at most ONE active seat in a group. Cancelled ones don't count.
        Index("one_seat_per_phone", "group_id", "phone", unique=True, postgresql_where=text("status = 'booked'")),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    reference: Mapped[str] = mapped_column(unique=True)  # what the student sees, like CC-3F9A1C
    group_id: Mapped[int] = mapped_column(ForeignKey("course_groups.id"), index=True)
    student_name: Mapped[str]
    phone: Mapped[str]
    status: Mapped[str] = mapped_column(default="booked")
    idempotency_key: Mapped[str | None] = mapped_column(unique=True)  # one enrollment per request key

    group: Mapped[Group] = relationship()


# ===== Chat: conversations and their messages (the agent's memory, Session 9) =====

class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # A change the student was asked to confirm, waiting for their "yes": {"id", "tool", "arguments", "confirm"}
    pending_action: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))  # None: SQL NULL, not JSON null


class Message(Base):
    """One message, stored exactly as the model saw it, so the next turn can send it again."""

    __tablename__ = "messages"
    __table_args__ = (CheckConstraint("role IN ('user', 'assistant', 'tool')", name="message_role"),)

    id: Mapped[int] = mapped_column(primary_key=True)  # also their order in the conversation
    conversation_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"))
    role: Mapped[str]
    content: Mapped[str] = mapped_column(default="")
    tool_calls: Mapped[list | None] = mapped_column(JSONB(none_as_null=True))  # the tools the model asked for
    tool_call_id: Mapped[str | None]  # which call this result answers (tool messages)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
