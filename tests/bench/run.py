"""One command that compares a released version with this checkout: export times, preview speed, sync and pictures.

    py -3 tests/bench/run.py                      all seven fixtures, 0.1.45 against this checkout (hours)
    py -3 tests/bench/run.py --quick              the same on 2 s fixtures at 480 lines, one round (a check of the benchmark itself)
    py -3 tests/bench/run.py --only title,glow --seconds 10 --rounds 3

Every round starts a fresh process with empty caches: its first export is the cold one, the second the
warm one. Old and new take turns, and the first round is thrown away. The report (report.md, report.json
and difference pictures) goes to --out, by default a folder in the PC's temp folder, never the repo.
"""
from __future__ import annotations

import argparse
import copy
import io
import json
import os
import platform
import random
import shutil
import statistics
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import fixtures  # noqa: E402
from pictures import difference, sheet  # noqa: E402  (loads Pillow before the app's own small PIL can take its name)

SLOWER = 1.10  # a median this much worse than before is marked
ENOUGH = 3     # with fewer rounds a difference is not called faster or slower
BUSY = 30      # percent of the processor other programs used before a round
SEEKS = 40
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


# ---- the timed side: runs in its own process, against one checkout ----

class Watch:
    """Largest memory of this process and everything it started, sampled five times a second."""

    def __enter__(self):
        self.peak, self.stop = 0, threading.Event()
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()
        return self

    def run(self):
        import psutil
        me = psutil.Process()
        while not self.stop.wait(.2):
            total = 0
            for process in [me, *me.children(recursive=True)]:
                try:
                    total += process.memory_info().rss
                except psutil.Error:
                    pass
            self.peak = max(self.peak, total)

    def __exit__(self, *_):
        self.stop.set()
        self.thread.join()


def timed_round(job):
    """One round of one case: link the recordings, export cold, export warm, keep the warm files."""
    tree, case = Path(job["tree"]), job["case"]
    sys.path.insert(0, str(tree / "tests/e2e"))
    import harness
    host = harness.Host()
    try:
        canvas = sys.modules.get("imk_e2e.backend.edit.export_canvas") or __import__("importlib").import_module("imk_e2e.backend.edit.export_canvas")
        browsers, start_browser = [], getattr(canvas, "_run", None)
        if start_browser:
            def counted(*args, **kw):
                browsers.append(1)
                return start_browser(*args, **kw)
            canvas._run = counted
        pid = host.call("imk_project_create", name="Benchmark")["item"]["id"]
        started = time.perf_counter()
        ids = {}
        for name in case["media"]:
            linked = host.call("imk_media_link", project_id=pid, path=job["files"][name])
            ids[name] = linked["item"]["id"]
            if linked.get("job"):
                ended = host.wait("imk_media_ingest_get", lambda r: r["item"]["status"] not in ("queued", "running"), seconds=3600, job_id=linked["job"]["id"])["item"]
                if ended["status"] != "completed":
                    raise RuntimeError("%s was not read in: %s" % (name, json.dumps({k: v for k, v in ended.items() if k in ("status", "stage", "code", "error", "failure")})))
        result = dict(ingest=time.perf_counter() - started)
        project = stored_project(host, pid)
        sequences = copy.deepcopy(case["sequences"])
        for seq in sequences:
            for clip in seq["clips"]:
                clip["mediaId"] = ids.get(clip["mediaId"])
        video = dict(project["video"], seqs=sequences, seqCur=sequences[0]["id"])
        video.update({k: v for k, v in sequences[0].items() if k not in ("id", "name")})
        host.call("imk_project_save", project_id=pid, fields=dict(project, video=video), expected_revision=project["revision"])
        targets = [seq["id"] for seq in sequences]
        for phase in ("cold", "warm"):
            before, browsers[:] = folder_size(host.tmp), []
            with Watch() as watch:
                started = time.perf_counter()
                files = exports(host, pid, targets, case)
                seconds = time.perf_counter() - started
            result[phase] = dict(seconds=seconds, peak_mb=round(watch.peak / 1e6), browser_starts=len(browsers) if start_browser else None,
                                 disk_mb=round((folder_size(host.tmp) - before) / 1e6, 1), encoder=files[0]["encoder"])
        if case.get("refuses"):
            refused = start_export(host, pid, targets[0], dict(case, kind=case["refuses"]))
            result["refused"] = refused_for_rate(refused)
            if refused.get("job_id"):
                host.tools["imk_render_cancel"](job_id=refused["job_id"])
        if case.get("cancels"):
            result["cancel_ok"] = cancel_one(host, pid, targets, case)
        keep = Path(job["keep"])
        keep.mkdir(parents=True, exist_ok=True)
        result["files"] = [str(shutil.copy(f["path"], keep / (f["sequence"] + Path(f["path"]).suffix))) for f in files]
        if job.get("previews"):
            result["previews"] = {name: previews(host, pid, ids[name], keep, name) for name in case["media"]}
        return result
    finally:
        host.close()


