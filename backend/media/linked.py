"""Local originals linked in place; all expensive work runs off the panel call.

On a team copy the PC that linked a file also puts its bytes in the team's copy: the
original as ``original/<asset>/<n>-<sha>.bin`` chunks listed in the asset's ``team_chunks``,
and its 720p proxy's chunks under their own paths. Teammates' PCs rebuild both in their
local folder (``team-originals``, ``proxies``) and use them like the linker's own, checked
against the asset's sha256. The path itself never leaves the PC: ``link.*`` and ``proxy.*``
are sensitive. A file linked before (in Local, or with an older version) is shared the
same way when the plugin starts on a team copy (``share_existing``)."""
from __future__ import annotations
import copy
import hashlib
import mimetypes
import os
from pathlib import Path
import stat
import subprocess
import threading
import time
import uuid
from ..render.runtime import _helper, _NO_WINDOW, _probe, _names, runtime_status
from .probe import inspect_source
from .previews import waveform_filter
from ..contracts import lossless_source_stat
from . import undo_log
from .quick_copies import QuickCopies

CHUNK = 8 * 1024 * 1024
_SLOTS = threading.BoundedSemaphore(2)
_LOCAL_DIR = [None]  # api.local_dir (build sets it): where teammates' originals are rebuilt
_ASSEMBLING = set()
_ASSEMBLE_LOCK = threading.Lock()
PENDING = "Original is still on its way from your teammate."
HEARTBEAT_S = 5
ORPHAN_MS = 45 * 1000

def _part_for(target):
    """A writer's own temp file: two writers of one target never share (or delete) the same .part."""
    return target.with_name(target.name + "." + uuid.uuid4().hex[:8] + ".part")


def _replace(part, target, tries=8):
    """os.replace that waits out Windows sharing locks (a reader or another writer still has target open)."""
    for attempt in range(tries):
        try:
            return os.replace(part, target)
        except PermissionError:
            if attempt == tries - 1:
                raise
            time.sleep(.05 * (attempt + 1))


def proxy_encoders(encoders, alpha=False):
    """Fastest available 720p preview encoders first; each is tried until one succeeds.

    A source with transparency (ProRes 4444, QuickTime Animation, VP9 WebM with alpha) gets a
    VP9 yuva420p WebM proxy first: the panel previews the proxy, and an H.264 proxy turned
    every transparent layer into a black box over the lanes beneath it.

    Every row says how often to make a key frame: a jump of the playhead decodes everything
    since the last one, and h264_nvenc on its own makes one for the whole film."""
    keys=["-g","15"]
    rows=[]
    if alpha and "libvpx-vp9" in encoders:
        rows.append(("libvpx-vp9-alpha","webm",["-c:v","libvpx-vp9","-deadline","realtime","-cpu-used","8",
            "-crf","36","-b:v","0","-pix_fmt","yuva420p","-auto-alt-ref","0"]))
    if "h264_nvenc" in encoders:
        rows.append(("h264_nvenc","mp4",["-c:v","h264_nvenc","-preset","p1","-tune","ll","-rc","vbr","-cq","30","-b:v","0","-pix_fmt","yuv420p"]))
    if "h264_qsv" in encoders:
        rows.append(("h264_qsv","mp4",["-c:v","h264_qsv","-preset","veryfast","-global_quality","28","-pix_fmt","nv12"]))
    if "h264_amf" in encoders:
        rows.append(("h264_amf","mp4",["-c:v","h264_amf","-quality","speed","-rc","vbr_latency","-b:v","3M","-pix_fmt","yuv420p"]))
    if "h264_mf" in encoders:
        rows.append(("h264_mf","mp4",["-c:v","h264_mf","-hw_encoding","1","-b:v","3M","-pix_fmt","nv12"]))
        rows.append(("h264_mf_software","mp4",["-c:v","h264_mf","-hw_encoding","0","-b:v","3M","-pix_fmt","nv12"]))
    if "libx264" in encoders:
        rows.append(("libx264","mp4",["-c:v","libx264","-preset","ultrafast","-crf","28","-pix_fmt","yuv420p"]))
    if "libopenh264" in encoders:
        rows.append(("libopenh264","mp4",["-c:v","libopenh264","-b:v","3M","-pix_fmt","yuv420p"]))
    if "libvpx-vp9" in encoders:
        rows.append(("libvpx-vp9","webm",["-c:v","libvpx-vp9","-deadline","realtime","-cpu-used","8",
            "-crf","36","-b:v","0","-pix_fmt","yuv420p"]))
    return [(label,extension,args+keys) for label,extension,args in rows]
_EXT = {".mp4":"video/mp4", ".mov":"video/quicktime", ".webm":"video/webm",
        ".avi":"video/x-msvideo", ".wav":"audio/wav", ".mp3":"audio/mpeg",
        ".flac":"audio/flac", ".ogg":"audio/ogg", ".m4a":"audio/mp4",
        ".png":"image/png", ".jpg":"image/jpeg", ".jpeg":"image/jpeg", ".webp":"image/webp"}

