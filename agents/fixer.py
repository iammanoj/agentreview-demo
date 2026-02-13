"""Fixer Agent — proposes patches and validates them for each issue.

Design Principles Applied:
- Principle 1 (Clear Scope): Only fixes the specific issue assigned; never discovers new issues.
- Principle 2 (Explicit Instructions): Strict JSON output schema, minimal diff requirement.
- Principle 4 (Responsible AI): Output validated for secrets, PII, protected file access.
- Principle 5 (Reasoning Complexity): Adaptive retry with test failure context for self-correction.
"""

import json
from models import ReviewIssue, FixResult, Severity
from config import SEVERITY_LEVELS, AUTO_APPLY_MAX_SEVERITY, MAX_FIX_RETRIES
from llm_client import get_llm_client
from agents.base import FIXER_SCOPE
from agents.guardrails import validate_fix_result, is_protected_file, sanitize_diff_output

FIXER_SYSTEM_PROMPT = """You are an expert code fixer. Given a code review issue, you propose a precise patch to fix it.

Output a single JSON object with this schema:
{
  "issue_id": "the issue ID from the review",
  "fix_type": "patch",
  "diff": "unified diff format showing the fix",
  "explanation": "Brief explanation of what the fix does and why",
  "test_code": "a pytest test function that verifies the fix (if requested)",
  "test_generated": true/false
}

Rules:
- The diff MUST be valid unified diff format
- Keep fixes minimal — change only what's necessary
- Explain the fix clearly in 1-2 sentences
- If test generation is requested, write a focused pytest test that catches the original bug
- Do NOT introduce new issues in your fix
- Preserve the original code style"""

RETRY_PROMPT = """Your previous fix attempt failed testing. Here's the test output:

{test_output}

Please provide a corrected fix that addresses the test failure. Output the same JSON schema as before."""

CONTEXT_PROMPT = """Here are relevant past fixes from this team's codebase for reference:

{rag_context}"""


class FixerAgent:
    """Proposes minimal patches for individual issues. Does NOT discover new issues."""

    scope = FIXER_SCOPE

    def __init__(self, rag_query_fn=None):
        self.llm = get_llm_client()
        self.rag_query_fn = rag_query_fn

    async def fix(
        self,
        issue: ReviewIssue,
        file_content: str,
        generate_tests: bool = True,
    ) -> FixResult:
        """Propose a fix for a single review issue."""
        # Principle 4: Block fixes to protected files
        if is_protected_file(issue.file):
            return FixResult(
                issue_id=issue.issue_id,
                status="escalated",
                failure_context=f"File '{issue.file}' is protected. Requires manual fix.",
            )

        severity_value = SEVERITY_LEVELS.get(issue.severity.value, 0)
        auto_applicable = severity_value <= AUTO_APPLY_MAX_SEVERITY

        system = FIXER_SYSTEM_PROMPT

        # Add RAG context
        if self.rag_query_fn:
            rag_context = await self.rag_query_fn(
                f"Past fixes for {issue.category.value} issues: {issue.title}"
            )
            if rag_context:
                system += "\n\n" + CONTEXT_PROMPT.format(rag_context=rag_context)

        user_content = f"""Fix this issue:

**Issue ID**: {issue.issue_id}
**Category**: {issue.category.value}
**Severity**: {issue.severity.value}
**Title**: {issue.title}
**Description**: {issue.description}
**File**: {issue.file}
**Lines**: {issue.line_range}
**Code Snippet**:
```
{issue.code_snippet}
```

**Full File Content**:
```
{file_content}
```

**Generate tests**: {"Yes — write a pytest test that catches the original bug" if generate_tests else "No"}"""

        messages = [{"role": "user", "content": user_content}]

        result = await self._call_llm(system, messages)
        result.auto_applicable = auto_applicable
        return result

    async def retry_fix(
        self,
        issue: ReviewIssue,
        file_content: str,
        previous_result: FixResult,
        test_output: str,
        generate_tests: bool = True,
    ) -> FixResult:
        """Retry a fix with test failure context."""
        system = FIXER_SYSTEM_PROMPT

        user_content = f"""Fix this issue:

**Issue ID**: {issue.issue_id}
**Title**: {issue.title}
**Description**: {issue.description}
**File**: {issue.file}

**Full File Content**:
```
{file_content}
```

**Previous fix attempt**:
```diff
{previous_result.diff}
```

{RETRY_PROMPT.format(test_output=test_output)}

**Generate tests**: {"Yes" if generate_tests else "No"}"""

        messages = [{"role": "user", "content": user_content}]

        result = await self._call_llm(system, messages)
        result.retry_count = previous_result.retry_count + 1
        result.auto_applicable = previous_result.auto_applicable
        return result

    async def _call_llm(self, system: str, messages: list) -> FixResult:
        """Make the LLM call and parse the result."""
        text = await self.llm.create_message(
            system=system,
            messages=messages,
            max_tokens=2048,
        )
        text = text.strip()

        # Extract JSON from the response
        start = text.find("{")
        end = text.rfind("}") + 1
        if start == -1 or end == 0:
            return FixResult(
                issue_id="unknown",
                status="failed",
                failure_context="Could not parse LLM response as JSON",
            )

        try:
            data = json.loads(text[start:end])
            result = FixResult(
                issue_id=data.get("issue_id", "unknown"),
                fix_type=data.get("fix_type", "patch"),
                diff=sanitize_diff_output(data.get("diff", "")),
                explanation=data.get("explanation", ""),
                test_generated=data.get("test_generated", False),
                test_code=data.get("test_code", ""),
                status="proposed",
            )
            # Principle 4: Validate output through guardrails
            is_valid, reason = validate_fix_result(result)
            if not is_valid:
                result.status = "escalated"
                result.failure_context = f"Guardrail blocked: {reason}"
            return result
        except json.JSONDecodeError:
            return FixResult(
                issue_id="unknown",
                status="failed",
                failure_context=f"JSON parse error in LLM response: {text[:200]}",
            )
