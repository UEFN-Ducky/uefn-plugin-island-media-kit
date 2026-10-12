"""Read completed packets from an in-progress benchmark artifact."""
import json, subprocess, sys
from test_effects_blends import PROBE
result=subprocess.run([PROBE,"-v","error","-count_packets","-select_streams","v:0","-show_entries","stream=nb_read_packets","-of","json",sys.argv[1]],capture_output=True,timeout=20)
print(json.dumps(dict(returncode=result.returncode,probe=result.stdout.decode(),error=result.stderr.decode())),flush=True)
