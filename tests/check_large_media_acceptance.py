"""Reject missing live large-media evidence and recheck source identity."""
import hashlib,json,sys
from pathlib import Path
proof=json.loads(Path(sys.argv[1]).read_text())["item"]
assert proof["ok"] is True and proof["threshold_ms"]==500
assert [p["name"] for p in proof["phases"]]==["picker-and-ingest","mounted-preview-scrub","segment-export"]
for phase in proof["phases"]:
 assert phase["visible"] and phase["ticks"]>0 and phase["max_gap_ms"]<500
source=proof["phases"][0]["result"]
assert source["size"]>2147483648 and source["blob_absent"] and source["proxy_asset_ref"]
scrubs=proof["phases"][1]["result"]
assert [s["target"] for s in scrubs]==[.1,15,29.9]
assert all(s["actual_preview"] and abs(s["target"]-s["current"])<=.05 and s["width"]>0 and s["height"]>0 for s in scrubs)
segment=proof["phases"][2]["result"];play=proof["playback"]
assert segment["range"]["duration"]==2 and segment["output"]["decoded"]
assert play["ok"] and play["ended"] and play["time_advanced"]>=1.9
assert play["job_id"]==segment["job_id"] and play["asset_id"]==segment["output"]["asset_ref"]
path=Path(sys.argv[2]);assert path.stat().st_size==source["size"]
digest=hashlib.sha256()
with path.open("rb") as file:
 for block in iter(lambda:file.read(8*1024*1024),b""):digest.update(block)
assert digest.hexdigest()==source["sha256"]
print(json.dumps({"ok":True,"size":source["size"],"sha256":source["sha256"],"phases":[{"name":p["name"],"elapsed_ms":p["elapsed_ms"],"max_gap_ms":p["max_gap_ms"]} for p in proof["phases"]],"segment_job":segment["job_id"],"playback_ended":play["ended"]}))
