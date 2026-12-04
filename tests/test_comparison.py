import csv
import io
import zipfile
from types import SimpleNamespace

import pytest
import pandas as pd
import pyarrow as pa

from versevad.analysis.phase2 import analyze_lexicon, compare_lexicons
from versevad.application import AnalysisRequest, WorkspaceAnalysis, detailed_export_zip
from versevad.exports.archive_contract import read_analysis_report, read_master_metrics
from scripts.validate_complete_audit import validate
from versevad.comparison import (
    PoemComparisonSet,
    PoemComparisonSetRow,
    PoemComparisonSetValue,
    build_poem_comparison,
    build_poem_comparison_set,
    comparison_rows,
    comparison_set_rows,
)
from versevad.exports.comparison import (
    export_poem_comparison_csv,
    export_poem_comparison_docx,
    export_poem_comparison_set_bundle,
    export_poem_comparison_set_csv,
    export_poem_comparison_set_docx,
    export_poem_comparison_set_selected_csv,
)
from versevad.analysis_profiles import (
    AggregationWeighting,
    LexicalScope,
    ProfileSelection,
)
from versevad.phase2_validation import (
    phase2_synthetic_emotion_lexicon,
    phase2_synthetic_intensity_lexicon,
    phase2_synthetic_vad_lexicon,
)
from versevad.preprocessing import PreparedPoemPreprocessor, create_text_document
from versevad.ui.comparison import (
    _REPORT_SECTIONS,
    _arrow_safe_display_frame,
    _chart_domain,
    _comparison_metric_family,
    _comparison_set_frame,
    _ordered_metric_families,
    _report_location,
)
from versevad.workspace_profiles import workspace_profile_metrics


def _workspace(preprocessor, *, identifier: str, title: str, text: str):
    document = create_text_document(identifier, title, text)
    poem = preprocessor.process_document(document)
    result = analyze_lexicon(
        document,
        phase2_synthetic_vad_lexicon(),
        PreparedPoemPreprocessor(poem),
        minimum_match_requirement=1,
    )
    request = AnalysisRequest(
        project_name="Comparison test",
        title=title,
        original_text=text,
        lexicon_ids=(result.lexicon_metadata.lexicon_id,),
        minimum_match_requirement=1,
    )
    return WorkspaceAnalysis(
        request=request,
        document=document,
        results=(result,),
        comparison=compare_lexicons((result,)),
        poem_document=poem,
    )


def _emotion_workspace(preprocessor, *, identifier: str, title: str, text: str):
    document = create_text_document(identifier, title, text)
    poem = preprocessor.process_document(document)
    prepared = PreparedPoemPreprocessor(poem)
    results = (
        analyze_lexicon(
            document,
            phase2_synthetic_emotion_lexicon(),
            prepared,
            minimum_match_requirement=1,
        ),
        analyze_lexicon(
            document,
            phase2_synthetic_intensity_lexicon(),
            prepared,
            minimum_match_requirement=1,
        ),
    )
    request = AnalysisRequest(
        project_name="Comparison test",
        title=title,
        original_text=text,
        lexicon_ids=tuple(
            result.lexicon_metadata.lexicon_id for result in results
        ),
        minimum_match_requirement=1,
    )
    return WorkspaceAnalysis(
        request=request,
        document=document,
        results=results,
        comparison=compare_lexicons(results),
        poem_document=poem,
    )


@pytest.fixture
def poem_comparison(preprocessor):
    first = _workspace(
        preprocessor,
        identifier="comparison-a",
        title="Poem A",
        text="Very dark night glows.\nBright night glows.",
    )
    second = _workspace(
        preprocessor,
        identifier="comparison-b",
        title="Poem B",
        text="Bright bright bright glows.\nNight glows.",
    )
    return build_poem_comparison(first, second)


@pytest.fixture
def poem_comparison_set(preprocessor):
    analyses = (
        _workspace(
            preprocessor,
            identifier="comparison-set-a",
            title="Poem A",
            text="Very dark night glows.\nBright night glows.",
        ),
        _workspace(
            preprocessor,
            identifier="comparison-set-b",
            title="Poem B",
            text="Bright bright bright glows.\nNight glows.",
        ),
        _workspace(
            preprocessor,
            identifier="comparison-set-c",
            title="Poem C",
            text="Dark night.\nVery bright glows.",
        ),
    )
    return build_poem_comparison_set(analyses)