def refused_for_rate(out):
    """Refused because of the frame rates, not for another reason."""
    said = json.dumps(out, default=str).lower()
    return out.get("ok") is False and ("rate" in said or "fps" in said)


def stored_project(host, pid):
    """The whole project, as the panel gets it: agents get shorter media rows, and saving those back would lose what linking proved."""
    whole = getattr(host.tools["imk_project_get"], "__wrapped__", host.tools["imk_project_get"])
    return whole(project_id=pid)["item"]


def start_export(host, pid, sequence, case):
    return host.tools["imk_export_sequence"](project_id=pid, sequence_id=sequence, kind=case["kind"], expected_revision=host.revision(pid),
                                             wait_seconds=0, resolution=case["resolution"])


def exports(host, pid, sequences, case):
    """Queue every sequence, wait for all; [{sequence, path, encoder}]."""
    jobs = []
    for sequence in sequences:
        out = start_export(host, pid, sequence, case)
        if out.get("ok") is False:
            raise RuntimeError("Export refused: " + json.dumps(out, default=str)[:600])
        jobs.append((sequence, out["job_id"]))
    done = []
    for sequence, job in jobs:
        while True:
            out = host.tools["imk_export_sequence"](project_id=pid, sequence_id=sequence, job_id=job, wait_seconds=100)
            if out.get("status") not in ("queued", "running"):
                break
        if out.get("status") != "succeeded":
            raise RuntimeError("Export failed: " + json.dumps((out.get("item") or {}).get("renderer_failure") or out, default=str)[:900])
        asset = host.api.data.get("asset." + out["files"][0]["asset_ref"])
        done.append(dict(sequence=sequence, path=asset["local_output_path"], encoder=(asset.get("provenance") or {}).get("encoder")))
    return done


def cancel_one(host, pid, sequences, case):
    """Cancelling the second of three exports must leave the other two whole."""
    jobs = [start_export(host, pid, s, case)["job_id"] for s in sequences]
    host.tools["imk_render_cancel"](job_id=jobs[1])
    states = []
    for sequence, job in zip(sequences, jobs):
        out = dict(status="queued")
        while out.get("status") in ("queued", "running"):
            out = host.tools["imk_export_sequence"](project_id=pid, sequence_id=sequence, job_id=job, wait_seconds=100)
        states.append(out.get("status"))
    return states == ["succeeded", "cancelled", "succeeded"]


def previews(host, pid, media_id, keep, name):
    """The small preview copy the panel plays for a recording, or the original where there is none."""
    import base64
    row = next(m for m in stored_project(host, pid)["video"]["media"] if m["id"] == media_id)
    fields = {k: row.get(k) for k in ("kind", "w", "h", "duration")}
    if not row.get("proxy_asset_ref"):
        return dict(fields, path=None)
    item = host.call("imk_asset_get", asset_id=row["proxy_asset_ref"])["item"]
    path = keep / ("preview-" + Path(name).stem + (".webm" if "webm" in str(item.get("mime")) else ".mp4"))
    with path.open("wb") as out:
        for index in range(item["chunk_count"]):
            out.write(base64.b64decode(host.call("imk_asset_get", asset_id=row["proxy_asset_ref"], index=index)["b64"]))
    return dict(fields, path=str(path))


