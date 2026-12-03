"""Keep profile reporting compatible with live Streamlit source updates."""

import sys
from importlib import reload
from threading import Lock


_RELOAD_LOCK = Lock()


def refresh_cached_profile_modules() -> bool:
    """Refresh older profile code before the page imports its table helpers."""
    with _RELOAD_LOCK:
        aggregation = sys.modules.get("versevad.profile_aggregation")
        profiles = sys.modules.get("versevad.workspace_profiles")
        tables = sys.modules.get("versevad.ui.profile_tables")

        summary_class = getattr(aggregation, "ScalarProfileSummary", None)
        summary_fields = getattr(summary_class, "__dataclass_fields__", {})
        stale_aggregation = (
            aggregation is not None and "distinct_type_identity_count" not in summary_fields
        )
        stale_profiles = profiles is not None and (
            not hasattr(getattr(profiles, "WorkspaceProfileMetric", None), "availability")
        )
        stale_tables = tables is not None and (
            getattr(tables, "PROFILE_TABLES_RUNTIME_VERSION", 0) < 1
        )
        if not (stale_aggregation or stale_profiles or stale_tables):
            return False

        # Refresh providers before consumers that import their functions.
        # Reloading the profile provider also replaces its derived-row cache.
        if stale_aggregation:
            reload(aggregation)
        if profiles is not None and (stale_aggregation or stale_profiles):
            reload(profiles)
        if tables is not None:
            reload(tables)
        return True