def test_comparison_reports_like_for_like_means_dispersion_and_loads(
    poem_comparison,
) -> None:
    rows = comparison_rows(
        poem_comparison,
        analysis_view="all_matched",
        weighting="token",
    )
    by_id = {row.metric_id: row for row in rows}
    prefix = "vad.synthetic_vad_phase2.valence"

    mean = by_id[f"{prefix}.mean"]
    dispersion = by_id[f"{prefix}.population_sd"]
    cumulative = by_id[f"{prefix}.above_midpoint"]
    normalized = by_id[f"{prefix}.absolute_midpoint_per_observation"]
    normalized_per_100 = by_id[f"{prefix}.absolute_midpoint_per_100"]
    mean_centered = by_id[f"{prefix}.average_deviation_from_poem_mean"]

    assert mean.value_a is not None
    assert mean.value_b is not None
    assert mean.difference_b_minus_a == pytest.approx(
        float(mean.value_b) - float(mean.value_a)
    )
    assert dispersion.value_a is not None
    assert dispersion.note.startswith("Within-poem lexical dispersion")
    assert cumulative.value_a is not None
    assert cumulative.denominator_a.endswith("matched tokens")
    assert normalized.value_a is not None
    assert normalized_per_100.value_a == pytest.approx(
        float(normalized.value_a) * 100
    )
    assert mean_centered.value_a is not None
    assert "own lexical mean" in mean_centered.note
    assert f"{prefix}.rating_total" not in by_id


def test_comparison_type_view_changes_repetition_sensitive_denominator(
    poem_comparison,
) -> None:
    token_rows = comparison_rows(poem_comparison, weighting="token")
    type_rows = comparison_rows(poem_comparison, weighting="type")
    metric_id = "vad.synthetic_vad_phase2.valence.mean"
    token = next(row for row in token_rows if row.metric_id == metric_id)
    type_weighted = next(row for row in type_rows if row.metric_id == metric_id)

    assert token.denominator_b != type_weighted.denominator_b
    assert token.value_b != type_weighted.value_b


def test_comparison_retains_nrc_association_and_intensity_rows_in_stopword_view(
    preprocessor,
) -> None:
    first = _emotion_workspace(
        preprocessor,
        identifier="emotion-a",
        title="Emotion A",
        text="Joy and fear rage.",
    )
    second = _emotion_workspace(
        preprocessor,
        identifier="emotion-b",
        title="Emotion B",
        text="Fear fear and joy.",
    )

    rows = comparison_rows(
        build_poem_comparison(first, second),
        analysis_view="stopwords_excluded",
        weighting="token",
    )
    metric_ids = {row.metric_id for row in rows}

    assert "emotion.synthetic_emotion_phase2.positive.proportion" in metric_ids
    assert "emotion.synthetic_emotion_phase2.negative.proportion" in metric_ids
    assert "emotion_intensity.synthetic_intensity_phase2.anger.mean" in metric_ids


def test_emotion_values_do_not_replace_resource_coverage(
    preprocessor,
) -> None:
    first = _emotion_workspace(
        preprocessor,
        identifier="emotion-coverage-a",
        title="Emotion coverage A",
        text="Joy and fear rage beside an unrated stone.",
    )
    second = _emotion_workspace(
        preprocessor,
        identifier="emotion-coverage-b",
        title="Emotion coverage B",
        text="Fear and joy wait beside another unrated stone.",
    )
    profile_rows = [
        row
        for row in workspace_profile_metrics(first)
        if row.module_id in {"emotion_association", "emotion_intensity"}
        and row.profile.scope is LexicalScope.STOPWORD_EXCLUDED
        and row.profile.weighting is AggregationWeighting.TOKEN
    ]
    by_source: dict[str, list] = {}
    for row in profile_rows:
        by_source.setdefault(row.source_id, []).append(row)
    assert by_source
    for source_rows in by_source.values():
        coverages = {row.coverage.token_coverage for row in source_rows}
        assert len(coverages) == 1
        assert any(row.value != row.coverage.token_coverage for row in source_rows)

    comparison = comparison_rows(
        build_poem_comparison(first, second),
        analysis_view="stopwords_excluded",
        weighting="token",
    )
    association_rows = [
        row for row in comparison if row.metric_id.startswith("emotion.")
    ]
    assert association_rows
    assert any(row.value_a != row.coverage_a for row in association_rows)
    assert len({row.coverage_a for row in association_rows}) == 1
    assert all("eligible tokens matched" in row.denominator_a for row in association_rows)


