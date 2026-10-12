"""Generate a four-second WebM fixture with the managed FFmpeg."""
import sys, tempfile, subprocess
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"render"))
from test_effects_blends import EXE
target=Path(tempfile.gettempdir())/"imk-upload-claim-fixture.webm"
subprocess.run([EXE,"-nostdin","-hide_banner","-loglevel","error","-y","-f","lavfi","-i","testsrc2=size=320x180:rate=12","-t","4","-c:v","libvpx-vp9","-an",str(target)],check=True)
print(target)
