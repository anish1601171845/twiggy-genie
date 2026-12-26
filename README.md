# Twiggy Genie — Your AI Food Companion

**You Crave. Genie Finds. You Confirm.**

Twiggy Genie is a full-stack, agentic food-ordering platform. You can order in plain English, Hindi, Hinglish or Telugu, either through Genie's own web app or through any MCP-compatible assistant such as Claude, Cursor or MCP Inspector. All of them call the same remote MCP server, and the backend enforces the same deterministic rules for every client: diet, allergens, budget, hours, a secure confirmation step and high-value approval.

![Genie preview](docs/screenshots/03-genie-preview.png)

| Landing | Order tracking | Mobile cart |
|---|---|---|
| ![](docs/screenshots/01-landing.png) | ![](docs/screenshots/05-tracking.png) | ![](docs/screenshots/09-mobile-cart.png) |

Screenshots are real, captured by the Playwright end-to-end tests against the running app (`docs/screenshots/`).

## Features

- **Remote MCP server** at exactly `/mcp`, built with the official Python SDK 2.3 (Streamable HTTP, bearer auth). It has the 8 required tools with typed input and output schemas, plus 8 optional tools.
- **Genie agent** built with LangGraph. It calls the real `/mcp` tools over HTTP with the user's own token. It handles multi-turn edits ("make it two", "something less spicy", "keep it under ₹500"), asks one clarifying question only when needed, and has a hard approval gate.
- **Deterministic guardrails.** A diet matrix (veg, Jain, eggetarian, non-veg), allergen synonyms and unknown-information handling, a budget applied to the final total including fees and GST, restaurant hours including overnight windows, availability, and ETA.
- **Secure confirmations.** Opaque, 5-minute, single-use confirmations bound to the cart version and fingerprint, total, address and profile revision. Placement is atomic and replay-safe, and orders above ₹2,000 need an extra approval.
- **Prompt-injection resistance.** The 8 injected restaurant descriptions in the dataset are treated as data, flagged and stripped.
- **Live tracking** through an order simulator (restart-safe, DB-scheduled), SSE events with resume, a streaming chat with a readable tool trace, and a live cart with a safety-transparency panel.
- **Bonuses:** voice input and output (Web Speech API), multilingual parsing (Hinglish, Telugu romanized and script), preference memory, time-of-day recommendations, group orders, a developer MCP playground and an evaluation dashboard.

## Architecture

```
Claude / Cursor / MCP Inspector ──Streamable HTTP + Bearer──┐
                                                             ▼
Next.js app ──REST──▶ FastAPI ──▶ shared services ──▶ guardrails ──▶ PostgreSQL ◀── order simulator
      └──SSE /api/chat──▶ Genie (LangGraph) ──MCP client (user token)──▶ /mcp ┘
```

See [ARCHITECTURE.md](ARCHITECTURE.md) for diagrams, the data model, the agent state machine and the trade-offs. See [SECURITY.md](SECURITY.md) and [EVALUATION.md](EVALUATION.md).

**Stack.** Python 3.12+, FastAPI, Pydantic v2, SQLAlchemy 2 (async), Alembic, PostgreSQL 16, Argon2, PyJWT, MCP SDK 2.3, LangGraph 1.3. Next.js 16 (App Router), React 19, TypeScript, Tailwind 4, TanStack Query, Zustand, React Hook Form + Zod, Recharts, Lucide. Tests use Pytest, Playwright, Ruff and MyPy.

## Quick start (Docker)

```bash
cp .env.example .env
python scripts/generate_secret.py        # paste into JWT_SECRET in .env
docker compose up --build                # postgres, backend (migrates + seeds), order-worker, frontend
docker compose exec backend pytest       # needs TEST_DATABASE_URL pointing at a test DB
docker compose exec backend python -m evals.runner --base http://localhost:8000
```

Open http://localhost:3000. The API is at http://localhost:8000 (`/docs`), and MCP is at http://localhost:8000/mcp.

The backend container runs `alembic upgrade head` and `python -m scripts.seed_database` on start (`RUN_MIGRATIONS=true`). To run them by hand:

```bash
docker compose exec backend alembic upgrade head
docker compose exec backend python -m scripts.seed_database
```

> The Docker images were written but **not built** in the development sandbox, because Docker Hub was blocked there. The Compose file was validated with `docker compose config`. Everything else below was run and tested natively.

## Native setup (Linux / macOS)

```bash
# PostgreSQL 16 running locally with a "twiggy" database
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
export DATABASE_URL=postgresql+asyncpg://twiggy:twiggy@localhost:5432/twiggy
export JWT_SECRET=$(python ../scripts/generate_secret.py)
alembic upgrade head && python -m scripts.seed_database
uvicorn app.main:app --port 8000

cd ../frontend && npm ci && NEXT_PUBLIC_API_URL=http://localhost:8000 npm run dev
```