def test_comparison_rejects_mismatched_configuration(
    poem_comparison,
) -> None:
    mismatched = WorkspaceAnalysis(
        request=AnalysisRequest(
            **{
                **poem_comparison.second.request.__dict__,
                "minimum_match_requirement": 9,
            }
        ),
        document=poem_comparison.second.document,
        results=poem_comparison.second.results,
        comparison=poem_comparison.second.comparison,
        poem_document=poem_comparison.second.poem_document,
    )
    with pytest.raises(ValueError, match="shared configuration"):
        build_poem_comparison(poem_comparison.first, mismatched)


def test_comparison_csv_and_docx_exports_are_auditable(poem_comparison) -> None:
    csv_content = export_poem_comparison_csv(poem_comparison)
    rows = list(
        csv.DictReader(io.StringIO(csv_content.decode("utf-8-sig")))
    )

    assert rows
    assert rows[0]["poem_a_title"] == "Poem A"
    assert rows[0]["poem_b_title"] == "Poem B"
    assert "difference_b_minus_a" in rows[0]
    assert "poem_a_denominator" in rows[0]
    assert "poem_b_coverage" in rows[0]

    docx_content = export_poem_comparison_docx(poem_comparison)
    with zipfile.ZipFile(io.BytesIO(docx_content)) as archive:
        document_xml = archive.read("word/document.xml").decode("utf-8")
    assert "Computational Poetics" in document_xml
    assert "Analysis Report" in document_xml
    assert "Poem A compared with Poem B" in document_xml


def test_comparison_set_supports_three_poems_and_descriptive_ranges(
    poem_comparison_set,
) -> None:
    rows = comparison_set_rows(poem_comparison_set)
    mean = next(
        row
        for row in rows
        if row.metric_id == "vad.synthetic_vad_phase2.valence.mean"
    )
    values = [float(value.value) for value in mean.values]

    assert len(mean.values) == 3
    assert mean.contributing_poem_count == 3
    assert mean.numeric_mean == pytest.approx(sum(values) / 3)
    assert mean.numeric_population_standard_deviation is not None
    assert mean.numeric_range == pytest.approx(max(values) - min(values))


def test_comparison_set_enforces_two_to_ten_poem_boundary(
    poem_comparison_set,
) -> None:
    analyses = poem_comparison_set.analyses

    with pytest.raises(ValueError, match="between 2 and 10"):
        build_poem_comparison_set(analyses[:1])
    with pytest.raises(ValueError, match="between 2 and 10"):
        build_poem_comparison_set(analyses * 4)


def test_comparison_set_exports_are_long_form_without_pairwise_differences(
    poem_comparison_set,
) -> None:
    csv_content = export_poem_comparison_set_csv(poem_comparison_set)
    rows = list(csv.DictReader(io.StringIO(csv_content.decode("utf-8-sig"))))

    assert rows
    assert {row["poem_title"] for row in rows} == {
        "Poem A",
        "Poem B",
        "Poem C",
    }
    assert "equal_poem_mean" in rows[0]
    assert "poem_level_population_sd" in rows[0]
    assert "range_max_minus_min" in rows[0]
    assert "difference_b_minus_a" not in rows[0]

    docx_content = export_poem_comparison_set_docx(poem_comparison_set)
    with zipfile.ZipFile(io.BytesIO(docx_content)) as archive:
        document_xml = archive.read("word/document.xml").decode("utf-8")
    assert "Comparison set: Poem A, Poem B, Poem C" in document_xml


