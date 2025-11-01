# AI Customer Support Agent

A production-grade, multi-channel AI customer support agent. It answers customer
questions by **calling tools** to look up orders and accounts in PostgreSQL,
**retrieving** answers from help docs with RAG over pgvector, and **handing off
to a human** when it isn't confident. It ships with conversation memory, rate
limiting, an admin dashboard, a live web-chat UI, an accuracy evaluation
harness, and a one-command Docker setup.

> Built with **FastAPI · LangGraph · pgvector · Redis · Docker**, and a
> **provider-agnostic** LLM/embedding layer (Claude, OpenAI, or a fully offline
> local/fake provider — switchable by one env var).

```
┌──────────┐   ┌───────────────────────────── FastAPI ─────────────────────────────┐
│ Web chat │   │                                                                     │
│ WhatsApp*│──▶│  Channel adapter ─▶ Support pipeline ─▶ LangGraph agent             │
│ Email*   │   │        │                  │                 │                       │
└──────────┘   │        │            conversation      ┌─────┴─────┐                 │
  *interface   │        │              memory          │  tools    │  lookup_order   │
   ready,      │        │           (Postgres)         │           │  lookup_account │─▶ Postgres
   adapters    │        ▼                              │           │  search_docs    │─▶ pgvector
   drop in     │   rate limiting (Redis)              └─────┬─────┘                 │
               │                                      confidence < threshold?        │
               │                                            └─▶ human handoff ticket │
               └─────────────────────────────────────────────────────────────────────┘
```

---

## Why this project

It demonstrates the pieces a real LLM support product needs, not just a chat
wrapper:

- **Tool calling over a real database** — order status, tracking, account plans.
- **RAG with citations** — answers grounded in help-center docs, with sources.
- **Confidence-based human handoff** — the agent escalates instead of guessing.
- **Durable conversation memory** — every turn persisted; resumable per user.
- **Operational hardening** — rate limiting, health checks, structured logs,
  migrations, an admin dashboard, and CI.
- **An evaluation set** — a scored question bank that gates CI on accuracy.
- **Provider independence** — the agent is written once and runs against Claude,
  OpenAI, or a local/offline stack.

---

## Quick start (Docker — one command)

```bash
cp .env.example .env          # defaults run fully offline, no API keys needed
docker compose up --build
```

Then open:

| URL | What |
| --- | --- |
| http://localhost:8000/            | Live web-chat widget |
| http://localhost:8000/admin       | Admin dashboard (token: `ADMIN_TOKEN`, default `change-me-in-production`) |
| http://localhost:8000/docs        | OpenAPI / Swagger UI |
| http://localhost:8000/health      | Health check (DB + Redis) |

The API container waits for Postgres, runs migrations, seeds demo orders and
accounts, and ingests the help docs automatically on startup.

### Try it

Ask the web chat (or `curl`) things like:

```bash
curl -s localhost:8000/chat -H 'content-type: application/json' \
  -d '{"user_id":"demo","message":"What is the status of order 1001?"}' | jq
```

```jsonc
{
  "conversation_id": "…",
  "channel": "web",
  "reply": "Based on what I found: … \"status\": \"shipped\" … \"tracking_number\": \"TRK1Z001\" …",
  "handoff": false,
  "confidence": 1.0,
  "used_tools": ["lookup_order"],
  "sources": []
}
```

Seeded demo data: orders `1001` (shipped), `1002` (processing), `1003`
(delivered), `2001` (cancelled); accounts `alice@example.com` (pro),
`bob@example.com` (free), `carol@example.com` (business).

---

## Local development (without Docker)

```bash
python3.12 -m venv .venv && source .venv/bin/activate
make install                 # pip install -e ".[dev]"

# start only the datastores in Docker
docker compose up -d db redis

export DATABASE_URL="postgresql+asyncpg://support:support@localhost:5432/support"
export REDIS_URL="redis://localhost:6379/0"

make migrate                 # alembic upgrade head
make seed                    # demo data + help-doc ingestion
uvicorn app.main:app --reload
```

Common tasks (`make help` lists them all):

```bash
make test        # unit tests (no external services needed)
make test-int    # full suite incl. integration tests (needs db + redis)
make eval        # run the accuracy evaluation
make lint        # ruff
make type        # mypy
```

---

## Configuration

All configuration is environment-driven (`.env`); see
[`.env.example`](.env.example) for the full list. The ones that matter most:

| Variable | Default | Notes |
| --- | --- | --- |
| `LLM_PROVIDER` | `fake` | `anthropic` \| `openai` \| `fake` |
| `LLM_MODEL` | `claude-opus-5-5` | provider-specific model id |
| `EMBEDDING_PROVIDER` | `local` | `local` (fastembed) \| `openai` \| `voyage` \| `fake` |
| `EMBEDDING_DIM` | `384` | must match the model **and** the DB vector column |
| `HANDOFF_CONFIDENCE_THRESHOLD` | `0.45` | escalate below this confidence |
| `RATE_LIMIT_REQUESTS` / `_WINDOW_SECONDS` | `30` / `60` | per client identity |
| `ADMIN_TOKEN` | `change-me-in-production` | required by `/admin/*` |

### Running against a real LLM

```bash
# Claude
LLM_PROVIDER=anthropic LLM_MODEL=claude-opus-5-5 ANTHROPIC_API_KEY=sk-ant-…

# OpenAI
LLM_PROVIDER=openai LLM_MODEL=gpt-4o OPENAI_API_KEY=sk-…
```

