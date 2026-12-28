"""Panel-independent managed FFmpeg worker for frozen original-source jobs."""
from __future__ import annotations
import copy
import hashlib
import re
import subprocess
import threading
import time
import traceback
import uuid
from pathlib import Path
from .graph import compile_graph, UnsupportedComposition
from .graph_file import managed_graph, graph_arguments
from . import parts
from ..edit.export_text import prepare_text_resources
from .runtime import runtime_status, _helper, _NO_WINDOW
from .spec import digest
from .identity import frozen_stat_matches
from .verifier import _scope
from ..media.linked import OriginalMoved, resolve_linked_source, linked_input
from ..media import read_chunk_bytes
import os
import shutil
import sys

_EXTENSIONS={"image/png":".png","image/jpeg":".jpg","image/webp":".webp","audio/wav":".wav","audio/x-wav":".wav",
    "audio/mpeg":".mp3","audio/ogg":".ogg","audio/flac":".flac","audio/mp4":".m4a","video/mp4":".mp4",
    "video/quicktime":".mov","video/webm":".webm"}

def stored_source_ready(data, media):
    """A clip's file kept inside the project (an uploaded logo, still or music) rather than linked from disk."""
    asset=data.get("asset."+str(media.get("asset_ref"))) or {}
    return (media.get("source_kind")!="linked" and asset.get("storage")!="linked" and asset.get("status")=="ready"
        and media.get("kind") in ("image","audio","video") and isinstance(asset.get("chunks"),list) and bool(asset["chunks"])
        and asset.get("sha256")==media.get("sha256"))

def safe_name(text, fallback="export"):
    cleaned=re.sub(r'[<>:"/\\|?*\x00-\x1f]+'," ",str(text or "")).strip().strip(".")
    return re.sub(r"\s+"," ",cleaned)[:120] or fallback

def default_export_folder():
    home=Path(os.environ.get("USERPROFILE") or Path.home())
    videos=home/"Videos"
    return (videos if videos.is_dir() else home)/"Island Media Kit"

_CHUNK=8*1024*1024
_SLOT=threading.BoundedSemaphore(1)
_ACTIVE=set()
_PENDING=set()
_LINE=[]  # exports waiting for the encoder, the first come first
_LOCK=threading.RLock()

_TEXT_RESOURCE_MAX=128*1024*1024
_TEXT_TOTAL_MAX=512*1024*1024

def verify_text_resources(request, resources, cache_dir, check):
    """Verify bounded candidate PNG inputs in the attempt's rebuildable cache."""
    from ..edit.export_timing import clip_window
    clips={c["id"]:c for c in request["sequence"]["clips"] if c.get("kind")=="text"
        and (c.get("effect") not in ("slow","crash") or clip_window(c,float(request["range"]["start"]),float(request["range"]["duration"])) is not None)}
    if set(resources)!=set(clips):
        raise ValueError("Prepared text resource set differs from frozen clips.")
    root=Path(cache_dir).resolve()
    width,height=int(request["output"]["width"]),int(request["output"]["height"])
    total=0
    expanded=[]
    for cid,resource in resources.items():
        animation=resource.get("animation")
        if animation:
            from fractions import Fraction
            import math
            from ..edit.export_timing import clip_window
            window=clip_window(clips[cid],float(request["range"]["start"]),float(request["range"]["duration"]))
            rate=Fraction(str(request["output"]["fps"]))
            frames=animation.get("frames",[])
            if (not window or Fraction(str(animation.get("fps")))!=rate
                    or abs(float(animation.get("local_start"))-window["local"])>1e-8
                    or abs(float(animation.get("duration"))-(window["b"]-window["a"]))>1e-8
                    or len(frames)!=max(1,math.ceil((window["b"]-window["a"])*float(rate)))):
                raise ValueError("Animated text clock differs from frozen output.")
            for index,frame in enumerate(frames):
                if (str(frame["path"])!=str(animation["pattern"]) % index
                        or abs(float(frame["local"])-(window["local"]+index/float(rate)))>1e-8):
                    raise ValueError("Animated text frame identity differs.")
                expanded.append((cid,{**resource,**frame,"zoom":1.}))
        else:
            expanded.append((cid,resource))
    for cid,resource in expanded:
        check()
        if (resource.get("width")!=width or resource.get("height")!=height
                or resource.get("metrics_basis")!="output-base" or resource.get("zoom")!=1.
                or resource.get("candidate") is not True):
            raise ValueError("Text resource geometry differs from frozen output.")
        path=Path(resource["path"]).resolve(strict=True)
        if not path.is_relative_to(root) or not path.is_file() or path.suffix.lower()!=".png":
            raise ValueError("Text resource is outside the render cache.")
        before=path.stat()
        total+=before.st_size
        if not 33<=before.st_size<=_TEXT_RESOURCE_MAX or total>_TEXT_TOTAL_MAX:
            raise ValueError("Text resource byte budget exceeded.")
        whole=hashlib.sha256()
        size=0
        with path.open("rb") as stream:
            header=stream.read(33)
            if (header[:8]!=b"\x89PNG\r\n\x1a\n" or header[8:16]!=b"\x00\x00\x00\x0dIHDR"
                    or int.from_bytes(header[16:20],"big")!=width
                    or int.from_bytes(header[20:24],"big")!=height
                    or header[24:29]!=bytes((8,6,0,0,0))):
                raise ValueError("Text resource is not the expected 8-bit RGBA PNG.")
            whole.update(header); size=len(header)
            while True:
                check()
                raw=stream.read(1024*1024)
                if not raw:
                    break
                size+=len(raw)
                if size>_TEXT_RESOURCE_MAX:
                    raise ValueError("Text resource grew beyond its byte budget.")
                whole.update(raw)
        check()
        after=path.stat()
        if (size!=before.st_size or after.st_size!=before.st_size
                or after.st_mtime_ns!=before.st_mtime_ns
                or whole.hexdigest()!=resource.get("sha256")):
            raise ValueError("Prepared text resource changed.")
    return dict(resource_count=len(resources),verified_bytes=total,candidate=True)


