# Multi-Agent Orchestrator

FastAPI service that runs a 4-stage agent pipeline using Anthropic models.

Stages run in this order:

1. architect
2. worker
3. tester
4. reviewer

Each stage returns structured output:

- assumptions
- decisions
- artifacts
- open_questions
- confidence_score

## Quick Start

### 1) Create and activate virtual environment

```bash
cd ai-orchestrator
python3 -m venv .venv
source .venv/bin/activate
```

### 2) Install dependencies

```bash
pip install -r requirements.txt
```

### 3) Configure environment

```bash
cp .env.example .env
```

Optional values in `.env`:

- `ANTHROPIC_API_KEY` (optional if you pass `api_key` per request)
- `CLAUDE_OPUS_MODEL` (default `claude-opus-4-5`)
- `CLAUDE_SONNET_MODEL` (default `claude-sonnet-4-5`)
- `CLAUDE_HAIKU_MODEL` (default `claude-haiku-3-5`)
- `CLIENT_ORIGIN`
- `PORT`

### 4) Run service

```bash
uvicorn app.main:app --reload --host 127.0.0.1 --port 9000
```

## Endpoints

- `GET /health` -> basic health response
- `POST /validate-key` -> validates an Anthropic API key
- `POST /orchestrate` -> runs live pipeline or sandbox dry-run
- `GET /runner` -> browser UI runner

## Curl Examples (Matches UI Features)

### 1) Health

```bash
curl -sS http://127.0.0.1:9000/health
```

### 2) Validate API key (same as "Test Key" button in UI)

```bash
curl -sS -X POST http://127.0.0.1:9000/validate-key \
  -H "Content-Type: application/json" \
  -d '{
    "api_key": "sk-ant-..."
  }'
```

### 3) Run live pipeline using key from request body

```bash
curl -sS -X POST http://127.0.0.1:9000/orchestrate \
  -H "Content-Type: application/json" \
  -d '{
    "task_id": "feature-community-search-v1",
    "prompt": "Add a community search endpoint with keyword filtering and pagination.",
    "product_context": "Backend is FastAPI + Mongo. Keep API backward compatible.",
    "sandbox": false,
    "api_key": "sk-ant-..."
  }'
```

### 4) Run live pipeline using env key (no api_key in body)

```bash
curl -sS -X POST http://127.0.0.1:9000/orchestrate \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "Implement profile update endpoint with validation.",
    "product_context": "Use existing user model patterns.",
    "sandbox": false
  }'
```

### 5) Run sandbox dry-run without any API key

```bash
curl -sS -X POST http://127.0.0.1:9000/orchestrate \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "Design and deliver community search with filters and pagination.",
    "product_context": "Frontend is React + Vite, backend is FastAPI + Mongo.",
    "sandbox": true
  }'
```

## Request Fields (`POST /orchestrate`)

- `task_id` (string, optional)
  - Client-defined request id for traceability.
  - If omitted, server generates a UUID.

- `prompt` (string, required, min length 10)
  - Main task instruction for the pipeline.

- `product_context` (string, optional, default `""`)
  - Extra constraints, architecture notes, coding style, or domain details.

- `sandbox` (boolean, optional, default `false`)
  - `true`: dry-run mode, describes what each stage would do and never calls Anthropic.
  - `false`: normal mode, attempts live agent execution.

- `api_key` (string, optional)
  - Anthropic API key for this specific request.
  - If provided, overrides `ANTHROPIC_API_KEY` from environment.
  - Not persisted by the API.

## Response Fields (`POST /orchestrate`)

- `task_id` (string)
- `created_at` (ISO timestamp)
- `sandbox` (boolean)
- `summary` (string)
- `stages` (array of stage outputs)

Each stage output contains:

- `stage` (`architect` | `worker` | `tester` | `reviewer`)
- `assumptions` (string[])
- `decisions` (string[])
- `artifacts` (`[{"name": string, "content": string}]`)
- `open_questions` (string[])
- `confidence_score` (float from `0.0` to `1.0`)

## Behavior Notes

- No bearer token/auth header is required for `/orchestrate` in local mode.
- If `sandbox=true`, the workflow runs even when no Anthropic key is available.
- If `sandbox=false` and no key is available, the service returns deterministic fallback stage outputs.