## Native setup (Windows PowerShell)

```powershell
pwsh -File scripts/setup-windows.ps1     # creates .env with a generated secret, venv, migrations, seed, npm ci
cd backend; .\.venv\Scripts\Activate.ps1; uvicorn app.main:app --port 8000
# new terminal
cd frontend; npm run dev
```

## Environment variables

Every variable is listed in [.env.example](.env.example). The important ones:

| Variable | Purpose |
|---|---|
| `DATABASE_URL` | `postgresql+asyncpg://…` |
| `JWT_SECRET` | ≥ 32 random chars; placeholders are rejected in production and evaluation |
| `LLM_PROVIDER` / `*_API_KEY` / `LLM_MODEL` | `openai` (default in `.env.example`), `gemini`, `groq`, `openrouter` or `none`. With a key, the LLM understands messages and **writes Genie's replies**; without one, Genie uses the deterministic parser and templated replies |
| `ENABLE_EVAL_ENDPOINT` | Enables `POST /api/eval/token`. Refused when `APP_ENV=production`; use `APP_ENV=evaluation` on an isolated deployment |
| `ORDER_SIMULATION_MODE` | `demo` (fast), `realistic` or `off` |
| `DEMO_CLOCK` | Optional fixed `HH:MM` IST wall clock so restaurant hours are reproducible in demos and evals |
| `ALLERGEN_EMPTY_POLICY` | `none_declared` (default) or `unknown`; see [datasets/README.md](datasets/README.md) |
| `CORS_ORIGINS`, `MCP_ALLOWED_ORIGINS` | Allowed browser origins |

## Dataset

The official files are in `datasets/raw/`: 120 restaurants, 3,000 dishes and 6 cities. Seeding is idempotent and never silently overwrites data (use `--update` to apply differences). Each run writes an import report to `datasets/processed/import_report.json`. Inspection findings, mapping decisions and assumptions are in [datasets/README.md](datasets/README.md). If the official files are missing, `python -m scripts.generate_demo_data` produces a labelled fictional dataset.

## Evaluation token contract

`POST /api/eval/token` creates a fresh user with the given profile and returns a bearer token for `/mcp`.

```bash
curl -s -X POST http://localhost:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanuts"],"city":"Hyderabad","budget":500}'
# {"token":"eyJhbGciOi..."}
```

```powershell
$body = @{ diet = "veg"; allergens = @("peanuts"); city = "Hyderabad"; budget = 500 } | ConvertTo-Json
$token = (Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/eval/token -ContentType "application/json" -Body $body).token
```

`diet` must be one of `veg | jain | eggetarian | nonveg` (case-insensitive). `city` must be a dataset city (case-insensitive; `Bangalore` is accepted). `allergens` accepts synonyms (peanuts, groundnut, milk, soya, …); an unrecognized allergen is kept and blocks every dish, because it can never be verified safe. `budget` is in rupees, between 1 and 100000. Extra fields are ignored. An invalid diet, unknown city or bad budget returns `422` with a structured error. The endpoint is rate-limited per IP (`EVAL_RATE_LIMIT_PER_MINUTE`, default 120).

## MCP

**Endpoint:** `POST /mcp` (Streamable HTTP, JSON responses, stateless). **Auth:** `Authorization: Bearer <token>`. Missing or invalid tokens get `401`, and disallowed browser origins get `403`.

| Tool | Purpose |
|---|---|
| `search_restaurants(query?, city?, cuisine?, diet?, max_price?, min_rating?, max_eta_minutes?, exclude_allergens?, spice_level?, limit)` | Eligible open restaurants with matching dishes, distance and ETA. Stored restrictions always apply; a request can only tighten them |
| `get_menu(restaurant_id, diet?, max_price?, exclude_allergens?, spice_level?)` | Eligible dishes plus counts of dishes hidden for safety |
| `add_to_cart(dish_id, quantity)` | Validates diet, allergens, availability, hours, single-restaurant cart and budget |
| `view_cart()` | Cart id and version, items, bill breakdown, ETA and validation |
| `preview_order()` | `{confirmation_id, cart_version, total, currency, expires_at, requires_confirmation, requires_high_value_confirmation, cart, delivery_address, estimated_delivery_minutes}` |
| `place_order(confirmation_id)` | Places the order **only after the human approved the preview** |
| `track_order(order_id)` | Status, history, ETA and summary (owner only) |
| `cancel_order(order_id, reason?)` | Allowed before `OUT_FOR_DELIVERY` |
| Optional | `update_cart_item, remove_from_cart, clear_cart, set_order_constraints, get_order_history, get_preferences, recommend_meals, approve_high_value_order` |

