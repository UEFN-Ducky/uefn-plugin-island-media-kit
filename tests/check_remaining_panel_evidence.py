"""Audit every prepared feature's live panel PNG evidence."""
import base64,hashlib,json
from pathlib import Path
root=Path.cwd()
inventory=json.loads((root/"tests/evidence/remaining-feature-inventory.json").read_text())
rows=[]
for feature in inventory["features"]:
    path=root/"tests/evidence/ui"/("parity-evidence-"+feature["name"]+".json")
    doc=json.loads(path.read_text())
    assert doc["project_id"]==inventory["project_id"] and doc["revision"]==inventory["revision"]
    assert doc["features"]==[feature["name"]] and len(doc["frames"])==1
    frame=doc["frames"][0]
    assert frame["time"]==feature["time"] and frame["width"]==1280 and frame["height"]==720
    b64="".join(json.loads((path.parent/part).read_text()) for part in frame["b64_parts"])
    png=base64.b64decode(b64,validate=True)
    assert len(png)==frame["size"] and hashlib.sha256(png).hexdigest()==frame["sha256"]
    assert png[:8]==b"\x89PNG\r\n\x1a\n" and int.from_bytes(png[16:20],"big")==1280 and int.from_bytes(png[20:24],"big")==720
    rows.append(dict(feature=feature["name"],time=frame["time"],request=doc["golden_request"],
        png_size=len(png),sha256=frame["sha256"],evidence=str(path.relative_to(root)),capture_verified=True,parity_compared=False))
result=dict(count=len(rows),rows=rows,panel_capture_audit_passed=True,parity_passed=None,
    blocked_job="9e0afe41a4e04c2f9a5824bc382468ae",blocked_reason="Windows command length: minimum65331characters exceeds32767")
(root/"tests/evidence/remaining-panel-capture-audit.json").write_text(json.dumps(result,indent=2),encoding="utf-8")
print(json.dumps(dict(count=len(rows),panel_capture_audit_passed=True,parity_compared=False)),flush=True)
