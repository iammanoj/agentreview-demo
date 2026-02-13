"""Base agent class implementing Design Principles for AI Agents.

Principle 1: Define Clear Scope — each agent declares its scope explicitly
Principle 2: Provide Explicit Instructions — structured system prompts with output schemas
Principle 3: Create Modular Architectures — small, focused agents with a shared interface
Principle 4: Responsible AI Controls — guardrails validate all inputs and outputs
Principle 5: Reasoning Complexity — agents expose their reasoning chain for observability
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any


@dataclass
class AgentScope:
    """Defines the clear boundaries for an agent's responsibilities.

    Design Principle #1: Define Clear Scope.
    """
    name: str
    description: str
    input_types: list[str]      # What this agent accepts
    output_types: list[str]     # What this agent produces
    allowed_actions: list[str]  # What this agent is permitted to do
    denied_actions: list[str]   # What this agent must NOT do


# ─── Agent Scope Definitions ───

REVIEWER_SCOPE = AgentScope(
    name="Reviewer Agent",
    description="Analyzes PR diffs to identify security, bug, performance, and style issues. "
                "Does NOT modify code or propose fixes.",
    input_types=["PRInfo (diff, files changed, PR metadata)"],
    output_types=["ReviewIssue (issue_id, file, category, severity, description)"],
    allowed_actions=[
        "Read and analyze code diffs",
        "Classify issues by category and severity",
        "Reference past review patterns via RAG",
        "Stream issues as they are discovered",
    ],
    denied_actions=[
        "Modify any source code",
        "Propose fixes or patches",
        "Access external systems beyond the diff",
        "Make deployment decisions",
    ],
)

FIXER_SCOPE = AgentScope(
    name="Fixer Agent",
    description="Proposes minimal patches for a single review issue. "
                "Does NOT discover new issues or modify unrelated code.",
    input_types=["ReviewIssue (single issue)", "File content"],
    output_types=["FixResult (diff, explanation, optional test)"],
    allowed_actions=[
        "Generate a minimal patch for the specific issue",
        "Generate a test case if requested",
        "Retry once with test failure feedback",
        "Reference past fix patterns via RAG",
    ],
    denied_actions=[
        "Modify files not related to the issue",
        "Discover or report new issues",
        "Apply fixes without validation",
        "Modify protected files (.env, credentials, secrets)",
    ],
)

RELEASE_NOTES_SCOPE = AgentScope(
    name="Release Notes Agent",
    description="Synthesizes review findings into PR comments and changelog entries. "
                "Does NOT review code or generate fixes.",
    input_types=["List[ReviewIssue]", "List[FixResult]", "PRInfo"],
    output_types=["ReleaseNotes (risk_score, pr_comment, changelog)"],
    allowed_actions=[
        "Aggregate and summarize review results",
        "Calculate risk scores from issue/fix data",
        "Generate markdown-formatted PR comments",
        "Generate changelog entries",
    ],
    denied_actions=[
        "Review or analyze source code",
        "Propose code changes",
        "Make deployment or merge decisions",
        "Expose sensitive information in summaries",
    ],
)
