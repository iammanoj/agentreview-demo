"""LaunchDarkly feature flag integration."""

import ldclient
from ldclient import Context
from ldclient.config import Config as LDConfig
from config import LAUNCHDARKLY_SDK_KEY, DEFAULT_FLAGS


_initialized = False


def init_launchdarkly():
    """Initialize the LaunchDarkly SDK client."""
    global _initialized
    if _initialized:
        return

    if not LAUNCHDARKLY_SDK_KEY:
        print("[LaunchDarkly] No SDK key configured — using default flag values")
        return

    ldclient.set_config(LDConfig(LAUNCHDARKLY_SDK_KEY))
    if ldclient.get().is_initialized():
        print("[LaunchDarkly] Client initialized successfully")
        _initialized = True
    else:
        print("[LaunchDarkly] Client failed to initialize — using defaults")


def get_flag(flag_key: str, default: bool | None = None) -> bool:
    """Get a feature flag value."""
    if default is None:
        default = DEFAULT_FLAGS.get(flag_key, False)

    if not _initialized or not LAUNCHDARKLY_SDK_KEY:
        return default

    context = Context.builder("agentreview-user").kind("user").name("demo-user").build()
    return ldclient.get().variation(flag_key, context, default)


def get_all_flags() -> dict[str, bool]:
    """Get all feature flag values."""
    return {
        "auto-apply-fixes": get_flag("auto-apply-fixes"),
        "enable-test-generation": get_flag("enable-test-generation"),
        "enable-auto-commit": get_flag("enable-auto-commit"),
    }


def shutdown_launchdarkly():
    """Gracefully shut down the LaunchDarkly client."""
    global _initialized
    if _initialized:
        ldclient.get().close()
        _initialized = False
