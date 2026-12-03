import csv
import io
import zipfile

import pytest

from versevad.analysis.phase2 import analyze_lexicon, compare_lexicons
from versevad.application import AnalysisRequest, WorkspaceAnalysis, detailed_export_zip
from versevad.measurement_definitions import MEASUREMENTS, PRIMARY_MEASUREMENTS
from versevad.phase2_validation import (
    phase2_synthetic_emotion_lexicon,
    phase2_synthetic_intensity_lexicon,
)
from versevad.preprocessing import create_text_document
from versevad.profile_aggregation import ScalarEvidence, aggregate_scalar_evidence
from versevad.workspace_profiles import workspace_profile_metrics


def _affect_workspace(text, preprocessor):
    document = create_text_document("measurement-test", "Fixture", text)
    lexicons = (
        phase2_synthetic_emotion_lexicon(),
        phase2_synthetic_intensity_lexicon(),
    )
    results = tuple(analyze_lexicon(document, lexicon, preprocessor) for lexicon in lexicons)
    request = AnalysisRequest("Test", document.title, text, tuple(
        lexicon.metadata.lexicon_id for lexicon in lexicons
    ))
    return WorkspaceAnalysis(request, document, results, compare_lexicons(results))


@pytest.mark.parametrize("text, association_value", [("Stone.", 0), ("!!!", None)])
def test_category_registry_and_profiles_distinguish_zero_from_missing(
    preprocessor, text, association_value,
):
    workspace = _affect_workspace(text, preprocessor)
    rows = workspace_profile_metrics(workspace)
    associations = [row for row in rows if row.module_id == "emotion_association"]
    intensity = [row for row in rows if row.module_id == "emotion_intensity"]
    assert len(associations) == 60
    assert len(intensity) == 48
    all_lexical = [
        row for row in associations if row.profile.scope.value == "ALL_LEXICAL"
    ]
    assert all(row.value == association_value for row in all_lexical)
    assert all(row.value is None and row.denominator_count == 0 for row in intensity)
    assert all(row.numerator_count == 0 for row in associations)
    assert all(row.coverage.matched_token_count == (text == "Stone.") for row in all_lexical)


def test_complete_audit_preserves_absent_category_records(preprocessor):
    workspace = _affect_workspace("Stone.", preprocessor)
    with zipfile.ZipFile(io.BytesIO(detailed_export_zip(workspace, use_cache=False))) as archive:
        assert archive.testzip() is None
        def read(path):
            return list(csv.DictReader(io.StringIO(archive.read(path).decode("utf-8-sig"))))
        rows = read("03_MASTER_DATA/Master_Metrics.csv")
        anger, = [
            row for row in rows
            if row["metric_id"] == "emotion.association.anger.proportion"
            and row["lexical_scope"] == "all_lexical" and row["weighting"] == "token"
        ]
        assert float(anger["value"]) == 0
        assert (anger["category"], anger["numerator_count"]) == ("anger", "0")
        assert anger["denominator_count"] == "1"
        assert anger["matched_token_count"] == "1"
        fear, = [
            row for row in rows if row["metric_id"] == "emotion.intensity.fear.mean"
            and row["lexical_scope"] == "all_lexical" and row["weighting"] == "token"
        ]
        assert fear["value"] == ""
        assert fear["availability"] == "no_matching_observations"
        definition_ids = {
            row["metric_id"] for row in read("05_REPRODUCIBILITY/Comprehensive_Measurement_Dictionary.csv")
        }
        assert set(MEASUREMENTS) <= definition_ids
        statistics = read("03_MASTER_DATA/Profile_Statistics.csv")
        assert statistics
        assert {row["measurement_id"] for row in statistics} <= definition_ids
        meta, = read("05_REPRODUCIBILITY/Export_Metadata.csv")
        assert meta["generated_at_utc"].endswith("+00:00")
        assert meta["generated_at_utc"] in archive.read(
            "05_REPRODUCIBILITY/REPRODUCIBILITY_README.txt"
        ).decode("utf-8")


def test_lexical_statistics_preserve_order_independent_identities(preprocessor):
    document = create_text_document("numbers", "Numbers", "Bright dark cold warm")
    tokens = preprocessor.process_document(document).tokens
    evidence = tuple(ScalarEvidence(
        (token.token_id,), value, token.normalized_form
    ) for token, value in zip(tokens, (0.1, 0.2, 0.8, 0.9), strict=True))
    profiles = aggregate_scalar_evidence(tokens=tokens, observations=evidence)
    for row in profiles.values():
        if row.statistics.count != 4:
            continue
        assert row.statistics.mean == pytest.approx(0.5)
        assert row.statistics.median == pytest.approx(0.5)
        assert row.statistics.population_standard_deviation == pytest.approx(0.3535533906)
        assert row.statistics.first_quartile == pytest.approx(0.175)
        assert row.statistics.third_quartile == pytest.approx(0.825)
        assert row.net_midpoint_load == pytest.approx(row.statistics.count * (row.statistics.mean - 0.5))
        assert row.absolute_midpoint_load == pytest.approx(1.4)
        assert row.cumulative_value == pytest.approx(2.0)
        assert row.value_per_100_observations == pytest.approx(50)
        assert row.average_deviation_from_mean == pytest.approx(0.35)
        assert row.coverage.eligible_token_count == (
            row.coverage.matched_token_count + row.coverage.unmatched_token_count
        )
    reversed_profiles = aggregate_scalar_evidence(tokens=tokens, observations=evidence[::-1])
    assert reversed_profiles.keys() == profiles.keys()
    for profile, row in profiles.items():
        assert reversed_profiles[profile].average_deviation_from_mean == pytest.approx(
            row.average_deviation_from_mean
        )


def test_primary_aliases_are_unambiguous():
    identities = {(definition.module_id, definition.legacy_metric_id) for definition in PRIMARY_MEASUREMENTS}
    assert len(identities) == len(PRIMARY_MEASUREMENTS)
