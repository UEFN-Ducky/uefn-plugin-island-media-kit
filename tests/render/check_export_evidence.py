"""Verify recorded real export bytes, then play them in Qt Chromium."""
import base64, hashlib, json, subprocess, sys, tempfile
from pathlib import Path
root=Path(__file__).resolve().parents[1]
evidence=json.loads(''.join((root/'evidence'/('short-export.'+str(i)+'.jsonpart')).read_text(encoding='utf-8').rstrip('\r\n') for i in range(3)))
raw=base64.b64decode(evidence['b64'],validate=True)
assert len(raw)==evidence['size']
assert hashlib.sha256(raw).hexdigest()==evidence['sha256']
with tempfile.TemporaryDirectory(prefix='imk-export-playback-') as folder:
    output=Path(folder)/'verified-export.webm'
    output.write_bytes(raw)
    print(json.dumps({'asset_id':evidence['asset_id'],'sha256':evidence['sha256'],'size':len(raw)}),flush=True)
    result=subprocess.run([sys.executable,str(Path(__file__).with_name('check_webm_playback.py')),str(output)])
    sys.exit(result.returncode)
