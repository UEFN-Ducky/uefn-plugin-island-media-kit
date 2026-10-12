"""Verify completed acceptance export identity and graph-cache cleanup."""
import hashlib
import json
import sys
from pathlib import Path

video=Path(sys.argv[1]).resolve()
created=float(sys.argv[2])/1000
completed=float(sys.argv[3])/1000
expected=sys.argv[4]
assert video.is_file(), "Acceptance export is missing"
actual=hashlib.sha256(video.read_bytes()).hexdigest()
assert actual==expected, "Acceptance artifact hash differs"
owned=[p.name for p in video.parent.glob("imk-filter-*.txt") if created<=p.stat().st_mtime<=completed]
assert not owned, "Acceptance graph cache was not cleaned: "+repr(owned)
print(json.dumps({"ok":True,"sha256":actual,"owned_graph_files_remaining":owned,"elapsed_export_seconds":completed-created}))
