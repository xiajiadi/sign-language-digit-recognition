"""CSV-to-schema validation and cross-table constraints for design baseline 3.1."""
from __future__ import annotations

import argparse
from collections import defaultdict
import csv
from datetime import date
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import sys

from jsonschema import Draft202012Validator, FormatChecker

SCHEMA_PATH = Path(__file__).resolve().parents[1] / "schemas" / "dataset.schema.json"
SCHEMA = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
TABLES = SCHEMA["$defs"]
IDS = {
    "participant_registry": "signer_id", "capture_registry": "capture_id",
    "sample_manifest": "sample_id", "consent_ledger": "consent_id",
    "action_labels": "label_id", "annotation_log": "annotation_id",
    "segment_manifest": "segment_id", "dataset_registry": "dataset_id",
    "model_registry": "model_id",
}
VALIDATOR = Draft202012Validator(SCHEMA, format_checker=FormatChecker())


def empty_bundle() -> dict:
    return {"version": "3.1", **{table: [] for table in TABLES}}


def _csv_value(value: str, field: dict):
    if value == "":
        return None
    choices = field.get("anyOf", [field])
    if any(x.get("type") == "integer" for x in choices):
        try:
            return int(value)
        except ValueError:
            return value
    return value


def load_bundle(folder: Path) -> dict:
    result = empty_bundle()
    for table, spec in TABLES.items():
        with (folder / f"{table}.csv").open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            if reader.fieldnames != spec["required"]:
                raise ValueError(f"{table}: unexpected CSV header or field order")
            for line, row in enumerate(reader, 2):
                if None in row or any(v is None for v in row.values()):
                    raise ValueError(f"{table}:{line}: invalid number of cells")
                result[table].append({k: _csv_value(v.strip(), spec["properties"][k])
                                      for k, v in row.items()})
    return result


def safe_uri(path: str) -> bool:
    parts = path.split("/")
    return not PurePosixPath(path).is_absolute() and all(p not in {"", ".", ".."} for p in parts)


def active_consent(ledger: list[dict], signer: str, purpose: str, on: date,
                   *, verified_by: date | None = None) -> dict | None:
    relevant = [c for c in ledger if c["signer_id"] == signer and c["purpose"] == purpose
                and date.fromisoformat(c["effective_on"]) <= on]
    if not relevant:
        return None
    latest_date = max(c["effective_on"] for c in relevant)
    latest = [c for c in relevant if c["effective_on"] == latest_date]
    if len(latest) != 1:
        return None
    c = latest[0]
    evidence = ("scope", "consent_doc_ref", "policy_ver", "verified_on", "verified_by", "expires_on")
    if c["status"] != "active" or not all(c[k] for k in evidence):
        return None
    if date.fromisoformat(c["verified_on"]) > (verified_by or on):
        return None
    if on > date.fromisoformat(c["expires_on"]):
        return None
    if c["withdrawn_on"] and date.fromisoformat(c["withdrawn_on"]) <= on:
        return None
    return c


