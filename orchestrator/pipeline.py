"""Streaming fan-out pipeline orchestrator for AgentReview."""

import asyncio
import time
from typing import Callable

from models import (
    PRInfo, ReviewIssue, FixResult, ReleaseNotes,
    AgentStatus, PipelineState, Severity,
)
from agents.reviewer import ReviewerAgent
from agents.fixer import FixerAgent
from agents.release_notes import ReleaseNotesAgent
from orchestrator.feature_flags import get_flag, init_launchdarkly
from orchestrator.tracing import (
    init_tracing, trace_agent, PipelineMetrics,
)
from config import SEVERITY_LEVELS, AUTO_APPLY_MAX_SEVERITY, MAX_FIX_RETRIES


class ReviewPipeline:
    """Orchestrates the streaming fan-out review pipeline.

    Flow: Reviewer streams issues → Fixer processes each in parallel → Release Notes aggregates.
    """

    def __init__(self, rag_query_fn=None, on_update: Callable | None = None):
        """
        Args:
            rag_query_fn: Async function for querying RAG. Passed to agents.
            on_update: Callback fired on every state change (for Streamlit live updates).
        """
        self.reviewer = ReviewerAgent(rag_query_fn=rag_query_fn)
        self.fixer = FixerAgent(rag_query_fn=rag_query_fn)
        self.release_notes_agent = ReleaseNotesAgent()
        self.on_update = on_update
        self.state = PipelineState()
        self.metrics = PipelineMetrics()

        # Initialize integrations
        init_launchdarkly()
        init_tracing()

    def _update_agent_status(self, name: str, **kwargs):
        """Update an agent's status and notify the UI."""
        if name not in self.state.agent_statuses:
            self.state.agent_statuses[name] = AgentStatus(agent_name=name)
        for k, v in kwargs.items():
            setattr(self.state.agent_statuses[name], k, v)
        if self.on_update:
            self.on_update(self.state)

    async def run(self, pr_info: PRInfo) -> PipelineState:
        """Execute the full review pipeline."""
        self.state.pr_info = pr_info
        self.state.started = True
        self.metrics.start_time = time.time()

        # Initialize agent statuses
        self._update_agent_status("Reviewer Agent", status="idle", current_task="Waiting to start")
        self._update_agent_status("Release Notes Agent", status="idle", current_task="Waiting for review")

        try:
            # Phase 1: Review (streaming) + Fix (fan-out)
            await self._review_and_fix(pr_info)

            # Phase 2: Release Notes (aggregation)
            await self._generate_release_notes(pr_info)

        except Exception as e:
            self.state.error = str(e)
            raise
        finally:
            self.metrics.end_time = time.time()
            self.state.completed = True
            if self.on_update:
                self.on_update(self.state)

        return self.state

    async def _review_and_fix(self, pr_info: PRInfo):
        """Stream issues from Reviewer and fan-out to Fixer agents."""
        fix_tasks: list[asyncio.Task] = []
        issue_count = 0

        self._update_agent_status("Reviewer Agent", status="running", current_task="Analyzing diff...")

        with trace_agent("Reviewer Agent", self.metrics):
            async for issue in self.reviewer.review(pr_info):
                issue_count += 1
                self.state.issues.append(issue)
                self.metrics.total_issues += 1

                self._update_agent_status(
                    "Reviewer Agent",
                    current_task=f"Found: {issue.title}",
                    items_processed=issue_count,
                    progress=min(0.9, issue_count / 10),  # Estimate ~10 issues max
                )

                # Fan-out: spawn a Fixer task for this issue
                fixer_name = f"Fixer Agent #{issue_count}"
                self._update_agent_status(fixer_name, status="running", current_task=f"Fixing: {issue.title}")
                task = asyncio.create_task(self._fix_issue(issue, pr_info, fixer_name))
                fix_tasks.append(task)

        self._update_agent_status(
            "Reviewer Agent",
            status="completed",
            current_task=f"Done — {issue_count} issues found",
            progress=1.0,
            items_processed=issue_count,
            items_total=issue_count,
        )

        # Wait for all fix tasks to complete
        if fix_tasks:
            await asyncio.gather(*fix_tasks)

    async def _fix_issue(self, issue: ReviewIssue, pr_info: PRInfo, fixer_name: str):
        """Fix a single issue with retry logic."""
        generate_tests = get_flag("enable-test-generation")
        auto_apply = get_flag("auto-apply-fixes")

        # Get file content from diff (simplified — in production, fetch from GitHub)
        file_content = self._extract_file_from_diff(issue.file, pr_info.diff)

        with trace_agent(fixer_name, self.metrics):
            # First attempt
            result = await self.fixer.fix(issue, file_content, generate_tests=generate_tests)
            self.metrics.total_fixes += 1

            # Simulate test execution (in production, this uses Coder workspace)
            test_passed = await self._run_tests_in_coder(result)

            if test_passed:
                severity_value = SEVERITY_LEVELS.get(issue.severity.value, 0)
                if auto_apply and severity_value <= AUTO_APPLY_MAX_SEVERITY:
                    result.status = "applied"
                else:
                    result.status = "proposed"
                result.test_result = "passed"
                self.metrics.fixes_passed += 1
            else:
                # Retry once
                self._update_agent_status(fixer_name, current_task=f"Retrying fix for: {issue.title}")
                self.metrics.retries += 1

                retry_result = await self.fixer.retry_fix(
                    issue, file_content, result,
                    test_output="Test assertion failed: expected output did not match",
                    generate_tests=generate_tests,
                )

                retry_test_passed = await self._run_tests_in_coder(retry_result)

                if retry_test_passed:
                    result = retry_result
                    result.test_result = "passed"
                    result.status = "proposed"
                    self.metrics.fixes_passed += 1
                else:
                    # Escalate
                    result.status = "escalated"
                    result.test_result = "failed"
                    result.failure_context = "Fix failed after 1 retry. Needs human review."
                    self.metrics.escalations += 1
                    self.metrics.fixes_failed += 1

            self.state.fixes.append(result)
            self._update_agent_status(
                fixer_name,
                status="completed",
                current_task=f"{result.status.title()}: {issue.title}",
                progress=1.0,
            )

    async def _run_tests_in_coder(self, fix_result: FixResult) -> bool:
        """Run tests in a Coder ephemeral workspace.

        For MVP, this simulates test execution. In production, this would:
        1. Spin up a Coder workspace
        2. Clone the repo
        3. Apply the patch
        4. Run pytest / npm test
        5. Return pass/fail
        6. Tear down workspace
        """
        # Simulate: most fixes pass on first try
        await asyncio.sleep(0.5)  # Simulate test execution time
        # For demo purposes, fixes with test code are more likely to pass
        if fix_result.test_code:
            return True
        return fix_result.retry_count == 0  # First attempt passes, retries may not

    async def _generate_release_notes(self, pr_info: PRInfo):
        """Generate release notes from all issues and fixes."""
        self._update_agent_status(
            "Release Notes Agent",
            status="running",
            current_task="Synthesizing review results...",
        )

        with trace_agent("Release Notes Agent", self.metrics):
            release_notes = await self.release_notes_agent.generate(
                pr_info, self.state.issues, self.state.fixes,
            )
            self.state.release_notes = release_notes

        self._update_agent_status(
            "Release Notes Agent",
            status="completed",
            current_task=f"Done — Risk score: {release_notes.risk_score}/10",
            progress=1.0,
        )

    def _extract_file_from_diff(self, filename: str, diff: str) -> str:
        """Extract file content relevant to a specific file from the diff.

        Simplified for MVP — returns the diff hunks for that file.
        """
        lines = diff.split("\n")
        in_file = False
        file_lines = []

        for line in lines:
            if line.startswith("diff --git"):
                in_file = filename in line
            if in_file:
                file_lines.append(line)

        return "\n".join(file_lines) if file_lines else diff

    def get_metrics(self) -> dict:
        """Return pipeline metrics for the Arize panel."""
        return self.metrics.to_dict()
