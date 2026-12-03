from types import ModuleType, SimpleNamespace

import pytest

from versevad.ui import profile_runtime


AGGREGATION = "versevad.profile_aggregation"
PROFILES = "versevad.workspace_profiles"
TABLES = "versevad.ui.profile_tables"


@pytest.mark.parametrize(
    ("stale_modules", "expected"),
    [
        ((), ()),
        ((AGGREGATION, PROFILES, TABLES), (AGGREGATION, PROFILES, TABLES)),
        ((AGGREGATION,), (AGGREGATION, PROFILES, TABLES)),
        ((PROFILES,), (PROFILES, TABLES)),
        ((TABLES,), (TABLES,)),
    ],
)
def test_live_profile_refresh_reloads_providers_before_consumers(
    monkeypatch, stale_modules, expected,
):
    aggregation = ModuleType(AGGREGATION)
    aggregation.ScalarProfileSummary = SimpleNamespace(
        __dataclass_fields__={} if AGGREGATION in stale_modules
        else {"distinct_type_identity_count": object()}
    )
    profiles = ModuleType(PROFILES)
    profiles.WorkspaceProfileMetric = (
        type("OldMetric", (), {}) if PROFILES in stale_modules
        else type("CurrentMetric", (), {"availability": property(lambda _self: "available")})
    )
    tables = ModuleType(TABLES)
    if TABLES not in stale_modules:
        tables.PROFILE_TABLES_RUNTIME_VERSION = 1
    for module in (aggregation, profiles, tables):
        monkeypatch.setitem(profile_runtime.sys.modules, module.__name__, module)

    reloaded = []
    monkeypatch.setattr(profile_runtime, "reload", lambda module: reloaded.append(module.__name__))

    assert profile_runtime.refresh_cached_profile_modules() is bool(expected)
    assert tuple(reloaded) == expected
