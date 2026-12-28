"""Bounded, cancellable FFmpeg visual cut detection on linked originals."""
from __future__ import annotations
import copy
import math
import re
import threading
import time
import uuid
from .linked import resolve_linked_source, _process, _SLOTS
from ..render.runtime import _helper, runtime_status

MAX_CUTS = 4096
STAMP = re.compile(r"pts_time:([0-9.eE+-]+)")
SCORE = re.compile(r"lavfi.scene_score=([0-9.eE+-]+)")

def detect(executable, path, check, threshold=.3, progress=None, start=0, end=0):
    """Inspect consecutive scaled frames; retain at most 4096 cut timestamps.

    start/end bound the analysed window in source seconds (end 0 = to the end), so a
    trailer's used range of a multi-hour capture is analysed instead of the whole file.
    """
    cuts=[]; stamp=[None]; truncated=[False]
    def consume(line):
        match=STAMP.search(line)
        if match: stamp[0]=float(match.group(1))
        match=SCORE.search(line)
        if not match or stamp[0] is None: return
        seconds=stamp[0]; score=float(match.group(1)); stamp[0]=None
        if not math.isfinite(seconds) or not math.isfinite(score) or seconds <= 0 or score <= threshold: return
        if cuts and seconds <= cuts[-1]["seconds"]: return
        if len(cuts) >= MAX_CUTS: truncated[0]=True; return
        cuts.append(dict(seconds=seconds,score=score))
    filters=("scale=320:180:force_original_aspect_ratio=decrease,"
             # The first frame always passes: FFmpeg fails on footage without a single cut otherwise.
             "select='gt(scene,"+str(threshold)+")+eq(n,0)',metadata=print:file=-")
    window=[]
    if start>0: window+=["-ss",str(start)]
    if end>0: window+=["-to",str(end)]
    argv=[str(executable),"-nostdin","-hide_banner","-v","error","-xerror",
          "-progress","pipe:2","-protocol_whitelist","file,pipe",*window,"-i",str(path),
          "-map","0:v:0","-vf",filters,"-an","-fps_mode","vfr","-f","null","-"]
    if start>0:
        # Output timestamps restart at zero after an input seek; report source seconds.
        base=start
        original_consume=consume
        def consume(line):
            match=STAMP.search(line)
            if match:
                line=line.replace(match.group(0),"pts_time:"+repr(float(match.group(1))+base))
            original_consume(line)
        base_progress=progress
        progress=(lambda seconds: base_progress(seconds+base)) if base_progress else None
    _process(argv,check,on_line=consume,progress=progress)
    return dict(cuts=cuts,truncated=truncated[0],algorithm="ffmpeg_scene",start=start,end=end,
                threshold=threshold,analysis_width_max=320,analysis_height_max=180,
                timestamp_origin="decoded_pts",max_cuts=MAX_CUTS,
                claim="Visual frame changes; no semantic content interpretation.")

SAMPLE_W, SAMPLE_H, SAMPLE_FPS = 64, 36, 4

def survey(executable, path, check, folder, start, length, threshold=.3, text_every=0, progress=None):
    """One decode of start..start+length: cuts at the native rate, small grey samples for
    movement (4 a second) and, with text_every, a still every so many seconds to read text on.

    Returns dict(cuts=[{seconds,score}], samples=Path, stills=[(seconds, Path)]) in source
    seconds; the files live in folder, which belongs to the caller."""
    cuts=[]; stamp=[None]
    def consume(line):
        match=STAMP.search(line)
        if match: stamp[0]=float(match.group(1))
        match=SCORE.search(line)
        if not match or stamp[0] is None: return
        seconds, score = stamp[0], float(match.group(1)); stamp[0]=None
        if math.isfinite(seconds) and math.isfinite(score) and seconds>0 and score>threshold and len(cuts)<MAX_CUTS:
            cuts.append(dict(seconds=start+seconds,score=min(1.,score)))
    # fps with round=up: output n is the last frame shown at or before n/fps, gaps are filled.
    graph=("[0:v:0]split="+("3" if text_every else "2")+"[a][b]"+("[c]" if text_every else "")
           +";[a]scale=320:180:force_original_aspect_ratio=decrease,select='gt(scene,"+str(threshold)
           +")+eq(n,0)',metadata=print:file=-[cuts]"
           +";[b]scale="+str(SAMPLE_W)+":"+str(SAMPLE_H)+":flags=area,format=gray,fps="
           +str(SAMPLE_FPS)+":start_time=0:round=up[small]")
    samples=folder/"samples.gray"
    argv=[str(executable),"-nostdin","-hide_banner","-v","error","-y","-progress","pipe:2",
          "-protocol_whitelist","file,pipe","-ss",str(start),"-t",str(length),"-i",str(path)]
    if text_every:
        graph+=";[c]fps=1/"+str(text_every)+":start_time=0:round=up,scale='min(1600,iw)':-2[still]"
    argv+=["-filter_complex",graph,"-map","[cuts]","-fps_mode","vfr","-f","null","-",
           "-map","[small]","-f","rawvideo",str(samples)]
    if text_every:
        argv+=["-map","[still]","-c:v","mjpeg","-q:v","3","-f","image2","-start_number","0",
               str(folder/"still-%05d.jpg")]
    _process(argv,check,on_line=consume,
             progress=(lambda seconds: progress(start+seconds)) if progress else None)
    stills=[(start+int(p.stem[6:])*text_every,p) for p in sorted(folder.glob("still-*.jpg"))]
    return dict(cuts=cuts,samples=samples,stills=stills)

