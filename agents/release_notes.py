"""Release Notes Agent — synthesizes review findings into structured outputs.

Design Principles Applied:
- Principle 1 (Clear Scope): Only synthesizes; never reviews code or proposes fixes.
- Principle 2 (Explicit Instructions): Exact JSON schema, risk calculation formula provided.
- Principle 4 (Responsible AI): Output validated for sensitive content before returning.
- Principle 5 (Reasoning Complexity): Risk score includes justification for transparency.
"""

import json
from models import ReviewIssue, FixResult, ReleaseNotes, PRInfo
from llm_client import get_llm_client
from agents.base import RELEASE_NOTES_SCOPE
from agents.guardrails import validate_release_notes

RELEASE_NOTES_SYSTEM_PROMPT = """You are an expert technical writer. Given a list of code review issues and their fixes, generate two outputs:

1. **PR Comment** — A markdown-formatted GitHub PR comment summarizing the review
2. **Changelog Entry** — A CHANGELOG.md-style entry

Also calculate a risk score (1-10) based on unresolved issues.

Output a single JSON object:
{
  "risk_score": 1-10,
  "risk_justification": "Brief explanation of the risk score",
  "pr_comment_markdown": "Full GitHub PR comment in markdown",
  "changelog_markdown": "CHANGELOG.md entry in markdown",
  "total_issues": N,
  "fixed_count": N,
  "pending_count": N,
  "escalated_count": N
}

Risk Score Calculation:
- +3 per unresolved critical issue
- +2 per unresolved high issue
- +1 per unresolved medium issue
- +0.5 per unresolved low issue
- -1 for each issue with a validated fix
- Clamp to 1-10

PR Comment format should include:
- Header with emoji and project name
- Risk score with visual bar
- Issues table (sortable by severity)
- Changes summary (fixed, pending, escalated counts)
- Reviewer checklist with actionable items

Changelog format should use Keep a Changelog sections:
- Security, Fixed, Changed, Added (only sections that have entries)"""


class ReleaseNotesAgent:
    """Synthesizes review results into summaries. Does NOT review or fix code."""

    scope = RELEASE_NOTES_SCOPE

    def __init__(self):
        self.llm = get_llm_client()

    async def generate(
        self,
        pr_info: PRInfo,
        issues: list[ReviewIssue],
        fixes: list[FixResult],
    ) -> ReleaseNotes:
        """Generate release notes from review results."""
        # Build summary of issues and fixes
        issues_summary = []
        for issue in issues:
            fix = next((f for f in fixes if f.issue_id == issue.issue_id), None)
            fix_status = fix.status if fix else "no fix attempted"
            test_status = fix.test_result if fix and fix.test_generated else "n/a"
            issues_summary.append({
                "issue_id": issue.issue_id,
                "category": issue.category.value,
                "severity": issue.severity.value,
                "title": issue.title,
                "file": issue.file,
                "fix_status": fix_status,
                "test_status": test_status,
                "auto_applied": fix.auto_applicable if fix else False,
            })

        user_content = f"""Generate release notes for this PR review:

**PR**: {pr_info.title} ({pr_info.url})
**Files Changed**: {', '.join(pr_info.files_changed)}
**Branch**: {pr_info.head_branch} → {pr_info.base_branch}

**Issues and Fixes**:
```json
{json.dumps(issues_summary, indent=2)}
```

Total issues found: {len(issues)}
"""

        text = await self.llm.create_message(
            system=RELEASE_NOTES_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_content}],
            max_tokens=3000,
        )
        text = text.strip()

        # Extract JSON
        start = text.find("{")
        end = text.rfind("}") + 1
        if start == -1 or end == 0:
            return self._fallback_notes(issues, fixes)

        try:
            data = json.loads(text[start:end])
            notes = ReleaseNotes(**data)
            # Principle 4: Validate output through guardrails
            is_valid, reason = validate_release_notes(notes)
            if not is_valid:
                return self._fallback_notes(issues, fixes)
            return notes
        except (json.JSONDecodeError, ValueError):
            return self._fallback_notes(issues, fixes)

    def _fallback_notes(self, issues: list[ReviewIssue], fixes: list[FixResult]) -> ReleaseNotes:
        """Generate basic release notes if LLM parsing fails."""
        fixed = sum(1 for f in fixes if f.status == "applied")
        escalated = sum(1 for f in fixes if f.status == "escalated")
        pending = len(issues) - fixed - escalated

        return ReleaseNotes(
            risk_score=min(10, max(1, len(issues) - fixed)),
            risk_justification="Auto-calculated based on issue counts",
            pr_comment_markdown=f"## AgentReview Summary\n\n{len(issues)} issues found, {fixed} fixed, {pending} pending review.",
            changelog_markdown=f"## [Unreleased]\n\n### Fixed\n- {fixed} issues auto-fixed",
            total_issues=len(issues),
            fixed_count=fixed,
            pending_count=pending,
            escalated_count=escalated,
        )
