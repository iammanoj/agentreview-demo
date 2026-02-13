"""Arize Phoenix observability and tracing setup."""

import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from config import PHOENIX_COLLECTOR_ENDPOINT

# Try to import Phoenix — graceful fallback if not available
try:
    import phoenix as px
    from opentelemetry import trace
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from openinference.instrumentation.llama_index import LlamaIndexInstrumentor
    PHOENIX_AVAILABLE = True
except ImportError:
    PHOENIX_AVAILABLE = False


_initialized = False
_tracer = None


@dataclass
class PipelineMetrics:
    """Collected metrics for a pipeline run."""
    start_time: float = 0.0
    end_time: float = 0.0
    total_issues: int = 0
    total_fixes: int = 0
    fixes_passed: int = 0
    fixes_failed: int = 0
    retries: int = 0
    escalations: int = 0
    total_tokens: int = 0
    total_cost: float = 0.0
    agent_timings: dict = field(default_factory=dict)

    @property
    def total_time(self) -> float:
        if self.end_time and self.start_time:
            return self.end_time - self.start_time
        return 0.0

    @property
    def fix_acceptance_rate(self) -> float:
        if self.total_fixes == 0:
            return 0.0
        return self.fixes_passed / self.total_fixes

    def to_dict(self) -> dict:
        return {
            "total_time_seconds": round(self.total_time, 2),
            "total_issues": self.total_issues,
            "total_fixes": self.total_fixes,
            "fixes_passed": self.fixes_passed,
            "fixes_failed": self.fixes_failed,
            "fix_acceptance_rate": f"{self.fix_acceptance_rate:.0%}",
            "retries": self.retries,
            "escalations": self.escalations,
            "total_tokens": self.total_tokens,
            "estimated_cost": f"${self.total_cost:.4f}",
            "agent_timings": {
                k: f"{v:.2f}s" for k, v in self.agent_timings.items()
            },
        }


def init_tracing():
    """Initialize Arize Phoenix tracing."""
    global _initialized, _tracer

    if _initialized:
        return

    if not PHOENIX_AVAILABLE:
        print("[Arize] Phoenix not installed — tracing disabled")
        return

    try:
        # Launch local Phoenix instance for the demo
        px.launch_app()

        provider = TracerProvider()
        trace.set_tracer_provider(provider)

        # Instrument LlamaIndex
        LlamaIndexInstrumentor().instrument()

        _tracer = trace.get_tracer("agentreview")
        _initialized = True
        print(f"[Arize] Phoenix tracing initialized at {PHOENIX_COLLECTOR_ENDPOINT}")
    except Exception as e:
        print(f"[Arize] Failed to initialize: {e}")


def get_tracer():
    """Get the OpenTelemetry tracer."""
    return _tracer


@contextmanager
def trace_agent(agent_name: str, metrics: PipelineMetrics):
    """Context manager to trace an agent's execution."""
    start = time.time()

    if _tracer:
        with _tracer.start_as_current_span(agent_name) as span:
            span.set_attribute("agent.name", agent_name)
            try:
                yield span
            finally:
                elapsed = time.time() - start
                metrics.agent_timings[agent_name] = elapsed
                span.set_attribute("agent.duration_seconds", elapsed)
    else:
        try:
            yield None
        finally:
            elapsed = time.time() - start
            metrics.agent_timings[agent_name] = elapsed
