"""AgentReview — Streamlit Dashboard with live agent status."""

import asyncio
import streamlit as st
import time
from models import PipelineState, AgentStatus, Severity, Category
from github_client import fetch_pr_info
from orchestrator.pipeline import ReviewPipeline
from orchestrator.feature_flags import get_all_flags, init_launchdarkly

# Page config
st.set_page_config(
    page_title="AgentReview",
    page_icon="🔍",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Custom CSS for styling
st.markdown("""
<style>
    .stApp { background-color: #0e1117; }
    .agent-card {
        background: #1a1f2e;
        border-radius: 10px;
        padding: 15px;
        margin: 8px 0;
        border-left: 4px solid #444;
    }
    .agent-running { border-left-color: #f0ad4e !important; }
    .agent-completed { border-left-color: #5cb85c !important; }
    .agent-error { border-left-color: #d9534f !important; }
    .severity-critical { color: #ff4444; font-weight: bold; }
    .severity-high { color: #ff8800; font-weight: bold; }
    .severity-medium { color: #ffbb33; }
    .severity-low { color: #88cc88; }
    .risk-gauge {
        height: 24px;
        border-radius: 12px;
        background: linear-gradient(to right, #5cb85c, #f0ad4e, #d9534f);
        position: relative;
    }
    .metric-card {
        background: #1a1f2e;
        border-radius: 8px;
        padding: 12px;
        text-align: center;
    }
</style>
""", unsafe_allow_html=True)


def init_session_state():
    """Initialize Streamlit session state."""
    if "pipeline_state" not in st.session_state:
        st.session_state.pipeline_state = None
    if "running" not in st.session_state:
        st.session_state.running = False
    if "metrics" not in st.session_state:
        st.session_state.metrics = None
    if "flags" not in st.session_state:
        init_launchdarkly()
        st.session_state.flags = get_all_flags()


def render_header():
    """Render the app header."""
    col1, col2 = st.columns([3, 1])
    with col1:
        st.title("AgentReview")
        st.caption("Multi-Agent PR Reviewer + Fixer | AWS AI Builder Lab 2026")
    with col2:
        st.markdown("**Tech Stack**")
        st.caption("Anthropic | LlamaIndex | Arize | LaunchDarkly | Pulumi | Coder | AWS")


def render_feature_flags():
    """Render LaunchDarkly feature flag controls in the sidebar."""
    st.sidebar.header("Feature Flags")
    st.sidebar.caption("Powered by LaunchDarkly")

    flags = st.session_state.flags

    auto_apply = st.sidebar.toggle(
        "Auto-apply fixes",
        value=flags.get("auto-apply-fixes", True),
        help="Auto-apply low/medium severity fixes without approval",
    )
    test_gen = st.sidebar.toggle(
        "Test generation",
        value=flags.get("enable-test-generation", True),
        help="Generate test cases for each proposed fix",
    )
    auto_commit = st.sidebar.toggle(
        "Auto-commit",
        value=flags.get("enable-auto-commit", False),
        help="Commit approved fixes directly to PR branch",
    )

    st.session_state.flags = {
        "auto-apply-fixes": auto_apply,
        "enable-test-generation": test_gen,
        "enable-auto-commit": auto_commit,
    }

    st.sidebar.divider()
    st.sidebar.header("About")
    st.sidebar.info(
        "**AgentReview** uses 3 AI agents to review your PRs:\n\n"
        "1. **Reviewer** — finds issues\n"
        "2. **Fixer** — proposes patches\n"
        "3. **Release Notes** — summarizes everything"
    )


def render_pr_input():
    """Render the PR URL input section."""
    st.markdown("### Submit a PR for Review")

    col1, col2 = st.columns([4, 1])
    with col1:
        pr_url = st.text_input(
            "GitHub PR URL",
            placeholder="https://github.com/owner/repo/pull/123",
            label_visibility="collapsed",
        )
    with col2:
        start_review = st.button(
            "Review PR",
            type="primary",
            use_container_width=True,
            disabled=st.session_state.running,
        )

    return pr_url, start_review


def render_agent_status(state: PipelineState):
    """Render live agent status cards."""
    st.markdown("### Agent Status")

    for name, agent_status in state.agent_statuses.items():
        status_emoji = {
            "idle": "⚪",
            "running": "🟡",
            "completed": "🟢",
            "error": "🔴",
        }.get(agent_status.status, "⚪")

        status_class = f"agent-{agent_status.status}"
        progress_pct = int(agent_status.progress * 100)

        col1, col2, col3 = st.columns([1, 3, 2])
        with col1:
            st.markdown(f"{status_emoji} **{name}**")
        with col2:
            st.progress(agent_status.progress, text=f"{progress_pct}%")
        with col3:
            st.caption(agent_status.current_task)


def render_issues(state: PipelineState):
    """Render the issues found panel."""
    st.markdown("### Issues Found")

    if not state.issues:
        st.info("Waiting for Reviewer Agent to find issues...")
        return

    severity_emoji = {
        Severity.CRITICAL: "🔴",
        Severity.HIGH: "🟠",
        Severity.MEDIUM: "🟡",
        Severity.LOW: "🟢",
    }

    for issue in sorted(state.issues, key=lambda i: -{"critical": 4, "high": 3, "medium": 2, "low": 1}.get(i.severity.value, 0)):
        emoji = severity_emoji.get(issue.severity, "⚪")
        with st.expander(f"{emoji} [{issue.severity.value.upper()}] {issue.title} — `{issue.file}`"):
            st.markdown(f"**Category**: {issue.category.value.title()}")
            st.markdown(f"**Confidence**: {issue.confidence:.0%}")
            st.markdown(f"**Description**: {issue.description}")
            if issue.reference:
                st.markdown(f"**Reference**: {issue.reference}")
            if issue.code_snippet:
                st.code(issue.code_snippet, language="python")


def render_fixes(state: PipelineState):
    """Render the proposed fixes panel."""
    st.markdown("### Proposed Fixes")

    if not state.fixes:
        st.info("Waiting for Fixer Agents to propose patches...")
        return

    for fix in state.fixes:
        status_emoji = {
            "proposed": "📋",
            "applied": "✅",
            "failed": "❌",
            "escalated": "⚠️",
        }.get(fix.status, "❓")

        issue = next((i for i in state.issues if i.issue_id == fix.issue_id), None)
        title = issue.title if issue else fix.issue_id

        with st.expander(f"{status_emoji} {fix.status.title()}: {title}"):
            st.markdown(f"**Explanation**: {fix.explanation}")
            if fix.diff:
                st.code(fix.diff, language="diff")
            if fix.test_generated and fix.test_code:
                st.markdown(f"**Test Result**: {fix.test_result}")
                st.code(fix.test_code, language="python")
            if fix.retry_count > 0:
                st.warning(f"Required {fix.retry_count} retry(s)")
            if fix.status == "escalated":
                st.error(f"Escalated: {fix.failure_context}")

            # Approval buttons for high-severity fixes
            if fix.status == "proposed":
                col1, col2 = st.columns(2)
                with col1:
                    if st.button(f"Approve", key=f"approve_{fix.issue_id}"):
                        fix.status = "applied"
                        st.rerun()
                with col2:
                    if st.button(f"Reject", key=f"reject_{fix.issue_id}"):
                        fix.status = "failed"
                        st.rerun()


def render_release_notes(state: PipelineState):
    """Render the release notes panel."""
    st.markdown("### Release Notes")

    if not state.release_notes:
        st.info("Waiting for Release Notes Agent...")
        return

    rn = state.release_notes

    # Risk score gauge
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        risk_color = "🟢" if rn.risk_score <= 3 else "🟡" if rn.risk_score <= 6 else "🔴"
        st.metric("Risk Score", f"{risk_color} {rn.risk_score}/10")
    with col2:
        st.metric("Total Issues", rn.total_issues)
    with col3:
        st.metric("Fixed", rn.fixed_count)
    with col4:
        st.metric("Needs Review", rn.pending_count + rn.escalated_count)

    st.markdown(f"**Risk Assessment**: {rn.risk_justification}")

    # Tabbed output
    tab1, tab2 = st.tabs(["PR Comment", "Changelog"])
    with tab1:
        st.markdown(rn.pr_comment_markdown)
        st.button("Copy to Clipboard", key="copy_pr")
    with tab2:
        st.markdown(rn.changelog_markdown)
        st.button("Copy to Clipboard", key="copy_changelog")


def render_metrics(metrics: dict | None):
    """Render the Arize metrics footer."""
    st.markdown("### Pipeline Metrics")
    st.caption("Powered by Arize Phoenix")

    if not metrics:
        st.info("Metrics will appear after the review completes.")
        return

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("Pipeline Time", metrics.get("total_time_seconds", "—"))
    with col2:
        st.metric("Total Tokens", metrics.get("total_tokens", "—"))
    with col3:
        st.metric("Fix Rate", metrics.get("fix_acceptance_rate", "—"))
    with col4:
        st.metric("Est. Cost", metrics.get("estimated_cost", "—"))

    if metrics.get("agent_timings"):
        st.markdown("**Agent Timings**")
        for agent, timing in metrics["agent_timings"].items():
            st.caption(f"  {agent}: {timing}")


async def run_pipeline(pr_url: str, status_placeholder):
    """Execute the review pipeline with live UI updates."""
    # Fetch PR info
    with st.spinner("Fetching PR from GitHub..."):
        try:
            pr_info = fetch_pr_info(pr_url)
        except Exception as e:
            st.error(f"Failed to fetch PR: {e}")
            st.session_state.running = False
            return

    st.success(f"Loaded PR: **{pr_info.title}** ({len(pr_info.files_changed)} files changed)")

    # Set up pipeline with UI callback
    def on_state_update(state: PipelineState):
        st.session_state.pipeline_state = state

    # Try to initialize RAG (non-blocking if it fails)
    rag_query_fn = None
    try:
        from rag.review_index import ReviewRAG
        rag = ReviewRAG()
        rag_query_fn = rag.query
    except Exception as e:
        st.warning(f"RAG initialization skipped: {e}")

    pipeline = ReviewPipeline(rag_query_fn=rag_query_fn, on_update=on_state_update)

    # Run the pipeline
    state = await pipeline.run(pr_info)

    st.session_state.pipeline_state = state
    st.session_state.metrics = pipeline.get_metrics()
    st.session_state.running = False


def main():
    """Main app entry point."""
    init_session_state()
    render_header()
    render_feature_flags()

    st.divider()

    # PR Input
    pr_url, start_review = render_pr_input()

    # Handle review start
    if start_review and pr_url:
        st.session_state.running = True
        st.session_state.pipeline_state = PipelineState()

        status_placeholder = st.empty()
        asyncio.run(run_pipeline(pr_url, status_placeholder))

    st.divider()

    # Render current state
    state = st.session_state.pipeline_state
    if state and state.started:
        col1, col2 = st.columns(2)

        with col1:
            render_agent_status(state)
            st.divider()
            render_issues(state)

        with col2:
            render_fixes(state)
            st.divider()
            render_release_notes(state)

        st.divider()
        render_metrics(st.session_state.metrics)


if __name__ == "__main__":
    main()
