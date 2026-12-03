"""Verify integrity and preserved processing evidence in a VerseVAD archive."""

import argparse
import csv
import hashlib
import io
import zipfile
from datetime import datetime, timedelta
from pathlib import Path, PurePosixPath


REPRO = "05_REPRODUCIBILITY/"
MANIFEST = REPRO + "Export_Manifest.csv"
INVENTORY = REPRO + "FILE_INVENTORY.csv"
SOURCE = "04_AUDIT/07_PROCESSING_AUDIT/source.csv"
TOKENS = "04_AUDIT/07_PROCESSING_AUDIT/tokens.csv"


def csv_rows(archive, member):
    content = archive.read(member).decode("utf-8-sig")
    return list(csv.DictReader(io.StringIO(content, newline=""), strict=True))


def validate(path, *, require_timestamp=True):
    errors = []
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        members = set(names)
        if len(names) != len(members):
            errors.append("Duplicate archive paths.")
        for name in names:
            archive_path = PurePosixPath(name)
            if archive_path.is_absolute() or ".." in archive_path.parts or "\\" in name:
                errors.append(f"Invalid relative path {name!r}.")
        invalid = archive.testzip()
        if invalid:
            errors.append(f"ZIP integrity failure for {invalid}.")
        for index, exclusions in (
            (MANIFEST, {MANIFEST, INVENTORY}),
            (INVENTORY, {INVENTORY}),
        ):
            if index not in members:
                errors.append(f"Missing index {index}.")
                continue
            rows = csv_rows(archive, index)
            listed = {row["path"] for row in rows}
            if listed != members - exclusions or len(listed) != len(rows):
                errors.append(f"{index} has a missing, unexpected or duplicate entry.")
            for row in rows:
                name = row["path"]
                if name in members:
                    data = archive.read(name)
                    if row["sha256"] != hashlib.sha256(data).hexdigest() or row["bytes"] != str(len(data)):
                        errors.append(f"{index} disagrees with archive bytes for {name}.")
        for name in sorted(members):
            if name.endswith(".csv"):
                try:
                    rows = csv_rows(archive, name)
                    if any(None in row or None in row.values() for row in rows):
                        errors.append(f"{name} has inconsistent row widths.")
                except (UnicodeError, csv.Error) as error:
                    errors.append(f"{name} could not be read as UTF-8 CSV: {error}")
        metadata_path = REPRO + "Export_Metadata.csv"
        if metadata_path in members:
            for row in csv_rows(archive, metadata_path):
                timestamp = row.get("generated_at_utc", "")
                if require_timestamp or timestamp:
                    try:
                        if datetime.fromisoformat(timestamp).utcoffset() != timedelta(0):
                            raise ValueError
                    except ValueError:
                        errors.append("Export metadata requires a valid UTC timestamp.")
                    readme = REPRO + "REPRODUCIBILITY_README.txt"
                    if readme in members and f"- Export timestamp: {timestamp}" not in archive.read(readme).decode("utf-8-sig").splitlines():
                        errors.append("Export metadata and README timestamps disagree.")
        if SOURCE in members:
            sources = {
                row["text_id"]: row for row in csv_rows(archive, SOURCE)
            }
            for source in sources.values():
                digest = hashlib.sha256(source["original_text"].encode("utf-8")).hexdigest()
                if digest != source["text_sha256"]:
                    errors.append(f"Source checksum mismatch for {source['text_id']}.")
            if TOKENS in members:
                for token in csv_rows(archive, TOKENS):
                    source = sources.get(token["text_id"])
                    if source is None:
                        errors.append(f"No source text for {token['token_id']}.")
                        continue
                    start, end = int(token["character_start"]), int(token["character_end"])
                    original = source["original_text"]
                    if not 0 <= start < end <= len(original) or original[start:end] != token["surface_form"]:
                        errors.append(f"Invalid source span for {token['token_id']}.")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--legacy-timestamp", action="store_true")
    args = parser.parse_args()
    errors = validate(args.archive, require_timestamp=not args.legacy_timestamp)
    for error in errors:
        print(error)
    if not errors:
        print(f"PASS {args.archive.name}")
    return bool(errors)


if __name__ == "__main__":
    raise SystemExit(main())
