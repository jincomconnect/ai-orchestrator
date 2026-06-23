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
- `GET /repo-options` -> lists sibling git repositories for runner auto-selection
- `POST /orchestrate` -> runs live pipeline or sandbox dry-run
- `POST /orchestrate/interactive/start` -> runs first stage and pauses for human review
- `POST /orchestrate/interactive/{session_id}/continue` -> proceed to next stage or revise current stage
- `GET /orchestrate/interactive/{session_id}` -> inspect interactive session state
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

### 6) Run with automatic repository skim (no manual file paste)

```bash
curl -sS -X POST http://127.0.0.1:9000/orchestrate \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "Plan and implement signup persistence improvements across backend and UI contracts.",
    "product_context": "Follow existing project conventions and keep incremental changes.",
    "sandbox": false,
    "api_key": "sk-ant-...",
    "repo_paths": [
      "/Users/hasz/Documents/jinCom/connect-back/python-backend",
      "/Users/hasz/Documents/jinCom/connect-ui"
    ]
  }'
```

### 7) Interactive human-in-the-loop run (stage-by-stage)

Start interactive session (runs only architect first):

```bash
curl -sS -X POST http://127.0.0.1:9000/orchestrate/interactive/start \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "Design signup flow changes and then implement safely.",
    "sandbox": true,
    "repo_paths": [
      "/Users/hasz/Documents/jinCom/connect-back/python-backend",
      "/Users/hasz/Documents/jinCom/connect-ui"
    ]
  }'
```

Proceed to next stage (replace `<session_id>`):

```bash
curl -sS -X POST http://127.0.0.1:9000/orchestrate/interactive/<session_id>/continue \
  -H "Content-Type: application/json" \
  -d '{"action":"proceed"}'
```

Ask current stage to fix missed items before proceeding:

```bash
curl -sS -X POST http://127.0.0.1:9000/orchestrate/interactive/<session_id>/continue \
  -H "Content-Type: application/json" \
  -d '{
    "action":"revise",
    "feedback":"You missed input validation and rollback strategy. Please update this stage output."
  }'
```

Check interactive session status:

```bash
curl -sS http://127.0.0.1:9000/orchestrate/interactive/<session_id>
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

- `repo_paths` (string[], optional)
  - Local folder paths to repositories the agents should skim automatically.
  - Supports paths outside the orchestrator folder.
  - The service samples files and injects repository context into agent prompts.
  - Use absolute paths for reliability.

## Response Fields (`POST /orchestrate`)

- `task_id` (string)
- `created_at` (ISO timestamp)
- `sandbox` (boolean)
- `summary` (string)
- `stages` (array of stage outputs)
- `handoff_trace` (array, stage-by-stage transfer details)

Each stage output contains:

- `stage` (`architect` | `worker` | `tester` | `reviewer`)
- `assumptions` (string[])
- `decisions` (string[])
- `artifacts` (`[{"name": string, "content": string}]`)
- `open_questions` (string[])
- `confidence_score` (float from `0.0` to `1.0`)

Each `handoff_trace` item contains:

- `stage` (`architect` | `worker` | `tester` | `reviewer`)
- `prompt_sent_to_agent` (full message sent to that stage)
- `prior_stage_payload_for_this_agent` (JSON payload this stage received from previous stages)
- `stage_response_raw` (raw JSON/text returned by that stage)
- `stage_response_parsed` (normalized structured stage output)
- `payload_passed_to_next_agent` (exact JSON payload forwarded to the next stage)

## Behavior Notes

- No bearer token/auth header is required for `/orchestrate` in local mode.
- If `sandbox=true`, the workflow runs even when no Anthropic key is available.
- If `sandbox=false` and no key is available, the service returns deterministic fallback stage outputs.
- `repo_paths` enables automatic codebase skim so you do not have to paste files manually.
- Runner auto-loads sibling git repositories (same parent folder as `ai-orchestrator`) and selects all of them by default via checkbox dropdown.
- Interactive mode lets a human review each stage before continuing; `revise` injects human feedback and re-runs the current stage.
