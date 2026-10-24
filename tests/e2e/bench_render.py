"""Render speed bench: a 30 s 1080p30 motion render (900 frames) with a stub rasterizer.

Run from the draft root: py -3 tests/e2e/bench_render.py [--bridge]
Times motion.render.render_scene with this PC's picked H.264 encoder and fails above 45 s.
The time is split into drawing (the stub, ~0) and piping + encoding. --bridge also times the same
render through imk_motion_render and the panel frame bridge (base64 RGBA per frame), for comparison.
"""
import json
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness

SECONDS, FPS, SIZE, BUDGET = 30, 30, (1920, 1080), 45.0


def bench_renderer():
    from backend.agent.video.encoder import pick_encoder
    import importlib
    harness.plugin()
    render = importlib.import_module("imk_e2e.backend.motion.render")
    encoder = pick_encoder()
    frame = bytes([30, 120, 220, 255]) * (SIZE[0] * SIZE[1])
    spent = dict(draw=0.)

    def draw(t, index):
        start = time.perf_counter()
        out = frame
        spent["draw"] += time.perf_counter() - start
        return out

    out = Path(tempfile.gettempdir()) / "imk-bench-render.mp4"
    cmd = render.encoder_command(harness.FFMPEG, out, SIZE, FPS, SECONDS * FPS, encoder=encoder)
    start = time.perf_counter()
    done = render.render_scene(dict(duration=SECONDS, size=SIZE), draw, out, fps=FPS, command=cmd)
    total = time.perf_counter() - start
    info = harness.probe(out)
    out.unlink(missing_ok=True)
    return dict(path="render_scene", encoder=encoder, frames=done["frames"], seconds=round(total, 2),
                draw_s=round(spent["draw"], 3), pipe_encode_s=round(total - spent["draw"], 2),
                realtime_x=round(SECONDS / total, 2), output_s=info["duration"])


def bench_bridge():
    host = harness.Host(paint=lambda job: (30, 120, 220))
    try:
        pid = host.call("imk_project_create", name="Bench")["item"]["id"]
        sid = host.call("imk_motion_generate", project_id=pid, template="title_card",
                        params=dict(duration=SECONDS, size="%dx%d" % SIZE))["scene"]["id"]
        start = time.perf_counter()
        done = host.call("imk_motion_render", project_id=pid, scene_id=sid, fps=FPS)
        total = time.perf_counter() - start
        Path(done["path"]).unlink(missing_ok=True)
        return dict(path="imk_motion_render via frame bridge", frames=done["frames"], seconds=round(total, 2),
                    realtime_x=round(SECONDS / total, 2))
    finally:
        host.close()


if __name__ == "__main__":
    results = [bench_renderer()]
    if "--bridge" in sys.argv:
        results.append(bench_bridge())
    print(json.dumps(results, indent=1))
    if results[0]["seconds"] > BUDGET:
        print("FAIL: %s s is over the %s s budget" % (results[0]["seconds"], BUDGET))
        sys.exit(1)
    print("OK: %s s for %s s of 1080p30 on %s" % (results[0]["seconds"], SECONDS, results[0]["encoder"]))