def folder_size(folder):
    total = 0
    for file in Path(folder).rglob("*"):
        try:
            total += file.stat().st_size if file.is_file() else 0
        except OSError:
            pass  # a temporary file that has just been removed
    return total


# ---- measuring finished files ----

def picture(ffmpeg, path, at, rate):
    """The decoded frame on screen at ``at`` seconds."""
    from PIL import Image
    frame = round(at * rate)
    start = max(0., (frame - rate) / rate)  # a second of run-up, so the exact frame number is counted, not guessed
    skip = frame - round(start * rate)
    raw = subprocess.run([ffmpeg, "-v", "error", "-ss", "%.6f" % max(0., start - .25 / rate), "-i", str(path), "-vf", "select='eq(n,%d)'" % skip,
                          "-frames:v", "1", "-fps_mode", "passthrough", "-f", "image2pipe", "-c:v", "png", "-"],
                         capture_output=True, check=True, creationflags=NO_WINDOW).stdout
    if not raw:
        raise ValueError("No picture at %.3f s in %s." % (at, Path(path).name))
    return Image.open(io.BytesIO(raw)).convert("RGB")


def probe(ffprobe, path):
    out = json.loads(subprocess.run([ffprobe, "-v", "error", "-count_packets", "-show_entries",
                                     "stream=codec_type,codec_name,r_frame_rate,nb_read_packets,channels,color_space,color_range:format=duration",
                                     "-of", "json", str(path)], capture_output=True, check=True, creationflags=NO_WINDOW).stdout)
    video = next(s for s in out["streams"] if s["codec_type"] == "video")
    top, bottom = video["r_frame_rate"].split("/")
    return dict(duration=float(out["format"]["duration"]), frames=int(video["nb_read_packets"]), fps=int(top) / int(bottom), codec=video["codec_name"],
                sound=next((s["codec_name"] for s in out["streams"] if s["codec_type"] == "audio"), None),
                color=[video.get("color_space"), video.get("color_range")])


def starts(on, gap):
    """Index of every rise that follows at least ``gap`` quiet samples."""
    import numpy as np
    hits = np.flatnonzero(on)
    return [] if not len(hits) else [int(i) for i in hits[np.concatenate(([True], np.diff(hits) > gap))]]


def drift(ffmpeg, path, fps):
    """Milliseconds the click comes after its flash, for every pair in the file."""
    import numpy as np
    light = np.frombuffer(subprocess.run([ffmpeg, "-v", "error", "-i", str(path), "-vf", "crop=iw/14:ih/8:4:4,scale=1:1:flags=area,format=gray", "-f", "rawvideo", "-"],
                                         capture_output=True, check=True, creationflags=NO_WINDOW).stdout, dtype=np.uint8)
    sound = np.abs(np.frombuffer(subprocess.run([ffmpeg, "-v", "error", "-i", str(path), "-ac", "1", "-ar", "48000", "-f", "s16le", "-"],
                                                capture_output=True, check=True, creationflags=NO_WINDOW).stdout, dtype=np.int16).astype(np.int32))
    if not len(sound) or sound.max() < 500:
        return []
    flashes = [i / fps for i in starts(light > 128, fps / 2)]
    clicks = [i / 48000 for i in starts(sound > sound.max() * .5, 24000)]
    pairs = []
    for flash in flashes:
        near = min(clicks, key=lambda c: abs(c - flash), default=None)
        if near is not None and abs(near - flash) < .4:
            pairs.append(round((near - flash) * 1000, 1))
    return pairs


# ---- the preview, in a hidden Edge ----