The default stack (`LLM_PROVIDER=fake`, `EMBEDDING_PROVIDER=local`) runs
**with no API keys** — the fake model is deterministic and tool-aware, so the
whole agent (routing, tool calls, RAG, handoff) works offline and in CI. See
[Provider independence](#provider-independence) for how this is wired.

---

## How it works

### The agent graph (LangGraph)

The agent is a small state machine (`app/agent/graph.py`):

```
START ─▶ agent ──(tool calls & step budget left)──▶ tools ─▶ agent
            │
            └──(no tool calls / budget spent)──▶ finalize ─▶ END
```

- **agent** — the LLM decides whether to answer or call a tool.
- **tools** — runs `lookup_order` / `lookup_account` / `search_docs` against the
  DB and records a **confidence** signal per call (a found record → high; a miss
  or a weak retrieval → low).
- **finalize** — turns the accumulated signals into one decision: answer, or
  open a **human handoff** when confidence is below the threshold (or the step
  budget was exhausted).

### Confidence & human handoff

Confidence is grounded in what actually happened, not the model's self-report:
a successful order/account lookup is high-confidence; the best cosine similarity
from RAG drives confidence for policy questions; a lookup miss or empty
retrieval is low. When it falls below `HANDOFF_CONFIDENCE_THRESHOLD`, the
pipeline flips the conversation to `handoff`, opens a ticket, and the reply
tells the customer a human is taking over. Open tickets appear in the admin
dashboard.

### RAG over pgvector

Help docs (`app/rag/docs/*.md`) are chunked heading-by-heading, embedded, and
stored in a `documents` table with an `ivfflat` cosine index. Retrieval returns
the top-k chunks with similarity scores, which the agent cites as `sources`.

### Conversation memory

Every user and assistant turn is persisted (`conversations` / `messages`). The
last N turns are replayed into each request as short-term memory, so a
conversation is coherent across turns and resumable on any channel. Redis is
used for ephemeral rate-limit state only.

### Channels

Each channel is a thin adapter (`app/channels/`) that normalises its transport
into a common `InboundMessage` and renders an `OutboundMessage` back. **Web chat
(REST + WebSocket) is implemented.** WhatsApp and email are deliberately left as
the next adapters to add — the agent, memory, and API need no changes to support
them; register a new `Channel` subclass and it's live.

### Provider independence

Both the LLM and the embeddings sit behind small factories
(`app/llm/`, `app/embeddings/`) that return a common interface. The LangGraph
agent is written once and runs against any provider. The bundled `fake` LLM and
`local`/`fake` embedders need no network, which is what keeps the test suite and
the offline demo fast and free.

---

## API

| Method | Path | Description |
| --- | --- | --- |
| `POST` | `/chat` | Send a web-chat message |
| `POST` | `/chat/{channel}` | Send a message on a named channel |
| `WS`   | `/chat/ws` | Live web chat |
| `GET`  | `/health` | Readiness (DB + Redis) |
| `GET`  | `/admin/stats` | Totals + handoff rate |
| `GET`  | `/admin/conversations` | Recent conversations |
| `GET`  | `/admin/conversations/{id}` | Full transcript |
| `GET`  | `/admin/handoffs` | Handoff queue |
| `POST` | `/admin/handoffs/{id}/resolve` | Resolve a ticket |

`/admin/*` requires the `X-Admin-Token` header. Interactive docs at `/docs`.

---

## Evaluation

A question bank (`eval/dataset.yaml`) of realistic support questions is graded
on expected tool use, handoff behaviour, answer content, and confidence:

```bash
make eval         # gates at 80% accuracy (EVAL_MIN_ACCURACY)
```

```
  ✓  order_status        conf=1.00 tools=[lookup_order]    handoff=False
  ✓  order_tracking      conf=1.00 tools=[lookup_order]    handoff=False
  ✓  unknown_order       conf=0.10 tools=[lookup_order]    handoff=True
  ✓  account_plan        conf=1.00 tools=[lookup_account]  handoff=False
  ✓  unknown_account     conf=0.10 tools=[lookup_account]  handoff=True
  ✓  returns_window           tools=[search_docs]          handoff=False
  …
  accuracy …%  (gated at 80%)
```

The tool and handoff rows above are deterministic — the agent always resolves a
known order/account with full confidence and escalates a miss. The knowledge-base
(RAG) rows depend on the configured **embedding provider**: run the eval with a
semantic embedder (`EMBEDDING_PROVIDER=local`, the Docker default, or
`openai`/`voyage`), not the `fake` hashing embedder used by the unit tests. The
eval runs in CI against a live Postgres + Redis with `local` embeddings and
fails the build below the threshold, so a prompt, tool, or retrieval regression
is caught automatically.

---

## Testing & CI

- **Unit tests** run with the offline providers and fake Redis — no services:
  `make test`.
- **Integration tests** (`-m integration`, `RUN_INTEGRATION=1`) exercise the
  full HTTP stack against live Postgres + Redis.
- **CI** ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)) runs ruff +
  mypy + unit tests on one job, and migrations + seed + integration tests + the
  accuracy eval on another (with pgvector and Redis service containers).

---

## Project layout

```
app/
  agent/        LangGraph graph, tools, prompts, runtime
  channels/     channel interface + web adapter + registry
  embeddings/   provider-agnostic embedders (local/openai/voyage/fake)
  llm/          provider-agnostic chat models (anthropic/openai/fake)
  rag/          pgvector store + help-doc ingestion + docs/
  services/     orders, accounts, conversation memory, handoff, pipeline
  api/          chat (REST + WS), admin, health, schemas, deps
  db/           SQLAlchemy models, async session
  static/       web-chat widget + admin dashboard
eval/           accuracy harness (dataset.yaml, metrics, runner)
migrations/     Alembic (async)
scripts/        entrypoint, wait-for-db, seed
tests/          unit + integration
```

---

## License

MIT — see [LICENSE](LICENSE).