def missing_dependency(exc):
    """Only expose module identifiers for the renderer's known dependencies."""
    name=getattr(exc,"name",None)
    if (not isinstance(exc,ModuleNotFoundError) or not isinstance(name,str)
            or len(name)>96 or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)*",name)
            or name.split(".")[0] not in {"fontTools","brotli","brotlicffi","PIL"}):
        return None
    return name

def progress_time_us(value):
    """FFmpeg can report N/A before a timestamp exists; preserve prior progress."""
    if value == "N/A":
        return None
    return max(0,int(value))

def encoder_diagnostic(raw, exit_code):
    """Retain bounded evidence using fixed labels; never return arbitrary stderr."""
    raw=raw[:262144]
    lowered=raw.lower()
    known={
        "vp8_rate_control": (b"neither bitrate nor constrained quality", b"cq level", b"bitrate not specified"),
        "vp8_rate_control_invalid": (b"rc_max_quantizer", b"rc_min_quantizer", b"rate control parameters"),
        "timestamp_order": (b"non monotonically", b"non-monoton", b"invalid pts"),
        "filter_configuration": (b"error reinitializing filters", b"failed to configure output pad", b"error applying option"),
        "encoder_frame_failure": (b"failed to encode frame", b"error encoding a frame", b"error submitting video frame"),
        "unknown_encoder": (b"unknown encoder",),
        "encoder_initialization": (b"error while opening encoder", b"failed to initialize encoder"),
    }
    return dict(exit_code=exit_code,stderr_bytes=len(raw),
        stderr_sha256=hashlib.sha256(raw).hexdigest(),
        categories=[key for key,needles in known.items() if any(n in lowered for n in needles)])