def preview(tree, case, files, seconds, rounds):
    """Seek times to fixed places and dropped pictures while playing."""
    from panel import Panel
    media = [dict(id=name.split(".")[0], name=name, hue=48, **{k: v for k, v in row.items() if k != "path"}) for name, row in files.items()]
    paths = {name.split(".")[0]: row["path"] for name, row in files.items()}
    sequence = copy.deepcopy(case["sequences"][0])
    for clip in sequence["clips"]:
        clip["mediaId"] = clip["mediaId"] and clip["mediaId"].split(".")[0]
    with Panel(tree, paths) as panel:
        panel.show(sequence, media)
        spots = random.Random(7)
        places = [round(spots.uniform(0, seconds - .1), 3) for _ in range(SEEKS)]
        panel.seek(0)
        first = [panel.seek(t) for t in places]
        again, late = [], []
        for _ in range(rounds):
            for t in places:
                again.append(panel.seek(t))
                late.append(panel.late(t))
        play = panel.play(min(seconds - .3, 10))
        gaps = play["gaps"]
        return dict(seek_cold=spread(first), seek_warm=spread(again), stale=sum(x > 1 / 24 for x in late), seeks=len(late),
                    drawn_per_second=round(1000 * len(gaps) / sum(gaps), 1) if gaps else 0, long_gaps=sum(g > 34 for g in gaps),
                    dropped=play["dropped"], decoded=play["decoded"], graphics=panel.graphics(), errors=panel.errors)


# ---- the report ----

def spread(values):
    values = sorted(values)
    if not values:
        return None
    at = (len(values) - 1) * .95
    low = int(at)
    high = min(low + 1, len(values) - 1)
    return dict(median=round(statistics.median(values), 3), p95=round(values[low] + (values[high] - values[low]) * (at - low), 3), runs=len(values))


def change(old, new):
    """(factor new/old, "slower" | "faster" | "")."""
    if not old or not new or not old["median"]:
        return None, ""
    factor = new["median"] / old["median"]
    if min(old["runs"], new["runs"]) < ENOUGH:
        return round(factor, 3), ""
    return round(factor, 3), "slower" if factor > SLOWER else "faster" if factor < 1 / SLOWER else ""


def command(*argv):
    try:
        return subprocess.run(argv, capture_output=True, text=True, timeout=20, creationflags=NO_WINDOW).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def this_pc(ffmpeg):
    import hashlib
    import psutil
    cpu = platform.processor()
    if sys.platform == "win32":
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
            cpu = winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
    battery = psutil.sensors_battery()
    version = command(ffmpeg, "-version").splitlines()
    return dict(os=platform.platform(), cpu=cpu, cores="%s cores, %s threads" % (psutil.cpu_count(False), psutil.cpu_count()),
                memory_gb=round(psutil.virtual_memory().total / 2 ** 30, 1),
                graphics=command("nvidia-smi", "--query-gpu=name,driver_version", "--format=csv,noheader") or "unknown",
                power=(command("powercfg", "/getactivescheme").partition("(")[2].rstrip(")") or "unknown")
                + ("" if battery is None else ", plugged in" if battery.power_plugged else ", on battery"),
                ffmpeg=version[0].split(" Copyright")[0] if version else "unknown", ffmpeg_options=next((v for v in version if v.startswith("configuration")), ""),
                fonts=hashlib.sha256((ROOT / "backend/render/fonts-v1.json").read_bytes()).hexdigest()[:16], python=platform.python_version())


def checkout(name, folder):
    """The files of a released version (its version number or any commit), unpacked beside the report."""
    def git(*args, **kw):
        return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, creationflags=NO_WINDOW, **kw)
    found = git("rev-parse", "--verify", "--quiet", name + "^{commit}", text=True).stdout.strip()
    if not found:
        rows = [line.split(" ", 1) for line in git("log", "--format=%H %s", text=True, encoding="utf-8").stdout.splitlines()]
        found = next((sha for sha, subject in rows if subject.strip() == name), "")
    if not found:
        raise SystemExit("There is no version or commit named %s." % name)
    target = Path(folder) / found[:12]
    if not (target / "plugin.json").is_file():
        packed = git("archive", "--format=tar", found, check=True).stdout
        with tarfile.open(fileobj=io.BytesIO(packed)) as tar:
            tar.extractall(target, filter="data")
    return target, found


