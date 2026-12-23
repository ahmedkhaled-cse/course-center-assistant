# 🎓 Course Center Assistant

An agentic RAG assistant for **Future Skills Center** (a fictional training center). Students ask in Arabic or English; it answers from the center's documents with sources, shows groups and free seats from the database, and enrolls only after an explicit "yes".

> Built on the architecture and code of the course lab project [OmarAmir2001/clinic-assistant](https://github.com/OmarAmir2001/clinic-assistant) (AI Engineering with Python), adapted to a new domain with the help of an AI assistant.

## What is different from the lab project
- New domain: courses, groups and enrollments instead of doctors, time slots and appointments.
- A group has **many seats**: the group row is locked, seats are counted, then the enrollment is inserted.
- One phone number can hold only one active seat in a group.
- Course matching is data-driven (`keywords` in `data/courses.json`) and normalizes Arabic spelling.
- A tool error says it is not the same as "full", so the model asks instead of guessing.

## Stack
Python 3.13, uv, FastAPI, PostgreSQL 17 + pgvector, SQLAlchemy async, hybrid search (multilingual-e5 + full text + reranker), Streamlit, any OpenAI-compatible LLM.

## Run
You need Python 3.13, [uv](https://docs.astral.sh/uv/) and Docker. Copy `.env.example` to `.env`, put your API key and a database password.

```bash
docker compose up -d db
uv run python -m app.db.setup
uv run fastapi dev                       # terminal 1: http://localhost:8000/docs
uv run python -m labs.upload_docs        # terminal 2: once, after the API is up
uv run python -m streamlit run ui/app.py # http://localhost:8501
```

The first API start downloads the search models (about 2.7 GB).

## Check
```bash
uv run --with pytest python -m pytest
uv run python -m labs.rush          # 20 requests for 3 seats
uv run python -m labs.search_eval   # search quality
uv run python -m labs.threshold     # re-check RERANK_THRESHOLD on these documents
uv run python -m labs.trace         # read the last conversation step by step
```

## Demo script
1. `لو لغيت الكورس هسترجع فلوسي؟` (document question, open Sources)
2. `Are there free seats in the Python course?` (schedule question)
3. `Enroll me in PY-1. My name is Ahmed Ali, 01012345678` then `yes`
