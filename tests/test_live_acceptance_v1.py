"""Validate real rendered acceptance reports without running codecs or touching host data.
Missing evidence is a failure. The 15 rows describe runner coverage, not full parity.
Call verify_live_report(report, request_id) from a host adapter or run this file's
negative regression checks with unittest. Native dispatch belongs to the UI owner.
"""
import copy
import unittest

ORDER = (
    "rendered-screen-home", "create-fixture", "rendered-screen-thumbs",
    "rendered-screen-video", "rendered-screen-rules", "rendered-screen-submit",
    "rendered-screen-thumbs", "save-open", "A-B-persistence", "artwork-canvas",
    "verified-artwork-save", "variant-B-artwork-save", "media-import-preview",
    "artwork-download-initiation", "native-MOV",
)
DIMENSIONS = {
    "landLogo": (1920, 1080), "landArt": (1920, 1080),
    "portLogo": (1440, 1920), "portArt": (1440, 1920),
    "logo": (1440, 608), "lobby": (2048, 1024),
}
FIXTURE = "TEST - MOV export fixture"

def verify_live_report(report, request_id, native=True):
    """Return individual failures; never infer PASS from backend counts."""
    failures = []
    def require(value, reason):
        if not value:
            failures.append(reason)
    require(isinstance(report, dict), "report_required")
    if not isinstance(report, dict):
        return {"ok": False, "failures": failures}
    require(bool(request_id) and report.get("request_id") == request_id,
            "request_mismatch")
    require(report.get("status") == "completed", "report_not_completed")
    require(report.get("started_at") and report.get("finished_at", 0) >=
            report.get("started_at", 0), "terminal_time_required")
    expected = ORDER if native else ORDER[:-1]
    rows = report.get("cases", [])
    require(isinstance(rows, list), "cases_required")
    if not isinstance(rows, list):
        rows = []
    require(tuple(r.get("name") for r in rows if isinstance(r, dict)) == expected,
            "ordered_cases_mismatch")
    for i, row in enumerate(rows):
        if not isinstance(row, dict):
            require(False, f"case_{i+1}_invalid")
            continue
        label = f"case_{i+1}"
        require(row.get("status") == "passed", label + "_not_passed")
        e = row.get("evidence")
        require(isinstance(e, dict) and bool(e), label + "_evidence_required")
        if not isinstance(e, dict):
            continue
        name = row.get("name", "")
        if name.startswith("rendered-screen-"):
            require(e.get("elements", 0) > 20 and bool(e.get("controls")),
                    label + "_mounted_controls_required")
            require(e.get("resolved_bindings", 0) > 0 and
                    e.get("unresolved_bindings") == [],
                    label + "_resolved_bindings_required")
        elif name == "create-fixture":
            require(e.get("fixture_id") == report.get("fixture_id") and
                    bool(e.get("fixture_id")), label + "_fixture_identity")
        elif name == "save-open":
            require(e.get("name_persisted") is True and
                    e.get("dom_project_open") is True, label + "_persistence")
        elif name == "A-B-persistence":
            require(e.get("active_variant") == "A" and e.get("has_B") is True,
                    label + "_variant_restore")
        elif name == "artwork-canvas":
            out = e.get("outputs", {})
            require(set(out) == set(DIMENSIONS), label + "_six_outputs")
            for key, size in DIMENSIONS.items():
                item = out.get(key, {})
                digest = item.get("sample_sha256", "")
                require((item.get("width"), item.get("height")) == size and
                        isinstance(digest, str) and len(digest) == 64 and
                        all(c in "0123456789abcdef" for c in digest),
                        label + "_" + key + "_decoded_pixels")
        elif name == "verified-artwork-save":
            require(e.get("count") == 6 and len(set(e.get("keys", []))) == 6,
                    label + "_verified_artifacts")
        elif name == "variant-B-artwork-save":
            require(e.get("variant") == "B" and e.get("count") == 6 and
                    e.get("restored_variant") == "A", label + "_B_artifacts")
        elif name == "media-import-preview":
            frame, viewer = e.get("frame", {}), e.get("viewer", {})
            require(e.get("imported", {}).get("kind") == "image" and
                    frame.get("width") == 160 and frame.get("height") == 90 and
                    e.get("placed_clips", 0) > 0 and viewer.get("width", 0) > 0
                    and viewer.get("height", 0) > 0, label + "_real_preview")
        elif name == "artwork-download-initiation":
            downloads = e.get("download_initiations", [])
            require(e.get("verified_manifest_count") == 6 and len(downloads) == 6
                    and len({d.get("filename") for d in downloads}) == 6,
                    label + "_six_download_anchors")
        elif name == "native-MOV":
            # UI owner supplies these explicit observations; nothing is auto-attested.
            require(e.get("fixture_name") == FIXTURE, label + "_exact_fixture")
            policy = e.get("policy_observation", {})
            require(policy.get("project_id") == report.get("fixture_id") and
                    policy.get("confirmed_count") == 5 and
                    policy.get("scene_analysis_verified") is True,
                    label + "_policy_scene_analysis")
            refusal = e.get("unconfirmed_refusal", {})
            require(refusal.get("ok") is False and bool(refusal.get("code")) and
                    refusal.get("unchanged") is True and
                    refusal.get("job_created") is False and
                    refusal.get("outputs_created") is False and
                    bool(refusal.get("project_id")) and
                    refusal.get("project_id") != report.get("fixture_id"),
                    label + "_unconfirmed_refusal")
            require(e.get("status") == "succeeded" and bool(e.get("job_id")) and
                    e.get("download_bytes", 0) > 0 and
                    bool(e.get("output", {}).get("asset_ref")),
                    label + "_real_artifact")
            inspection = e.get("artifact_inspection", {})
            require(inspection.get("video_codec") == "prores" and
                    inspection.get("profile") == "HQ" and
                    inspection.get("native_frame_rate_verified") is True and
                    str(inspection.get("audio_codec", "")).startswith("pcm_") and
                    inspection.get("audio_channels") == 2,
                    label + "_decoded_codec_inspection")
    cleanup = report.get("cleanup", {})
    require(cleanup.get("status") == "project-removed" and
            cleanup.get("prior_state_restored") is True, "cleanup_restore_required")
    return {"ok": not failures, "case_count": len(rows), "failures": failures,
            "claim": "15 runner cases only; physical files and full feature parity excluded."}

