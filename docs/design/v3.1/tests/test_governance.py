from datetime import date
from pathlib import Path
import tempfile
import unittest

from PIL import Image

from fixtures import fixture
from governance import Registry, Retention, incident_plan, inspect_image_privacy, may_see_feedback

NOW = date(2026, 12, 3)


class GovernanceTests(unittest.TestCase):
    def setUp(self):
        self.bundle = fixture()
        self.registry = Registry(self.bundle)

    def test_uses_are_independent(self):
        self.assertEqual(self.registry.admit("S1", "train", NOW).status, "allow")
        for purpose in ("public_display", "public_distribution", "model_release", "child_pilot"):
            self.assertEqual(self.registry.admit("S1", purpose, NOW, publication_reviewed=True).status, "hold")
        self.assertEqual(self.registry.model_release("Model1", NOW, release_reviewed=True).status, "hold")

    def test_published_sample_permissions_are_still_checked(self):
        for p in [r for r in self.bundle["consent_ledger"] if r["signer_id"]=="P1" and r["purpose"]=="train"]:
            self.bundle["consent_ledger"].append({**p, "purpose": "public_distribution",
                                                    "consent_id": "Distribution1"})
        registry = Registry(self.bundle)
        self.assertEqual(registry.admit("S1", "public_distribution", NOW).status, "hold")
        self.assertEqual(registry.admit("S1", "public_distribution", NOW, publication_reviewed=True).status, "allow")
        self.assertEqual(registry.admit("S1", "public_display", NOW, publication_reviewed=True).status, "hold")

    def test_unverified_collection_stops(self):
        self.assertEqual(self.registry.collection_permission("Unknown", NOW).reason, "signer_unverified")

    def test_retention_proposal_does_not_trigger_deletion(self):
        d = Retention("V31", date(2026, 10, 1))
        plan = self.registry.plan(NOW, d)
        self.assertEqual(plan["proposed_due_on"], "2026-10-31")
        self.assertFalse(plan["retention_confirmed"])
        self.assertEqual(plan["deletion_ledger"], [])

    def test_approved_retention_blocks_train_and_returns_only_plan(self):
        d = Retention("V31", date(2026, 10, 1), 30, True, date(2026, 9, 29))
        self.assertEqual(self.registry.admit("S1", "train", NOW, retention=d).reason, "retention_due")
        plan = self.registry.plan(NOW, d)
        self.assertEqual(plan["mode"], "dry-run")
        self.assertEqual(len(plan["deletion_ledger"]), 3)
        self.assertEqual(plan["affected_models"], ["Model1"])

    def test_withdrawal_follows_descendants_and_respects_hold(self):
        parent = self.bundle["sample_manifest"][0]
        self.bundle["sample_manifest"].append({**parent, "sample_id": "ChildCrop",
                                                "parent_sample_id": "S1", "source_type": "derived"})
        plan = Registry(self.bundle).plan(NOW, Retention("V31"), withdrawal_signer="P1",
                                          legal_holds=frozenset({"ChildCrop"}))
        actions = {a["sample_id"]: a["action"] for a in plan["deletion_ledger"]}
        self.assertEqual(set(actions), {"S1", "ChildCrop"})
        self.assertEqual(actions["ChildCrop"], "restrict_and_review_legal_basis")
        self.assertEqual(plan["affected_datasets"], ["Data1"])
        self.assertEqual(plan["affected_models"], ["Model1"])

    def test_append_only_withdrawal_blocks_current_not_historical(self):
        self.bundle["consent_ledger"].append({**self.bundle["consent_ledger"][1], "consent_id": "Withdrawn1",
                                               "status": "withdrawn", "effective_on": "2026-12-02",
                                               "withdrawn_on": "2026-12-02"})
        registry = Registry(self.bundle)
        self.assertEqual(registry.admit("S1", "train", NOW).status, "hold")
        self.assertEqual(registry.plan(NOW, Retention("V31"))["affected_models"], ["Model1"])

    def test_past_consent_expires(self):
        self.assertEqual(self.registry.admit("S1", "train", date(2027, 2, 2)).status, "hold")
        self.assertTrue(self.registry.plan(date(2027, 2, 2), Retention("V31"))["deletion_ledger"])

    def test_feedback_permissions_default_deny(self):
        self.assertTrue(may_see_feedback("learner", same_learner=True))
        self.assertFalse(may_see_feedback("learner", assigned_teacher=True))
        self.assertTrue(may_see_feedback("teacher", assigned_teacher=True))
        self.assertFalse(may_see_feedback("external", same_learner=True))
        self.assertFalse(may_see_feedback("developer"))

    def test_synthetic_metadata_only_and_unreadable_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"synthetic.jpg"
            image = Image.new("RGB", (32, 32))
            image.save(path)
            self.assertEqual(inspect_image_privacy(path)["container_status"], "clean")
            meta = Image.Exif()
            meta[271] = "synthetic"
            image.save(path, exif=meta)
            flags = inspect_image_privacy(path)
            self.assertEqual(flags["container_status"], "hold")
            self.assertNotIn("synthetic", str(flags))
            path.write_bytes(b"not a picture")
            self.assertEqual(inspect_image_privacy(path)["container_status"], "unreadable")

    def test_incident_plan_is_ordered(self):
        self.assertEqual(incident_plan()[0], "isolate_affected_assets")
        self.assertIn("assess_notice_under_applicable_rules", incident_plan())