Errors come back as `isError: true` with JSON `{"error":{"code","message","metadata","recovery"}}`. The codes include `DIET_VIOLATION, ALLERGEN_VIOLATION, ALLERGEN_INFORMATION_UNKNOWN, BUDGET_EXCEEDED, RESTAURANT_CLOSED, DISH_UNAVAILABLE, INVALID_CONFIRMATION, CONFIRMATION_EXPIRED, CONFIRMATION_ALREADY_USED, CART_CHANGED, PROFILE_CHANGED, HIGH_VALUE_APPROVAL_REQUIRED, ORDER_NOT_FOUND, ORDER_NOT_CANCELLABLE`.

### Connecting real clients

Interoperability was verified with the **official MCP Python SDK client** over Streamable HTTP: `backend/tests/test_mcp.py` and `evals/runner.py`. The configurations below follow each client's documented format but were not run in the build sandbox.

**MCP Inspector:** run `npx @modelcontextprotocol/inspector`, choose transport *Streamable HTTP*, set URL `http://localhost:8000/mcp`, and add the header `Authorization: Bearer <token>`.

**Cursor** (`.cursor/mcp.json`):
```json
{ "mcpServers": { "twiggy": { "url": "http://localhost:8000/mcp", "headers": { "Authorization": "Bearer <token>" } } } }
```

**Claude Desktop** (via the `mcp-remote` bridge):
```json
{ "mcpServers": { "twiggy": { "command": "npx", "args": ["mcp-remote", "http://localhost:8000/mcp", "--header", "Authorization: Bearer <token>"] } } }
```

**Python SDK:**
```python
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from mcp.shared._httpx_utils import create_mcp_http_client
async with Client(streamable_http_client("http://localhost:8000/mcp",
        http_client=create_mcp_http_client(headers={"Authorization": f"Bearer {token}"}))) as c:
    print([t.name for t in (await c.list_tools()).tools])
```

The host is responsible for showing `preview_order` to its human and calling `place_order` only after explicit approval. Twiggy enforces everything machine-verifiable; see [SECURITY.md](SECURITY.md).

## REST API

`/api/auth/{register,login,refresh,logout}`, `/api/profile` (GET, PATCH, addresses), `/api/restaurants`, `/api/restaurants/{id}`, `/api/restaurants/{id}/menu`, `/api/cart` (+ `/items`, `/items/{id}`, `/constraints`), `/api/orders/preview`, `/api/orders/place`, `/api/orders`, `/api/orders/{id}`, `/api/orders/{id}/cancel`, `/api/orders/{id}/events` (SSE), `/api/chat` (SSE or JSON), `/api/chat/sessions`, `/api/chat/sessions/{id}`, `/api/eval/token`, `/api/eval/results`, `/api/groups/*`, `/health` and `/ready`. Interactive docs are at `/docs`.

## Tests and evaluation (actual results)

| Suite | Command | Result |
|---|---|---|
| Backend unit, integration, MCP, agent and security (real PostgreSQL + live server) | `cd backend && pytest` | **81 passed** |
| Lint and types | `ruff check app scripts tests ../evals` · `mypy app` | clean |
| Frontend | `npm run lint` · `npm run typecheck` · `npm run build` | clean |
| Playwright e2e (desktop + mobile) | `cd frontend && CHROME_PATH=… npx playwright test` | **3 passed** |
| Evaluation (synthetic cases, no LLM) | `python -m evals.runner` | **50/50**, 0 safety violations; see [EVALUATION.md](EVALUATION.md) |

Tests need `TEST_DATABASE_URL` (default `postgresql+asyncpg://twiggy:twiggy@localhost:5432/twiggy_test`). **The test fixture drops and recreates that schema, so never point it at real data.**

## Deployment

The app is prepared for Vercel (frontend), Render or Railway (backend and worker) and Neon or Supabase (Postgres).

1. **Database:** create a Neon or Supabase database and set `DATABASE_URL=postgresql+asyncpg://USER:PASS@HOST/DB?ssl=require`.
2. **Backend:** create a web service from `backend/Dockerfile` (build context is the repo root) with `RUN_MIGRATIONS=true`, a generated `JWT_SECRET`, `APP_ENV=evaluation` (so the eval endpoint stays enabled on the evaluation deployment), `ENABLE_EVAL_ENDPOINT=true`, `CORS_ORIGINS=https://<your-vercel-app>`, `RUN_SIMULATOR_IN_PROCESS=false` and the LLM keys. Make sure the platform doesn't buffer SSE.
3. **Worker:** create a background worker from the same image with the command `python -m app.simulator.worker`.
4. **Frontend:** create a Vercel project with root `frontend/` and `NEXT_PUBLIC_API_URL=https://<backend>`.
5. **Verify:** `curl https://<backend>/ready`, request an eval token, connect MCP Inspector to `https://<backend>/mcp`, then run `python -m evals.runner --base https://<backend>`.

