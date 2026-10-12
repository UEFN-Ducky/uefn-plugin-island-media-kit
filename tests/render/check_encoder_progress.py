"""Read encoder liveness without exposing media paths or command arguments."""
import json
import os
import psutil
import time
print(json.dumps({"logical_cpus":os.cpu_count(),"physical_cpus":psutil.cpu_count(logical=False)}))
import subprocess
import hashlib
from pathlib import Path
for proc in psutil.process_iter(["pid", "name"]):
    if "ffmpeg" in (proc.info["name"] or "").lower():
        try:
            argv=proc.cmdline()
            info=dict(pid=proc.pid,elapsed_seconds=time.time()-proc.create_time(), cpu_seconds=sum(proc.cpu_times()[:2]), rss_bytes=proc.memory_info().rss, status=proc.status(), command_characters=len(subprocess.list2cmdline(argv)))
            if "-/filter_complex" in argv:
                path=Path(argv[argv.index("-/filter_complex")+1])
                graph=path.read_text(encoding="utf-8")
                info.update(filter_characters=len(graph),active_intervals=graph.count("active];"),trimmed_post_effect_inputs=graph.count("]trim=start="),enabled_blends=graph.count("shortest=1:enable="),trim_before_theme="trim=start=0:end=2[0active]" in graph,graph_sha256=hashlib.sha256(graph.encode()).hexdigest())
            print(json.dumps(info))
        except psutil.Error:
            pass