def round_of(tree, case, files, keep, wants_previews):
    """Run timed_round in a fresh process; its result or {error}."""
    with tempfile.TemporaryDirectory(prefix="imk-bench-", ignore_cleanup_errors=True) as tmp:
        job = Path(tmp) / "job.json"
        job.write_text(json.dumps(dict(tree=str(tree), case=case, files={n: str(files[n]) for n in case["media"]}, keep=str(keep), previews=wants_previews)), encoding="utf-8")
        ran = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--round", str(job)], capture_output=True, text=True, encoding="utf-8",
                             errors="replace", creationflags=NO_WINDOW, env=dict(os.environ, TEMP=tmp, TMP=tmp, PYTHONIOENCODING="utf-8"))
        answer = job.with_name("result.json")
        if answer.is_file():
            return json.loads(answer.read_text(encoding="utf-8"))
        return dict(error="The round ended early (exit %s). %s" % (ran.returncode, ran.stderr[-400:]))


def measure(case, trees, files, tools, out, rounds, warmup, seconds):
    """Every round of one case for both versions, then sync, pictures and preview."""
    import psutil
    ffmpeg, ffprobe = tools
    busy = []
    runs, row = {k: [] for k in trees}, dict(id=case["id"], fixture=case["fixture"], label=case["label"], versions={})
    for number in range(rounds + warmup):
        order = list(trees) if number % 2 == 0 else list(trees)[::-1]
        for version in order:
            busy.append(psutil.cpu_percent(1))
            done = round_of(trees[version], case, files, out / "exports" / version / case["id"], bool(case.get("preview")) and number == 0)
            print("  %s round %d: %s" % (version, number + 1, done.get("error") or "cold %.1f s, warm %.1f s" % (done["cold"]["seconds"], done["warm"]["seconds"])), flush=True)
            if number == 0:
                row["versions"][version] = dict(first=done)
            if done.get("error"):
                row["versions"][version]["error"] = done["error"]
            elif number >= warmup:
                runs[version].append(done)
    for version, results in runs.items():
        entry = row["versions"][version]
        first = entry.pop("first")
        if entry.get("error") or not results:
            continue
        last = results[-1]
        info = [probe(ffprobe, f) for f in last["files"]]
        entry.update(cold=spread([r["cold"]["seconds"] for r in results]), warm=spread([r["warm"]["seconds"] for r in results]),
                     ingest=spread([r["ingest"] for r in results]), peak_mb=max(r["warm"]["peak_mb"] for r in results), disk_mb=last["warm"]["disk_mb"],
                     browser_starts=last["warm"]["browser_starts"], encoder=last["warm"]["encoder"], output=info,
                     export_fps=round(sum(i["frames"] for i in info) / statistics.median(r["warm"]["seconds"] for r in results), 1))
        for name in ("refused", "cancel_ok"):
            if name in last:
                entry[name] = all(r[name] for r in results)
        if case["sync"]:
            entry["drift_ms"] = drift(ffmpeg, last["files"][0], info[0]["fps"])
        if case.get("preview") and first.get("previews"):
            shown = {n: dict(v, path=v["path"] or str(files[n])) for n, v in first["previews"].items()}
            try:
                entry["preview"] = preview(trees[version], case, shown, seconds, rounds)
            except Exception as error:
                entry["preview"] = dict(error=str(error)[:300])
        entry["files"] = last["files"]
    row["busy_percent"] = round(statistics.median(busy))
    old, new = (row["versions"][v] for v in trees)
    row["cold"], row["warm"] = change(old.get("cold"), new.get("cold")), change(old.get("warm"), new.get("warm"))
    seek = [(v.get("preview") or {}).get("seek_warm") for v in (old, new)]
    if all(seek):
        row["seek"] = change(*seek)
    if not old.get("error") and not new.get("error"):
        row["pictures"] = []
        for a, b, info in zip(old["files"], new["files"], new["output"]):
            for at in case["frames"]:
                at = min(at, (info["frames"] - 1) / info["fps"])
                pair = [picture(ffmpeg, f, at, info["fps"]) for f in (a, b)]
                name = "%s-%s-%.3fs.png" % (case["id"], Path(b).stem, at)
                sheet(*pair, out / "pictures" / name)
                row["pictures"].append(dict(at=at, file="pictures/" + name, **difference(*pair)))
    for entry in (old, new):
        entry.pop("files", None)
    return row