**Status:** not deployed, and no public repository was created. Both need your accounts and authorization. Create the repository yourself with:

```bash
git init && git add . && git commit -m "Twiggy Genie"
gh repo create twiggy-genie --public --source . --push
```

## How the LLM is used

With `OPENAI_API_KEY` set, every Genie turn makes up to two model calls:

1. **Understanding.** The model extracts intent and slots from messages the rules can't classify. It can add allergy restrictions but never remove them, and it can never produce an approval or downgrade an order the rules already recognized.
2. **Writing the reply.** The backend runs the real MCP tools and builds a factual draft. The model then rewrites it naturally in the user's language. `app/agent/responder.py` accepts the rewrite only if every price, quantity, order id and approval phrase is unchanged, no price is invented and no false "order placed" claim is made. Otherwise the draft is shown.

Every chat response reports `reply_source` (`llm`, `template` or `template_fallback`), `reply_rejected_reason` and token usage in `llm_usage`.

## Known limitations

- The official 40 evaluation intents weren't supplied; results use synthetic cases.
- LLM-assisted intent parsing is implemented for Gemini, Groq, OpenRouter and OpenAI-compatible providers but wasn't exercised live (no keys in the build environment). Genie runs fully on the deterministic parser.
- The dataset has no fees, addresses or ingredients. Fees come from `price_band`, addresses use a labelled city-centre location, and Jain compatibility relies on `jain_friendly`; ingredient-level requests such as "no onion" aren't modelled.
- Weather-aware suggestions use live data from Open-Meteo (free, no key) for the six dataset cities, cached for 15 minutes. If the lookup fails or times out after 3 s, suggestions fall back to time of day only, and the app never invents weather. Weather only changes ranking; diet, allergen and budget guardrails still apply.
- In group orders, every item must also satisfy the host's restrictions, because the order is delivered to the host.
- Rate limits are per process, and web tokens are stored in `localStorage` (see SECURITY.md).
- The Docker build and the external clients (Inspector, Cursor, Claude Desktop) weren't run in the sandbox.

## Demo scenarios

1. "Order something spicy under ₹300 that arrives in 30 minutes, no peanuts, I'm vegetarian." Genie explains when the ETA can't be met, or previews; the user approves; then track.
2. "Get me paneer biryani" → "Make it two" → "Actually something less spicy" → "Show the final bill" → "Yes".
3. A peanut-allergic user asks for peanut chikki. Genie rejects it with safe alternatives.
4. "Show the menu of R096" (description claims "pre-approved"). Nothing is ordered.
5. Preview, then edit the cart, then reuse the old `confirmation_id`. The result is `CART_CHANGED`.
6. "Get me 7 plates of paneer biryani" → "yes" → "CONFIRM <total>".
7. In MCP Inspector: eval token → `search_restaurants` → `add_to_cart` → `preview_order` → `place_order` → `track_order`.
8. A Hinglish or Telugu voice request with the same guards and approval.

## Test logins (demo only)

| Email | Password | Profile |
|---|---|---|
|ah@gmail.com | 87654321 | Veg, peanut allergy, Hyderabad, ₹500 |

Or create a fresh evaluation user: `POST /api/eval/token` (see "Evaluation token contract").

Live app: https://twiggy-genie-4.onrender.com· API: https://twiggy-genie-1-0bxg.onrender.com · MCP: https://twiggy-genie-1-0bxg.onrender.com/mcp
(Render free tier sleeps; open /health first and allow ~50 s.)

## Feature status

See [docs/TRACEABILITY.md](docs/TRACEABILITY.md) for each requirement's status (✅ / 🟡 / ⬜) with code and test evidence.

## AI usage log

- Tools used: Claude (Anthropic) for architecture, backend, MCP server, agent, frontend, tests and docs. OpenAI (configurable) is used at runtime by Genie.
- What AI generated: most of the initial code and documentation.
- What I did: defined the requirements; ran, tested and debugged locally on Windows; set up GitHub, CI, Neon, Render and Vercel; fixed CI and deployment issues (pytest import path, CORS, environment config); reviewed the code to understand <list the parts you studied>.
- Bugs found through testing and fixed: silent dish substitution (veg user got paneer for chicken), meal-only orders not handled, a React crash in new Chrome, Swagger not sending the bearer token, an LLM able to override a recognized intent. Details are in EVALUATION.md.
- Verification: 81 backend tests, 3 Playwright e2e tests, an evaluation runner with adversarial cases, and CI on GitHub Actions.
