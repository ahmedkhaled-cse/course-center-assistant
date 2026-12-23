# app/api/dependencies.py
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.repositories.chunks import ChunkRepository
from app.repositories.conversations import ConversationRepository
from app.repositories.courses import CourseRepository
from app.repositories.documents import DocumentRepository
from app.repositories.enrollments import EnrollmentRepository
from app.repositories.groups import GroupRepository
from app.services.agent import AgentService
from app.services.answer import AnswerService
from app.services.enrollment import EnrollmentService
from app.services.ingestion import IngestionService
from app.services.search import SearchService
from app.services.tools import CenterTools


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    """One database session per request, closed when the request ends (whatever happened)."""
    async with request.app.state.sessions() as session:
        yield session


async def get_memory_session(request: Request) -> AsyncIterator[AsyncSession]:
    """A second session, only for the chat's memory (Session 9). Saving messages never mixes with an enrollment."""
    async with request.app.state.sessions() as session:
        yield session


SettingsDep = Annotated[Settings, Depends(get_settings)]
SessionDep = Annotated[AsyncSession, Depends(get_session)]
MemorySessionDep = Annotated[AsyncSession, Depends(get_memory_session)]


def get_enrollment_service(session: SessionDep) -> EnrollmentService:
    return EnrollmentService(session, CourseRepository(session), GroupRepository(session),
                             EnrollmentRepository(session))


EnrollmentServiceDep = Annotated[EnrollmentService, Depends(get_enrollment_service)]


def get_ingestion_service(request: Request, session: SessionDep, settings: SettingsDep) -> IngestionService:
    state = request.app.state
    return IngestionService(state.files, DocumentRepository(session), state.embeddings, session, settings)


def get_search_service(request: Request, session: SessionDep, settings: SettingsDep) -> SearchService:
    # The two models are loaded once at startup and shared; the repository is per request
    state = request.app.state
    return SearchService(ChunkRepository(session), state.embeddings, state.reranker, settings)


SearchServiceDep = Annotated[SearchService, Depends(get_search_service)]


def get_answer_service(request: Request, search: SearchServiceDep, settings: SettingsDep) -> AnswerService:
    # Search is per request; the model's client and the prompt were made once, at startup
    state = request.app.state
    return AnswerService(search, state.llm, state.answer_prompt, settings)


def get_agent_service(
    request: Request,
    session: SessionDep,
    enrollment: EnrollmentServiceDep,
    search: SearchServiceDep,
    memory: MemorySessionDep,
    settings: SettingsDep,
) -> AgentService:
    # The tools use this request's session and services; the memory has its own session
    state = request.app.state
    tools = CenterTools(session, enrollment, search, settings)
    return AgentService(state.llm, state.agent_prompt, tools, ConversationRepository(memory), settings)


# Short names for "give me this object" in a route's parameters
AgentServiceDep = Annotated[AgentService, Depends(get_agent_service)]
AnswerServiceDep = Annotated[AnswerService, Depends(get_answer_service)]
IngestionServiceDep = Annotated[IngestionService, Depends(get_ingestion_service)]