@pytest.mark.parametrize(
    ("mode", "section"),
    [("complete_audit", ""), ("current_view", "Affective Evidence")],
)
def test_comparison_set_audit_has_single_poem_report_and_metrics_for_each_work(
    poem_comparison_set,
    mode,
    section,
    tmp_path,
) -> None:
    bundle = export_poem_comparison_set_bundle(
        poem_comparison_set,
        selection=ProfileSelection(),
        export_mode=mode,
        visible_section=section,
    )
    path = tmp_path / "comparison.zip"
    path.write_bytes(bundle)
    assert validate(path) == []

    with zipfile.ZipFile(io.BytesIO(bundle)) as archive:
        names = set(archive.namelist())
        assert "01_REPORTS/Analysis_Report.docx" in names
        assert "01_REPORTS/Coverage_and_Data_Quality.docx" in names
        assert "03_MASTER_DATA/Master_Metrics.csv" in names
        assert "03_MASTER_DATA/Profile_Statistics.csv" in names
        assert "03_MASTER_DATA/Comparison_Summary.csv" in names
        assert "05_REPRODUCIBILITY/REPRODUCIBILITY_README.txt" in names
        document_bytes = read_analysis_report(archive)
        master = list(csv.DictReader(io.StringIO(read_master_metrics(archive).decode("utf-8-sig"))))
        poem_index = list(
            csv.DictReader(io.StringIO(archive.read("00_READ_ME/Poems.csv").decode("utf-8-sig")))
        )
        assert {row["work_id"] for row in master} == {
            row["work_id"] for row in poem_index
        }
        for entry, analysis in zip(poem_index, poem_comparison_set.analyses, strict=True):
            expected = detailed_export_zip(
                analysis, profile_selection=ProfileSelection(),
                export_mode=mode, visible_section=section,
            )
            with zipfile.ZipFile(io.BytesIO(expected)) as single:
                # Check exact fields and values on the retained canonical rows.
                single_master = list(csv.DictReader(io.StringIO(read_master_metrics(single).decode("utf-8-sig"))))
                for row in single_master:
                    row.update(
                        analysis_id=poem_comparison_set.comparison_set_id,
                        analysis_mode="compare_poems",
                        work_id=entry["work_id"],
                    )
                assert [row for row in master if row["work_id"] == entry["work_id"]] == single_master
                for path in single.namelist():
                    folder, basename = path.split("/", 1)
                    assert f"{folder}/{entry['folder']}/{basename}" in names
    with zipfile.ZipFile(io.BytesIO(document_bytes)) as report_archive:
        report_xml = report_archive.read("word/document.xml").decode("utf-8")
    for entry in poem_index:
        assert entry["title"] in report_xml
    assert report_xml.count(
        "Complete Audit Report" if mode == "complete_audit" else "Current View Report"
    ) >= len(poem_index)


def test_comparison_current_view_scope_exception_replaces_only_emotion_profiles(
    poem_comparison_set,
) -> None:
    content = export_poem_comparison_set_selected_csv(
        poem_comparison_set,
        selection=ProfileSelection(),
        export_mode="current_view",
        visible_section="Affective Evidence",
        module_scope_overrides=frozenset(
            {"emotion_association", "emotion_intensity"}
        ),
    )
    rows = list(csv.DictReader(io.StringIO(content.decode("utf-8-sig"))))
    vad_rows = [row for row in rows if row["metric_id"].startswith("vad.")]
    emotion_rows = [
        row
        for row in rows
        if row["metric_id"].startswith(("emotion.", "emotion_intensity."))
    ]

    assert vad_rows and {row["analysis_view"] for row in vad_rows} == {
        "stopwords_excluded"
    }
    assert {row["analysis_view"] for row in emotion_rows} <= {"content_words"}


def test_comparison_display_values_are_arrow_safe() -> None:
    display = _arrow_safe_display_frame(
        pd.DataFrame(
            {
                "Poem A": [0.5, "accentual-syllabic", None],
                "Poem B": [0.6, "free verse", None],
                "B − A Difference": [0.1, None, None],
            }
        )
    )

    assert display["Poem A"].tolist() == [
        "0.5",
        "accentual-syllabic",
        "—",
    ]
    assert pa.Table.from_pandas(display).num_rows == 3


def test_comparison_set_display_values_are_arrow_safe() -> None:
    display = _arrow_safe_display_frame(
        pd.DataFrame(
            {
                "Poem One": [0.5, "accentual-syllabic"],
                "Poem Two": [0.6, "free verse"],
            }
        ),
        value_columns=("Poem One", "Poem Two"),
    )

    assert display["Poem One"].tolist() == ["0.5", "accentual-syllabic"]
    assert pa.Table.from_pandas(display).num_rows == 2


def test_comparison_report_map_matches_single_poem_structure() -> None:
    assert _REPORT_SECTIONS == (
        "Overview",
        "Affective Evidence",
        "Lexical Character, Imagery & Embodiment",
        "Sound & Form",
        "Structure",
        "VerseMap",
        "Evidence & Diagnostics",
        "Export & Help",
    )
    assert _report_location("vad.source.valence.mean") == (
        "Affective Evidence",
        "VAD Profile",
    )
    assert _report_location("sensorimotor.visual.mean") == (
        "Lexical Character, Imagery & Embodiment",
        "Sensorimotor Imagery & Embodiment",
    )


