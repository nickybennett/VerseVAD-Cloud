"""Re-run the supplied No Difference fixture with checksum-matched resources."""

import argparse
import io
import json
import math
import zipfile
from pathlib import Path

from validate_complete_audit import REPRO, SOURCE, csv_rows, validate

from versevad.application import AnalysisRequest, detailed_export_zip, run_workspace_analysis
from versevad.prosody.meter import MeterAnalysisMode, MeterConfiguration


PROFILES = "03_MASTER_DATA/All_Profiles.csv"
RESOURCE_MANIFEST = REPRO + "Resource_Manifest.csv"
PROFILE_KEY = ("profile_id", "module_id", "source_id", "metric_id")


def profile_key(row):
    return tuple(row[field] for field in PROFILE_KEY)


def matching_resources(baseline, updated):
    expected = {row["resource_id"]: row for row in csv_rows(baseline, RESOURCE_MANIFEST)}
    actual = {row["resource_id"]: row for row in csv_rows(updated, RESOURCE_MANIFEST)}
    mismatches = {}
    for resource_id, resource in expected.items():
        pinned = {
            key: resource.get(key)
            for key in ("source_sha256", "resource_version", "adapter_version")
            if resource.get(key)
        }
        different = {
            key: [value, actual.get(resource_id, {}).get(key)]
            for key, value in pinned.items()
            if actual.get(resource_id, {}).get(key) != value
        }
        if different:
            mismatches[resource_id] = different
    return mismatches


def profile_comparison(baseline, updated):
    old = {profile_key(row): row for row in csv_rows(baseline, PROFILES)}
    new = {profile_key(row): row for row in csv_rows(updated, PROFILES)}
    mismatches = []
    ignored = {"profile_label", "source", "metric", "unit"}
    for key, original in old.items():
        if key not in new:
            mismatches.append({"identity": key, "missing": True})
            continue
        for field in set(original).intersection(new[key]) - ignored:
            before, after = original[field], new[key][field]
            if before != after:
                try:
                    if math.isclose(float(before), float(after), rel_tol=1e-12, abs_tol=1e-12):
                        continue
                except ValueError:
                    pass
                mismatches.append({"identity": key, "field": field, "before": before, "after": after})
    added = [new[key] for key in sorted(new.keys() - old.keys())]
    return {
        "baseline_primary_profiles": len(old),
        "updated_primary_profiles": len(new),
        "primary_profile_differences": mismatches,
        "added_zero_associations": sum(
            row["module_id"] == "emotion_association"
            and row["value"] != "" and float(row["value"]) == 0 for row in added
        ),
        "added_unavailable_intensities": sum(
            row["module_id"] == "emotion_intensity" and row["value"] == "" for row in added
        ),
    }


def native_comparison(baseline, updated):
    prefix = "04_AUDIT/"
    common = set(baseline.namelist()) & set(updated.namelist())
    checked = []
    differences = []
    for path in sorted(common):
        if not path.startswith(prefix) or not path.endswith("/summary.csv"):
            continue
        before, after = csv_rows(baseline, path), csv_rows(updated, path)
        if len(before) != len(after):
            differences.append({"path": path, "row_count": [len(before), len(after)]})
            continue
        checked.append(path)
        for index, (old, new) in enumerate(zip(before, after, strict=True), start=2):
            for field in sorted(set(old) & set(new) - {"analysis_id", "note"}):
                try:
                    a, b = float(old[field]), float(new[field])
                except (ValueError, TypeError):
                    continue
                if not math.isclose(a, b, rel_tol=1e-12, abs_tol=1e-12):
                    differences.append({"path": path, "row": index, "field": field,
                                        "before": a, "after": b})
    return {"native_summaries_checked": checked, "native_numeric_differences": differences}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("installed_repo", type=Path)
    parser.add_argument("output_directory", type=Path)
    args = parser.parse_args()
    with zipfile.ZipFile(args.reference) as baseline:
        source, = csv_rows(baseline, SOURCE)
        resource_ids = {row["resource_id"] for row in csv_rows(baseline, RESOURCE_MANIFEST)}
        meter_path = "04_AUDIT/04_SOUND_AND_FORM/meter/manifest.csv"
        meter_manifest = {row["path"]: row["value"] for row in csv_rows(baseline, meter_path)}
        meter_configuration = MeterConfiguration(
            analysis_mode=MeterAnalysisMode(meter_manifest["configuration.analysis_mode"]),
        )
        lexicon_ids = tuple(key for key in (
            "warriner_vad_2013", "nrc_vad_v1", "nrc_vad_v2_1",
            "nrc_emotion_v0_92", "nrc_emotion_intensity_v1",
        ) if key in resource_ids)
        request = AnalysisRequest(
            project_name="Export QA",
            title=source["title"],
            original_text=source["original_text"],
            lexicon_ids=lexicon_ids,
            text_id=source["text_id"],
            text_version_id=source["text_version_id"],
            include_concreteness=True,
            include_frequency=True,
            include_aoa=True,
            include_sensorimotor=True,
            include_pronunciation=True,
            include_meter=True,
            meter_configuration=meter_configuration,
            include_phonology=True,
            include_lexical_style=True,
            include_poetry_id=True,
            include_inherited_form=True,
            include_versemap=True,
            analysis_cache_enabled=False,
        )
        workspace = run_workspace_analysis(
            request,
            source_root=args.installed_repo / "source_lexicons",
            resource_root=args.installed_repo / "resources",
        )
        complete_audit = detailed_export_zip(workspace, use_cache=False)
        with zipfile.ZipFile(io.BytesIO(complete_audit)) as updated:
            mismatch = matching_resources(baseline, updated)
            new_source, = csv_rows(updated, SOURCE)
            new_config = "04_AUDIT/07_PROCESSING_AUDIT/configuration.csv"
            report = {
                "resource_mismatches": mismatch,
                "source_and_preprocessing_match": all(
                    source[key] == new_source[key] for key in (
                        "text_sha256", "preprocessing_recipe_id", "preprocessing_pipeline_name",
                        "preprocessing_pipeline_version",
                    )
                ) and csv_rows(baseline, new_config) == csv_rows(updated, new_config),
                "meter_configuration_matches": meter_manifest["provenance.configuration_id"]
                == {row["path"]: row["value"] for row in csv_rows(updated, meter_path)}[
                    "provenance.configuration_id"
                ],
            }
            if not mismatch and report["source_and_preprocessing_match"] and report["meter_configuration_matches"]:
                report.update(profile_comparison(baseline, updated))
                report.update(native_comparison(baseline, updated))
    args.output_directory.mkdir(parents=True, exist_ok=True)
    output = args.output_directory / "No_Difference_VerseVAD_updated_audit.zip"
    output.write_bytes(complete_audit)
    report["integrity_errors"] = validate(output)
    (args.output_directory / "No_Difference_comparison.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, indent=2))
    return bool(
        report["integrity_errors"] or report["resource_mismatches"]
        or not report["source_and_preprocessing_match"]
        or not report["meter_configuration_matches"]
        or report.get("primary_profile_differences") or report.get("native_numeric_differences")
    )


if __name__ == "__main__":
    raise SystemExit(main())
