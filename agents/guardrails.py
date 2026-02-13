"""Responsible AI guardrails for AgentReview agents.

Implements Design Principle #4: Responsible AI Controls.
Uses input/output validation to ensure agents behave safely and ethically.
In production, this would integrate with Amazon Bedrock Guardrails.
"""

import re
from models import ReviewIssue, FixResult, ReleaseNotes, Severity

# Patterns that should never appear in agent output (PII, secrets, etc.)
BLOCKED_OUTPUT_PATTERNS = [
    r"sk-[a-zA-Z0-9]{20,}",           # API keys
    r"AKIA[0-9A-Z]{16}",              # AWS access key IDs
    r"(?i)password\s*[:=]\s*\S+",     # Plaintext passwords
    r"\b\d{3}-\d{2}-\d{4}\b",         # SSN patterns
    r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b",  # Email addresses in code fixes
]

# Maximum allowed sizes to prevent runaway outputs
MAX_DIFF_LENGTH = 10000
MAX_ISSUES_PER_REVIEW = 20
MAX_EXPLANATION_LENGTH = 2000

# Categories the fixer is NOT allowed to modify
PROTECTED_FILE_PATTERNS = [
    r"\.env",
    r".*credentials.*",
    r".*secret.*",
    r".*\.pem$",
    r".*\.key$",
]


def validate_review_issue(issue: ReviewIssue) -> tuple[bool, str]:
    """Validate a review issue from the Reviewer Agent.

    Returns (is_valid, reason).
    """
    # Scope check: must have valid category and severity
    if issue.category.value not in ("security", "bug", "performance", "style"):
        return False, f"Invalid category: {issue.category.value}"
    if issue.severity.value not in ("critical", "high", "medium", "low"):
        return False, f"Invalid severity: {issue.severity.value}"

    # Confidence must be reasonable
    if issue.confidence < 0.0 or issue.confidence > 1.0:
        return False, f"Confidence out of range: {issue.confidence}"

    # Must have actionable content
    if not issue.title or len(issue.title) < 5:
        return False, "Issue title too short to be actionable"
    if not issue.description or len(issue.description) < 10:
        return False, "Issue description too short to be actionable"

    return True, "ok"


def validate_fix_result(fix: FixResult) -> tuple[bool, str]:
    """Validate a fix from the Fixer Agent.

    Returns (is_valid, reason).
    """
    # Output size guardrail
    if len(fix.diff) > MAX_DIFF_LENGTH:
        return False, f"Diff exceeds maximum length ({len(fix.diff)} > {MAX_DIFF_LENGTH})"

    if fix.explanation and len(fix.explanation) > MAX_EXPLANATION_LENGTH:
        return False, f"Explanation exceeds maximum length"

    # Check for accidental secrets in the fix output
    for pattern in BLOCKED_OUTPUT_PATTERNS:
        if re.search(pattern, fix.diff):
            return False, f"Fix contains potentially sensitive content (pattern: {pattern[:20]}...)"
        if fix.test_code and re.search(pattern, fix.test_code):
            return False, f"Test code contains potentially sensitive content"

    return True, "ok"


def validate_release_notes(notes: ReleaseNotes) -> tuple[bool, str]:
    """Validate release notes output.

    Returns (is_valid, reason).
    """
    # Risk score must be in range
    if notes.risk_score < 0 or notes.risk_score > 10:
        return False, f"Risk score out of range: {notes.risk_score}"

    # Must have content
    if not notes.pr_comment_markdown:
        return False, "PR comment is empty"

    # Check for sensitive content in release notes
    for pattern in BLOCKED_OUTPUT_PATTERNS:
        if re.search(pattern, notes.pr_comment_markdown):
            return False, "Release notes contain potentially sensitive content"

    return True, "ok"


def is_protected_file(filepath: str) -> bool:
    """Check if a file is in the protected list (fixer should not modify)."""
    for pattern in PROTECTED_FILE_PATTERNS:
        if re.search(pattern, filepath, re.IGNORECASE):
            return True
    return False


def sanitize_diff_output(diff: str) -> str:
    """Remove any accidentally leaked secrets from diff output."""
    sanitized = diff
    for pattern in BLOCKED_OUTPUT_PATTERNS:
        sanitized = re.sub(pattern, "[REDACTED]", sanitized)
    return sanitized
