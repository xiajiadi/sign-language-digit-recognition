from contracts import empty_bundle, manifest_digest


def fixture():
    b = empty_bundle()
    b["action_labels"].append(dict(label_id="L7A", digit=7, variant="A", spec_ver="3.1",
                                   source_ref="synthetic-reference", review_state="approved"))
    for idx, split in enumerate(("train", "dev", "test"), 1):
        signer, capture, sample_id = f"P{idx}", f"C{idx}", f"S{idx}"
        digest = str(idx) * 64
        b["participant_registry"].append(dict(signer_id=signer, age_band="adult", identity_state="verified",
                                              evidence_ref=f"Proof{idx}"))
        b["capture_registry"].append(dict(capture_id=capture, signer_id=signer,
                                          collector_id="Collector1", captured_on="2026-10-01"))
        for purpose in ("capture", "train"):
            b["consent_ledger"].append(dict(
                consent_id=f"{purpose}{idx}", signer_id=signer, age_band="adult", authorized_by="self",
                purpose=purpose, scope="course engineering only", consent_doc_ref="ProofDoc", policy_ver="Policy",
                verified_on="2026-10-01", verified_by="Reviewer1", status="active", expires_on="2027-02-01",
                withdrawn_on=None, processed_on=None, notes=None, effective_on="2026-10-01"))
        b["sample_manifest"].append(dict(
            sample_id=sample_id, signer_id=signer, capture_id=capture, media_type="still",
            uri=f"protected/{sample_id}.png", sha256=digest, parent_sample_id=None,
            digit=7, variant="A", hand="R", palm="U", orientation="upright", lighting="normal",
            background="plain", distance_cm=None, angle="frontal", device=None, qc_status="accepted",
            consent_ref=f"train{idx}", review_state="approved", spec_ver="3.1", dup_group=None,
            remarks=None, collector_id="Collector1", source_type="original", sample_kind="target",
            source_ref="synthetic-reference", storage="controlled", exif_status="clean",
            privacy_review="clean", source_segment_id=None))
        b["annotation_log"].append(dict(annotation_id=f"Mark{idx}", sample_id=sample_id,
                                        label_id="L7A", segment_id=None, sample_kind="target",
                                        review_state="approved", reviewer_id="Reviewer2", reviewed_on="2026-10-02"))
        b["split_manifest"].append(dict(dataset_id="Data1", sample_id=sample_id, signer_id=signer,
                                        dup_group=None, sha256=digest, split=split, spec_ver="3.1",
                                        consent_check_date="2026-10-03", train_consent_id=f"train{idx}"))
    b["dataset_registry"].append(dict(dataset_id="Data1", spec_ver="3.1", state="frozen",
                                       manifest_hash=manifest_digest(b["split_manifest"], "Data1"), frozen_on="2026-10-03"))
    b["model_registry"].append(dict(
        model_id="Model1", dataset_id="Data1", model_role="classifier", package_hash="e"*64,
        state="internal", code_sha="f"*40, preprocess_ref="Preprocess1", threshold_ref="Threshold1",
        label_map_ref="Labels1"))
    return b
