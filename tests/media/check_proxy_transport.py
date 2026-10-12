"""Check complete and tail-range proxy transport without buffering the file."""
import argparse,hashlib,json
from urllib.request import Request,urlopen
p=argparse.ArgumentParser();p.add_argument("--url",required=True);p.add_argument("--size",type=int,required=True);p.add_argument("--sha",required=True);a=p.parse_args()
rows=[]
for start in (None,0,a.size-65536):
 h=hashlib.sha256();total=0;expected=a.size-(start or 0)
 try:
  with urlopen(Request(a.url,headers={} if start is None else {"Range":f"bytes={start}-{a.size-1}"}),timeout=15) as r:
   status=r.status;header=r.headers.get("Content-Range")
   while True:
    block=r.read(65536)
    if not block:break
    h.update(block);total+=len(block)
  rows.append(dict(start=start,status=status,content_range=header,bytes=total,expected=expected,ok=total==expected and (start not in (None,0) or h.hexdigest()==a.sha)))
 except Exception as e:rows.append(dict(start=start,bytes=total,expected=expected,ok=False,error=str(e)))
print(json.dumps(rows),flush=True)
raise SystemExit(0 if all(r["ok"] for r in rows) else 1)