def text_report(report):
    old, new = report["versions"]
    lines = ["# %s against %s" % (new, old), "", " | ".join("**%s** %s" % (k, v) for k, v in report["pc"].items() if k != "ffmpeg_options"), "",
             "%d rounds after %d to warm up, %g s fixtures, %g min recording. Times are medians in seconds, p95 in brackets." %
             (report["rounds"], report["warmup"], report["seconds"], report["long_seconds"] / 60), "",
             "| Fixture | Case | Cold %s | Cold %s | Warm %s | Warm %s | Warm change | Browser starts | Largest picture difference |" % (old, new, old, new),
             "|---|---|---|---|---|---|---|---|---|"]

    def cell(value):
        return "%.2f (%.2f)" % (value["median"], value["p95"]) if value else "failed"
    for row in report["cases"]:
        a, b = (row["versions"][v] for v in (old, new))
        factor, word = row["warm"]
        worst = max((p["mean"] for p in row.get("pictures", [])), default=None)
        lines.append("| %s | %s | %s | %s | %s | %s | %s | %s to %s | %s |" % (
            row["fixture"], row["label"], cell(a.get("cold")), cell(b.get("cold")), cell(a.get("warm")), cell(b.get("warm")),
            "" if factor is None else "%+.0f %% %s" % ((factor - 1) * 100, word), a.get("browser_starts"), b.get("browser_starts"),
            "" if worst is None else "%.2f %%" % worst))
    lines += ["", "## Preview", "", "| Case | Version | Seek median | Seek p95 | Drawn per second | Dropped | Stale after a seek |", "|---|---|---|---|---|---|---|"]
    for row in report["cases"]:
        for version, entry in row["versions"].items():
            p = entry.get("preview")
            if p and not p.get("error"):
                lines.append("| %s | %s | %.0f ms | %.0f ms | %s | %s of %s | %s of %s |" % (row["label"], version, p["seek_warm"]["median"], p["seek_warm"]["p95"],
                                                                                         p["drawn_per_second"], p["dropped"], p["decoded"], p["stale"], p["seeks"]))
            elif p:
                lines.append("| %s | %s | failed: %s | | | | |" % (row["label"], version, p["error"]))
    lines += ["", "## Sync", ""]
    for row in report["cases"]:
        for version, entry in row["versions"].items():
            if entry.get("drift_ms") is not None:
                marks = entry["drift_ms"]
                lines.append("- %s, %s: %s" % (row["label"], version, "no flash and click pair found" if not marks else
                                               "%d pairs, sound %+.1f to %+.1f ms after the picture" % (len(marks), min(marks), max(marks))))
    lines += ["", "## To look at", ""] + (["- " + w for w in report["warnings"]] or ["Nothing."])
    lines += ["", "Not measured here: a timed stop and crash recovery of a recording (tests/capture), and graphics memory. "
              "Cold means empty plugin caches; Windows may still hold the recordings in memory."]
    return "\n".join(lines) + "\n"


def warnings(cases):
    out = []
    for row in cases:
        name = row["label"]
        if row["busy_percent"] > BUSY:
            out.append("%s: other programs used %d %% of the processor, so these times are not reliable. Close them and run again." % (name, row["busy_percent"]))
        for phase in ("cold", "warm", "seek"):
            factor, word = row.get(phase) or (None, "")
            if word == "slower" and row["busy_percent"] <= BUSY:
                out.append("%s: %s is %.0f %% slower." % (name, phase, (factor - 1) * 100))
        for version, entry in row["versions"].items():
            if entry.get("error"):
                out.append("%s, %s: %s" % (name, version, entry["error"]))
            for at in entry.get("drift_ms") or []:
                if abs(at) > 1000 / entry["output"][0]["fps"] + 1:
                    out.append("%s, %s: picture and sound are %.1f ms apart, more than one frame." % (name, version, at))
                    break
            if entry.get("drift_ms") == []:
                out.append("%s, %s: no flash and click pair found." % (name, version))
            if entry.get("refused") is False:
                out.append("%s, %s: Epic's trailer file was not refused for its mixed frame rates." % (name, version))
            if entry.get("cancel_ok") is False:
                out.append("%s, %s: cancelling one export touched the others." % (name, version))
            if (entry.get("preview") or {}).get("error"):
                out.append("%s, %s: the preview could not be measured." % (name, version))
    return out


