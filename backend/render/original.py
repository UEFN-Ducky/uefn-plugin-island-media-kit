"""Background original decode for export-only canvas hydration; never preview input."""
from __future__ import annotations
import copy
import hashlib
import math
import subprocess
import threading
import time
import uuid
from ..media.linked import linked_input, resolve_linked_source
from .runtime import _helper, _NO_WINDOW
from .spec import digest
from .identity import frozen_stat_matches
from .verifier import _scope

_CHUNK = 8 * 1024 * 1024
_LIMIT = 64 * 1024 * 1024
_SLOTS = threading.BoundedSemaphore(2)

def build(api, core):
    data = api.data
    active = set()
    active_sources = set()
    lock = threading.RLock()

    def context(job_id, executor, attempt_token, media_id):
        job = data.get("job."+core.safe_id(job_id))
        scope = data.scope()
        identity = dict(kind=scope.get("kind"), teamId=(scope.get("spaceId") or scope.get("teamId")))
        if (not isinstance(job, dict) or job.get("scope_identity") != identity
                or job.get("status") != "running" or job.get("cancel_requested")
                or job.get("executor") != executor or job.get("attempt_token") != attempt_token
                or job.get("lease_until", 0) <= int(time.time()*1000)
                or scope.get("readOnly")):
            raise ValueError("Original decode requires the current scoped render attempt.")
        media = next((m for m in job["request"]["media"] if m.get("id") == media_id), None)
        if (not media or media.get("source_kind") != "linked"
                or media.get("ingest_status") != "ready" or media.get("metadata_verified") is not True):
            raise ValueError("Frozen original media is not ready.")
        asset = data.get("asset."+media["asset_ref"])
        if (not isinstance(asset, dict) or asset.get("status") != "ready"
                or asset.get("id") != media["asset_ref"] or asset.get("storage") != "linked"
                or asset.get("linked_source_id") != media.get("linked_source_id")
                or not frozen_stat_matches(asset.get("source_stat"),media.get("source_stat"))
                or asset.get("sha256") != media.get("sha256")
                or asset.get("id") == media.get("proxy_asset_ref")):
            raise ValueError("Original identity differs from the frozen source.")
        resolve_linked_source(data, asset, wait=True)
        return job, media, asset

    def session_key(job, media):
        return "original."+digest(dict(job_id=job["id"], attempt_token=job["attempt_token"],
            request_sha256=job["request"]["sha256"], media_id=media["id"]))

    def verify_original(asset, check, progress):
        adapter, manifest = linked_input(data, asset)
        whole = hashlib.sha256()
        total = 0
        last_report = 0.0
        for row in manifest["chunks"]:
            check()
            raw = adapter.get_file(row["path"])
            if (not isinstance(raw, bytes) or len(raw) != row["size"]
                    or hashlib.sha256(raw).hexdigest() != row["sha256"]):
                raise ValueError("Original chunk hash changed.")
            whole.update(raw)
            total += len(raw)
            if time.monotonic()-last_report >= 1:
                progress(total,asset["size"])
                last_report = time.monotonic()
        progress(total,asset["size"])
        check()
        if total != asset["size"] or whole.hexdigest() != asset["sha256"]:
            raise ValueError("Original full hash changed.")

    def decode(argv, check):
        buffers = [bytearray(), bytearray()]
        fault = threading.Event()
        proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, shell=False, creationflags=_NO_WINDOW, bufsize=0)
        def drain(stream, out, limit):
            try:
                while True:
                    raw = stream.read(65536)
                    if not raw:
                        break
                    check()
                    if len(out)+len(raw) > limit:
                        raise ValueError("Decoded segment exceeds memory bound.")
                    out.extend(raw)
            except Exception:
                fault.set()
                proc.kill()
            finally:
                stream.close()
        workers = [threading.Thread(target=drain, args=(s,b,n), daemon=True)
            for s,b,n in ((proc.stdout,buffers[0],_LIMIT),(proc.stderr,buffers[1],262144))]
        for worker in workers:
            worker.start()
        deadline = time.monotonic()+60
        try:
            while proc.poll() is None:
                check()
                if fault.is_set() or time.monotonic() >= deadline:
                    raise ValueError("Original decode failed or timed out.")
                fault.wait(.05)
            for worker in workers:
                worker.join(3)
            if fault.is_set() or proc.returncode or any(w.is_alive() for w in workers):
                raise ValueError("Managed original decoder rejected the segment.")
            check()
            return bytes(buffers[0])
        finally:
            if proc.poll() is None:
                proc.kill()
            proc.wait(3)
            for worker in workers:
                worker.join(3)

    def run(ident, params, scope):
        result = data.get("sourcejob."+ident)
        jid, executor, token, mid, kind, start, duration = params
        def check():
            if _scope(data) != scope or not api.is_enabled():
                raise ValueError("Original decode scope changed.")
            return context(jid, executor, token, mid)
        acquired = False
        source_key = (jid, token, mid)
        def progress(done,total):
            check()
            result.update(verified_bytes=done,total_bytes=total,progress=done/total)
            data.put("sourcejob."+ident,result)
        try:
            while not _SLOTS.acquire(timeout=.1):
                check()
            acquired = True
            job, media, asset = check()
            skey = session_key(job, media)
            result.update(status="running", phase="hashing" if kind in ("prepare","finalize") else "decoding")
            data.put("sourcejob."+ident, result)
            session = data.get(skey)
            if kind in ("prepare", "finalize"):
                if kind == "finalize" and (not session or session.get("finalized")
                        or (session.get("decoded_segments",0)<1
                            and session.get("original_stream_resolved") is not True)):
                    raise ValueError("Consume original transport before finalization.")
                verify_original(asset, check, progress)
                session = dict(session if kind=="finalize" else {}, job_id=jid, media_id=mid,
                    request_sha256=job["request"]["sha256"], asset_ref=asset["id"],
                    sha256=asset["sha256"], source_stat=copy.deepcopy(asset["source_stat"]),
                    verified_at=int(time.time()*1000), finalized=kind=="finalize")
                check()
                data.put(skey, session)
                result.update(status="completed", phase="verified", progress=1, original=session)
            else:
                if not session or session.get("finalized") or session.get("sha256") != asset["sha256"]:
                    raise ValueError("Prepare a verified original decode session first.")
                binaries, _ = _helper()
                pair = binaries()
                if not pair:
                    raise ValueError("Managed decoder is unavailable.")
                path = resolve_linked_source(data, asset, wait=True)
                from .graph import source_decoder
                argv = [str(pair[0]), "-nostdin", "-hide_banner", "-v", "error", "-xerror",
                    * (["-ss", str(start)] if kind == "audio" else []),
                    *(source_decoder(media) if kind == "frame" else []),
                    "-protocol_whitelist", "file,pipe", "-i", str(path)]
                if kind == "frame":
                    if not 0 < int(media.get("w",0))*int(media.get("h",0))*4 <= _LIMIT:
                        raise ValueError("Original frame exceeds the64MiB decoded bound.")
                    from .sampling import frame_filter
                    argv += ["-map","0:v:0","-vf",frame_filter(start),
                        "-frames:v","1","-fps_mode","passthrough","-an",
                        "-c:v","png","-f","image2pipe","pipe:1"]
                    mime = "image/png"
                else:
                    argv += ["-map","0:a:0","-vn","-t",str(duration),"-ar","48000","-ac","2",
                        "-c:a","pcm_s16le","-f","s16le","pipe:1"]
                    mime = "application/x-imk-pcm-s16le"
                raw = decode(argv, check)
                if (not raw or (kind=="frame" and not raw.startswith(b"\x89PNG\r\n\x1a\n"))
                        or (kind=="audio" and len(raw)%4)):
                    raise ValueError("Original decoder returned an invalid segment.")
                aid = uuid.uuid4().hex
                rows = []
                for offset in range(0,len(raw),_CHUNK):
                    check()
                    part = raw[offset:offset+_CHUNK]
                    location = "assets/"+aid+"/"+str(len(rows))+".bin"
                    data.put_file(location, part)
                    rows.append(dict(index=len(rows),path=location,size=len(part),
                        sha256=hashlib.sha256(part).hexdigest()))
                provenance = dict(job_id=jid, request_sha256=job["request"]["sha256"],
                    original_asset_ref=asset["id"], original_sha256=asset["sha256"],
                    source_stat=asset["source_stat"], media_id=mid, kind=kind,
                    start=start, duration=duration if kind=="audio" else None,
                    original_width=media.get("w"),original_height=media.get("h"))
                artifact = dict(id=aid,project_id=job["project_id"],name="original-"+kind,
                    mime=mime,size=len(raw),sha256=hashlib.sha256(raw).hexdigest(),chunks=rows,
                    chunk_count=len(rows),chunk_bytes=_CHUNK,status="ready",
                    purpose="render_intermediate" if kind=="audio" else "render_source_frame",
                    created=int(time.time()*1000),provenance=provenance)
                check()
                data.put("asset."+aid,artifact)
                api.changeset.record(command="imk_render_source_decode",kind="asset",ident=aid,
                    facet="manifest",before=None,inverse=[],slot=api.plugin_id+"://asset/"+aid+"/manifest")
                session = data.get(skey)
                session["decoded_segments"] = int(session.get("decoded_segments",0))+1
                session["last_decode_at"] = int(time.time()*1000)
                data.put(skey,session)
                result.update(status="completed",phase="decoded",progress=1,asset_ref=aid,provenance=provenance,
                    decoded_samples=len(raw)//4 if kind=="audio" else None, sample_rate=48000 if kind=="audio" else None)
            result["finished_at"] = int(time.time()*1000)
            check()
            data.put("sourcejob."+ident,result)
        except Exception:
            if _scope(data)==scope and api.is_enabled() and not data.scope().get("readOnly"):
                code = "original_verification_failed" if kind in ("prepare","finalize") else "original_decode_failed"
                try:
                    context(jid,executor,token,mid)
                except Exception:
                    code = "original_or_attempt_unavailable"
                result.update(status="failed",phase="failed",code=code,
                    error="Original changed, decode failed, or render attempt ended.",
                    finished_at=int(time.time()*1000))
                data.put("sourcejob."+ident,result)
        finally:
            if acquired:
                _SLOTS.release()
            with lock:
                active.discard(ident)
                active_sources.discard(source_key)

    def imk_render_source_decode(job_id="",executor="",attempt_token="",media_id="",kind="prepare",start=0,duration=0):
        """Queue original verification, full-resolution frame, or <=5s stereo PCM segment."""
        try:
            job_id,executor,media_id = map(core.safe_id,(job_id,executor,media_id))
            if isinstance(start,bool) or isinstance(duration,bool):
                raise ValueError("Source times must be numbers.")
            start,duration = float(start),float(duration)
            if (kind not in ("prepare","frame","audio","finalize") or not math.isfinite(start)
                    or not math.isfinite(duration) or start<0 or duration<0):
                raise ValueError("Invalid original decode request.")
            job,media,asset = context(job_id,executor,attempt_token,media_id)
            if kind in ("frame","audio") and (start >= float(media["duration"])
                    or (kind=="audio" and (not 0<duration<=5 or start+duration>float(media["duration"])+.000001))):
                raise ValueError("Original segment is outside decoded source bounds.")
            if kind == "frame" and media.get("kind") not in ("video","image"):
                raise ValueError("A video/image source is required for frame decode.")
            if kind == "audio" and media.get("has_audio") is not True:
                raise ValueError("Verified source audio is required for segment decode.")
            if kind in ("frame","audio") and media.get("kind") != "image":
                clips = [c for c in job["request"]["sequence"]["clips"] if c.get("mediaId")==media_id]
                if not any(float(c.get("in",0)) <= start and
                    start+(duration if kind=="audio" else 0) <= float(c["out"])+.000001 for c in clips):
                    raise ValueError("Original segment is outside frozen clip trims.")
            with lock:
                source_key = (job_id,attempt_token,media_id)
                if source_key in active_sources:
                    return dict(ok=False,code="source_decode_busy",error="One request for this original is already pending.")
                if len(active)>=4:
                    return dict(ok=False,code="source_decode_busy",error="Four bounded source requests are pending.")
                ident = uuid.uuid4().hex
                result = dict(id=ident,job_id=job_id,media_id=media_id,kind=kind,status="queued",
                    executor=executor,attempt_token=attempt_token,
                    phase="queued",request_sha256=job["request"]["sha256"],created=int(time.time()*1000))
                data.put("sourcejob."+ident,result)
                active.add(ident)
                active_sources.add(source_key)
                params = (job_id,executor,attempt_token,media_id,kind,start,duration)
                try:
                    threading.Thread(target=run,args=(ident,params,_scope(data)),daemon=True).start()
                except Exception:
                    active.discard(ident)
                    active_sources.discard(source_key)
                    result.update(status="failed",phase="failed",code="source_worker_unavailable",
                        error="Original worker could not start.")
                    data.put("sourcejob."+ident,result)
                    return dict(ok=False,code="source_worker_unavailable",item=result)
                return dict(ok=True,item=result)
        except Exception:
            return dict(ok=False,code="original_decode_unavailable",error="Original decode needs ready frozen media and current attempt.")

    def imk_render_source_get(source_job_id=""):
        """Poll one scoped original decode result; no paths or source bytes returned."""
        try:
            item = data.get("sourcejob."+core.safe_id(source_job_id))
            if not item:
                return dict(ok=False,code="not_found")
            job = data.get("job."+item["job_id"])
            scope=data.scope()
            if not job or job.get("scope_identity") != dict(kind=scope.get("kind"),teamId=(scope.get("spaceId") or scope.get("teamId"))):
                raise ValueError("Source result belongs to another scope.")
            if (job.get("attempt_token") != item.get("attempt_token")
                    or job.get("executor") != item.get("executor") or job.get("status") != "running"
                    or job.get("cancel_requested") or job.get("lease_until",0)<=int(time.time()*1000)):
                return dict(ok=False,code="stale_attempt",
                    error="This original result belongs to an ended render attempt.")
            return dict(ok=True,item=item)
        except Exception:
            return dict(ok=False,code="source_decode_unavailable")

    def imk_render_source_url(job_id="",executor="",attempt_token="",media_id=""):
        """Resolve a verified ORIGINAL stream for export only; never a proxy URL."""
        try:
            job,media,asset = context(core.safe_id(job_id),core.safe_id(executor),
                attempt_token,core.safe_id(media_id))
            session = data.get(session_key(job,media))
            if (not session or session.get("finalized")
                    or session.get("sha256") != asset["sha256"]
                    or session.get("source_stat") != asset["source_stat"]
                    or session.get("asset_ref") != asset["id"]
                    or session.get("request_sha256") != job["request"]["sha256"]):
                return dict(ok=False,code="original_verification_required",
                    error="Complete original prepare verification before export hydration.")
            media_url = getattr(api,"media_url",None)
            if not callable(media_url):
                return dict(ok=False,code="next_build_required",
                    error="This host does not expose the committed original stream API.")
            path = resolve_linked_source(data,asset,wait=True)
            url = media_url(str(path))
            context(job["id"],executor,attempt_token,media["id"])
            if not isinstance(url,str):
                raise ValueError("Invalid host original stream response.")
            if not url:
                return dict(ok=True,playable=False,url="",fallback="bounded_original_decode",
                    media_id=media["id"],request_sha256=job["request"]["sha256"])
            session.update(original_stream_resolved=True,stream_resolved_at=int(time.time()*1000))
            data.put(session_key(job,media),session)
            return dict(ok=True,playable=True,url=url,media_id=media["id"],
                request_sha256=job["request"]["sha256"],original_asset_ref=asset["id"],
                original_sha256=asset["sha256"],source_stat=copy.deepcopy(asset["source_stat"]),
                original_width=media.get("w"),original_height=media.get("h"),
                duration=media.get("duration"),fps=media.get("fps"))
        except Exception:
            return dict(ok=False,code="original_stream_unavailable",
                error="Original stream could not be resolved for the current frozen attempt.")

    return {fn.__name__:fn for fn in (imk_render_source_decode,imk_render_source_get,imk_render_source_url)}

def original_provenance(data, job):
    """Require completed original hash verification around the export decode session."""
    rows = []
    for media in job["request"]["media"]:
        if media.get("source_kind") != "linked":
            continue
        key = "original."+digest(dict(job_id=job["id"],attempt_token=job["attempt_token"],
            request_sha256=job["request"]["sha256"],media_id=media["id"]))
        session = data.get(key)
        asset = data.get("asset."+media["asset_ref"])
        if (not isinstance(session,dict) or session.get("finalized") is not True
                or (session.get("decoded_segments",0)<1 and session.get("original_stream_resolved") is not True)
                or not isinstance(asset,dict)
                or asset.get("status")!="ready" or asset.get("sha256")!=media.get("sha256")
                or not frozen_stat_matches(asset.get("source_stat"),media.get("source_stat"))
                or session.get("sha256")!=media.get("sha256")
                or session.get("source_stat")!=asset.get("source_stat")
                or session.get("asset_ref")!=media.get("asset_ref")
                or session.get("request_sha256")!=job["request"]["sha256"]):
            raise ValueError("Export requires finalized original decode provenance.")
        resolve_linked_source(data,asset,wait=True)
        rows.append({k:session.get(k) for k in ("media_id","asset_ref","sha256","source_stat",
            "request_sha256","verified_at","decoded_segments","original_stream_resolved")})
    return rows
