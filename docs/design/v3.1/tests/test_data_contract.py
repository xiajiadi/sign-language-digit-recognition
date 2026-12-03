from datetime import date
from io import StringIO
import copy
from pathlib import Path
import unittest

from contracts import active_consent, empty_bundle, load_bundle, validate
from fixtures import fixture
from migrate_metadata import OLD, migrate


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.bundle = fixture()

    def test_fixture_and_blank_templates(self):
        self.assertEqual(validate(self.bundle), [])
        self.assertEqual(load_bundle(Path(__file__).resolve().parents[1] / "templates"), empty_bundle())

    def test_same_person_different_folders_cannot_cross_split(self):
        b = self.bundle
        b["sample_manifest"][1].update(signer_id="P1", capture_id="C1", consent_ref="train1")
        b["split_manifest"][1].update(signer_id="P1", train_consent_id="train1")
        self.assertTrue(any("signer_id crosses" in x for x in validate(b)))

    def test_exact_and_near_duplicates_cannot_cross_split(self):
        for row in self.bundle["sample_manifest"][:2]:
            row.update(sha256="1"*64, dup_group="Near1")
        for row in self.bundle["split_manifest"][:2]:
            row.update(sha256="1"*64, dup_group="Near1")
        errors = validate(self.bundle)
        self.assertTrue(any("sha256 crosses" in x for x in errors))
        self.assertTrue(any("dup_group crosses" in x for x in errors))

    def test_lineage_cycle_and_participant_change(self):
        row = self.bundle["sample_manifest"][0]
        row.update(parent_sample_id="S1", source_type="derived")
        self.assertIn("sample: lineage cycle or missing parent", validate(self.bundle))
        row["parent_sample_id"] = "S2"
        self.assertIn("sample: lineage changed participant or capture", validate(self.bundle))

    def test_transition_cannot_have_digit_or_variant(self):
        b = self.bundle
        b["sample_manifest"][0]["sample_kind"] = "transition"
        self.assertTrue(any("target still" in x for x in validate(b)))

    def test_frozen_dataset_detects_tampering(self):
        self.bundle["split_manifest"][0]["consent_check_date"] = "2026-10-04"
        self.assertIn("dataset: manifest hash mismatch", validate(self.bundle))

    def test_reject_path_traversal(self):
        self.bundle["sample_manifest"][0]["uri"] = "protected/../../invalid.png"
        self.assertIn("sample: unsafe relative URI", validate(self.bundle))

    def test_reject_unsupported_variant(self):
        self.bundle["action_labels"][0].update(digit=9, variant="B")
        self.assertIn("action label: unsupported B variant", validate(self.bundle))

    def test_bad_shape_does_not_echo_evidence(self):
        self.bundle["sample_manifest"][0]["device"] = "@person-name"
        errors = validate(self.bundle)
        self.assertTrue(errors)
        self.assertFalse(any("@person-name" in e for e in errors))

    def test_ambiguous_ledger_fails_closed(self):
        c = copy.deepcopy(self.bundle["consent_ledger"][0])
        c["consent_id"] = "Conflicting"
        self.bundle["consent_ledger"].append(c)
        self.assertIsNone(active_consent(self.bundle["consent_ledger"], "P1", "capture", date(2026, 11, 1)))

    def test_no_historical_label_without_annotations(self):
        self.bundle["annotation_log"].pop()
        self.assertIn("split: target still lacks approved label", validate(self.bundle))

    def test_migration_never_infers_signer_label_or_rights(self):
        source = StringIO(",".join(OLD) + "\nold,data/raw/7/1.jpg,7,collector,session,source,true,spec,note\n")
        result = StringIO()
        count = migrate(source, result)
        self.assertEqual(count["staged"], 1)
        line = result.getvalue().splitlines()[1]
        self.assertIn("quarantine", line)
        self.assertNotIn("collector", line)
        self.assertNotIn("true", line)

    def test_migration_drops_invalid_and_duplicate_paths(self):
        line = "old,data/raw/7/1.jpg,7,c,s,source,true,spec,note\n"
        source = StringIO(",".join(OLD) + "\n" + line * 2 + line.replace("data/raw/7/1.jpg", "../privacy"))
        self.assertEqual(migrate(source, StringIO()), {"staged": 1, "unsafe_path": 1, "duplicate_path": 1})
