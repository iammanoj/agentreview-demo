"""Pydantic models for AgentReview data structures."""

from __future__ import annotations
from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field


class Severity(str, Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class Category(str, Enum):
    SECURITY = "security"
    BUG = "bug"
    PERFORMANCE = "performance"
    STYLE = "style"


class ReviewIssue(BaseModel):
    """A single issue found by the Reviewer Agent."""
    issue_id: str
    file: str
    line_range: list[int] = Field(default_factory=list)
    category: Category
    severity: Severity
    title: str
    description: str
    confidence: float = Field(ge=0.0, le=1.0)
    reference: str = ""
    code_snippet: str = ""


class FixResult(BaseModel):
    """A fix proposed by the Fixer Agent."""
    issue_id: str
    fix_type: str = "patch"
    diff: str = ""
    explanation: str = ""
    test_generated: bool = False
    test_code: str = ""
    test_result: str = ""  # "passed", "failed", "skipped"
    auto_applicable: bool = False
    retry_count: int = 0
    status: str = "proposed"  # "proposed", "applied", "failed", "escalated"
    failure_context: str = ""


class ReleaseNotes(BaseModel):
    """Output from the Release Notes Agent."""
    risk_score: float = Field(ge=0.0, le=10.0)
    risk_justification: str = ""
    pr_comment_markdown: str = ""
    changelog_markdown: str = ""
    total_issues: int = 0
    fixed_count: int = 0
    pending_count: int = 0
    escalated_count: int = 0


class PRInfo(BaseModel):
    """Metadata about the PR being reviewed."""
    url: str
    owner: str = ""
    repo: str = ""
    pr_number: int = 0
    title: str = ""
    description: str = ""
    diff: str = ""
    files_changed: list[str] = Field(default_factory=list)
    base_branch: str = "main"
    head_branch: str = ""


class AgentStatus(BaseModel):
    """Real-time status of an agent for the dashboard."""
    agent_name: str
    status: str = "idle"  # "idle", "running", "completed", "error"
    progress: float = 0.0  # 0.0 to 1.0
    current_task: str = ""
    items_processed: int = 0
    items_total: int = 0


class PipelineState(BaseModel):
    """Overall state of a review pipeline run."""
    pr_info: Optional[PRInfo] = None
    agent_statuses: dict[str, AgentStatus] = Field(default_factory=dict)
    issues: list[ReviewIssue] = Field(default_factory=list)
    fixes: list[FixResult] = Field(default_factory=list)
    release_notes: Optional[ReleaseNotes] = None
    started: bool = False
    completed: bool = False
    error: Optional[str] = None
