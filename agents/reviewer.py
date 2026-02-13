"""Reviewer Agent — analyzes PR diffs and identifies issues.

Design Principles Applied:
- Principle 1 (Clear Scope): Only identifies issues; never proposes fixes or modifies code.
- Principle 2 (Explicit Instructions): Structured JSON output schema with exact field definitions.
- Principle 4 (Responsible AI): All output validated through guardrails before yielding.
- Principle 5 (Reasoning Complexity): Uses RAG context for adaptive, team-specific review calibration.
"""

import json
from typing import AsyncIterator
from models import ReviewIssue, PRInfo, Category, Severity
from llm_client import get_llm_client
from agents.base import REVIEWER_SCOPE
from agents.guardrails import validate_review_issue

REVIEWER_SYSTEM_PROMPT = """You are an expert code reviewer. You analyze git diffs and identify issues across four categories, in priority order:

1. **Security** (critical): SQL injection, XSS, hardcoded secrets, insecure deserialization, SSRF, path traversal
2. **Bugs** (high): Logic errors, null references, race conditions, unhandled errors, off-by-one errors
3. **Performance** (medium): N+1 queries, unnecessary allocations, blocking calls, missing indexes
4. **Style** (low): Naming conventions, code organization, readability, unused imports

For each issue you find, output a JSON object on its own line with this exact schema:
{
  "issue_id": "REV-NNN",
  "file": "path/to/file.py",
  "line_range": [start, end],
  "category": "security|bug|performance|style",
  "severity": "critical|high|medium|low",
  "title": "Short descriptive title",
  "description": "Detailed explanation of the issue and why it matters",
  "confidence": 0.0-1.0,
  "reference": "e.g. OWASP A03:2021 or relevant standard",
  "code_snippet": "the problematic code"
}

Rules:
- Output ONE JSON object per line, no other text between issues
- Number issues sequentially: REV-001, REV-002, etc.
- Be thorough but avoid false positives — only flag real issues
- Include the actual problematic code in code_snippet
- Set confidence based on how certain you are this is a real issue
- After all issues, output a line: REVIEW_COMPLETE"""

CONTEXT_PROMPT = """Here is context from past reviews on this team's codebase. Use these patterns to calibrate your review:

{rag_context}"""


class ReviewerAgent:
    """Identifies code issues in PR diffs. Does NOT propose fixes."""

    scope = REVIEWER_SCOPE

    def __init__(self, rag_query_fn=None):
        self.llm = get_llm_client()
        self.rag_query_fn = rag_query_fn

    async def review(self, pr_info: PRInfo) -> AsyncIterator[ReviewIssue]:
        """Stream issues as they are found in the PR diff."""
        # Build user message with diff and optional RAG context
        user_content = f"Review this PR diff and identify all issues:\n\n"
        user_content += f"**PR Title**: {pr_info.title}\n"
        user_content += f"**Files Changed**: {', '.join(pr_info.files_changed)}\n\n"
        user_content += f"```diff\n{pr_info.diff}\n```"

        system = REVIEWER_SYSTEM_PROMPT

        # Add RAG context if available
        if self.rag_query_fn:
            rag_context = await self.rag_query_fn(
                f"Past review patterns for files like: {', '.join(pr_info.files_changed)}"
            )
            if rag_context:
                system += "\n\n" + CONTEXT_PROMPT.format(rag_context=rag_context)

        messages = [{"role": "user", "content": user_content}]

        # Stream the response and parse issues as they appear
        buffer = ""
        async for text in self.llm.stream_message(system=system, messages=messages, max_tokens=4096):
            buffer += text
            # Try to extract complete JSON objects from buffer
            while "\n" in buffer:
                line, rest = buffer.split("\n", 1)
                line = line.strip()
                buffer = rest

                if line == "REVIEW_COMPLETE":
                    return

                if line.startswith("{"):
                    try:
                        data = json.loads(line)
                        issue = ReviewIssue(**data)
                        # Principle 4: Validate output through guardrails
                        is_valid, reason = validate_review_issue(issue)
                        if is_valid:
                            yield issue
                    except (json.JSONDecodeError, ValueError):
                        continue

        # Handle any remaining content in buffer
        line = buffer.strip()
        if line.startswith("{"):
            try:
                data = json.loads(line)
                issue = ReviewIssue(**data)
                is_valid, reason = validate_review_issue(issue)
                if is_valid:
                    yield issue
            except (json.JSONDecodeError, ValueError):
                pass