def build(api, core):
    data=api.data; lock=threading.RLock(); active=set()
    def token():
        s=data.scope()
        return s.get("kind"),(s.get("spaceId") or s.get("teamId"))
    def eligible():
        s=data.scope()
        return not s.get("readOnly")
    def save(job, command, before=None):
        data.put("shots."+job["id"],copy.deepcopy(job))
        inverse=(dict(command="imk_shots_start",params=dict(project_id=job["project_id"],
            media_id=job["media_id"],threshold=job["threshold"],start=job.get("start",0),end=job.get("end",0))) if before else
            dict(command="imk_shots_cancel",params=dict(job_id=job["id"])))
        api.changeset.record(command=command,kind="shot_analysis",ident=job["id"],
            facet="job",before=before,
            inverse=[inverse],
            slot=api.plugin_id+"://shot_analysis/"+job["id"]+"/job")
    def run(jid,scope):
        acquired=False; job={}; asset={}
        def check():
            if token()!=scope or not eligible() or not api.is_enabled():
                raise ValueError("Analysis scope unavailable.")
            current=data.get("shots."+jid)
            if not current or current.get("status")=="cancelled": raise ValueError("Analysis cancelled.")
            project=core.get_project(job["project_id"])
            if not project or not any(m.get("id")==job["media_id"] and m.get("asset_ref")==asset["id"]
                for m in project.get("video",{}).get("media",[])):
                raise ValueError("Source removed.")
            resolve_linked_source(data,asset)
        def update(**fields):
            with lock:
                check(); job.update(fields,updated=int(time.time()*1000))
                data.put("shots."+jid,copy.deepcopy(job))
        try:
            if token()!=scope: return
            job=data.get("shots."+jid) or {}
            asset=data.get("asset."+job["asset_id"]) or {}
            check()
            while not _SLOTS.acquire(timeout=.2): check()
            acquired=True
            if not runtime_status().get("available"): raise ValueError("Managed runtime unavailable.")
            pair=_helper()[0]()
            update(status="running")
            last=[0]
            def progress(seconds):
                if time.monotonic()-last[0]>1:
                    update(processed_seconds=seconds);last[0]=time.monotonic()
            result=detect(pair[0],resolve_linked_source(data,asset),check,job["threshold"],progress,
                start=float(job.get("start",0) or 0),end=float(job.get("end",0) or 0))
            update(status="completed",result=result)
        except Exception as exc:
            with lock:
                current=data.get("shots."+jid) if token()==scope and eligible() else None
                if current and current.get("status")!="cancelled":
                    current.update(status="failed",failure_type=type(exc).__name__,
                        error="Visual shot analysis failed; original media was unchanged.")
                    data.put("shots."+jid,current)
        finally:
            if acquired: _SLOTS.release()
            with lock: active.discard(jid)
    def imk_shots_start(project_id="",media_id="",threshold=.3,start=0,end=0):
        """Queue visual shot detection on a ready linked video (optionally only start..end source seconds); poll imk_shots_get."""
        try:
            if not eligible(): raise ValueError("A writable copy is required.")
            if isinstance(threshold,bool) or not isinstance(threshold,(int,float)) or not math.isfinite(threshold) or not .01<=threshold<=.99:
                raise ValueError("Threshold must be 0.01 through 0.99.")
            for value in (start,end):
                if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or value<0 or value>86400*7:
                    raise ValueError("Start and end must be nonnegative source seconds.")
            if end and end<=start: raise ValueError("End must follow start.")
            pid=core.safe_id(project_id);mid=core.safe_id(media_id)
            project=core.get_project(pid)
            row=next((m for m in (project or {}).get("video",{}).get("media",[]) if m.get("id")==mid),None)
            asset=data.get("asset."+str((row or {}).get("asset_ref","")))
            if not asset or asset.get("status")!="ready" or not asset.get("mime","").startswith("video/"):
                raise ValueError("Choose a ready linked video.")
            resolve_linked_source(data,asset)
            with lock:
                if len(active)>=16: raise ValueError("Analysis queue is full.")
                jid=uuid.uuid4().hex
                job=dict(id=jid,project_id=pid,media_id=mid,asset_id=asset["id"],
                    source_sha256=asset["sha256"],status="queued",threshold=float(threshold),
                    start=float(start),end=float(end),
                    processed_seconds=0,created=int(time.time()*1000))
                save(job,"imk_shots_start");active.add(jid)
                try: threading.Thread(target=run,args=(jid,token()),daemon=True).start()
                except Exception:
                    active.discard(jid);job.update(status="failed",error="Analysis worker unavailable.")
                    data.put("shots."+jid,job)
                return dict(ok=True,item=job)
        except (ValueError,KeyError): return dict(ok=False,code="shot_source_unavailable",error="Choose a ready linked video in a writable copy and a threshold from 0.01 through 0.99.")
        except Exception: return dict(ok=False,code="shot_start_failed")
    def imk_shots_get(job_id=""):
        """Read measured cut timestamps and background visual-analysis status."""
        try:
            job=data.get("shots."+core.safe_id(job_id))
            return dict(ok=True,item=copy.deepcopy(job)) if job else dict(ok=False,code="not_found")
        except Exception: return dict(ok=False,code="analysis_unavailable")
    def imk_shots_cancel(job_id=""):
        """Cancel queued/running visual analysis; completed evidence remains unchanged."""
        try:
            if not eligible(): return dict(ok=False,code="local_scope_required")
            with lock:
                job=data.get("shots."+core.safe_id(job_id))
                if not job: return dict(ok=False,code="not_found")
                if job["status"] in ("queued","running"):
                    before=copy.deepcopy(job)
                    job.update(status="cancelled")
                    save(job,"imk_shots_cancel",before)
                return dict(ok=True,item=job)
        except Exception: return dict(ok=False,code="analysis_unavailable")
    return {f.__name__:f for f in (imk_shots_start,imk_shots_get,imk_shots_cancel)}
