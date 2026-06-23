from __future__ import annotations

import os
from pathlib import Path
from typing import Dict, List, Literal
from uuid import uuid4

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse

from pydantic import BaseModel, Field

from .schemas import WorkflowRequest
from .workflow import STAGES, run_workflow


class KeyValidationRequest(BaseModel):
    api_key: str = Field(min_length=1)


class InteractiveContinueRequest(BaseModel):
    action: Literal["proceed", "revise"]
    feedback: str = Field(default="")


_INTERACTIVE_SESSIONS: Dict[str, dict] = {}


def _interactive_payload(*, session_id: str, result: dict, current_stage_index: int, note: str = "") -> dict:
    current_stage = STAGES[current_stage_index]
    is_complete = current_stage_index >= len(STAGES) - 1
    return {
        "session_id": session_id,
        "status": "completed" if is_complete else "awaiting_human_review",
        "note": note,
        "current_stage_index": current_stage_index,
        "current_stage": current_stage,
        "next_stage": None if is_complete else STAGES[current_stage_index + 1],
        "result": result,
    }

load_dotenv()

app = FastAPI(title="Multi-Agent Orchestrator", version="0.1.0")
_RUNNER_HTML = Path(__file__).parent / "static" / "runner.html"

_raw_origins = os.getenv("CLIENT_ORIGIN", "http://localhost:5173,http://127.0.0.1:5173")
_allowed_origins = [o.strip() for o in _raw_origins.split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/repo-options")
def repo_options() -> dict:
    """
    Discover git repositories in the same parent folder as ai-orchestrator.
    Used by the runner UI to pre-populate selectable repo paths.
    """
    orchestrator_root = Path(__file__).resolve().parent.parent
    workspace_root = orchestrator_root.parent

    repos: List[dict] = []
    for entry in sorted(workspace_root.iterdir(), key=lambda p: p.name.lower()):
        if not entry.is_dir() or entry.name.startswith("."):
            continue
        if (entry / ".git").is_dir():
            repos.append(
                {
                    "name": entry.name,
                    "path": str(entry.resolve()),
                    "is_current": entry.resolve() == orchestrator_root.resolve(),
                }
            )

    return {
        "base_dir": str(workspace_root.resolve()),
        "repos": repos,
    }


@app.post("/validate-key")
async def validate_key(body: KeyValidationRequest) -> dict:
    """
    Make a minimal Anthropic API call (list models) to confirm the key is valid.
    Never logs or stores the key.
    """
    import httpx

    key = body.api_key.strip()
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            r = await client.get(
                "https://api.anthropic.com/v1/models",
                headers={
                    "x-api-key": key,
                    "anthropic-version": "2023-06-01",
                },
            )
        if r.status_code == 200:
            return {"valid": True, "message": "API key is valid."}
        elif r.status_code == 401:
            return {"valid": False, "message": "Invalid API key (401 Unauthorized)."}
        else:
            return {"valid": False, "message": f"Anthropic returned HTTP {r.status_code}."}
    except Exception as exc:
        return {"valid": False, "message": f"Request failed: {exc}"}


@app.get("/runner", response_class=HTMLResponse)
def runner() -> str:
    if not _RUNNER_HTML.exists():
        raise HTTPException(status_code=404, detail="Runner UI not found")
    return _RUNNER_HTML.read_text(encoding="utf-8")


@app.post("/orchestrate")
async def orchestrate(request: WorkflowRequest):
    result = await run_workflow(request)
    return result.model_dump()


@app.post("/orchestrate/interactive/start")
async def orchestrate_interactive_start(request: WorkflowRequest):
    result = await run_workflow(request, stop_after_stage=1)
    session_id = str(uuid4())
    _INTERACTIVE_SESSIONS[session_id] = {
        "request": request.model_dump(),
        "current_stage_index": 0,
        "stage_feedback": {},
    }
    return _interactive_payload(
        session_id=session_id,
        result=result.model_dump(),
        current_stage_index=0,
        note="Interactive workflow started. Review this stage, then proceed or revise.",
    )


@app.post("/orchestrate/interactive/{session_id}/continue")
async def orchestrate_interactive_continue(session_id: str, body: InteractiveContinueRequest):
    session = _INTERACTIVE_SESSIONS.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Interactive session not found")

    request = WorkflowRequest(**session["request"])
    current_stage_index: int = int(session["current_stage_index"])
    stage_feedback: Dict[str, List[str]] = dict(session.get("stage_feedback") or {})
    current_stage = STAGES[current_stage_index]

    if body.action == "revise":
        feedback = body.feedback.strip()
        if not feedback:
            raise HTTPException(status_code=400, detail="feedback is required when action=revise")
        stage_feedback.setdefault(current_stage, []).append(feedback)
        session["stage_feedback"] = stage_feedback
        result = await run_workflow(
            request,
            stop_after_stage=current_stage_index + 1,
            stage_feedback=stage_feedback,
        )
        return _interactive_payload(
            session_id=session_id,
            result=result.model_dump(),
            current_stage_index=current_stage_index,
            note=f"Re-ran stage '{current_stage}' with human feedback.",
        )

    if current_stage_index >= len(STAGES) - 1:
        result = await run_workflow(request, stop_after_stage=len(STAGES), stage_feedback=stage_feedback)
        return _interactive_payload(
            session_id=session_id,
            result=result.model_dump(),
            current_stage_index=current_stage_index,
            note="Workflow already at final stage.",
        )

    next_stage_index = current_stage_index + 1
    session["current_stage_index"] = next_stage_index
    result = await run_workflow(
        request,
        stop_after_stage=next_stage_index + 1,
        stage_feedback=stage_feedback,
    )
    return _interactive_payload(
        session_id=session_id,
        result=result.model_dump(),
        current_stage_index=next_stage_index,
        note="Moved to next stage after human approval.",
    )


@app.get("/orchestrate/interactive/{session_id}")
def orchestrate_interactive_get(session_id: str):
    session = _INTERACTIVE_SESSIONS.get(session_id)
    if not session:
        raise HTTPException(status_code=404, detail="Interactive session not found")
    return {
        "session_id": session_id,
        "current_stage_index": session["current_stage_index"],
        "current_stage": STAGES[int(session["current_stage_index"])],
        "stage_feedback": session.get("stage_feedback", {}),
        "task_id": session["request"].get("task_id"),
    }
