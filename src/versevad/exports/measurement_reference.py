"""Render static measurement definitions and describe fields in an export."""

import csv
import io
from dataclasses import asdict

from versevad.measurement_definitions import (
    MEASUREMENTS,
    PROFILE_MEASUREMENTS_BY_LEGACY,
    PROFILE_STATISTICS,
)
from versevad.metric_capabilities import metric_capabilities


MEASUREMENT_PATH = "05_REPRODUCIBILITY/Comprehensive_Measurement_Dictionary.csv"
ALIASES_PATH = "05_REPRODUCIBILITY/Metric_Aliases.csv"
FIELD_PATH = "05_REPRODUCIBILITY/Export_Field_Dictionary.csv"
GUIDE_PATH = "05_REPRODUCIBILITY/Measurement_Guide.txt"
PROFILE_STATISTICS_PATH = "03_MASTER_DATA/Profile_Statistics.csv"

FIELD_COLUMNS = (
    "path", "column", "data_type", "definition", "unit", "metric_family",
    "missing_value_convention",
)

FIELD_DEFINITIONS = {
    "metric_id": ("text", "Stable measurement identifier within the declared export schema."),
    "legacy_metric_id": ("text", "Identifier emitted by the original module or profile."),
    "value": ("measurement-dependent", "Reported result. Resolve using metric ID, module, unit and scope."),
    "eligible_token_count": ("integer", "Lexical token positions admitted by this evidence policy."),
    "eligible_type_count": ("integer", "Distinct eligible observed forms under the coverage identity rule."),
    "matched_token_count": ("integer", "Eligible token positions supported by the resource."),
    "matched_type_count": ("integer", "Distinct eligible observed forms supported by the resource."),
    "unmatched_token_count": ("integer", "Eligible lexical tokens minus matched lexical tokens."),
    "unmatched_type_count": ("integer", "Eligible observed types minus matched observed types."),
    "token_coverage": ("number", "Matched eligible token positions divided by eligible positions."),
    "type_coverage": ("number", "Matched observed types divided by eligible observed types."),
    "observation_count": ("integer", "Observations contributing at this row's weighting and scope."),
    "numerator_count": ("integer", "Actual count in the reported statistic's numerator, when applicable."),
    "denominator_count": ("integer", "Actual count in the statistic's denominator, when known."),
    "denominator_kind": ("text", "Identifier for the population used as the statistic's denominator."),
    "denominator": ("text", "Description of the evidence population used for the statistic."),
    "type_identity_rule": ("text", "Identity used to deduplicate observations for type-weighted statistics."),
    "coverage_type_identity_rule": ("text", "Identity used for the separate observed-type coverage population."),
    "distinct_matched_resource_entries": ("integer", "Distinct resource-entry identities matched within the scope."),
    "phrase_match_count": ("integer", "Number of retained phrase matches for the specified scope."),
    "availability": ("text", "Whether a value is available, or the recorded reason for unavailability."),
    "path": ("text", "Case-sensitive path relative to the archive root."),
    "analysis_id": ("text", "Identity of the completed analysis or comparison used by the export."),
    "analysis_mode": ("text", "Workspace that produced the export."),
    "analysis_level": ("text", "Unit of the reported analysis, such as work, line, or corpus."),
    "resource_id": ("text", "Stable resource identifier joined to the resource manifest."),
    "resource_version": ("text", "Version or edition of the resource used for the result."),
    "profile_id": ("text", "Stable identifier combining the lexical scope and weighting."),
    "lexical_scope": ("text", "Policy defining eligible lexical positions for the reported result."),
    "weighting": ("text", "Occurrence or supported type weighting applied to the measurement."),
    "corpus_aggregation": ("text", "Pooling or equal-work policy for a collection statistic."),
    "dimension": ("text", "Named rated dimension, such as valence or visual strength."),
    "category": ("text", "Named association, intensity, or other category applicable to the row."),
    "statistic_type": ("text", "Distinguishes summary statistics that share an established metric ID."),
    "bytes": ("integer", "Length of the archived member in bytes."),
    "sha256": ("text", "Lowercase SHA-256 digest of the archived bytes."),
    "generated_at_utc": ("datetime", "Time the archive was assembled, expressed in ISO 8601 UTC."),
    "original_text": ("text", "Original input text, including its line endings."),
    "character_start": ("integer", "Zero-based start offset in the preserved original text."),
    "character_end": ("integer", "Exclusive end offset in the preserved original text."),
    "line_distribution": ("JSON array", "Pairs of physical line number and included category count."),
    "stanza_distribution": ("JSON array", "Pairs of stanza number and included category count."),
    "top_contributing_terms": (
        "JSON array", "Ranked records with term, token_count, and optional source_value."
    ),
    "intensities": ("JSON object", "Object keyed by emotion category with source intensity values."),
}