def manifest_digest(members: list[dict], dataset_id: str) -> str:
    rows = sorted((r for r in members if r["dataset_id"] == dataset_id), key=lambda row: row["sample_id"])
    body = json.dumps(rows, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return sha256(body.encode("utf-8")).hexdigest()


def validate(bundle: dict) -> list[str]:
    errors = [
        f"/{'/'.join(map(str, err.absolute_path))}: {err.validator} constraint failed"
        for err in VALIDATOR.iter_errors(bundle)
    ]
    if errors:
        return errors

    def assert_rule(ok, detail):
        if not ok:
            errors.append(detail)

    indices = {}
    for name, key in IDS.items():
        indices[name] = {row[key]: row for row in bundle[name]}
        assert_rule(len(indices[name]) == len(bundle[name]), f"{name}: duplicate primary key")
    people = indices["participant_registry"]
    captures = indices["capture_registry"]
    samples = indices["sample_manifest"]
    labels = indices["action_labels"]
    segments = indices["segment_manifest"]
    versions = indices["dataset_registry"]
    ledger = bundle["consent_ledger"]
    auth_keys = set()
    for c in ledger:
        person = people.get(c["signer_id"])
        key = (c["signer_id"], c["purpose"], c["effective_on"])
        assert_rule(person is not None and person["age_band"] == c["age_band"], "consent: participant mismatch")
        assert_rule(key not in auth_keys, "consent: ambiguous effective date for signer/purpose")
        auth_keys.add(key)
        if c["status"] == "active":
            assert_rule(bool(active_consent([c], c["signer_id"], c["purpose"], date.fromisoformat(
                max(c["effective_on"], c["verified_on"] or c["effective_on"])))),
                "consent: active authorization requires current verifiable evidence")
            expected = "self" if c["age_band"] == "adult" else "guardian"
            assert_rule(c["age_band"] != "unknown" and c["authorized_by"] == expected,
                        "consent: signing role not verified")
        if c["status"] == "withdrawn":
            assert_rule(bool(c["withdrawn_on"]), "consent: missing withdrawal date")
    for c in captures.values():
        assert_rule(c["signer_id"] in people, "capture: unknown participant")

    signatures = set()
    for label in labels.values():
        key = (label["spec_ver"], label["digit"], label["variant"])
        assert_rule(key not in signatures, "action label: duplicate version/digit/variant")
        assert_rule(label["variant"] != "B" or label["digit"] not in {0, 9}, "action label: unsupported B variant")
        signatures.add(key)

    for sample in samples.values():
        assert_rule(safe_uri(sample["uri"]), "sample: unsafe relative URI")
        assert_rule(sample["signer_id"] is None or sample["signer_id"] in people, "sample: unknown participant")
        capture = captures.get(sample["capture_id"])
        if sample["capture_id"] is not None:
            assert_rule(capture is not None and capture["signer_id"] == sample["signer_id"], "sample: capture mismatch")
            if capture is not None:
                assert_rule(sample["collector_id"] is None or sample["collector_id"] == capture["collector_id"],
                            "sample: collector mismatch")
        if sample["sample_kind"] == "target" and sample["media_type"] == "still" and sample["review_state"] == "approved":
            assert_rule(sample["digit"] is not None and sample["variant"] is not None,
                        "sample: approved target still requires digit and variant")
        if sample["consent_ref"] is not None:
            authority = indices["consent_ledger"].get(sample["consent_ref"])
            assert_rule(authority is not None and authority["signer_id"] == sample["signer_id"]
                        and authority["purpose"] == "train", "sample: consent_ref must point to signer training consent")
        mark = sample["digit"] is not None or sample["variant"] is not None
        assert_rule(not mark or (sample["media_type"] == "still" and sample["sample_kind"] == "target"
                                and sample["digit"] is not None and sample["variant"] is not None),
                    "sample: digit/variant require target still")
        ancestor = sample["parent_sample_id"]
        assert_rule((sample["source_type"] == "derived") == bool(ancestor), "sample: missing or unexpected parent")
        if sample["source_segment_id"] is not None:
            segment = segments.get(sample["source_segment_id"])
            assert_rule(segment is not None and segment["sample_id"] == ancestor,
                        "sample: source segment does not belong to parent clip")
        visited = {sample["sample_id"]}
        while ancestor:
            if ancestor in visited or ancestor not in samples:
                errors.append("sample: lineage cycle or missing parent")
                break
            visited.add(ancestor)
            parent = samples[ancestor]
            assert_rule(sample["signer_id"] == parent["signer_id"] and sample["capture_id"] == parent["capture_id"],
                        "sample: lineage changed participant or capture")
            ancestor = parent["parent_sample_id"]

    for s in segments.values():
        clip = samples.get(s["sample_id"])
        assert_rule(clip is not None and clip["media_type"] == "clip", "segment: expected existing clip")
        assert_rule(s["t0_ms"] < s["t1_ms"], "segment: invalid half-open interval")
        mark = s["digit"] is not None or s["variant"] is not None
        assert_rule(not mark or (s["segment_kind"] == "stable" and s["digit"] is not None
                                and s["variant"] is not None), "segment: invalid target label")
        if s["review_state"] == "approved":
            assert_rule(bool(s["annotator_1"] and s["annotator_2"] and s["annotator_1"] != s["annotator_2"]),
                        "segment: independent review missing")
            assert_rule(s["segment_kind"] != "stable" or mark, "segment: approved stable requires digit and variant")
    active_annotations, approved_targets = set(), set()
    for a in bundle["annotation_log"]:
        sample = samples.get(a["sample_id"])
        label = labels.get(a["label_id"])
        seg = segments.get(a["segment_id"])
        assert_rule(sample is not None and (a["label_id"] is None or label is not None), "annotation: missing sample/label")
        assert_rule(a["segment_id"] is None or (seg is not None and seg["sample_id"] == a["sample_id"]),
                    "annotation: segment/sample mismatch")
        assert_rule(a["sample_kind"] == "target" or a["label_id"] is None, "annotation: negative/transition carries a target label")
        if a["review_state"] == "approved":
            target = (a["sample_id"], a["segment_id"])
            assert_rule(target not in active_annotations, "annotation: multiple active approvals for sample/segment")
            active_annotations.add(target)
            if a["sample_kind"] == "target":
                expected = seg if seg is not None else sample
                match = (expected is not None and label is not None and label["review_state"] == "approved"
                         and (label["digit"], label["variant"]) == (expected["digit"], expected["variant"])
                         and sample is not None and label["spec_ver"] == sample["spec_ver"])
                assert_rule(match, "annotation: approved target must match approved label")
                if match:
                    approved_targets.add(target)

    membership, partitions, covered = set(), {}, defaultdict(set)
    for member in bundle["split_manifest"]:
        dataset = versions.get(member["dataset_id"])
        sample = samples.get(member["sample_id"])
        unique = (member["dataset_id"], member["sample_id"])
        assert_rule(unique not in membership, "split: duplicate dataset/sample membership")
        membership.add(unique)
        if not dataset or not sample:
            errors.append("split: unknown dataset/sample")
            continue
        covered[member["dataset_id"]].add(member["split"])
        assert_rule(all(member[k] == sample[k] for k in ("signer_id","sha256","spec_ver","dup_group"))
                    and member["spec_ver"] == dataset["spec_ver"], "split: membership provenance mismatch")
        person = people.get(sample["signer_id"])
        assert_rule(person is not None and person["identity_state"] == "verified" and person["age_band"] == "adult"
                    and bool(person["evidence_ref"]), "split: verified adult participant required")
        assert_rule(sample["storage"] == "controlled" and sample["qc_status"] == "accepted"
                    and sample["privacy_review"] == "clean" and sample["exif_status"] == "clean"
                    and sample["review_state"] == "approved" and sample["source_type"] != "unknown"
                    and sample["sample_kind"] != "unknown" and sample["capture_id"] in captures
                    and sample["media_type"] in {"still", "clip"}, "split: sample has not passed admission")
        assert_rule(sample["sample_kind"] != "target" or sample["media_type"] != "still"
                    or (member["sample_id"], None) in approved_targets, "split: target still lacks approved label")
        on = date.fromisoformat(member["consent_check_date"])
        capture = captures.get(sample["capture_id"])
        train = active_consent(ledger, sample["signer_id"], "train", on)
        assert_rule(bool(train and train["consent_id"] == member["train_consent_id"] and capture
                         and capture["captured_on"] <= member["consent_check_date"]
                         and active_consent(ledger, sample["signer_id"], "capture", date.fromisoformat(capture["captured_on"]), verified_by=on)),
                    "split: missing capture/training permission")
        for k in ("signer_id", "sha256", "dup_group"):
            if member[k] is not None:
                key = (member["dataset_id"], k, member[k])
                assert_rule(partitions.setdefault(key, member["split"]) == member["split"],
                            f"split: {k} crosses partitions")
    for v in versions.values():
        if v["state"] == "frozen":
            assert_rule(bool(v["manifest_hash"] and v["frozen_on"]
                             and covered[v["dataset_id"]] == {"train", "dev", "test"}),
                        "dataset: frozen version requires manifest hash/date and three nonempty partitions")
            assert_rule(v["manifest_hash"] == manifest_digest(bundle["split_manifest"], v["dataset_id"]),
                        "dataset: manifest hash mismatch")
    for model in bundle["model_registry"]:
        dataset = versions.get(model["dataset_id"])
        assert_rule(dataset is not None, "model: unknown dataset")
        if model["state"] in {"internal", "published"}:
            assert_rule(dataset is not None and dataset["state"] == "frozen", "model: active model needs frozen dataset")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv_dir", type=Path)
    args = parser.parse_args()
    try:
        errors = validate(load_bundle(args.csv_dir))
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
    if errors:
        print("\n".join(errors), file=sys.stderr)
    else:
        print("v3.1 schema and cross-table constraints passed")
    return bool(errors)


if __name__ == "__main__":
    raise SystemExit(main())
