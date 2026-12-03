"""Read-only reference decisions. This module never moves, deletes or publishes files."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date, timedelta
import json
from pathlib import Path

from contracts import active_consent, validate

SAMPLE_USES = {"capture", "train", "public_display", "public_distribution"}
RESTRICTED_USES = {"child_pilot", "model_release"}


@dataclass(frozen=True)
class Decision:
    status: str
    reason: str
    purpose: str
    as_of: str

    def record(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class Retention:
    policy_ver: str
    acceptance_date: date | None = None
    retention_days: int = 30
    approved: bool = False
    notified_on: date | None = None

    def __post_init__(self):
        if type(self.retention_days) is not int or self.retention_days < 0:
            raise ValueError("Retention days must be a nonnegative integer")
        if self.approved and not self.notified_on:
            raise ValueError("Confirmed retention requires a notification date")

    def due_date(self) -> date | None:
        return self.acceptance_date + timedelta(days=self.retention_days) if self.acceptance_date else None


def inspect_image_privacy(path: Path) -> dict:
    """Check container/metadata presence only. An authorized human checks pixels."""
    from PIL import Image
    try:
        with Image.open(path) as image:
            exif = image.getexif()
            record = {"exif": bool(exif or image.info.get("exif")),
                      "gps_tag": 34853 in exif,
                      "xmp": any("xmp" in k.lower() for k in image.info),
                      "app13": bool(getattr(image, "app", {}).get("APP13")),
                      "multi_image": getattr(image, "n_frames", 1) > 1}
            image.verify()
    except (OSError, ValueError, Image.DecompressionBombError):
        return {"container_status": "unreadable", "requires_visual_review": True}
    return {**record, "container_status": "hold" if any(record.values()) else "clean",
            "requires_visual_review": True}


class Registry:
    def __init__(self, bundle: dict):
        errors = validate(bundle)
        if errors:
            raise ValueError("Invalid bundle: " + errors[0])
        self.bundle = bundle
        self.people = {p["signer_id"]: p for p in bundle["participant_registry"]}
        self.samples = {s["sample_id"]: s for s in bundle["sample_manifest"]}
        self.sessions = {c["capture_id"]: c for c in bundle["capture_registry"]}

    def _decision(self, status: str, reason: str, purpose: str, on: date) -> Decision:
        return Decision(status, reason, purpose, on.isoformat())

    def collection_permission(self, signer_id: str, on: date) -> Decision:
        person = self.people.get(signer_id)
        if not person or person["identity_state"] != "verified" or not person["evidence_ref"]:
            return self._decision("hold", "signer_unverified", "capture", on)
        if person["age_band"] != "adult":
            return self._decision("hold", "adult_engineering_only", "capture", on)
        permission = active_consent(self.bundle["consent_ledger"], signer_id, "capture", on)
        return self._decision("allow" if permission else "hold",
                              "verified_scope" if permission else "capture_permission_missing", "capture", on)

    def admit(self, sample_id: str, purpose: str, on: date, *, publication_reviewed: bool = False,
              retention: Retention | None = None) -> Decision:
        if purpose not in SAMPLE_USES | RESTRICTED_USES:
            raise ValueError("Unknown purpose")
        if purpose in RESTRICTED_USES:
            return self._decision("hold", "separate_institutional_or_model_review", purpose, on)
        sample = self.samples.get(sample_id)
        if not sample or sample["signer_id"] not in self.people or sample["capture_id"] not in self.sessions:
            return self._decision("hold", "missing_sample_or_traceability", purpose, on)
        ledger = self.bundle["consent_ledger"]
        capture_on = date.fromisoformat(self.sessions[sample["capture_id"]]["captured_on"])
        person = self.people[sample["signer_id"]]
        if person["identity_state"] != "verified" or not person["evidence_ref"] or person["age_band"] != "adult":
            return self._decision("hold", "verified_adult_required", purpose, on)
        past = active_consent(ledger, sample["signer_id"], "capture", capture_on, verified_by=on)
        if capture_on > on or not past:
            return self._decision("hold", "historical_capture_permission_missing", purpose, on)
        # A subsequent capture withdrawal bars further use even if collection was lawful.
        permission = active_consent(ledger, sample["signer_id"], purpose, on)
        if not permission or not active_consent(ledger, sample["signer_id"], "capture", on):
            return self._decision("hold", "purpose_permission_missing_or_ended", purpose, on)
        if purpose == "train" and sample["consent_ref"] != permission["consent_id"]:
            return self._decision("hold", "train_consent_reference_stale", purpose, on)
        if retention and retention.approved and retention.due_date() and on >= retention.due_date():
            return self._decision("hold", "retention_due", purpose, on)
        if (sample["storage"] != "controlled" or sample["exif_status"] != "clean"
                or sample["privacy_review"] != "clean" or sample["qc_status"] != "accepted"
                or not sample["sha256"] or sample["source_type"] == "unknown"
                or sample["sample_kind"] == "unknown" or sample["media_type"] == "unknown"):
            return self._decision("hold", "quarantine_or_privacy_quality_pending", purpose, on)
        if purpose == "train":
            needs_label = sample["media_type"] == "still" and sample["sample_kind"] == "target"
            approved = any(a["sample_id"] == sample_id and a["segment_id"] is None
                           and a["sample_kind"] == "target" and a["review_state"] == "approved"
                           for a in self.bundle["annotation_log"])
            if sample["review_state"] != "approved" or (needs_label and not approved):
                return self._decision("hold", "label_review_pending", purpose, on)
        if purpose in {"public_display", "public_distribution"} and not publication_reviewed:
            return self._decision("hold", "separate_release_scope_and_pixel_review_required", purpose, on)
        return self._decision("allow", "registry_preconditions_met", purpose, on)

    def model_release(self, model_id: str, on: date, *, release_reviewed: bool = False) -> Decision:
        model = next((m for m in self.bundle["model_registry"] if m["model_id"] == model_id), None)
        purpose = "model_release"
        if not release_reviewed or not model or model["state"] not in {"internal", "published"}:
            return self._decision("hold", "model_review_or_version_required", purpose, on)
        members = [r for r in self.bundle["split_manifest"] if r["dataset_id"] == model["dataset_id"]]
        ledger = self.bundle["consent_ledger"]
        if not members or any(not active_consent(ledger, row["signer_id"], purpose, on)
                              or self.admit(row["sample_id"], "train", on).status != "allow"
                              for row in members):
            return self._decision("hold", "model_ancestor_permissions_pending", purpose, on)
        return self._decision("allow", "model_scope_review_recorded", purpose, on)

    def _descendants(self, initial: set[str]) -> set[str]:
        children: dict[str, set[str]] = {}
        for row in self.samples.values():
            if row["parent_sample_id"] is not None:
                children.setdefault(row["parent_sample_id"], set()).add(row["sample_id"])
        result = set(initial)
        pending = list(result)
        while pending:
            unseen = children.get(pending.pop(), set()) - result
            pending.extend(unseen)
            result.update(unseen)
        return result

    def plan(self, on: date, retention: Retention, *, withdrawal_signer: str | None = None,
             legal_holds: frozenset[str] = frozenset()) -> dict:
        if withdrawal_signer is not None and withdrawal_signer not in self.people:
            raise ValueError("Verify the withdrawal request in the identity vault first")
        due = retention.due_date()
        terminal = {}
        ledger = self.bundle["consent_ledger"]
        for sample_id, sample in self.samples.items():
            signer = sample["signer_id"]
            if withdrawal_signer is not None and signer == withdrawal_signer:
                terminal[sample_id] = "verified_withdrawal_request"
            elif retention.approved and due is not None and on >= due:
                terminal[sample_id] = "project_retention_due"
            else:
                existing = [c for c in ledger if c["signer_id"] == signer and c["purpose"] in {"capture", "train"}
                            and date.fromisoformat(c["effective_on"]) <= on]
                ended = False
                for use in ("capture", "train"):
                    rows = [c for c in existing if c["purpose"] == use]
                    if not rows:
                        continue
                    latest = max(rows, key=lambda c: c["effective_on"])
                    expired = latest["expires_on"] is not None and date.fromisoformat(latest["expires_on"]) < on
                    withdrawn = latest["withdrawn_on"] is not None and date.fromisoformat(latest["withdrawn_on"]) <= on
                    ended |= expired or withdrawn or latest["status"] in {"withdrawn", "expired"}
                if ended:
                    terminal[sample_id] = "authorization_ended"
        touched = self._descendants(set(terminal))
        datasets = sorted({m["dataset_id"] for m in self.bundle["split_manifest"] if m["sample_id"] in touched})
        models = sorted(m["model_id"] for m in self.bundle["model_registry"] if m["dataset_id"] in datasets)
        actions = [{
            "sample_id": sid, "reason": terminal.get(sid, "derived_from_affected_sample"),
            "object_scope": "original_or_derived_and_local_copies",
            "action": "restrict_and_review_legal_basis" if sid in legal_holds else "restrict_then_review_controlled_delete",
            "status": "planned",
        } for sid in sorted(touched)]
        return {
            "mode": "dry-run", "evaluated_on": on.isoformat(),
            "proposed_due_on": due.isoformat() if due else None,
            "retention_confirmed": retention.approved, "deletion_ledger": actions,
            "affected_datasets": datasets, "affected_models": models,
            "mapping": "review_vault_after_subject_samples_reconciled" if actions else "no_action",
        }


def may_see_feedback(role: str, *, same_learner: bool = False,
                     assigned_teacher: bool = False, debug_authorized: bool = False) -> bool:
    return {"learner": same_learner, "teacher": assigned_teacher,
            "developer": debug_authorized}.get(role, False)


def incident_plan() -> tuple[str, ...]:
    return ("isolate_affected_assets", "suspend_links_and_permissions", "record_scope_without_public_identifiers",
            "notify_project_lead_and_school", "assess_notice_under_applicable_rules",
            "verify_remediation_and_log_closure")


if __name__ == "__main__":
    from contracts import empty_bundle
    demo = Registry(empty_bundle())
    print(json.dumps(demo.plan(date(2026, 12, 3), Retention("proposed-v31")), ensure_ascii=False, indent=2))
