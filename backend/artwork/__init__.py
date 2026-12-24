"""Artwork state/actions and real canvas executor transport; root owns registration."""
from __future__ import annotations
import copy
import functools
import hashlib
import time
import uuid
import traceback
from . import spec
from .assets import read_asset, image_info, persist_image
from . import composer

def build(api, core):
    data = api.data

    def guarded(fn):
        @functools.wraps(fn)
        def run(*args, **kwargs):
            try:
                return fn(*args, **kwargs)
            except (ValueError, PermissionError) as exc:
                return dict(ok=False, code="invalid_or_unavailable", error=str(exc))
            except Exception as exc:
                frames=traceback.extract_tb(exc.__traceback__)
                frame=frames[-1] if frames else None
                return dict(ok=False, code="artwork_error", error="Artwork execution failed.", diagnostic=dict(type=type(exc).__name__,function=frame.name if frame else "",line=frame.lineno if frame else 0))
        return run

    def project(pid):
        d = core.get_project(pid)
        if not d:
            raise ValueError("Project not found.")
        return d

    def asset_ref(pid, aid):
        row, raw = read_asset(data, core, aid)
        info = image_info(raw)
        decoded = composer.decode(raw)
        info["decode_verified"] = True
        info["transparent"] = decoded.getchannel("A").getextrema()[0] < 255
        if row["project_id"] != pid:
            # Duplicated projects may share immutable images.
            existing = project(pid)
            def contains(value):
                if isinstance(value,dict):
                    return value.get("asset_ref") == aid or any(contains(v) for v in value.values())
                if isinstance(value,list):
                    return any(contains(v) for v in value)
                return False
            if not contains(existing):
                raise ValueError("Image belongs to another project.")
        return dict(asset_ref=row["id"], **info, size=row["size"], sha256=row["sha256"])

    def invalidate(d):
        t = d["thumbs"]
        for k in ("out","crops","contrast"):
            t[k] = {}
        t.pop("render_fingerprint", None)
        d["preview"] = None
        return d

    def mutate(pid, rev, command, fn, origin):
        return core.mutate(pid, rev, command, fn, origin_id=origin)

    @guarded
    def imk_artwork_specs():
        """Read the six exact export sizes, preview size, adjustment defaults and source policy statements."""
        return dict(ok=True, specs=copy.deepcopy(spec.SPECS), adjustments=copy.deepcopy(spec.ADJ), limits=copy.deepcopy(spec.LIMITS), policy=list(spec.POLICY))

    @guarded
    def imk_artwork_get(project_id="", variant=""):
        """Read persisted current or A/B artwork settings; image bytes remain asset references."""
        d = project(project_id)
        v = variant or d.get("vCur","A")
        if v not in ("A","B"):
            raise ValueError("Variant must be A or B.")
        t = spec.variant_state(d,v)
        if t is None:
            raise ValueError("Variant does not exist.")
        return dict(ok=True, item=copy.deepcopy(t), variant=v, revision=d["revision"], fingerprint=spec.fingerprint(t))

    @guarded
    def imk_artwork_source(project_id="", asset_id="", name="", expected_revision=None, origin_id=""):
        """Use an uploaded PNG/JPEG source thumbnail; dimensions are read from actual bytes."""
        d = project(project_id)
        ref = asset_ref(d["id"],asset_id)
        def change(doc):
            doc["thumbs"].update(src=ref, srcName=name or data.get("asset."+ref["asset_ref"])["name"], srcW=ref["width"], srcH=ref["height"])
            return invalidate(doc)
        return mutate(project_id,expected_revision,"imk_artwork_source",change,origin_id)

    @guarded
    def imk_artwork_clear(project_id="", expected_revision=None, origin_id=""):
        """Clear source and derived output references; retained assets remain available for undo."""
        def change(d):
            d["thumbs"].update(src=None, srcName="", srcW=0, srcH=0)
            return invalidate(d)
        return mutate(project_id,expected_revision,"imk_artwork_clear",change,origin_id)

    @guarded
    def imk_artwork_override(project_id="", kind="", asset_id="", expected_revision=None, origin_id=""):
        """Set or clear own art/logo overrides from persisted image assets."""
        if kind not in ("art","logo","both"):
            raise ValueError("Override kind must be art, logo or both.")
        if kind == "both" and asset_id:
            raise ValueError("Clear both overrides, or set one image at a time.")
        ref = asset_ref(core.safe_id(project_id),asset_id) if asset_id else None
        def change(d):
            for k in (("ownArt","ownLogo") if kind == "both" else ("ownArt",) if kind == "art" else ("ownLogo",)):
                d["thumbs"][k] = ref
            return invalidate(d)
        return mutate(project_id,expected_revision,"imk_artwork_override",change,origin_id)

    @guarded
    def imk_artwork_box(project_id="", box=None, expected_revision=None, origin_id=""):
        """Set the normalized logo extraction/removal box used by the exact source compositor."""
        if not isinstance(box,dict) or set(box) != {"x","y","w","h"}:
            raise ValueError("Supply normalized x, y, w and h.")
        b = {k:spec.number(box[k],0,1) for k in box}
        if b["w"] < .05 or b["h"] < .04 or b["x"]+b["w"] > 1+1e-9 or b["y"]+b["h"] > 1+1e-9:
            raise ValueError("Logo box must stay inside the source image.")
        def change(d):
            d["thumbs"]["box"] = b
            return invalidate(d)
        return mutate(project_id,expected_revision,"imk_artwork_box",change,origin_id)

    @guarded
    def imk_artwork_adjust(project_id="", adjustments=None, reset=False, expected_revision=None, origin_id=""):
        """Set exposure, contrast, saturation, warmth, vignette, zoom, logo outline/shadow and offsets."""
        if type(reset) is not bool or not isinstance(adjustments or {},dict):
            raise ValueError("Supply adjustment fields and a boolean reset.")
        a = adjustments or {}
        if set(a) - set(spec.LIMITS):
            raise ValueError("Unknown source adjustment.")
        a = {k:spec.number(v,*spec.LIMITS[k]) for k,v in a.items()}
        def change(d):
            d["thumbs"]["adj"] = {**spec.ADJ, **({} if reset else d["thumbs"].get("adj",{})), **a}
            return invalidate(d)
        return mutate(project_id,expected_revision,"imk_artwork_adjust",change,origin_id)

    @guarded
    def imk_artwork_layout(project_id="", fields=None, expected_revision=None, origin_id=""):
        """Set source focal points, logo position/scale, lobby logo and background key threshold."""
        if not isinstance(fields,dict) or not fields:
            raise ValueError("Supply artwork layout fields.")
        allowed = {"focalL","focalP","focalLB","logoPos","logoScaleL","logoScaleP","lobbyLogo","keyBg","threshold"}
        if set(fields)-allowed:
            raise ValueError("Unknown artwork layout control.")
        f = copy.deepcopy(fields)
        for k,v in f.items():
            if k.startswith("focal"):
                if not isinstance(v,dict) or set(v) != {"x","y"}:
                    raise ValueError("Focal points need normalized x and y.")
                f[k] = {p:spec.number(n,0,1) for p,n in v.items()}
            elif k in ("lobbyLogo","keyBg"):
                if type(v) is not bool:
                    raise ValueError("Logo/key switches must be boolean.")
            elif k == "logoPos":
                if v not in ("top","bottom"):
                    raise ValueError("Logo position must be top or bottom.")
            else:
                f[k] = spec.number(v,0,255 if k=="threshold" else 100)
        def change(d):
            d["thumbs"].update(f)
            return invalidate(d)
        return mutate(project_id,expected_revision,"imk_artwork_layout",change,origin_id)

    @guarded
    def imk_artwork_overlay(project_id="", overlay_id="", fields=None, remove=False, expected_revision=None, origin_id=""):
        """Add/edit/remove a persisted text or image overlay for the canvas artwork executor."""
        oid = core.safe_id(overlay_id) if overlay_id else uuid.uuid4().hex[:16]
        if type(remove) is not bool or (not remove and not isinstance(fields,dict)):
            raise ValueError("Supply an overlay object or remove=true.")
        row = copy.deepcopy(fields or {})
        if not remove:
            if row.get("kind") not in ("text","image"):
                raise ValueError("Overlay kind must be text or image.")
            if set(row)-{"kind","text","font","weight","size","color","x","y","scale","rotation","opacity","asset_ref","outline","outlineColor","shadow"}:
                raise ValueError("Unknown overlay field.")
            if row["kind"] == "text":
                if not isinstance(row.get("text"),str) or not 1 <= len(row["text"]) <= 500:
                    raise ValueError("Text overlay needs 1 through 500 characters.")
                if row.get("font","Geist") not in ("Geist","Geist Mono","Anton","Bungee"):
                    raise ValueError("Use a bundled source font.")
            else:
                row["image"] = asset_ref(core.safe_id(project_id),row.pop("asset_ref",""))
            for k, bounds in {"x":(0,1),"y":(0,1),"scale":(.01,10),"rotation":(-360,360),"opacity":(0,1),"size":(1,512),"weight":(100,900),"outline":(0,50),"shadow":(0,100)}.items():
                if k in row:
                    spec.number(row[k],*bounds)
            row["id"] = oid
        def change(d):
            rows = d["thumbs"].get("overlays",[])
            rows = [x for x in rows if x.get("id") != oid]
            if not remove:
                rows.append(row)
            if len(rows) > 32:
                raise ValueError("At most 32 artwork overlays.")
            d["thumbs"]["overlays"] = rows
            return invalidate(d)
        return mutate(project_id,expected_revision,"imk_artwork_overlay",change,origin_id)

    @guarded
    def imk_artwork_variant(project_id="", variant="", remove_b=False, expected_revision=None, origin_id=""):
        """Switch/snapshot independent A/B artwork state, or remove B using reversible project changes."""
        if variant not in ("A","B") or type(remove_b) is not bool:
            raise ValueError("Choose variant A or B.")
        def change(d):
            cur = d.get("vCur","A")
            variants = d.get("variants",{})
            variants = copy.deepcopy(variants) if isinstance(variants,dict) else {}
            if remove_b:
                if cur == "B":
                    tgt = variants.get("A")
                    if tgt is None:
                        raise ValueError("Variant A snapshot is missing.")
                    d["thumbs"].update(copy.deepcopy(tgt))
                d.update(vCur="A", variants={})
            elif variant != cur:
                variants[cur] = spec.snapshot(d["thumbs"])
                tgt = variants.pop(variant,None) or spec.snapshot(d["thumbs"])
                d["thumbs"].update(copy.deepcopy(tgt))
                d.update(vCur=variant, variants=variants)
            d["preview"] = d["thumbs"].get("out",{}).get("preview")
            return d
        return mutate(project_id,expected_revision,"imk_artwork_variant",change,origin_id)

    def record_job(command, before, job):
        if data.scope().get("readOnly"):
            raise PermissionError("Plugin data scope is read-only.")
        # The changeset inverse carries the snapshot itself; no per-save history doc.
        data.put("artworkjob."+job["id"],job)
        api.changeset.record(command=command,kind="artwork_job",ident=job["id"],facet="record",before=before,
            inverse=[dict(command="imk_artwork_job_restore",params=dict(job_id=job["id"],snapshot=before))],
            slot=api.plugin_id+"://artwork_job/"+job["id"]+"/record")
        core.emit("imk_job_changed",dict(job_id=job["id"],project_id=job["project_id"],kind="artwork",status=job["status"]))

    @guarded
    def imk_artwork_render(project_id="", expected_revision=None, origin_id=""):
        """Create a canvas executor request; returns actual image refs only after imk_artwork_complete."""
        d = project(project_id)
        if expected_revision != d["revision"]:
            return dict(ok=False,code="revision_conflict",error="Reload before rendering artwork.",revision=d["revision"])
        t = d["thumbs"]
        # Own artwork plus own logo is a complete set without a source picture to cut them from.
        if not t.get("src") and not (t.get("ownArt") and t.get("ownLogo")):
            raise ValueError("Upload source artwork first.")
        for key in ("src","ownArt","ownLogo"):
            if t.get(key):
                asset_ref(d["id"],t[key]["asset_ref"])
        job = dict(id=uuid.uuid4().hex,kind="artwork",project_id=d["id"],source_revision=d["revision"],
                   variant=d.get("vCur","A"),fingerprint=spec.fingerprint(t),status="awaiting_executor",
                   created=int(time.time()*1000),request=dict(thumbs=spec.snapshot(t),specs=copy.deepcopy(spec.SPECS)),
                   origin_id=origin_id,outputs={})
        record_job("imk_artwork_render",None,job)
        event = dict(action="artwork.render",job_id=job["id"],project_id=d["id"],variant=job["variant"],
                     source_revision=d["revision"],fingerprint=job["fingerprint"],request=job["request"])
        core.emit("imk_action",event)
        return dict(ok=True,item=job,executor_event=event,ready=False)

    @guarded
    def imk_artwork_job_get(job_id=""):
        """Read artwork executor status and persisted output refs without treating a queued job as ready."""
        job = data.get("artworkjob."+core.safe_id(job_id))
        if not isinstance(job,dict):
            raise ValueError("Artwork job not found.")
        return dict(ok=True,item=job)

    @guarded
    def imk_artwork_job_restore(job_id="", snapshot=None):
        """Restore a scoped changeset artwork-job snapshot, or cancel a job creation."""
        jid = core.safe_id(job_id)
        before = data.get("artworkjob."+jid)
        if not isinstance(before,dict):
            raise ValueError("Artwork job not found.")
        job = dict(before,status="cancelled") if snapshot is None else copy.deepcopy(snapshot)
        if snapshot is not None and snapshot != data.get("artworkhistory."+jid+"."+hashlib.sha256(repr(snapshot).encode()).hexdigest()):
            raise ValueError("Only recorded job snapshots can be restored.")
        if not isinstance(job,dict) or job.get("id") != jid or job.get("project_id") != before["project_id"]:
            raise ValueError("Invalid artwork job snapshot.")
        record_job("imk_artwork_job_restore",before,job)
        return dict(ok=True,item=job)

    @guarded
    def imk_artwork_complete(job_id="", outputs=None, crops=None, contrast=None, expected_revision=None, origin_id=""):
        """Inspect persisted canvas PNG/JPEG bytes against every exact output spec before saving refs."""
        jid = core.safe_id(job_id)
        job = data.get("artworkjob."+jid)
        if not isinstance(job,dict) or job.get("status") not in ("awaiting_executor","succeeded"):
            raise ValueError("Artwork job is unavailable.")
        d = project(job["project_id"])
        if d.get("vCur","A") != job["variant"] or spec.fingerprint(d["thumbs"]) != job["fingerprint"]:
            return dict(ok=False,code="stale_artwork",error="Artwork inputs changed; request a new render.")
        if not isinstance(outputs,dict) or set(outputs) != set(spec.SPECS):
            raise ValueError("Return all six outputs and the real 384x216 preview as asset ids.")
        checked = {}
        for key, aid in outputs.items():
            aid = aid.get("asset_ref") if isinstance(aid,dict) else aid
            info = asset_ref(d["id"],aid)
            s = spec.SPECS[key]
            if any(info[k] != s[k] for k in ("width","height","mime")) or info["size"] > s["max_bytes"]:
                raise ValueError("Output "+key+" does not match its exact dimensions, MIME or size limit.")
            if key == "logo" and (not info["alpha"] or not info["transparent"]):
                raise ValueError("Logo PNG must carry an alpha channel.")
            checked[key] = dict(info,job_id=jid,fingerprint=job["fingerprint"],variant=job["variant"])
        def change(doc):
            doc["thumbs"].update(out={**checked,"sizes":{k:v["size"] for k,v in checked.items()}},
                                 crops=copy.deepcopy(crops or {}),contrast=copy.deepcopy(contrast or {}),
                                 render_fingerprint=job["fingerprint"])
            doc["preview"] = checked["preview"]
            return doc
        result = mutate(d["id"],expected_revision,"imk_artwork_complete",change,origin_id)
        if not result.get("ok"):
            return result
        finished = dict(job,status="succeeded",outputs=checked,updated=int(time.time()*1000),revision=result["revision"])
        record_job("imk_artwork_complete",job,finished)
        return dict(**result,outputs=checked,job=finished)

    @guarded
    def imk_artwork_runtime():
        """Read local image decoder/compositor availability without installing anything."""
        return composer.runtime()

    @guarded
    def imk_artwork_execute(job_id="", expected_revision=None, origin_id=""):
        """Produce and persist six actual native image exports plus preview for a current artwork job."""
        job = data.get("artworkjob."+core.safe_id(job_id))
        if not isinstance(job,dict) or job.get("status") != "awaiting_executor":
            raise ValueError("Artwork job is not awaiting execution.")
        d = project(job["project_id"])
        if expected_revision != d["revision"] or job["variant"] != d.get("vCur","A") or job["fingerprint"] != spec.fingerprint(d["thumbs"]):
            return dict(ok=False,code="stale_artwork",error="Artwork changed; request a current render.")
        available=composer.runtime()
        if not available.get("available"):
            return dict(ok=False,code="image_decoder_unavailable",error="Local image decoder unavailable; use the actual panel canvas executor.")
        images={}
        for key in ("src","ownArt","ownLogo"):
            ref=d["thumbs"].get(key)
            if ref:
                asset_ref(d["id"],ref["asset_ref"])
                _,raw=read_asset(data,core,ref["asset_ref"])
                images[key]=composer.decode(raw)
        for row in d["thumbs"].get("overlays",[]):
            if row.get("kind")=="image":
                ref=row["image"]
                asset_ref(d["id"],ref["asset_ref"])
                _,raw=read_asset(data,core,ref["asset_ref"])
                images["overlay:"+row["id"]]=composer.decode(raw)
        encoded,crops,contrast=composer.render(d["thumbs"],images)
        outputs={key:persist_image(api,core,d["id"],spec.filename(key,job["variant"],False),raw) for key,raw in encoded.items()}
        result=imk_artwork_complete(job_id=job_id,outputs=outputs,crops=crops,contrast=contrast,expected_revision=expected_revision,origin_id=origin_id)
        result["executor"]="native_pillow"
        result["pixel_parity"]="source_geometry; native filter rasterization differs from Canvas2D"
        return result

    @guarded
    def imk_artwork_exports(project_id="", variant=""):
        """Return integrity-checked download manifests/filenames for one variant; no fake exports."""
        d = project(project_id)
        v = variant or d.get("vCur","A")
        t = spec.variant_state(d,v)
        if t is None:
            raise ValueError("Variant does not exist.")
        from ..media.export_variants import collect_variant_outputs
        selected = collect_variant_outputs(d, data, core, variants=(v,))
        rows = []
        for output in selected["items"]:
            info = asset_ref(d["id"], output["asset_ref"])
            rows.append(dict(output, **{k: value for k, value in info.items() if k not in output}))
        return dict(ok=True,items=rows,count=len(rows),variant=v,revision=d["revision"],
                    ready=selected["ready"],missing=selected["missing"],
                    requested_count=selected["requested_count"],state_unchanged=selected["state_unchanged"])

    @guarded
    def imk_policy_attest(project_id="", index=-1, confirmed=False, expected_revision=None, origin_id=""):
        """Record one explicit manual source policy attestation; AI analysis never sets these."""
        if type(index) is not int or not 0 <= index < len(spec.POLICY) or type(confirmed) is not bool:
            raise ValueError("Choose a valid policy index and explicit boolean confirmation.")
        def change(d):
            d.setdefault("policy",{})[str(index)] = confirmed
            d.setdefault("policy_evidence",{})[str(index)] = dict(confirmed=confirmed,method="manual",statement=spec.POLICY[index],at=int(time.time()*1000))
            return d
        return mutate(project_id,expected_revision,"imk_policy_attest",change,origin_id)

    @guarded
    def imk_rules_get():
        """Read exact reference artwork, GA trailer and unedited-gameplay checklist statements."""
        return dict(ok=True,artwork=list(spec.POLICY),trailer=list(spec.GA),gameplay=list(spec.GP),specs=copy.deepcopy(spec.SPECS),
                    reference_only=True,manual_attestation_required=True)

    @guarded
    def imk_submission_readiness(project_id=""):
        """Inspect actual current A/B files and verified video jobs; never count truthy placeholders as ready."""
        d = project(project_id)
        has_b = d.get("vCur")=="B" or isinstance(d.get("variants"),dict) and "B" in d["variants"]
        rows = []
        advice = []
        for v in (("A","B") if has_b else ("A",)):
            exports = imk_artwork_exports(project_id,v)
            advice += [dict(w,variant=v) for w in spec.warnings(spec.variant_state(d,v) or {})]
            found = {r["key"]:r for r in exports.get("items",[])}
            for key,s in spec.SPECS.items():
                if key == "preview":
                    continue
                rows.append(dict(kind="artwork",key=key,variant=v,required=s["required"],ready=key in found,asset=found.get(key)))
        from ..render.artifacts import inspect_asset
        from ..render.spec import make_request, digest
        jobs=list(data.items("job.").values())
        # From Oct 22 2026 Epic requires only the thumbnails and the logo; both videos are optional.
        for mode,required in (("gameplay",False),("trailer",False)):
            verified=[]
            for job in jobs:
                if not isinstance(job,dict) or job.get("project_id")!=d["id"] or job.get("status")!="succeeded":
                    continue
                request=job.get("request",{})
                sequence=request.get("sequence",{})
                if sequence.get("vMode")!=mode or request.get("output",{}).get("container")!="mov":
                    continue
                try:
                    current=make_request(d,request["source"]["sequence_id"],"prores")
                    keys=("sequence","media","range","output","composition")
                    if digest({k:request[k] for k in keys})!=digest({k:current[k] for k in keys}):
                        continue
                    outputs=job.get("outputs",[])
                    for output in outputs:
                        if output.get("decoded") is not True:
                            continue
                        asset,integrity=inspect_asset(data,core.safe_id(output["asset_ref"]),d["id"])
                        if output.get("sha256")!=integrity["sha256"] or output.get("size")!=integrity["size"]:
                            continue
                        provenance=output.get("provenance",{})
                        if provenance.get("job_id")!=job["id"] or provenance.get("request_sha256")!=request.get("sha256"):
                            continue
                        verified.append(dict(job_id=job["id"],asset_ref=asset["id"],sha256=integrity["sha256"]))
                except (ValueError,KeyError,TypeError):
                    continue
            rows.append(dict(kind="video",key=mode,required=required,ready=bool(verified),artifacts=verified))
        required = [r for r in rows if r["required"]]
        policy = d.get("policy",{})
        attestations = [policy.get(str(i)) is True or policy.get(i) is True for i in range(len(spec.POLICY))]
        count = sum(r["ready"] for r in required)
        return dict(ok=True,items=rows,ready_count=count,required_count=len(required),assets_ready=count==len(required),
                    policy_confirmed=all(attestations),policy_open=[p for p,ok in zip(spec.POLICY,attestations) if not ok],
                    warnings=advice,ready=count==len(required) and all(attestations),revision=d["revision"],
                    rule="From Oct 22 2026 an island can't be published or updated without its landscape and portrait thumbnails and its logo. The trailer and the gameplay video are optional; a Discover feature request needs the gameplay video.",
                    portal_submission_performed=False)

    return {fn.__name__:fn for fn in (
        imk_artwork_specs,imk_artwork_get,imk_artwork_source,imk_artwork_clear,imk_artwork_override,
        imk_artwork_box,imk_artwork_adjust,imk_artwork_layout,imk_artwork_overlay,imk_artwork_variant,
        imk_artwork_render,imk_artwork_complete,imk_artwork_job_get,imk_artwork_job_restore,
        imk_artwork_runtime,imk_artwork_execute,imk_artwork_exports,imk_policy_attest,imk_rules_get,imk_submission_readiness)}
