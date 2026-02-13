"""Central configuration for AgentReview."""

import os
from dotenv import load_dotenv

load_dotenv()

# Anthropic
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
CLAUDE_MODEL = "claude-sonnet-4-5-20250929"

# LaunchDarkly
LAUNCHDARKLY_SDK_KEY = os.getenv("LAUNCHDARKLY_SDK_KEY", "")

# Arize
PHOENIX_API_KEY = os.getenv("PHOENIX_API_KEY", "")
PHOENIX_COLLECTOR_ENDPOINT = os.getenv("PHOENIX_COLLECTOR_ENDPOINT", "http://localhost:6006")

# AWS
AWS_REGION = os.getenv("AWS_REGION", "us-east-1")

# Coder
CODER_URL = os.getenv("CODER_URL", "")
CODER_TOKEN = os.getenv("CODER_TOKEN", "")

# Feature flag defaults (used when LaunchDarkly is unavailable)
DEFAULT_FLAGS = {
    "auto-apply-fixes": True,
    "enable-test-generation": True,
    "enable-auto-commit": False,
}

# Severity tiers
SEVERITY_LEVELS = {
    "critical": 4,
    "high": 3,
    "medium": 2,
    "low": 1,
}

# Auto-apply threshold: issues at or below this severity get auto-applied
AUTO_APPLY_MAX_SEVERITY = 2  # medium and below

# Fixer retry config
MAX_FIX_RETRIES = 1