GUIDE = """VerseVAD Measurement Guide

Master_Metrics.csv contains the primary configurable profile results and selected
module-native summaries. All_Profiles.csv carries secondary profile statistics.
Profile_Statistics.csv expresses the same retained secondary values in long form.
Module audit tables preserve evidence, settings, and additional native statistics.
Selected_Profiles.csv uses the export selection. It can equal All_Profiles.csv
when every profile is selected. Work_Summary_Provenance.csv identifies the exact
source row for each Work Summary value.

The Comprehensive Measurement Dictionary describes registered measurements,
including definitions that apply when an analysis has no observations. The
Export Field Dictionary indexes the CSV columns present in this package.
The module manifests and methods accompany module-native fields.

Zero is a measured result. An empty value indicates missing or inapplicable
evidence. NRC association is a proportion of all eligible tokens or observed
types. Its category numerator is distinct from resource-wide coverage, and
categories overlap. Intensity averages available ratings for each category.

Token coverage counts matched eligible positions, including positions inside
retained phrases. Each phrase supplies one rating observation in a token-weighted
rating profile. Type coverage counts normalized observed forms. A type-weighted
rating profile can deduplicate by resource entry instead.

For a profile with n included ratings, raw cumulative load is n times the mean.
Raw load per 100 rating observations is 100 times the mean. On normalized VAD,
net midpoint load is n times (mean - 0.5). Net equals above minus below and
absolute equals above plus below. These related quantities share evidence.

Population standard deviation uses n in the variance denominator. Inclusive
quartiles interpolate the sorted observations after scope and weighting selection.
Both are withheld for singleton primary profiles. Mean-Centered Lexical
Volatility is mean absolute deviation from the lexical mean. Use trajectory
outputs to inspect observations in text order.

Corpus aggregation labels identify pooled results and equal-work results.
Work-level standard deviations and the dispersion of work means describe
different populations. Compare coverage within the same resource and scope.

Export_Manifest.csv excludes itself and FILE_INVENTORY.csv. FILE_INVENTORY.csv
lists all other members, including Export_Manifest.csv.
"""


def _applicable_statistics(module_id):
    capability = metric_capabilities(module_id)
    for item in PROFILE_STATISTICS:
        field = item[0]
        if capability.supports_categorical_rate and field != "observation_count":
            continue
        if field.endswith("midpoint_load") and not capability.supports_midpoint_deviation:
            continue
        if field == "cumulative_value" and not capability.supports_raw_accumulation:
            continue
        if field == "value_per_100_observations" and not capability.supports_normalized_accumulation:
            continue
        yield item


def _statistic_unit(field, observation_unit):
    if field == "observation_count":
        return "observations"
    if field.endswith("midpoint_load") or field == "cumulative_value":
        return f"summed {observation_unit} rating points"
    if field == "value_per_100_observations":
        return f"{observation_unit} rating points per 100 observations"
    return observation_unit


