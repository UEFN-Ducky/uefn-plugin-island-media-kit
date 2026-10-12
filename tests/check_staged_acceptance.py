"""Check correlated live non-native and native stages without merging identities."""
import json
from pathlib import Path
from test_live_acceptance_v1 import verify_live_report
root=Path(__file__).parent/"evidence"
first=json.loads((root/"live-acceptance-non-native.json").read_text())["reports"][0]
assert verify_live_report(first,first["request_id"],native=False)["ok"]
raw=json.loads((root/"live-acceptance-native.json").read_text())
report=raw["report"]["reports"][0];job=raw["job"]["item"]
assert report["mode"]=="native-only" and report["status"]=="completed"
assert report["fixture_name"]=="TEST - MOV export fixture"
assert first["finished_at"]<report["started_at"]
row=report["cases"][-1]; assert row["name"]=="native-MOV" and row["status"]=="passed"
assert job["id"]==row["evidence"]["job_id"] and job["project_id"]==report["fixture_id"]
assert job["status"]=="succeeded"
assert len([v for v in job["request"]["sequence"]["ga"].values() if v is True])==5
assert job["request"]["media"][0]["scenes"][0]["flag"] is None
assert set(report["native_refusal"]["failed_checks"])>={"manual_rules","no_ga_flagged_moments"}
assert report["native_refusal"]["ready"] is False
output=job["outputs"][0];info=output["media"]
assert info["video_codec"]=="prores" and info["codec_tag"]=="apch"
assert info["fps"]==job["request"]["media"][0]["nativeFPS"]
assert info["audio_codec"].startswith("pcm_") and info["channels"]==2
assert info["decoded_frames"]==200 and info["decoded_audio_samples"]==960000
assert row["evidence"]["download_bytes"]==output["size"]
assert row["evidence"]["download_initiations"][0]["filename"].endswith(".mov")
assert report["cleanup"]["status"]=="project-removed" and report["cleanup"]["prior_state_restored"]
play=json.loads((root/"native-mov-playback.json").read_text())
assert play["ok"] and play["ended"] and play["sha256"]==output["sha256"] and play["frames"]==200
print(json.dumps({"ok":True,"passed":15,"non_native_request":first["request_id"],"native_request":report["request_id"],"mov_job":job["id"],"mov_sha256":output["sha256"]}))
