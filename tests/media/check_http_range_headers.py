"""Bounded reads around a reported seek failure; never download the source."""
import json, sys
from urllib.request import Request, urlopen
for value in ('bytes=0-63', 'bytes=4194304-4194367', 'bytes=4194304-'):
    with urlopen(Request(sys.argv[1],headers={'Range':value,'User-Agent':'Lavf/63.1.101'}),timeout=15) as response:
        body=response.read(64)
        print(json.dumps({'range':value,'status':response.status,'headers':dict(response.headers),'read_bytes':len(body),'prefix':body[:8].hex()}),flush=True)
        assert response.status==206 and len(body)==64