class ReportEvidenceGuards(unittest.TestCase):
    def test_selftest_counts_cannot_pass_as_live_report(self):
        out = verify_live_report({"ok": True, "cases": [], "registration": {
            "tool_count": 109}}, "request")
        self.assertFalse(out["ok"])
        self.assertIn("ordered_cases_mismatch", out["failures"])

    def test_duplicate_thumbnails_visit_is_required(self):
        report = {"request_id": "r", "status": "completed", "started_at": 1,
                  "finished_at": 2, "cases": [
                      {"name": n, "status": "passed", "evidence": {}}
                      for n in dict.fromkeys(ORDER)]}
        out = verify_live_report(report, "r")
        self.assertIn("ordered_cases_mismatch", out["failures"])

    def test_wrong_fixture_or_missing_refusal_cannot_pass(self):
        report = {"request_id": "r", "status": "completed", "started_at": 1,
                  "finished_at": 2, "cases": [
                      {"name": "native-MOV", "status": "passed",
                       "evidence": {"fixture_name": "IMK rendered acceptance"}}]}
        out = verify_live_report(report, "r")
        self.assertIn("case_1_exact_fixture", out["failures"])
        self.assertIn("case_1_unconfirmed_refusal", out["failures"])

    def test_stale_request_cannot_pass(self):
        out = verify_live_report({"request_id": "old"}, "new")
        self.assertIn("request_mismatch", out["failures"])

if __name__ == "__main__":
    unittest.main()