def test_comparison_metric_families_separate_means_loads_and_dispersion() -> None:
    assert _comparison_metric_family(
        "vad.source.valence.mean",
        "Mean normative valence",
        "VAD Profile",
    ) == "VAD Means"
    assert _comparison_metric_family(
        "vad.source.valence.population_sd",
        "Valence population standard deviation",
        "VAD Profile",
    ) == "Within-Poem Dispersion"
    assert _comparison_metric_family(
        "vad.source.valence.net_midpoint",
        "Valence — Net midpoint load",
        "VAD Profile",
    ) == "Cumulative Midpoint Loads"
    assert _comparison_metric_family(
        "vad.source.valence.absolute_midpoint_per_observation",
        "Valence — Absolute midpoint deviation per matched observation",
        "VAD Profile",
    ) == "Midpoint Deviation per Matched Token/Type"
    assert _comparison_metric_family(
        "vad.source.valence.average_deviation_from_poem_mean",
        "Valence — Average deviation from poem mean",
        "VAD Profile",
    ) == "Mean-Centered Lexical Volatility"
    assert _report_location("meter.whole_poem_mean_fit") == (
        "Sound & Form",
        "Candidate Meter & Rhythmic Regularity",
    )


def test_reader_facing_family_order_places_means_before_loads_and_dispersion() -> None:
    rows = pd.DataFrame(
        {
            "Metric Family": [
            "Within-Poem Dispersion",
            "Midpoint Deviation per Matched Token/Type",
            "Mean-Centered Lexical Volatility",
            "Cumulative Midpoint Loads",
            "VAD Means",
            ]
        }
    )

    assert _ordered_metric_families(rows, "VAD Profile") == (
        "VAD Means",
        "Cumulative Midpoint Loads",
        "Midpoint Deviation per Matched Token/Type",
        "Mean-Centered Lexical Volatility",
        "Within-Poem Dispersion",
    )


def test_comparison_dashboard_keeps_one_active_poetry_id_source(
    monkeypatch,
) -> None:
    analyses = tuple(
        SimpleNamespace(request=SimpleNamespace(title=f"Poem {index}"))
        for index in (1, 2)
    )
    comparison_set = PoemComparisonSet("set", analyses)

    def poetry_row(source_id: str, view: str, weighting: str, metric_id: str):
        values = tuple(
            PoemComparisonSetValue(
                poem_id=f"poem-{index}",
                title=f"Poem {index}",
                value="observer",
                denominator="three classified VAD levels",
                coverage=None,
            )
            for index in (1, 2)
        )
        return PoemComparisonSetRow(
            section="Affective Evidence",
            source="Poetry Id",
            analysis_view=f"{source_id}:{view}",
            weighting=weighting,
            metric_id=metric_id,
            metric=metric_id,
            values=values,
            numeric_mean=None,
            numeric_population_standard_deviation=None,
            contributing_poem_count=2,
            categorical_summary="observer (2/2)",
            unit_or_scale="canonical profile ID",
            note="",
            numeric_range=None,
        )

    rows = tuple(
        poetry_row(source, view, weighting, metric)
        for source in ("warriner_vad_2013", "nrc_vad_v2_1")
        for view in ("all_matched", "stopwords_excluded")
        for weighting in ("token", "type")
        for metric in (
            "poetry_id.categorical_archetype_id",
            "poetry_id.nearest_centroid_archetype_id",
        )
    )
    monkeypatch.setattr(
        "versevad.ui.comparison.comparison_set_rows",
        lambda *args, **kwargs: rows,
    )

    frame = _comparison_set_frame(
        comparison_set,
        analysis_view="all_matched",
        weighting="token",
    )

    assert frame["Metric ID"].tolist() == [
        "poetry_id.categorical_archetype_id",
        "poetry_id.nearest_centroid_archetype_id",
    ]
    assert frame["Source"].str.contains("NRC VAD v2.1").all()


def test_comparison_value_chart_domain_is_fitted_around_observed_values() -> None:
    domain = _chart_domain([4.2, 4.4])

    assert domain[0] > 0
    assert domain[0] < 4.2
    assert domain[1] > 4.4