def frame_sample_count(duration):
    """8 samples up to 30 minutes, then one per 4 minutes, at most 48 (a 3.7 h capture gets 48)."""
    try:
        seconds=float(duration)
    except (TypeError, ValueError):
        return 8
    if seconds<=1800:
        return 8
    return max(8,min(48,int(seconds//240)))

def thumbnail_command(executable, path, duration, index, image=False, count=8):
    # Seeking even to zero can discard a JPEG's only frame.
    seek = [] if image else ["-ss", str(duration*index/count)]
    return [str(executable), "-nostdin", "-hide_banner", "-v", "error", "-xerror",
            *seek, "-protocol_whitelist", "file,pipe", "-i", str(path),
            "-map", "0:v:0", "-frames:v", "1", "-vf",
            "scale=320:180:force_original_aspect_ratio=decrease",
            "-an", "-c:v", "png", "-f", "image2pipe", "pipe:1"]

def _identity(path):
    st = path.stat()
    if not stat.S_ISREG(st.st_mode) or st.st_size <= 0:
        raise ValueError("Choose a nonempty regular media file.")
    return dict(size=st.st_size, mtime_ns=st.st_mtime_ns, device=st.st_dev, inode=st.st_ino)

class OriginalMoved(ValueError):
    """The linked file is not where it was, or is not the same file any more."""


def resolve_linked_source(data, asset, wait=False):
    """The original behind a frozen linked asset, stat-checked: the private linked file on
    the PC that linked it, else this PC's copy of the team's chunks (``wait``: rebuild it
    now; else start rebuilding it and say it is on its way)."""
    if asset.get("storage") != "linked":
        raise ValueError("Expected an original linked asset.")
    record = data.get("link."+asset["linked_source_id"], sensitive=True)
    if record and lossless_source_stat(record.get("source_stat")) == lossless_source_stat(asset.get("source_stat")):
        path = Path(record["path"])
        try:
            if lossless_source_stat(_identity(path)) == lossless_source_stat(asset["source_stat"]):
                return path
        except (OSError, ValueError):
            pass
        if not asset.get("team_chunks"):
            raise OriginalMoved("Original linked file changed or moved.")
    elif not asset.get("team_chunks"):
        raise ValueError("Original link identity is unavailable.")
    return team_copy(data, asset, wait=wait)


def team_copy(data, asset, wait=False):
    """This PC's copy of an original another PC linked, rebuilt from the team's chunks and
    checked against the asset's sha256 once (a marker file remembers it)."""
    local_dir = _LOCAL_DIR[0]
    if not callable(local_dir):
        raise ValueError("Teammates' originals need this app's local media folder.")
    rows = sorted(asset.get("team_chunks") or [], key=lambda r: r.get("index", 0))
    if not rows or not asset.get("sha256"):
        raise ValueError("Original is not shared with the team yet.")
    folder = Path(local_dir("team-originals")).resolve(strict=True)
    suffix = Path(str(asset.get("name") or "")).suffix.lower()
    target = folder / (str(asset["id"]) + (suffix if suffix in _EXT else ".bin"))
    marker = target.with_name(target.name + ".sha256")
    try:
        if target.stat().st_size == asset.get("size") and marker.read_text().strip() == asset["sha256"]:
            return target
    except OSError:
        pass
    if not wait:
        _assemble_soon(data, asset, rows, target, marker)
        raise ValueError(PENDING)
    _assemble(data, asset, rows, target, marker)
    return target


def _assemble(data, asset, rows, target, marker):
    part = _part_for(target)
    whole = hashlib.sha256()
    total = 0
    try:
        with part.open("wb") as out:
            for index, row in enumerate(rows):
                raw = data.get_file(row["path"])
                if (row.get("index") != index or not isinstance(raw, bytes) or len(raw) != row.get("size")
                        or hashlib.sha256(raw).hexdigest() != row.get("sha256")):
                    raise ValueError(PENDING)
                out.write(raw)
                whole.update(raw)
                total += len(raw)
        if total != asset.get("size") or whole.hexdigest() != asset["sha256"]:
            raise ValueError("The team's copy of the original failed its check.")
        _replace(part, target)
        marker.write_text(asset["sha256"])
    finally:
        if part.exists():
            part.unlink()


def _assemble_soon(data, asset, rows, target, marker):
    """Rebuild a teammate's original in the background, one at a time per file."""
    with _ASSEMBLE_LOCK:
        if asset["id"] in _ASSEMBLING:
            return
        _ASSEMBLING.add(asset["id"])
    def work():
        try:
            _assemble(data, asset, rows, target, marker)
        except Exception:
            pass  # the next read tries again
        finally:
            with _ASSEMBLE_LOCK:
                _ASSEMBLING.discard(asset["id"])
    threading.Thread(target=work, daemon=True).start()


def verified_relink_row(data, row, asset):
    """Repair only frozen stat from an independently verified private original."""
    if (row.get("source_kind") != "linked" or asset.get("storage") != "linked"
            or row.get("asset_ref") != asset.get("id")
            or row.get("linked_source_id") != asset.get("linked_source_id")
            or asset.get("linked_source_id") != asset.get("id")
            or asset.get("status") != "ready" or asset.get("decode_verified") is not True
            or asset.get("verification") != "bytes_sha256_linked_stat"
            or row.get("sha256") != asset.get("sha256")
            or row.get("metadata_sha256") != asset.get("sha256")
            or row.get("metadata_verified") is not True):
        raise ValueError("Verified original asset/link/hash identity is required for relink.")
    path = resolve_linked_source(data, asset)
    private = data.get("link."+asset["linked_source_id"], sensitive=True)
    if not private.get("chunks") or private.get("sha256") != asset.get("sha256"):
        raise ValueError("Verified private original manifest is required for relink.")
    whole = hashlib.sha256()
    total = 0
    with path.open("rb") as original:
        for index, chunk in enumerate(private["chunks"]):
            raw = original.read(CHUNK)
            if (chunk.get("index") != index or chunk.get("size") != len(raw)
                    or chunk.get("sha256") != hashlib.sha256(raw).hexdigest()):
                raise ValueError("Original chunk changed; relink refused.")
            total += len(raw)
            whole.update(raw)
        if original.read(1):
            raise ValueError("Original grew; relink refused.")
    resolve_linked_source(data, asset)
    if total != asset.get("size") or whole.hexdigest() != asset.get("sha256"):
        raise ValueError("Original hash changed; relink refused.")
    repaired = copy.deepcopy(row)
    repaired["source_stat"] = lossless_source_stat(asset["source_stat"])
    return repaired

def original_media_url(api, asset):
    """Fresh host URL for the stat-checked original (a teammate's: this PC's copy of it, once
    it is here); never return its private path."""
    factory = getattr(api, "media_url", None)
    if not callable(factory):
        return dict(ok=False, code="media_url_unavailable", url="")
    try:
        path = resolve_linked_source(api.data, asset)
    except ValueError:
        return dict(ok=False, code="original_pending", url="")
    try:
        url = factory(str(path)) or ""
    except Exception:
        return dict(ok=False, code="media_url_failed", url="")
    return dict(ok=True, url=url, source="original", asset_ref=asset["id"],
                playable=bool(url))

class _LinkedInput:
    def __init__(self, data, path, identity):
        self.data, self.path, self.identity = data, path, identity
    def scope(self):
        return self.data.scope()
    def get_file(self, key):
        if lossless_source_stat(_identity(self.path)) != lossless_source_stat(self.identity):
            raise ValueError("Original linked file changed.")
        _, index = key.rsplit("/",1)
        with self.path.open("rb") as source:
            source.seek(int(index)*CHUNK)
            return source.read(CHUNK)

def linked_input(data, asset):
    """Integrity-pipe adapter for an original (the linked file, else this PC's copy of the
    team's); never substitutes its preview proxy."""
    path = resolve_linked_source(data, asset, wait=True)
    record = data.get("link."+asset["linked_source_id"], sensitive=True) or {}
    if record.get("path") and Path(record["path"]) == path:
        if not record.get("chunks") or record.get("sha256") != asset.get("sha256"):
            raise ValueError("Original background hash is not ready.")
        manifest = dict(asset, chunks=copy.deepcopy(record["chunks"]))
        return _LinkedInput(data,path,asset["source_stat"]), manifest
    rows = [dict(index=r["index"], path="linked/"+str(r["index"]), size=r["size"], sha256=r["sha256"])
            for r in sorted(asset["team_chunks"], key=lambda r: r["index"])]
    return _LinkedInput(data,path,_identity(path)), dict(asset, chunks=rows)

def _throttled(check, interval=.25):
    """Scope/cancel checks hydrate project documents; run them at most every interval."""
    last=[0.]
    def run():
        now=time.monotonic()
        if now-last[0]>=interval:
            last[0]=now
            check()
    return run

def _process(argv, check, on_bytes=None, on_line=None, progress=None, timeout=86400):
    """Bounded pipe drain, cancellation, and native FFmpeg progress; no shell/temp files."""
    check()
    check=_throttled(check)
    proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, shell=False, creationflags=_NO_WINDOW, bufsize=0)
    faults = []
    def drain_output():
        try:
            if on_line:
                count=0
                while True:
                    line=proc.stdout.readline(16385)
                    if not line: break
                    count+=len(line)
                    if len(line)>16384 or count>64*1024*1024: raise ValueError("Probe output exceeded limits.")
                    check();on_line(line.decode("utf-8","replace").strip())
            else:
                while True:
                    block=proc.stdout.read(65536)
                    if not block: break
                    check()
                    if on_bytes: on_bytes(block)
        except Exception as exc:
            faults.append(exc)
            proc.kill()
    def drain_error():
        try:
            while True:
                line=proc.stderr.readline(4097)
                if not line: break
                if len(line)>4096: raise ValueError("Native diagnostic line exceeded limits.")
                check()
                if progress and line.startswith(b"out_time_us="):
                    try: progress(int(line.split(b"=",1)[1])/1000000)
                    except ValueError: pass
        except Exception as exc:
            faults.append(exc)
            proc.kill()
    workers=[threading.Thread(target=drain_output,daemon=True),threading.Thread(target=drain_error,daemon=True)]
    for worker in workers: worker.start()
    deadline=time.monotonic()+timeout
    try:
        while proc.poll() is None:
            check()
            if faults: raise faults[0]
            if time.monotonic()>deadline: raise TimeoutError("Background media deadline exceeded.")
            threading.Event().wait(.1)
        for worker in workers: worker.join(3)
        if faults: raise faults[0]
        if proc.returncode or any(w.is_alive() for w in workers): raise ValueError("Managed media process failed.")
        check()
    finally:
        if proc.poll() is None: proc.kill()
        proc.wait(3)
        for worker in workers: worker.join(3)
        for stream in (proc.stdout, proc.stderr): stream.close()

def build(api, core):
    data=api.data
    active=set()
    lock=threading.RLock()
    _LOCAL_DIR[0]=getattr(api,"local_dir",None) or _LOCAL_DIR[0]  # the self-test's stand-in has none: keep the real one
    def on_team():
        return data.scope().get("kind")=="shared"
    def token():
        s=data.scope()
        return s.get("kind"),(s.get("spaceId") or s.get("teamId"))
    def record_asset(item, command):
        before=data.get("asset."+item["id"])
        data.put("asset."+item["id"],item)
        undo=undo_log.put(data,item["id"],before)
        api.changeset.record(command=command,kind="asset",ident=item["id"],facet="manifest",before=before,
            inverse=[dict(command="imk_asset_undo",params=dict(undo_id=undo))],
            slot=api.plugin_id+"://asset/"+item["id"]+"/manifest")
    def run(jid,aid,pid,mid,scope):
        job={}
        source={}
        beat=[0.]
        def check():
            if token()!=scope or not api.is_enabled() or data.scope().get("readOnly"):
                raise ValueError("Media scope is unavailable.")
            current=data.get("ingest."+jid)
            if not current or current.get("status")=="cancelled": raise ValueError("Background ingest cancelled.")
            if current.get("worker") and job.get("worker") and current.get("worker")!=job.get("worker"):
                raise ValueError("Another worker resumed this ingest.")
            if not source or not job: raise ValueError("Background source is unavailable.")
            if not core.get_project(pid): raise ValueError("Project was removed.")
            resolve_linked_source(data,source)
            # Heartbeat: a worker that stops updating for a while is treated as gone.
            now=time.monotonic()
            if now-beat[0]>=HEARTBEAT_S:
                beat[0]=now
                job["updated"]=int(time.time()*1000)
                data.put("ingest."+jid,dict(job))
        def update(stage,value,status="running"):
            check()
            beat[0]=time.monotonic()
            job.update(stage=stage,progress=max(0,min(1,value)),status=status,updated=int(time.time()*1000))
            data.put("ingest."+jid,dict(job))
        def attach(fields):
            for _ in range(3):
                check()
                doc=core.get_project(pid)
                def change(d):
                    row=next((m for m in d.get("video",{}).get("media",[]) if m.get("id")==mid and m.get("asset_ref")==aid),None)
                    if row is None: return dict(ok=False,code="source_removed")
                    row.update(fields)
                    return d
                result=core.mutate(pid,doc["revision"],"imk_media_ingest",change)
                if result.get("ok"): return
                if result.get("code")!="revision_conflict": break
            raise ValueError("Project changed while attaching background results.")
        def derivative(argv,name,mime,duration,stage,local_path=None):
            ident=uuid.uuid4().hex; rows=[]; pending=bytearray(); total=0; whole=hashlib.sha256()
            team=on_team()
            def flush(raw):
                index=len(rows); digest=hashlib.sha256(raw).hexdigest()
                path="media/"+ident+"/"+str(index)+"-"+digest+".bin"
                check()
                with lock:
                    if local_path is not None:
                        # The proxy already lives on disk: store its byte range, not a second copy
                        # (on a team copy teammates need the bytes, so they go to the team too).
                        rows.append(dict(index=index,path=path,size=len(raw),sha256=digest,
                            local_path=str(local_path),offset=index*CHUNK))
                        if team: data.put_file(path,raw)
                    else:
                        data.put_file(path,raw)
                        rows.append(dict(index=index,path=path,size=len(raw),sha256=digest))
                    record_asset(dict(id=ident,project_id=pid,name=name,mime=mime,size=sum(x["size"] for x in rows),
                        sha256=None,chunk_bytes=CHUNK,chunk_count=len(rows),chunks=list(rows),status="processing",
                        purpose="media",created=int(time.time()*1000)),"imk_media_ingest")
            def output(block):
                nonlocal total
                total+=len(block)
                if local_output is not None: local_output.write(block)
                whole.update(block);pending.extend(block)
                if len(pending)>=CHUNK:
                    flush(bytes(pending[:CHUNK]));del pending[:CHUNK]
            last=[0]
            def progress(seconds):
                now=time.monotonic()
                if now-last[0]>1:
                    update(stage,seconds/max(duration,.001));last[0]=now
            local_output=None
            try:
                if local_path is not None:
                    # Seekable local muxing writes indexes/cues, then persists bounded chunks.
                    file_argv=list(argv)
                    file_argv[-1]=str(local_path)
                    file_argv[1:1]=["-n"]
                    _process(file_argv,check,progress=progress)
                    with local_path.open("rb") as encoded:
                        while True:
                            check();block=encoded.read(65536)
                            if not block: break
                            output(block)
                else:
                    _process(argv,check,on_bytes=output,progress=progress)
            finally:
                if local_output is not None: local_output.close()
            if pending: flush(bytes(pending))
            if not total: raise ValueError("Native derivative is empty.")
            item=dict(id=ident,project_id=pid,name=name,mime=mime,size=total,sha256=whole.hexdigest(),
                chunk_bytes=CHUNK,chunk_count=len(rows),chunks=rows,status="ready",purpose="media",
                created=int(time.time()*1000),verification="managed_ffmpeg_sha256",decode_verified=True)
            check();record_asset(item,"imk_media_ingest")
            if local_path is not None:
                identity=_identity(local_path)
                if identity["size"] != total: raise ValueError("Local proxy byte count changed.")
                data.put("proxy."+mid,dict(path=str(local_path),source_stat=identity,
                    sha256=item["sha256"],asset_ref=ident,media_id=mid),sensitive=True)
                quick.good(local_path)
            return ident
        acquired=False
        try:
            if token()!=scope: raise ValueError("Media scope changed before ingest started.")
            job=data.get("ingest."+jid) or {}
            source=data.get("asset."+aid) or {}
            check()
            while not _SLOTS.acquire(timeout=.2): check()
            acquired=True
            update("runtime",0)
            if not runtime_status().get("available"): raise ValueError("Managed runtime is unavailable.")
            path=resolve_linked_source(data,source);binaries,_=_helper();pair=binaries()
            update("hash",0);whole=hashlib.sha256();chunks=[];total=0;last=0;team_rows=[];team=on_team()
            with path.open("rb") as original:
                while True:
                    check();raw=original.read(CHUNK)
                    if not raw: break
                    index=len(chunks);total+=len(raw);whole.update(raw);digest=hashlib.sha256(raw).hexdigest()
                    chunks.append(dict(index=index,path="linked/"+str(index),size=len(raw),sha256=digest))
                    if team:
                        # Teammates' PCs rebuild the original from these (team_copy).
                        name="original/"+aid+"/"+str(index)+"-"+digest+".bin"
                        data.put_file(name,raw)
                        team_rows.append(dict(index=index,path=name,size=len(raw),sha256=digest))
                    if time.monotonic()-last>1:
                        update("hash",total/source["size"]);last=time.monotonic()
            check()
            if total!=source["size"]: raise ValueError("Original byte count changed.")
            private=data.get("link."+aid,sensitive=True)
            private.update(chunks=chunks,sha256=whole.hexdigest())
            data.put("link."+aid,private,sensitive=True)
            source.update(sha256=whole.hexdigest())
            if team_rows: source.update(team_chunks=team_rows)
            record_asset(source,"imk_media_ingest")
            if not runtime_status().get("available"): raise ValueError("Managed runtime became unavailable.")
            update("metadata",0)
            def runner(argv,_data,_asset,consume,cancel,timeout=60):
                try:
                    argv=list(argv);argv[-1]=str(path)
                    argv[1:1]=["-protocol_whitelist","file,pipe"]
                    _process(argv,check,on_line=consume)
                    return dict(ok=True)
                except Exception: return dict(ok=False,code="linked_probe_failed")
            # Headers plus a short packet sample establish timing; decoding every frame
            # of a multi-hour original kept this stage at 0% for hours.
            metadata=inspect_source(data,source,cancel=lambda:token()!=scope,runner=runner,bounded=True)
            if not metadata.get("ok"): raise ValueError("Original metadata could not be verified.")
            metadata.pop("ok");duration=metadata["duration"]
            ff=[str(pair[0]),"-nostdin","-hide_banner","-v","error","-xerror","-progress","pipe:2",
                "-protocol_whitelist","file,pipe","-i",str(path)]
            refs=[]
            if metadata.get("w"):
                count=1 if source["mime"].startswith("image/") else frame_sample_count(duration)
                for i in range(count):
                    update("thumbnails",i/count)
                    argv=thumbnail_command(pair[0],path,duration,i,
                        image=source["mime"].startswith("image/"),count=count)
                    refs.append(derivative(argv,"frame.png","image/png",duration,"thumbnails"))
            wave=None
            if metadata.get("has_audio"):
                update("waveform",0)
                wave=derivative(ff+["-filter_complex",waveform_filter(duration),
                    "-map","[preview]","-frames:v","1","-c:v","png","-f","image2pipe","pipe:1"],
                    "wave.png","image/png",duration,"waveform")
            # Preserve independently observed metadata and previews if proxy encoding fails.
            frame_samples=[dict(asset_ref=ref, source_seconds=duration*i/max(1,len(refs)),
                timestamp_origin="requested_seek", width_max=320, height_max=180)
                for i,ref in enumerate(refs)]
            observed_fields=dict(metadata, frame_refs=refs, frame_samples=frame_samples, wave_ref=wave,
                ingest_status="processing", preview_origin="managed_ffmpeg",
                preview_sha256=source["sha256"], sha256=source["sha256"])
            attach(observed_fields)
            job["observations"]=copy.deepcopy(observed_fields)
            data.put("ingest."+jid,dict(job))
            proxy=None
            if source["mime"].startswith("video/"):
                update("proxy",0)
                proxy_path=None
                local_dir=getattr(api,"local_dir",None)
                if callable(local_dir) and callable(getattr(api,"media_url",None)):
                    directory=Path(local_dir("proxies")).resolve(strict=True)
                    proxy_path=directory/(mid+"_720p.mp4")
                encoder_probe=_probe([str(pair[0]),"-hide_banner","-encoders"])
                if not encoder_probe.get("ok"):
                    raise ValueError("Proxy encoder probe failed.")
                encoders=_names(encoder_probe["text"])
                candidates=proxy_encoders(encoders,alpha=bool(metadata.get("has_alpha")))
                if not candidates:
                    raise ValueError("No managed H264/VP9 proxy encoder is available.")
                # libvpx decodes a WebM's alpha plane; the built-in VP8/VP9 decoders drop it.
                from ..render.graph import source_decoder
                decoder=source_decoder(dict(metadata,kind="video")) if metadata.get("has_alpha") else []
                ff_in=ff[:-2]+decoder+ff[-2:]
                attempts=[]
                failure=None
                for label,extension,video_args in candidates:
                    audio_args=["-c:a","libopus" if extension=="webm" else "aac","-b:a","128k"]
                    mux_args=[] if extension=="webm" else ["-movflags","+faststart" if proxy_path is not None else "frag_keyframe+delay_moov"]
                    target=proxy_path.with_suffix("."+extension) if proxy_path is not None else None
                    if target is not None and target.exists():
                        target.unlink()
                    try:
                        proxy=derivative(ff_in+["-map","0:v:0","-map","0:a:0?","-vf","scale=-2:min(720\\,ih)"]+video_args+
                            audio_args+mux_args+["-f",extension,"pipe:1"],
                            "proxy-720p."+extension,"video/"+extension,duration,"proxy",local_path=target)
                        attempts.append(dict(encoder=label,ok=True))
                        break
                    except ValueError as exc:
                        # A listed hardware encoder can still be absent on this PC; try the next one.
                        check()
                        failure=exc
                        attempts.append(dict(encoder=label,ok=False,failure_type=type(exc).__name__))
                        if target is not None and target.exists():
                            try: target.unlink()
                            except OSError: pass
                        continue
                job["proxy_attempts"]=attempts
                if proxy is None:
                    raise ValueError("Every managed proxy encoder failed.") from failure
            check()
            source.update(status="ready",verification="bytes_sha256_linked_stat",decode_verified=True)
            record_asset(source,"imk_media_ingest")
            metadata.update(frame_refs=refs,frame_samples=frame_samples,wave_ref=wave,proxy_asset_ref=proxy,ingest_status="ready",
                source_kind="linked",preview_origin="managed_ffmpeg",preview_sha256=source["sha256"],sha256=source["sha256"])
            attach(metadata)
            job["result"]=dict(asset_ref=aid,sha256=source["sha256"],source_stat=source["source_stat"],
                metadata=dict(metadata),frame_refs=refs,wave_ref=wave,proxy_asset_ref=proxy)
            update("ready",1,"completed")
        except Exception as exc:
            if job and token()==scope and api.is_enabled() and not data.scope().get("readOnly"):
                failed_stage=job.get("stage","unknown")
                # ValueError messages here are the plugin's own fixed sentences (never a path).
                job.update(status="failed",stage="failed",failed_stage=failed_stage,
                    failure_type=type(exc).__name__,failure_detail=(str(exc)[:200] if isinstance(exc,ValueError) else type(exc).__name__),
                    error="Background linked-media ingest failed; original bytes were not copied or changed.",updated=int(time.time()*1000))
                data.put("ingest."+jid,dict(job))
                try:
                    attach({"ingest_status":"failed"})
                except Exception:
                    pass
        finally:
            if acquired: _SLOTS.release()
            with lock: active.discard(jid)
    def start_worker(job):
        """Persist a queued job and start its daemon worker; shared by link, resume and retry."""
        worker=uuid.uuid4().hex
        job.update(status="queued",stage="queued",progress=0,worker=worker,updated=int(time.time()*1000))
        for key in ("error","failed_stage","failure_type"):
            job.pop(key,None)
        data.put("ingest."+job["id"],dict(job))
        active.add(job["id"])
        try:
            threading.Thread(target=run,args=(job["id"],job["asset_id"],job["project_id"],job["media_id"],token()),daemon=True).start()
        except Exception:
            active.discard(job["id"])
            job.update(status="failed",stage="failed",error="Background worker could not start; original bytes were not copied or changed.")
            data.put("ingest."+job["id"],dict(job))
            return False
        return True
    def set_ingest_status(pid,mid,aid,status):
        current=core.get_project(pid)
        if not current: return None
        def change(d):
            target=next((m for m in d.get("video",{}).get("media",[]) if m.get("id")==mid and m.get("asset_ref")==aid),None)
            if target is None: return dict(ok=False,code="source_removed")
            target["ingest_status"]=status
            return d
        return core.mutate(pid,current["revision"],"imk_media_ingest",change)
    def orphaned(job):
        """A queued/running job with no live worker here and a stale heartbeat (app restart)."""
        if job.get("status") not in ("queued","running"): return False
        with lock:
            if job["id"] in active: return False
        age=int(time.time()*1000)-int(job.get("updated") or job.get("created") or 0)
        return age>ORPHAN_MS
    def resume(job):
        """Requeue an orphaned ingest; the panel keeps polling and sees it continue."""
        with lock:
            if job["id"] in active: return job
            source=data.get("asset."+job["asset_id"])
            if not source or source.get("storage")!="linked" or source.get("status")=="deleted": return job
            project=core.get_project(job["project_id"])
            if not project or not any(m.get("id")==job["media_id"] and m.get("asset_ref")==job["asset_id"]
                    for m in project.get("video",{}).get("media",[])): return job
            try: resolve_linked_source(data,source)
            except ValueError: return job
            if len(active)>=16: return job
            job=dict(job,resumed=int(job.get("resumed",0))+1)
            start_worker(job)
            return job
    def imk_media_link(project_id="",path=""):
        """Link a local original immediately; queue metadata, thumbnails, waveform and720p proxy."""
        try:
            if data.scope().get("readOnly"):
                raise ValueError("Original file links need a writable copy.")
            pid=core.safe_id(project_id);doc=core.get_project(pid)
            if not doc: raise ValueError("Project is unavailable.")
            if not isinstance(path,str) or not Path(path).is_absolute(): raise ValueError("Supply an absolute local media path.")
            original=Path(path).resolve(strict=True)
            mime=_EXT.get(original.suffix.lower())
            if not mime: raise ValueError("Unsupported linked media extension.")
            identity=_identity(original)
            with lock:
                if len(active)>=16: raise ValueError("Background media queue is full.")
                aid=uuid.uuid4().hex;mid=uuid.uuid4().hex;jid=uuid.uuid4().hex
                source=dict(id=aid,project_id=pid,name=original.name,mime=mime,size=identity["size"],sha256=None,
                    chunks=[],chunk_count=0,chunk_bytes=CHUNK,status="processing",storage="linked",
                    linked_source_id=aid,source_stat=identity,purpose="media",created=int(time.time()*1000),decode_verified=False)
                data.put("link."+aid,dict(path=str(original),source_stat=identity),sensitive=True)
                record_asset(source,"imk_media_link")
                media=dict(id=mid,name=original.name,kind=mime.split("/")[0],asset_ref=aid,mime=mime,size=identity["size"],
                    source_kind="linked",linked_source_id=aid,source_stat=identity,ingest_job_id=jid,ingest_status="queued",
                    frame_refs=[],wave_ref=None,proxy_asset_ref=None,fps=None,nativeFPS=None,timebase=None,
                    metadata_verified=False,decode_verified=False,w=0,h=0,duration=None,hue=48)
                def change(d):
                    d.setdefault("video",{}).setdefault("media",[]).append(media)
                    return d
                result=core.mutate(pid,doc["revision"],"imk_media_link",change)
                if not result.get("ok"): return result
                job=dict(id=jid,project_id=pid,media_id=mid,asset_id=aid,status="queued",stage="queued",progress=0,
                    created=int(time.time()*1000),original_copied=False)
                if not start_worker(job):
                    # Keep the original reference and persisted job recoverable.
                    media["ingest_status"]="failed"
                    repaired=set_ingest_status(pid,mid,aid,"failed")
                    if repaired and repaired.get("ok"): result=repaired
                media["source_stat"]=lossless_source_stat(media["source_stat"])
                return dict(ok=True,item=media,job=job,revision=result.get("item",{}).get("revision"),original_copied=False)
        except Exception as exc:
            return dict(ok=False,code="link_unavailable",error=str(exc) if isinstance(exc,ValueError) else "Local original could not be linked.")
    def rebuild_proxy(mid,aid):
        """This PC's copy of a proxy another PC made, from the team's chunks; None while they
        are not all here (or there is no proxy)."""
        from . import read_chunk_bytes
        asset=data.get("asset."+str(aid or ""))
        if not isinstance(asset,dict) or asset.get("status")!="ready" or not asset.get("sha256") or not asset.get("chunks"):
            return None
        extension=Path(str(asset.get("name") or "proxy.mp4")).suffix or ".mp4"
        target=Path(api.local_dir("proxies")).resolve(strict=True)/(core.safe_id(mid)+"_720p"+extension)
        part=_part_for(target);whole=hashlib.sha256()
        try:
            with part.open("wb") as out:
                for row in sorted(asset["chunks"],key=lambda r:r["index"]):
                    raw=read_chunk_bytes(data,row)
                    if not isinstance(raw,bytes) or len(raw)!=row["size"] or hashlib.sha256(raw).hexdigest()!=row["sha256"]:
                        return None
                    out.write(raw);whole.update(raw)
            if whole.hexdigest()!=asset["sha256"]: return None
            _replace(part,target)
        finally:
            if part.exists(): part.unlink()
        record=dict(path=str(target),source_stat=_identity(target),sha256=asset["sha256"],asset_ref=asset["id"],media_id=mid)
        data.put("proxy."+mid,record,sensitive=True)
        return record
    def packets(path):
        """When its first minute has packets and which are key frames (nothing is decoded)."""
        rows=[]
        _process([str(_helper()[0]()[1]),"-v","error","-select_streams","v:0","-read_intervals","%+60",
            "-show_entries","packet=pts_time,flags","-of","csv=p=0",str(path)],enabled,on_line=rows.append,timeout=120)
        return rows
    def enabled():
        if not api.is_enabled(): raise ValueError("The plugin was turned off.")
    def quick_encode(path,target):
        ffmpeg=str(_helper()[0]()[0]);found=_probe([ffmpeg,"-hide_banner","-encoders"])
        if not found.get("ok"): raise ValueError("Proxy encoder probe failed.")
        for _label,extension,video_args in proxy_encoders(_names(found["text"])):
            if extension!="mp4": continue
            part=_part_for(target)
            try:
                # Two decoding threads: the editor is open while this runs.
                _process([ffmpeg,"-nostdin","-hide_banner","-v","error","-threads","2","-i",str(path),"-map","0:v:0","-map","0:a:0?"]
                    +video_args+["-c:a","copy","-movflags","+faststart","-f","mp4",str(part)],enabled)
                return _replace(part,target)
            except ValueError:
                enabled()  # a listed hardware encoder can be absent on this PC: the next one
            finally:
                if part.exists(): part.unlink()
        raise ValueError("No encoder could write the copy again.")
    quick=QuickCopies(packets,quick_encode)
    def proxy_transport(job,wait=True):
        aid=(job.get("result") or {}).get("proxy_asset_ref")
        base=dict(ok=False,url="",asset_ref=aid,source="proxy")
        factory=getattr(api,"media_url",None)
        if not callable(getattr(api,"local_dir",None)) or not callable(factory):
            return dict(base,code="next_build_required")
        record=data.get("proxy."+job["media_id"],sensitive=True)
        try:
            fresh=bool(record) and _identity(Path(record["path"]))==record["source_stat"]
        except (OSError,ValueError):
            fresh=False
        if not fresh:
            # Not made on this PC (a teammate's link), or its file went: rebuild it from the team's copy.
            # wait=False only says so: opening a project never waits for whole videos to be put together.
            if not wait:
                waiting=data.get("asset."+str(aid or ""))
                return dict(base,code="proxy_building" if isinstance(waiting,dict) and waiting.get("status")=="ready" and waiting.get("chunks") else "proxy_pending")
            record=rebuild_proxy(job["media_id"],aid)
            if not record:
                return dict(base,code="proxy_pending")
        path=Path(record["path"])
        asset=data.get("asset."+record["asset_ref"])
        if not asset or asset.get("status")!="ready" or asset.get("sha256")!=record["sha256"]:
            return dict(base,code="proxy_rebuild_required")
        # slow: ask again later, this copy is being checked or written again so that it jumps quickly.
        path,slow=quick.get(path,start=wait)
        try:
            url=factory(str(path)) or ""
        except Exception:
            return dict(base,code="media_url_failed")
        return dict(ok=True,url=url,asset_ref=record["asset_ref"],source="proxy",
            playable=bool(url),sha256=record["sha256"],size=record["source_stat"]["size"],**(dict(slow=True) if slow else {}))
    def imk_media_ingest_get(job_id=""):
        """Read background ingest stage and progress without waiting; a job orphaned by an app restart is resumed."""
        return ingest_state(job_id)
    def ingest_state(job_id="",wait=True):
        try:
            job=data.get("ingest."+core.safe_id(job_id))
            if not job: return dict(ok=False,code="not_found")
            if orphaned(job) and not data.scope().get("readOnly"):
                job=resume(job)
            source=data.get("asset."+job["asset_id"])
            transport=original_media_url(api,source) if source else dict(ok=False,code="source_unavailable",url="")
            job=copy.deepcopy(job)
            if (job.get("result") or {}).get("source_stat") is not None:
                job["result"]["source_stat"]=lossless_source_stat(job["result"]["source_stat"])
            return dict(ok=True,item=job,original_transport=transport,
                proxy_transport=proxy_transport(job,wait=wait))
        except Exception: return dict(ok=False,code="ingest_unavailable")
    core.ingest_state=ingest_state  # panel_open.py: every linked video of a project in one call
    def imk_media_ingest_retry(project_id="",media_id=""):
        """Requeue a failed or stalled linked-media ingest for one media row; the original is read again in place."""
        try:
            if data.scope().get("readOnly"):
                raise ValueError("Original file ingest needs a writable copy.")
            pid=core.safe_id(project_id);mid=core.safe_id(media_id)
            project=core.get_project(pid)
            row=next((m for m in (project or {}).get("video",{}).get("media",[]) if m.get("id")==mid),None)
            if row is None or row.get("source_kind")!="linked": raise ValueError("Choose a linked media row.")
            aid=row.get("asset_ref","")
            source=data.get("asset."+aid)
            if not source or source.get("storage")!="linked": raise ValueError("Linked original is unavailable.")
            resolve_linked_source(data,source)
            with lock:
                job=data.get("ingest."+str(row.get("ingest_job_id") or ""))
                if job and job["id"] in active and job.get("status") in ("queued","running"):
                    return dict(ok=True,item=job,changed=False)
                if len(active)>=16: raise ValueError("Background media queue is full.")
                if not job:
                    job=dict(id=uuid.uuid4().hex,project_id=pid,media_id=mid,asset_id=aid,
                        created=int(time.time()*1000),original_copied=False)
                # Re-home the record: media rows copied between projects keep an ingest job id
                # that still names the project they came from (possibly deleted since).
                job=dict(job,project_id=pid,media_id=mid,asset_id=aid,resumed=int(job.get("resumed",0))+1)
                if not start_worker(job): return dict(ok=False,code="worker_unavailable",item=job)
            def change(d):
                target=next((m for m in d.get("video",{}).get("media",[]) if m.get("id")==mid and m.get("asset_ref")==aid),None)
                if target is None: return dict(ok=False,code="source_removed")
                target.update(ingest_job_id=job["id"],ingest_status="queued")
                return d
            current=core.get_project(pid)
            result=core.mutate(pid,current["revision"],"imk_media_ingest",change) if current else dict(ok=False,code="not_found")
            if not result.get("ok"): return result
            return dict(ok=True,item=job,revision=result.get("item",{}).get("revision"),changed=True)
        except Exception as exc:
            return dict(ok=False,code="retry_unavailable",error=str(exc) if isinstance(exc,ValueError) else "Ingest could not be retried.")
    DEMO_CLIPS=(
        ("demo_lobby_round1.mp4","testsrc2=s=1920x1080:r=30",12),
        ("demo_combat_zone.mp4","gradients=s=1920x1080:r=30:speed=0.08:n=4",16),
        ("demo_drone_flythrough.mp4","life=s=480x270:r=30:ratio=0.25:mold=12:life_color=#2ee6a0:death_color=#141028,scale=1920:1080:flags=neighbor",10),
    )
    DEMO_AUDIO=("demo_lobby_music.wav",
        "aevalsrc=0.22*sin(220*2*PI*t)+0.16*sin(277.18*2*PI*t)+0.12*sin(329.63*2*PI*t)+0.08*sin(440*2*PI*t)*sin(0.5*2*PI*t):s=48000,tremolo=f=2:d=0.3",20)
    def demo_files():
        """Render the demo clips once into the plugin's local folder; every later call reuses them."""
        local_dir=getattr(api,"local_dir",None)
        if not callable(local_dir): raise ValueError("Local media folder is unavailable.")
        folder=Path(local_dir("demo")).resolve(strict=True)
        if not runtime_status().get("available"): raise ValueError("Managed ffmpeg runtime is unavailable.")
        binaries,_=_helper();ffmpeg=str(binaries()[0])
        encoders=None;made=[]
        for name,graph,seconds in DEMO_CLIPS:
            target=folder/name
            if target.exists() and target.stat().st_size>0:
                made.append(target);continue
            if encoders is None:
                probe=_probe([ffmpeg,"-hide_banner","-encoders"])
                if not probe.get("ok"): raise ValueError("Demo encoder probe failed.")
                encoders=[row for row in proxy_encoders(_names(probe["text"])) if row[1]=="mp4"]
                if not encoders: raise ValueError("No H.264 encoder is available for demo footage.")
            temp=target.with_name(name+".part.mp4");last=None
            for label,_extension,video_args in encoders:
                argv=[ffmpeg,"-nostdin","-hide_banner","-v","error","-y","-f","lavfi","-i",graph,
                    "-f","lavfi","-i","anullsrc=r=48000:cl=stereo","-t",str(seconds)]+video_args+[
                    "-c:a","aac","-b:a","64k","-shortest","-movflags","+faststart",str(temp)]
                try:
                    done=subprocess.run(argv,stdin=subprocess.DEVNULL,capture_output=True,timeout=240,creationflags=_NO_WINDOW)
                except subprocess.TimeoutExpired:
                    last=label+" timed out";continue
                if done.returncode==0 and temp.exists() and temp.stat().st_size>0:
                    temp.replace(target);break
                last=label+": "+done.stderr.decode("utf-8","replace")[-200:].strip()
            else:
                raise ValueError("Demo clip could not be encoded ("+(last or "unknown")+").")
            made.append(target)
        name,graph,seconds=DEMO_AUDIO
        target=folder/name
        if not (target.exists() and target.stat().st_size>0):
            temp=target.with_name(name+".part.wav")
            done=subprocess.run([ffmpeg,"-nostdin","-hide_banner","-v","error","-y","-f","lavfi","-i",graph,"-t",str(seconds),
                "-c:a","pcm_s16le","-ac","2","-ar","48000",str(temp)],stdin=subprocess.DEVNULL,capture_output=True,timeout=120,creationflags=_NO_WINDOW)
            if done.returncode!=0 or not temp.exists():
                raise ValueError("Demo music could not be rendered ("+done.stderr.decode("utf-8","replace")[-200:].strip()+").")
            temp.replace(target)
        made.append(target)
        return made
    def imk_media_demo(project_id=""):
        """Add real demo footage (three rendered clips and a music bed) to a project as linked originals."""
        try:
            if data.scope().get("readOnly"):
                raise ValueError("Demo footage needs a writable copy.")
            pid=core.safe_id(project_id)
            if not core.get_project(pid): raise ValueError("Project is unavailable.")
            items=[];jobs=[];revision=None
            for path in demo_files():
                doc=core.get_project(pid) or {}
                present=False
                for m in doc.get("video",{}).get("media",[]):
                    if m.get("source_kind")=="linked" and (data.get("link."+str(m.get("asset_ref"))) or {}).get("path")==str(path):
                        present=True;break
                if present: continue
                result=imk_media_link(project_id=pid,path=str(path))
                if not result.get("ok"): return result
                items.append(result["item"]);jobs.append(result["job"]);revision=result.get("revision")
            if revision is None: revision=(core.get_project(pid) or {}).get("revision")
            return dict(ok=True,items=items,jobs=jobs,revision=revision,changed=bool(items))
        except Exception as exc:
            return dict(ok=False,code="demo_unavailable",error=str(exc) if isinstance(exc,ValueError) else "Demo footage could not be added.")
    def share_existing():
        """On a team copy, files this PC linked before (in Local, or with an older version)
        go to the team too: their ingest record, the original's chunks and the proxy's, so
        teammates can play and render them. Only the PC that linked a file has it."""
        from . import read_chunk_bytes
        if not on_team() or data.scope().get("readOnly"): return
        mine=data.personal()
        for pkey in data.keys("project."):
            try: project=core.get_project(pkey.split(".",1)[1])
            except Exception: continue
            for row in ((project or {}).get("video") or {}).get("media") or []:
                if row.get("source_kind")!="linked": continue
                asset=data.get("asset."+str(row.get("asset_ref") or ""))
                if not isinstance(asset,dict) or asset.get("storage")!="linked" or asset.get("status")!="ready": continue
                record=data.get("link."+asset["linked_source_id"],sensitive=True)
                if not record or not record.get("chunks") or record.get("sha256")!=asset.get("sha256"): continue
                try:
                    path=resolve_linked_source(data,asset)
                    if path!=Path(record["path"]): continue
                    jid=str(row.get("ingest_job_id") or "")
                    if jid and not data.get("ingest."+jid) and mine.get("ingest."+jid):
                        data.put("ingest."+jid,mine.get("ingest."+jid))
                    if not asset.get("team_chunks"):
                        rows=[]
                        with path.open("rb") as original:
                            for chunk in record["chunks"]:
                                raw=original.read(CHUNK)
                                if len(raw)!=chunk["size"] or hashlib.sha256(raw).hexdigest()!=chunk["sha256"]: raise ValueError("Original changed.")
                                name="original/"+asset["id"]+"/"+str(chunk["index"])+"-"+chunk["sha256"]+".bin"
                                data.put_file(name,raw)
                                rows.append(dict(index=chunk["index"],path=name,size=chunk["size"],sha256=chunk["sha256"]))
                        data.put("asset."+asset["id"],dict(asset,team_chunks=rows))
                    proxy=data.get("asset."+str(row.get("proxy_asset_ref") or ""))
                    for chunk in (proxy or {}).get("chunks") or []:
                        if chunk.get("local_path") and not data.has_file(chunk["path"]):
                            raw=read_chunk_bytes(data,chunk)
                            if isinstance(raw,bytes) and hashlib.sha256(raw).hexdigest()==chunk["sha256"]:
                                data.put_file(chunk["path"],raw)
                except Exception:
                    continue  # moved, changed or unreadable here: the next start tries again
    if on_team(): threading.Thread(target=share_existing,daemon=True).start()
    return {fn.__name__:fn for fn in (imk_media_link,imk_media_demo,imk_media_ingest_get,imk_media_ingest_retry)}
