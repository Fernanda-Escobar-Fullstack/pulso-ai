# Pulso backend

I use FastAPI, Python 3.11+, SQLAlchemy, Alembic, and PostgreSQL. I separate API routes, application services, domain rules, and infrastructure inside `src/pulso`.

I handle login, business permissions, purchases, ingredient prices, versioned recipes, expenses, sales, files, and chat. I calculate money with Decimal values and keep historical sale snapshots. I use Gemini through a model adapter; business writes need confirmation.

## Run with Docker

From the repository root, I copy `.env.example` to `.env` if needed and set my private database password and Gemini key. I keep existing database credentials when data already exists. Then I run:

```bash
docker compose up --build -d database backend
```

I open [Swagger](http://localhost:8000/docs) or the [health endpoint](http://localhost:8000/api/v1/health). The backend runs migrations before starting. PostgreSQL uses port **5434** on my machine and **5432** inside Compose.

## Run Python locally

From the repository root, I create the development environment:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e './backend[dev]'
docker compose up -d database
```

I export `DATABASE_URL` with my PostgreSQL credentials and host port 5434. I also export `GEMINI_API_KEY`. Alembic reads the process environment, so a value only in `.env` is not enough for migrations. From `backend/`, I run:

```bash
../.venv/bin/alembic upgrade head
../.venv/bin/uvicorn pulso.main:app --reload --port 8000
```

I stop a Docker backend before using its port for local Python.

## Configuration and checks

I configure the provider in the process environment or local `.env`. My application defaults are `AI_MODEL_ID=gemini-3.5-flash-lite`, `AI_TEMPERATURE=0.2`, `AI_MAX_OUTPUT_TOKENS=1024`, and `AI_CONTEXT_MESSAGES=20`. Business owners can edit business instructions, not these model parameters or the base safety rules.

From `backend/`, I run:

```bash
../.venv/bin/ruff check src tests
../.venv/bin/ruff format --check src tests
../.venv/bin/mypy --config-file pyproject.toml
../.venv/bin/pytest -q
```

I keep secrets out of Git. I preserve database and media volumes when stopping containers. I document architecture, backup steps, and known safety limits in the [project overview](../README.md) and project documentation.