def reference_tables(csv_bytes):
    measurements = [asdict(definition) for definition in MEASUREMENTS.values()]
    for row in measurements:
        row["resource_ids"] = " | ".join(row["resource_ids"])
    for definition in MEASUREMENTS.values():
        if not definition.resource_ids:
            continue
        for field, label, meaning, formula in _applicable_statistics(definition.module_id):
            measurements.append({
                **asdict(definition),
                "resource_ids": " | ".join(definition.resource_ids),
                "metric_id": f"{definition.metric_id}.{field}",
                "legacy_metric_id": field,
                "display_label": f"{definition.display_label} — {label}",
                "unit": _statistic_unit(field, definition.unit),
                "definition": meaning,
                "formula": formula,
                "redundancy_group": (
                    "midpoint_load" if "midpoint_load" in field
                    else "mean_and_normalized_load" if field in {
                        "cumulative_value", "value_per_100_observations"
                    } else ""
                ),
            })
    aliases = [
        {"module_id": item.module_id, "legacy_metric_id": item.legacy_metric_id,
         "metric_id": item.metric_id}
        for item in MEASUREMENTS.values()
        if item.legacy_metric_id
    ]
    return {
        MEASUREMENT_PATH: csv_bytes(measurements),
        ALIASES_PATH: csv_bytes(aliases),
        GUIDE_PATH: GUIDE.encode("utf-8"),
    }


def profile_statistics_csv(profiles, *, analysis_id, work_id, csv_bytes):
    fields = (
        "analysis_id", "work_id", "profile_id", "scope", "weighting", "resource_id",
        "primary_metric_id", "measurement_id", "statistic", "value", "unit",
        "observation_count", "availability",
    )
    rows = []
    for profile in profiles:
        definition = PROFILE_MEASUREMENTS_BY_LEGACY.get(
            (profile.get("module_id", ""), profile.get("metric_id", ""))
        )
        if definition is None:
            continue
        for field, _label, _meaning, _formula in _applicable_statistics(definition.module_id):
            value = profile.get(field, "")
            if value == "":
                continue
            rows.append({
                "analysis_id": analysis_id,
                "work_id": work_id,
                "profile_id": profile.get("profile_id", ""),
                "scope": profile.get("scope", ""),
                "weighting": profile.get("weighting", ""),
                "resource_id": profile.get("source_id", ""),
                "primary_metric_id": definition.metric_id,
                "measurement_id": f"{definition.metric_id}.{field}",
                "statistic": field,
                "value": value,
                "unit": _statistic_unit(field, definition.unit),
                "observation_count": profile.get("observation_count", profile.get("observations", "")),
                "availability": "available",
            })
    return csv_bytes(rows, fields)


def field_dictionary(files, csv_bytes):
    headers_by_path = {FIELD_PATH: FIELD_COLUMNS}
    for path, content in files.items():
        if path.endswith(".csv"):
            reader = csv.reader(io.StringIO(content.decode("utf-8-sig"), newline=""))
            headers_by_path[path] = next(reader, ())
    headers_by_path["05_REPRODUCIBILITY/Export_Manifest.csv"] = (
        "path", "export_schema_version", "analysis_mode", "export_type", "bytes", "sha256",
    )
    headers_by_path["05_REPRODUCIBILITY/FILE_INVENTORY.csv"] = (
        "path", "folder", "bytes", "sha256",
    )
    statistics = {name: meaning for name, _label, meaning, _formula in PROFILE_STATISTICS}
    rows = []
    for path, headers in sorted(headers_by_path.items()):
        for column in headers:
            field = column.casefold().replace(" ", "_")
            data_type, definition = FIELD_DEFINITIONS.get(field, ("", ""))
            if field in statistics:
                data_type, definition = "number", statistics[field]
            if not data_type:
                label = column.replace("_", " ").strip().capitalize()
                if field.endswith(("_count", "_position", "_number", "_rank")):
                    data_type, definition = "integer", f"{label} for the unit identified by this row."
                elif field.endswith(("_id", "_version", "_label")):
                    data_type, definition = "text", f"{label} used to identify or describe this row's evidence."
                else:
                    data_type = "serialized field"
                    definition = (
                        f"{label} as recorded by this table. Consult the module method "
                        "and neighboring fields for context."
                    )
            rows.append({
                "path": path, "column": column, "data_type": data_type,
                "definition": definition,
                "unit": "proportion" if field in {"token_coverage", "type_coverage"} else "",
                "metric_family": "resolve by metric_id and module_id" if field == "value" else "",
                "missing_value_convention": "Empty field when unavailable or inapplicable.",
            })
    return csv_bytes(rows, FIELD_COLUMNS)
