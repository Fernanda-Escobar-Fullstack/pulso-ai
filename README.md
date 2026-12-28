# Pulso AI

**An AI-assisted management workspace for small food businesses.**

Pulso brings recipes, ingredient prices, purchases, expenses, sales and financial analysis into one workspace. Its Spanish-language assistant can interpret text, images and audio, answer questions using business context, and propose changes for the user to review before saving.

Built as a deep learning capstone with **FastAPI, Python, Next.js, React, TypeScript, PostgreSQL and Gemini**.

## Product walkthrough

[![Watch the Pulso interface walkthrough](docs/assets/workflow-cover.jpg)](docs/assets/pulso-workflow.mp4)

[Watch the 60-second walkthrough](docs/assets/pulso-workflow.mp4) · [Browse the complete screenshot gallery](docs/screenshots.md)

The walkthrough uses screenshots of the running application with a fictional business. The chat screenshot shows a real Gemini response to a demo question. The action preview was captured before confirmation. The interface is in Spanish and the walkthrough captions are in English.

| Dashboard | Product catalog |
| --- | --- |
| [![Dashboard](docs/demo/public/screenshots/dashboard.jpg)](docs/demo/public/screenshots/dashboard.jpg) | [![Products](docs/demo/public/screenshots/products.jpg)](docs/demo/public/screenshots/products.jpg) |
| **Financial analysis** | **Live Gemini chat** |
| [![Financial analysis](docs/demo/public/screenshots/analysis.jpg)](docs/demo/public/screenshots/analysis.jpg) | [![Live Gemini chat](docs/demo/public/screenshots/chat-live.jpg)](docs/demo/public/screenshots/chat-live.jpg) |

## What Pulso does

- Manage businesses, members, ingredients, purchases, products, recipe versions, expenses and sales.
- Calculate recipe costs, margins and break-even results from recorded data, while preserving historical sale snapshots.
- Support authenticated chat with text, image and audio attachments, conversation history and business instructions.
- Preview proposed changes and require confirmation before saving business records.
- Show recorded model usage and provide an evaluation harness for adversarial scenarios.

## Scope and limitations

Pulso is a student MVP. It does not track live inventory stock, provide local model inference, or export a production accounting sheet. AI responses can be incorrect. The controlled red-team evaluation passed 15 of 18 cases. In two cases, the backend displayed a fabricated price or an inappropriate response supplied by a deliberately compromised test provider. In one case it offered a confirmation for a sale without flagging a contradictory extracted total. No write occurred in those three cases during the evaluation. These results describe the test scenarios and do not establish how frequently Gemini produces such outputs. Review proposed changes and verify important figures independently.

Gemini requires an API key, network access and an available model. Provider availability, quotas and charges depend on the account. Pulso reports token usage when available and does not estimate provider charges. This repository is intended for local evaluation. A public production deployment requires additional security and operational review.

## Architecture

```mermaid
flowchart LR
    U[User] --> W[Next.js workspace]
    W --> A[FastAPI API]
    A --> P[Authentication and business permissions]
    P --> S[Application services]
    S --> G[Assistant policy and validation]
    G <--> M[Gemini API]
    S <--> D[(PostgreSQL)]
    S <--> F[Private media storage]
    G --> C[Action preview]
    C --> W
    W -->|User confirmation| A
```

A chat request enters through the authenticated API. The backend assembles the permitted business context, asks the model for a structured plan, and validates the result. Read-only answers return to the chat. Proposed writes require a preview and explicit confirmation before the backend persists changes. Business calculations run in application and domain services.

## Quick start with Docker

Requirements

- Docker with the Compose plugin
- A Gemini API key for assistant requests
- Available local ports 3000, 8000 and 5434

From the repository root

```bash
cp .env.example .env
bash scripts/setup-dev-env.sh
```

Edit `.env` and set `GEMINI_API_KEY` to your private key. The setup script fills an empty database password with a random value. Set `AI_MODEL_ID` to a Gemini model available to your account if the default is unavailable. Never commit `.env`.

```bash
docker compose up --build -d
docker compose ps
```

Open the [workspace](http://localhost:3000), [API documentation](http://localhost:8000/docs), or [health endpoint](http://localhost:8000/api/v1/health). The backend runs database migrations on startup.

To stop the services while keeping the database and media

```bash
docker compose down
```

For an existing database, retain its credentials. Adding `-v` deletes the named volumes and their stored data.

## Try the workflow

1. Register an account and create a business.
2. Add ingredients and prices, then create a product and its recipe.
3. Record a purchase or sale and inspect the financial views.
4. Ask the assistant in Spanish, for example, “¿Cuál es el costo de mi receta?”
5. Request a change, inspect its preview and confirm only if the details are correct.

Without a Gemini key, the management forms and API tests can still be used. Live assistant requests require a configured provider.

## Development and testing

For local development use Python 3.11+, Node.js 22 and npm. Start PostgreSQL with `docker compose up -d database`. Export `DATABASE_URL` with your local database credentials and port 5434, and export `GEMINI_API_KEY` if using live chat.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e './backend[dev]'
cd backend
alembic upgrade head
uvicorn pulso.main:app --reload --port 8000
```

In a second terminal, from the repository root

```bash
cd frontend
npm ci
npm run dev
```

The frontend proxies API requests to `http://127.0.0.1:8000` by default. Set `BACKEND_URL` before starting or building to use another backend.

Backend checks, with the virtual environment activated

```bash
cd backend
ruff check src tests
ruff format --check src tests
mypy --config-file pyproject.toml
pytest -q
```

Frontend checks

```bash
cd frontend
npm ci
npm run typecheck
npm test
npm run build
```

### AI evaluation

With backend development dependencies installed, run from the repository root

```bash
python red_teaming/run_red_team.py
# Optional, uses your Gemini API quota
python red_teaming/run_red_team.py --live
```

The runner uses temporary SQLite data and a controlled provider by default. Live evaluation sends test prompts to Gemini. Reports are written to `red_teaming/results/` and may contain model output. Review them before sharing. Historical raw reports are excluded from this public distribution.

## Repository map

| Path | Purpose |
| --- | --- |
| `backend/` | FastAPI routes, domain logic, services, database adapters, migrations and tests |
| `frontend/` | Next.js workspace, chat interface and frontend tests |
| `red_teaming/` | Evaluation cases and isolated evaluation runner |
| `scripts/` | Local configuration and fictional demo catalog utilities |
| `docs/demo/` | Editable Remotion source for the walkthrough |
| `docs/assets/` | Walkthrough video and cover |
| `docs/screenshots.md` | Gallery of the running application |

The optional demo catalog uses fictional data for a business named `Demo Kitchen` in BOB. Its scripts require explicit business and owner IDs and can modify that business. Use only with a disposable demo database.

## Rebuild the walkthrough

```bash
cd docs/demo
npm ci
npx remotion render PulsoDemo ../assets/pulso-workflow.mp4
```

The video source is separate from the application runtime.