def build(api,core,actions):
    data=api.data
    def start_job(job_id="", wait=False):
        """Start a persisted queued render; all work and leases live in the backend."""
        acquired=False
        try:
            job=actions["imk_render_get"](job_id)
            if not job.get("ok"):
                return job
            job=job["item"]
            if data.scope().get("readOnly"):
                return dict(ok=False,code="writable_scope_required")
            if job["kind"] not in ("prores", "webm", "mp4"):
                return dict(ok=False,code="background_kind_unsupported")
            expected_container = {"prores": "mov", "mp4": "mp4"}.get(job["kind"], "webm")
            if job["request"]["output"].get("container") != expected_container:
                return dict(ok=False,code="background_container_mismatch")
            if job["status"]=="running" and job.get("executor","").startswith("background-"):
                return dict(ok=True,item=job,background=True,unchanged=True)
            if job["status"] not in ("queued","interrupted"):
                return dict(ok=False,code="not_claimable")
            def startable(m):
                if m.get("source_kind")=="linked":
                    return m.get("ingest_status")=="ready" and m.get("metadata_verified") is True
                return stored_source_ready(data,m)
            waiting=[m.get("name") or m.get("id") for m in job["request"]["media"] if not startable(m)]
            if not job["request"]["media"] or waiting:
                return dict(ok=False,code="linked_originals_required",
                    error=("Still processing or missing: "+", ".join(str(n) for n in waiting[:4])+
                           ". Wait for every media tile to finish, then export again.") if waiting else "Add clips before exporting.")
            # Graph validation is pure and intentionally runs before acquiring a lease.
            compile_graph(job["request"],{m["id"]:"original" for m in job["request"]["media"]},defer_text_resources=True)
            scope=_scope(data)
            if wait:
                while not (_LINE[:1] in ([],[job["id"]]) and _SLOT.acquire(timeout=.25)):
                    time.sleep(.05)
                    current=data.get("job."+job["id"])
                    if (_scope(data)!=scope or not api.is_enabled() or data.scope().get("readOnly")
                            or not isinstance(current,dict) or current.get("status") not in ("queued","interrupted")):
                        return dict(ok=False,code="queued_attempt_ended")
                acquired=True
                current=actions["imk_render_get"](job["id"])
                if (_scope(data)!=scope or not api.is_enabled() or not current.get("ok")
                        or current["item"]["status"] not in ("queued","interrupted")):
                    _SLOT.release(); acquired=False
                    return dict(ok=False,code="queued_attempt_ended")
                job=current["item"]
            elif _LINE or not _SLOT.acquire(blocking=False):
                with _LOCK:
                    if job["id"] not in _PENDING:
                        _PENDING.add(job["id"])
                        _LINE.append(job["id"])
                        try:
                            threading.Thread(target=wait_job,args=(job["id"],),daemon=True).start()
                        except Exception:
                            _PENDING.discard(job["id"])
                            _LINE.remove(job["id"])
                            return dict(ok=False,code="background_worker_unavailable")
                return dict(ok=True,item=job,background=True,queued=True,status_tool="imk_render_get",cancel_tool="imk_render_cancel")
            else:
                acquired=True
            executor="background-"+uuid.uuid4().hex
            claim=actions["imk_render_claim"](job["id"],executor,job["request"]["sha256"])
            if not claim.get("ok"):
                _SLOT.release()
                acquired=False
                return claim
            job=claim["item"]
            with _LOCK:
                _ACTIVE.add(job["id"])
            try:
                threading.Thread(target=run,args=(copy.deepcopy(job),),daemon=True).start()
            except Exception:
                with _LOCK:
                    _ACTIVE.discard(job["id"])
                _SLOT.release()
                acquired=False
                actions["imk_render_fail"](job["id"],executor,job["attempt_token"],"interrupted")
                return dict(ok=False,code="background_worker_unavailable")
            return dict(ok=True,item=job,background=True,status_tool="imk_render_get",
                cancel_tool="imk_render_cancel")
        except UnsupportedComposition as exc:
            if acquired:
                _SLOT.release()
            return dict(ok=False,code="background_composition_unsupported",error=str(exc))
        except Exception as exc:
            if acquired:
                _SLOT.release()
            reason=re.sub(r"[A-Za-z]:[\\/][^\s]*","[path]",str(exc))[:200]
            return dict(ok=False,code="background_start_failed",
                error="The export could not start"+(": "+reason if isinstance(exc,(ValueError,KeyError,TypeError)) and reason else "."),
                detail=type(exc).__name__)

    def wait_job(job_id):
        try:
            start_job(job_id,wait=True)
        finally:
            with _LOCK:
                _PENDING.discard(job_id)
                if job_id in _LINE:
                    _LINE.remove(job_id)

    def imk_render_background_start(job_id=""):
        """Schedule a queued render, waiting in the backend when the encoder is busy."""
        return start_job(job_id)

    def run(job):
        scope=_scope(data)
        stop=threading.Event()
        proc=None
        graph_context=None
        readers=[]
        state=dict(progress=0,phase="preparing",last_encoded_us=0)
        diagnostics=bytearray()
        encoder_attempts=[]
        state_lock=threading.Lock()
        executor,token=job["executor"],job["attempt_token"]
        def check():
            current=data.get("job."+job["id"])
            if (_scope(data)!=scope or not api.is_enabled() or data.scope().get("readOnly")
                    or not isinstance(current,dict) or current.get("scope_identity")!=job["scope_identity"]
                    or current.get("status")!="running" or current.get("cancel_requested")
                    or current.get("executor")!=executor or current.get("attempt_token")!=token
                    or current.get("lease_until",0)<=int(time.time()*1000) or stop.is_set()):
                raise InterruptedError("Render attempt ended.")
            if current["request"]["sha256"]!=job["request"]["sha256"]:
                raise InterruptedError("Frozen request changed.")
        def beat():
            while not stop.wait(3):
                try:
                    check()
                    with state_lock:
                        p,phase=state["progress"],state["phase"]
                    result=actions["imk_render_progress"](job["id"],executor,token,p,phase)
                    if result.get("ok") is not True:
                        stop.set()
                except Exception:
                    stop.set()
        heartbeat=threading.Thread(target=beat,daemon=True)
        heartbeat.start()
        sources=[]
        stored_dir=[None]
        def stored_file(media,asset):
            """Decrypt a stored asset's chunks into this job's cache folder, verifying every chunk and the whole."""
            if stored_dir[0] is None:
                stored_dir[0]=Path(api.local_dir("render-cache"))/("src-"+job["id"])
                stored_dir[0].mkdir(parents=True,exist_ok=True)
            target=stored_dir[0]/(asset["id"]+_EXTENSIONS.get(str(asset.get("mime") or media.get("mime") or ""),".bin"))
            if target.exists() and target.stat().st_size==int(asset.get("size") or -1):
                return target
            whole=hashlib.sha256(); total=0; part=target.with_suffix(target.suffix+".part")
            with part.open("wb") as out:
                for row in asset["chunks"]:
                    check()
                    raw=read_chunk_bytes(data,row)
                    if not isinstance(raw,bytes) or len(raw)!=row["size"] or hashlib.sha256(raw).hexdigest()!=row["sha256"]:
                        raise ValueError("A stored media file failed its integrity check.")
                    out.write(raw); whole.update(raw); total+=len(raw)
            if total!=int(asset.get("size") or -1) or whole.hexdigest()!=asset["sha256"]:
                part.unlink(missing_ok=True)
                raise ValueError("A stored media file changed.")
            part.replace(target)
            return target
        def verified_sources(final=False):
            paths={}
            total_bytes=sum(int((data.get("asset."+m["asset_ref"]) or {}).get("size") or 0) for m in job["request"]["media"])
            hashed_bytes=0
            for media in job["request"]["media"]:
                check()
                asset=data.get("asset."+media["asset_ref"])
                if stored_source_ready(data,media):
                    path=stored_file(media,asset)
                    paths[media["id"]]=path
                    if not final:
                        sources.append(dict(media_id=media["id"],asset_ref=asset["id"],sha256=asset["sha256"],
                            size=int(asset.get("size") or 0),source_stat=None,width=media.get("w"),height=media.get("h"),
                            input_kind="stored-asset",proxy_asset_ref=None,original_path=None,
                            hash_source="stored-chunks",verified_before=int(time.time()*1000)))
                    continue
                if (not isinstance(asset,dict) or asset.get("id")!=media["asset_ref"]
                        or asset.get("status")!="ready" or asset.get("sha256")!=media.get("sha256")
                        or asset.get("id")==media.get("proxy_asset_ref")):
                    raise ValueError("Frozen original identity mismatch.")
                if media.get("source_kind")!="linked" or asset.get("storage")!="linked":
                    raise UnsupportedComposition("Background export requires linked original files.")
                if (media.get("metadata_verified") is not True or media.get("ingest_status")!="ready"
                        or not frozen_stat_matches(asset.get("source_stat"),media.get("source_stat"))
                        or asset.get("linked_source_id")!=media.get("linked_source_id")):
                    raise ValueError("Original ingest identity mismatch.")
                try:
                    path=resolve_linked_source(data,asset,wait=True)
                except OriginalMoved as exc:
                    raise OriginalMoved("\""+str(asset.get("name") or "A recording")+"\" is not where it was, or it was changed. "
                        "Put it back or find it again in Media, then export once more.") from exc
                if final:
                    # The pre-encode pass hashed every byte; afterwards the frozen stat
                    # identity (size, mtime, inode) proves the file was not replaced.
                    paths[media["id"]]=path
                    continue
                private=data.get("link."+asset["linked_source_id"],sensitive=True) or {}
                if (private.get("sha256")==asset.get("sha256") and private.get("chunks")
                        and frozen_stat_matches(private.get("source_stat"),asset.get("source_stat"))
                        and frozen_stat_matches(private.get("source_stat"),media.get("source_stat"))):
                    # Ingest hashed this exact file (same size, mtime_ns, device, inode) and
                    # resolve_linked_source just re-checked the stat: reuse that hash instead
                    # of reading a multi-gigabyte original again before every export.
                    paths[media["id"]]=path
                    sources.append(dict(media_id=media["id"],asset_ref=asset["id"],
                        sha256=asset["sha256"],size=int(asset["size"]),source_stat=copy.deepcopy(asset["source_stat"]),
                        width=media.get("w"),height=media.get("h"),input_kind="original-file",
                        proxy_asset_ref=media.get("proxy_asset_ref"),original_path=str(path),
                        hash_source="ingest-stat-identity",verified_before=int(time.time()*1000)))
                    continue
                adapter,manifest=linked_input(data,asset)
                whole=hashlib.sha256(); total=0
                for row in manifest["chunks"]:
                    check()
                    raw=adapter.get_file(row["path"])
                    if not isinstance(raw,bytes) or len(raw)!=row["size"] or hashlib.sha256(raw).hexdigest()!=row["sha256"]:
                        raise ValueError("Original chunk changed.")
                    whole.update(raw); total+=len(raw)
                    hashed_bytes+=len(raw)
                    with state_lock:
                        state["progress"]=min(4,4*hashed_bytes/max(1,total_bytes))
                check()
                if total!=asset["size"] or whole.hexdigest()!=asset["sha256"]:
                    raise ValueError("Original hash changed.")
                if data.get("asset."+asset["id"])!=asset or resolve_linked_source(data,asset,wait=True)!=path:
                    raise ValueError("Original identity changed during hashing.")
                paths[media["id"]]=path
                if not final:
                    sources.append(dict(media_id=media["id"],asset_ref=asset["id"],
                        sha256=asset["sha256"],size=total,source_stat=copy.deepcopy(asset["source_stat"]),
                        width=media.get("w"),height=media.get("h"),input_kind="original-file",
                        proxy_asset_ref=media.get("proxy_asset_ref"),original_path=str(path),
                        hash_source="full-read",verified_before=int(time.time()*1000)))
            return paths
        try:
            check()
            runtime=runtime_status()
            if runtime.get("encoder_available") is not True:
                raise ValueError("Managed encoder unavailable.")
            if job["kind"]=="mp4" and not runtime.get("mp4_available"):
                raise ValueError("Managed H.264 encoder unavailable.")
            with state_lock:
                state.update(phase="preparing",progress=0)
            paths=verified_sources()
            folder=Path(api.local_dir("render-cache"))
            folder.mkdir(parents=True,exist_ok=True)
            binaries,_=_helper()
            pair=binaries()
            if not pair:
                raise ValueError("Managed encoder unavailable.")
            container={"prores":"mov","mp4":"mp4"}.get(job["kind"],"webm")
            output=folder/(job["id"]+"-"+token+"."+container)
            if output.exists():
                raise ValueError("Attempt output already exists.")
            codec_options=[]
            if job["kind"]=="prores":
                codec_options.append(("prores_ks",["-c:v","prores_ks","-profile:v","3","-pix_fmt","yuv422p10le",
                    "-tag:v","apch","-c:a","pcm_s16le","-movflags","+faststart"]))
            elif job["kind"]=="mp4":
                from .runtime import h264_arguments,h264_order
                bitrate=job["request"]["output"].get("video_bitrate",0)
                for name in h264_order(runtime.get("h264_encoders") or [],bitrate):
                    codec_options.append((name,h264_arguments(name,bitrate=bitrate)+["-c:a","aac","-b:a","256k","-movflags","+faststart"]))
            else:
                # 4:4:4 keeps colored outlines and graphic edges intact. Tag the
                # same matrix used by graph conversion so browsers decode RGB correctly.
                from .vp9 import arguments as vp9_arguments
                codec_options.append(("libvpx-vp9",vp9_arguments(job["request"]["output"],
                    lossless=job["request"]["output"].get("lossless",False))+["-c:a","libopus","-b:a","192k"]))
            if not codec_options:
                raise ValueError("No managed encoder for this export kind.")
            def titles(part):
                drawn=prepare_text_resources(part,folder,cancel=lambda: stop.is_set())
                check()
                return dict(drawn,proof=verify_text_resources(part,drawn["resources"],folder,check))
            def share(done):
                with state_lock:
                    state.update(phase="encoding",progress=min(84,5+79*done))
            # Parts of earlier exports are used again; what can't be divided is made in one go below.
            undivided=[]
            joined=parts.make(job["request"],paths,folder,pair,codec_options,output,titles,check,share,stop,undivided.append)
            if joined:
                plan=compile_graph(job["request"],paths,defer_text_resources=True)
                text_plan=dict(resources={},observations=joined["observations"])
                text_proof=dict(resource_count=len(joined["observations"]),candidate=True,by_part=True)
            else:
                text_plan=titles(job["request"])
                text_proof=text_plan["proof"]
                plan=compile_graph(job["request"],paths,text_resources=text_plan["resources"])
                graph_context=managed_graph(plan["filter_complex"],folder)
                graph_path=graph_context.__enter__()
                base_argv=[str(pair[0]),"-nostdin","-hide_banner","-v","error","-xerror","-y",
                    "-filter_complex_threads",parts.CORES,*plan["input_arguments"],
                    *graph_arguments(graph_path),"-map","[vout]","-map","[aout]",
                    "-frames:v",str(plan["frame_count"]),"-threads",parts.CORES]
            tail=["-ar","48000","-ac","2","-fps_mode","passthrough",
                "-progress","pipe:1","-nostats","-f",container,str(output)]
            if not joined:
                with state_lock:
                    state.update(phase="encoding",progress=5)
                check()
                verify_text_resources(job["request"],text_plan["resources"],folder,check)
            encoder_attempts=[a if a["ok"] else dict(encoder=a["encoder"],ok=False,exit_code=a["exit_code"],
                diagnostic=encoder_diagnostic(a["said"],a["exit_code"])) for a in joined["attempts"]] if joined else []
            fault=threading.Event()
            def progress_reader():
                try:
                    while True:
                        line=proc.stdout.readline(16385)
                        if not line:
                            break
                        if len(line)>16384:
                            raise ValueError("Progress line limit.")
                        check()
                        key,sep,value=line.decode("ascii",errors="replace").strip().partition("=")
                        if sep and key=="out_time_us":
                            measured=progress_time_us(value)
                            if measured is None:
                                continue
                            with state_lock:
                                state["last_encoded_us"]=measured
                                state["progress"]=min(85,5+80*measured/(plan["duration"]*1000000))
                except Exception:
                    fault.set()
                finally:
                    proc.stdout.close()
            def error_reader():
                count=0
                try:
                    while True:
                        raw=proc.stderr.read(4096)
                        if not raw:
                            break
                        count+=len(raw)
                        diagnostics.extend(raw[:max(0,262144-len(diagnostics))])
                        if count>262144:
                            raise ValueError("Encoder diagnostic limit.")
                except Exception:
                    fault.set()
                finally:
                    proc.stderr.close()
            for attempt_index,(encoder_name,codec_args) in enumerate([] if joined else codec_options):
                argv=base_argv+codec_args+tail
                fault.clear()
                del diagnostics[:]
                if output.exists():
                    output.unlink()
                proc=subprocess.Popen(argv,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,shell=False,creationflags=_NO_WINDOW,bufsize=0)
                readers=[threading.Thread(target=f,daemon=True) for f in (progress_reader,error_reader)]
                for reader in readers:
                    reader.start()
                deadline=time.monotonic()+3600
                while proc.poll() is None:
                    check()
                    if fault.is_set() or time.monotonic()>deadline:
                        raise ValueError("Encoder timeout or pipe failure.")
                    stop.wait(.1)
                for reader in readers:
                    reader.join(3)
                failed=bool(proc.returncode or fault.is_set() or any(r.is_alive() for r in readers))
                encoder_attempts.append(dict(encoder=encoder_name,ok=not failed,
                    exit_code=proc.returncode,diagnostic=encoder_diagnostic(bytes(diagnostics),proc.returncode)))
                if not failed:
                    break
                # A listed hardware encoder may be absent on this PC; try the next one.
                if attempt_index+1<len(codec_options):
                    check()
                    continue
                raise ValueError("Managed encoder rejected original timeline.")
            with state_lock:
                state["encoder_attempts"]=encoder_attempts
            check()
            verified_sources(final=True)
            if not joined:
                verify_text_resources(job["request"],text_plan["resources"],folder,check)
            verified_at=int(time.time()*1000)
            for source in sources:
                source["verified_after"]=verified_at
            with state_lock:
                state.update(phase="uploading",progress=87)
            aid=uuid.uuid4().hex
            rows=[]; whole=hashlib.sha256(); total=0
            size=output.stat().st_size
            if size < 64:
                raise ValueError("Encoded output is empty or incomplete.")
            with output.open("rb") as stream:
                while True:
                    check()
                    raw=stream.read(_CHUNK)
                    if not raw:
                        break
                    path="assets/"+aid+"/"+str(len(rows))+".bin"
                    data.put_file(path,raw)
                    rows.append(dict(index=len(rows),path=path,size=len(raw),sha256=hashlib.sha256(raw).hexdigest()))
                    whole.update(raw);total+=len(raw)
            check()
            if total!=size or output.stat().st_size!=size:
                raise ValueError("Output changed during persistence.")
            asset=dict(id=aid,project_id=job["project_id"],mime={"mov":"video/quicktime","mp4":"video/mp4"}.get(container,"video/webm"),
                name="render-"+job["id"]+"."+container,size=size,sha256=whole.hexdigest(),
                status="ready",chunks=rows,chunk_count=len(rows),chunk_bytes=_CHUNK,
                created=int(time.time()*1000),render_transport=("ordinary-faststart-"+container if container in ("mov","mp4") else "ordinary-webm"),
                submission_compatibility=("unattested" if container=="mov" else "not-applicable"),local_output_path=str(output),
                encoder_attempts=encoder_attempts,
                provenance=dict(job_id=job["id"],attempt_token=token,
                    request_sha256=job["request"]["sha256"],original_sources=sources,
                    composition_renderer=plan["renderer"],filter_graph_sha256=hashlib.sha256(
                        plan["filter_complex"].encode("utf-8")).hexdigest(),
                    frame_count=plan["frame_count"],sample_count=plan["sample_count"],
                    text_observations=text_plan["observations"],text_resource_integrity=text_proof,
                    encoder=next((a["encoder"] for a in encoder_attempts if a.get("ok")),None),
                    parts=dict(count=joined["parts"],reused=joined["reused"]) if joined else dict(count=1,reused=0,why=str((undivided or [""])[-1])[:80]),
                    panel_independent=True))
            data.put("asset."+aid,asset)
            api.changeset.record(command="imk_render_background_start",kind="asset",ident=aid,
                facet="manifest",before=None,inverse=[],slot=api.plugin_id+"://asset/"+aid+"/manifest")
            with state_lock:
                state.update(phase="verifying",progress=92)
            # Refresh observations after long encoding before the independent decoder.
            refreshed=runtime_status()
            if not refreshed.get("decoder_available") or not refreshed.get("ffprobe_available"):
                raise ValueError("Independent decoder unavailable.")
            verified_sources(final=True)
            checked=actions["imk_render_complete"](job["id"],executor,token,aid)
            if not checked.get("ok"):
                raise ValueError("Independent artifact verification failed.")
        except InterruptedError:
            # Cancellation/scope/lease loss is authoritative; never revive a job.
            pass
        except Exception as exc:
            try:
                check()
                # Store code locations, never private paths, command arguments or media data.
                frames=traceback.extract_tb(exc.__traceback__)
                current=data.get("job."+job["id"])
                # The plugin's own sentence (no paths: they are scrubbed) says what to fix.
                detail=re.sub(r"[A-Za-z]:[\\/][^'\"\n]*","[path]",str(exc))[:240] if isinstance(exc,(ValueError,InterruptedError)) else ""
                current["renderer_failure"]=dict(exception_type=type(exc).__name__,missing_module=missing_dependency(exc),detail=detail,
                    frames=[dict(module=Path(f.filename).name,function=f.name,line=f.lineno) for f in frames[-8:]],
                    phase=state["phase"],encoder=encoder_diagnostic(bytes(diagnostics),proc.returncode if proc else None))
                data.put("job."+job["id"],current)
                actions["imk_render_fail"](job["id"],executor,token,"source_moved" if isinstance(exc,OriginalMoved) else "render_failed")
            except Exception:
                pass
        finally:
            stop.set()
            if proc and proc.poll() is None:
                try:
                    proc.kill();proc.wait(3)
                except Exception:
                    pass
            for reader in readers:
                reader.join(3)
            heartbeat.join(4)
            if graph_context is not None:
                try:
                    graph_context.__exit__(None,None,None)
                except OSError:
                    pass
            if stored_dir[0] is not None:
                shutil.rmtree(stored_dir[0],ignore_errors=True)
            with _LOCK:
                _ACTIVE.discard(job["id"])
            _SLOT.release()

    def saved_record():
        record=data.get("export.saved")
        return record if isinstance(record,dict) else {}

    def imk_export_folder(folder=""):
        """Read or set the folder finished exports are copied to (default: Videos\\Island Media Kit)."""
        try:
            if folder:
                path=Path(str(folder)).expanduser()
                if not path.is_absolute():
                    raise ValueError("Give a full folder path, for example D:\\Videos\\Trailers.")
                path.mkdir(parents=True,exist_ok=True)
                data.put("export.folder",dict(path=str(path),updated=int(time.time()*1000)))
            stored=(data.get("export.folder") or {}).get("path")
            current=Path(stored) if stored else default_export_folder()
            return dict(ok=True,folder=str(current),default=str(default_export_folder()),custom=bool(stored))
        except (OSError,ValueError) as exc:
            return dict(ok=False,code="folder_unavailable",error=str(exc) if isinstance(exc,ValueError) else "That folder cannot be created or written.")

    def imk_export_save(job_id="", folder="", filename=""):
        """Copy a finished, verified export into a folder (default: the chosen export folder) and return its path.
        Saving the same job to the same folder again returns the existing copy."""
        try:
            got=actions["imk_render_get"](job_id)
            if not got.get("ok"):
                return got
            job=got["item"]
            if job["status"]!="succeeded" or not job.get("outputs"):
                return dict(ok=False,code="not_finished",error="This export has not finished yet.")
            output=job["outputs"][0]
            asset=data.get("asset."+str(output.get("asset_ref"))) or {}
            local=asset.get("local_output_path")
            if not local or not Path(local).is_file() or Path(local).stat().st_size!=int(asset.get("size") or -1):
                return dict(ok=False,code="output_missing",error="The finished file is no longer in the render cache; export it again.")
            if folder:
                # A one-off destination; the remembered export folder stays as it is.
                target_dir=Path(str(folder)).expanduser()
                if not target_dir.is_absolute():
                    return dict(ok=False,code="folder_unavailable",error="Give a full folder path, for example D:\\Videos\\Trailers.")
            else:
                chosen=imk_export_folder()
                if not chosen.get("ok"):
                    return chosen
                target_dir=Path(chosen["folder"])
            target_dir.mkdir(parents=True,exist_ok=True)
            record=saved_record(); previous=record.get(job["id"])
            if previous and Path(previous).is_file() and Path(previous).parent==target_dir and Path(previous).stat().st_size==asset["size"]:
                return dict(ok=True,path=previous,folder=str(target_dir),size=asset["size"],already=True)
            project=core.get_project(job["project_id"]) or {}
            sequence=next((q for q in (project.get("video") or {}).get("seqs",[]) if q.get("id")==job["sequence_id"]),{})
            out=job["request"]["output"]
            ext={"mov":".mov","mp4":".mp4"}.get(out.get("container"),".webm")
            base=safe_name(filename) if filename else safe_name(" - ".join(x for x in (project.get("name"),sequence.get("name"),str(min(int(out["width"]),int(out["height"])))+"p") if x))
            if base.lower().endswith(ext):
                base=base[:-len(ext)]
            target=target_dir/(base+ext); n=2
            while target.exists():
                target=target_dir/(base+" ("+str(n)+")"+ext); n+=1
            part=target.with_name(target.name+".part")
            shutil.copyfile(local,part)
            if part.stat().st_size!=asset["size"]:
                part.unlink(missing_ok=True)
                return dict(ok=False,code="copy_failed",error="The copy came out a different size; try again.")
            part.replace(target)
            record[job["id"]]=str(target)
            if len(record)>200:
                for key in list(record)[:len(record)-200]:
                    record.pop(key,None)
            data.put("export.saved",record)
            # One named doc per saved file, so ducky_find("promo") answers with the file itself.
            # export. is data_local: a path on this PC never syncs to a team.
            data.put("export.file."+job["id"],dict(name=target.name,path=str(target),project_id=job["project_id"],
                     sequence_id=job["sequence_id"],size=asset["size"],created=int(time.time()*1000)))
            return dict(ok=True,path=str(target),folder=str(target_dir),size=asset["size"],already=False)
        except OSError:
            return dict(ok=False,code="copy_failed",error="The export could not be written to that folder. Pick another folder.")

    def imk_export_reveal(path=""):
        """Open File Explorer at a file this plugin saved (only paths returned by imk_export_save)."""
        if not path or str(path) not in saved_record().values() or not Path(str(path)).is_file():
            return dict(ok=False,code="unknown_file",error="Only files saved by an export can be shown.")
        try:
            if sys.platform.startswith("linux"):
                # ponytail: opens the folder; selecting the file needs the FileManager1 D-Bus call.
                subprocess.Popen(["xdg-open",str(Path(str(path)).parent)],creationflags=_NO_WINDOW)
                return dict(ok=True)
            if sys.platform=="darwin":
                subprocess.Popen(["open","-R",str(Path(str(path)))],creationflags=_NO_WINDOW)  # Finder, file selected
                return dict(ok=True)
            subprocess.Popen(["explorer","/select,",str(Path(str(path)))],creationflags=_NO_WINDOW)
            return dict(ok=True)
        except OSError:
            return dict(ok=False,code="explorer_unavailable",error="File Explorer could not be opened.")

    return {"imk_render_background_start":imk_render_background_start,"imk_export_folder":imk_export_folder,
            "imk_export_save":imk_export_save,"imk_export_reveal":imk_export_reveal}
