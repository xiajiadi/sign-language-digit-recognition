"""Validate the public M003 aggregate, not the private source dataset."""
import json
from pathlib import Path

p = Path(__file__).with_name("M003-provenance-summary.json")
s = json.loads(p.read_text(encoding="utf-8"))
counts = s["participant_confirmed_digit_counts"]
assert set(counts) == {str(i) for i in range(11)}
assert all(type(v) is int and v > 0 for v in counts.values())
assert sum(counts.values()) == s["participant_confirmed_labels"]
assert s["participant_confirmed_labels"] + s["excluded_images"] == s["original_images"]
assert s["confirmed_sources"] == s["original_images"] == s["original_sha256_rechecked"]
assert s["quality_pending"] == s["participant_confirmed_labels"]
assert s["independently_verified_labels"] == s["formal_training_eligible"] == 0
assert s["public_image_files_added"] == 0
assert not s["formal_consent_verified"] and not s["privacy_review_complete"]
assert s["gps_metadata_presence"] == s["original_images"]
print("PASS: public M003 summary is internally consistent; no data admission implied.")
