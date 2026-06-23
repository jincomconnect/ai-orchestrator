from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import List, Literal, Optional

from pydantic import BaseModel, Field


StageName = Literal["architect", "worker", "tester", "reviewer"]


class Artifact(BaseModel):
    name: str = Field(min_length=1)
    content: str = Field(min_length=1)


class StageOutput(BaseModel):
    stage: StageName
    assumptions: List[str] = Field(default_factory=list)
    decisions: List[str] = Field(default_factory=list)
    artifacts: List[Artifact] = Field(default_factory=list)
    open_questions: List[str] = Field(default_factory=list)
    confidence_score: float = Field(ge=0.0, le=1.0)


class StageHandoffTrace(BaseModel):
    stage: StageName
    prompt_sent_to_agent: str = Field(default="")
    prior_stage_payload_for_this_agent: str = Field(default="")
    stage_response_raw: str = Field(default="")
    stage_response_parsed: StageOutput
    payload_passed_to_next_agent: str = Field(default="")


class WorkflowRequest(BaseModel):
    task_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    prompt: str = Field(min_length=10)
    product_context: str = Field(default="")
    sandbox: bool = Field(default=False, description="Dry-run: explain what each agent would do without calling Claude.")
    api_key: Optional[str] = Field(default=None, description="Anthropic API key; overrides ANTHROPIC_API_KEY env var when provided.")
    repo_paths: List[str] = Field(
        default_factory=list,
        description="Absolute or relative local repository directories for automatic codebase skim context.",
    )


class WorkflowResult(BaseModel):
    task_id: str
    created_at: str
    stages: List[StageOutput]
    handoff_trace: List[StageHandoffTrace] = Field(default_factory=list)
    summary: str
    sandbox: bool = Field(default=False)

    @staticmethod
    def now_iso() -> str:
        return datetime.now(timezone.utc).isoformat()