def outside_repo(folder):
    folder = Path(folder).resolve()
    if folder.is_relative_to(ROOT):
        raise SystemExit("Choose a folder outside the repo for the report.")
    return folder


def main(argv=None):
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("--baseline", default="0.1.45", help="version number or commit to compare with")
    ask.add_argument("--only", default="", help="parts of case names, comma separated")
    ask.add_argument("--seconds", type=float, default=30)
    ask.add_argument("--long-minutes", type=float, default=60)
    ask.add_argument("--rounds", type=int, default=5)
    ask.add_argument("--warmup", type=int, default=1)
    ask.add_argument("--quick", action="store_true")
    ask.add_argument("--out", default="")
    ask.add_argument("--round", help=argparse.SUPPRESS)
    args = ask.parse_args(argv)
    if args.round:
        path = Path(args.round)
        try:
            result = timed_round(json.loads(path.read_text(encoding="utf-8")))
        except Exception as error:
            traceback.print_exc()
            result = dict(error=("%s: %s" % (type(error).__name__, error))[:900])
        path.with_name("result.json").write_text(json.dumps(result), encoding="utf-8")
        return 0
    seconds, long_seconds, rounds, warmup = args.seconds, args.long_minutes * 60, max(1, args.rounds), max(0, args.warmup)
    if args.quick:
        seconds, long_seconds, rounds, warmup = 2., 20., 1, 0
    wanted = [w.strip() for w in args.only.split(",") if w.strip()]
    cases = [c for c in fixtures.cases(seconds, long_seconds) if not wanted or any(w in c["id"] for w in wanted)]
    if args.quick:
        cases = [dict(c, resolution=480) for c in cases]
    if not cases:
        raise SystemExit("No case has that name. Cases: " + ", ".join(c["id"] for c in fixtures.cases()))
    home = Path(tempfile.gettempdir()) / "imk-bench"
    out = outside_repo(args.out or home / time.strftime("%Y%m%d-%H%M%S"))
    out.mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(ROOT / "tests/e2e"))
    from harness import FFMPEG, FFPROBE
    baseline, commit = checkout(args.baseline, home / "versions")
    now = command("git", "-C", str(ROOT), "rev-parse", "HEAD")
    changed = bool(command("git", "-C", str(ROOT), "status", "--porcelain", "--untracked-files=no"))
    trees = {args.baseline: baseline, "now": ROOT}
    print("Making the recordings", flush=True)
    files, hashes = fixtures.make(FFMPEG, home / "recordings", seconds, long_seconds, {m for c in cases for m in c["media"]})
    report = dict(versions=list(trees), commits=[commit, now + (" with local changes" if changed else "")], pc=this_pc(FFMPEG), seconds=seconds, long_seconds=long_seconds,
                  rounds=rounds, warmup=warmup, recordings=hashes, cases=[])
    for index, case in enumerate(cases):
        print("%d/%d %s, %s" % (index + 1, len(cases), case["fixture"], case["label"]), flush=True)
        report["cases"].append(measure(case, trees, files, (FFMPEG, FFPROBE), out, rounds, warmup, seconds))
        # Written after every case: a stopped run keeps what it measured.
        report["warnings"] = warnings(report["cases"])
        (out / "report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
        (out / "report.md").write_text(text_report(report), encoding="utf-8")
    for warning in report["warnings"]:
        print("WARNING " + warning)
    print("Report: " + str(out / "report.md"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
