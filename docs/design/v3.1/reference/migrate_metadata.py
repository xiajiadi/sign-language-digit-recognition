"""Stage legacy metadata in a private output file. No authorization is imported."""
from __future__ import annotations

import argparse
import csv
from hashlib import sha256
from pathlib import Path
import re

from contracts import TABLES, safe_uri

OLD = ["sample_id", "relative_path", "label", "collector_id", "session_id", "source",
       "public_consent", "standard_ref", "notes"]


def migrate(stream, out) -> dict[str, int]:
    reader = csv.DictReader(stream)
    if reader.fieldnames != OLD:
        raise ValueError("Unexpected legacy header")
    fields = TABLES["sample_manifest"]["required"]
    writer = csv.DictWriter(out, fieldnames=fields)
    writer.writeheader()
    count = {"staged": 0, "unsafe_path": 0, "duplicate_path": 0}
    seen = set()
    for row in reader:
        if None in row or any(value is None for value in row.values()):
            raise ValueError("Invalid number of legacy fields")
        uri = row["relative_path"].strip()
        if not safe_uri(uri) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_./-]{0,255}", uri):
            count["unsafe_path"] += 1
            continue
        if uri in seen:
            count["duplicate_path"] += 1
            continue
        seen.add(uri)
        # A stable staging ID represents the path, never a person's identity.
        staging_id = "legacy_" + sha256(uri.encode()).hexdigest()[:24]
        writer.writerow({"sample_id": staging_id, "media_type": "unknown", "uri": uri, "hand": "U",
                         "palm": "U", "orientation": "U", "lighting": "U", "background": "U", "angle": "U",
                         "qc_status": "hold", "review_state": "pending", "source_type": "unknown",
                         "sample_kind": "unknown", "storage": "quarantine", "exif_status": "unknown",
                         "privacy_review": "unknown"})
        count["staged"] += 1
    return count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("legacy_csv", type=Path)
    parser.add_argument("private_new_csv", type=Path, help="New file located in a controlled directory")
    args = parser.parse_args()
    from io import StringIO
    prepared = StringIO(newline="")
    with args.legacy_csv.open(encoding="utf-8-sig", newline="") as source:
        count = migrate(source, prepared)
    with args.private_new_csv.open("x", encoding="utf-8-sig", newline="") as out:
        out.write(prepared.getvalue())
    print(count)


if __name__ == "__main__":
    main()
