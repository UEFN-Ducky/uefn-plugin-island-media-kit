"""Read-only export selection from independent active/saved artwork snapshots."""
from __future__ import annotations
import copy
import hashlib
from ..artwork import spec, composer
from ..artwork.assets import read_asset, image_info

def _selected(project, variant, key, data, core):
    state = spec.variant_state(project, variant)
    if not isinstance(state, dict):
        raise ValueError("Requested artwork variant does not exist.")
    fp = spec.fingerprint(state)
    output = state.get("out", {}).get(key)
    if not isinstance(output, dict) or output.get("variant") != variant or output.get("fingerprint") != fp:
        raise ValueError("Artwork output is absent or stale for this variant.")
    if state.get("render_fingerprint") != fp:
        raise ValueError("Variant artwork state changed after rendering.")
    job = data.get("artworkjob." + core.safe_id(output.get("job_id", "")))
    if not isinstance(job, dict) or job.get("project_id") != project["id"] or job.get("variant") != variant or job.get("status") != "succeeded" or job.get("fingerprint") != fp or job.get("outputs", {}).get(key) != output:
        raise ValueError("Variant output does not match its completed artwork job.")
    return copy.deepcopy(output), fp

def collect_variant_outputs(project, data, core, variants=("A", "B"), keys=None):
    """Validate existing image bytes and return export descriptors, never switch state.
    
    Partial results name missing/stale outputs; ready means every requested item passed.
    Missing B is reported rather than copied from A. Existing outputs stay untouched.
    """
    if not isinstance(project, dict) or not project.get("id"):
        raise ValueError("A persisted project is required.")
    variants = tuple(variants)
    if not variants or len(set(variants)) != len(variants) or any(v not in ("A", "B") for v in variants):
        raise ValueError("Request unique A/B variant identities.")
    keys = tuple(k for k in spec.SPECS if k != "preview") if keys is None else tuple(keys)
    if not keys or len(set(keys)) != len(keys) or any(k not in spec.SPECS or k == "preview" for k in keys):
        raise ValueError("Request unique artwork export keys.")
    before = copy.deepcopy(project)
    has_b = project.get("vCur") == "B" or isinstance(project.get("variants"), dict) and "B" in project["variants"]
    rows, missing = [], []
    for variant in variants:
        for key in keys:
            try:
                output, fp = _selected(project, variant, key, data, core)
                asset, raw = read_asset(data, core, output["asset_ref"])
                info = image_info(raw)
                required = spec.SPECS[key]
                if any(info[field] != required[field] for field in ("width", "height", "mime")) or len(raw) > required["max_bytes"]:
                    raise ValueError("Output dimensions, MIME or size differ from the export specification.")
                if any(output.get(field) != value for field, value in dict(size=len(raw), sha256=asset["sha256"], **{f:info[f] for f in ("width", "height", "mime")}).items()):
                    raise ValueError("Output descriptor differs from the actual immutable asset.")
                image = composer.decode(raw)
                if image.size != (required["width"], required["height"]):
                    raise ValueError("Decoded dimensions differ from the output specification.")
                if key == "logo" and (not info["alpha"] or image.getchannel("A").getextrema()[0] >= 255):
                    raise ValueError("Logo export requires actual transparent alpha.")
                rows.append(dict(variant=variant, key=key, filename=spec.filename(key, variant, has_b),
                    asset_ref=asset["id"], sha256=asset["sha256"], size=len(raw),
                    width=info["width"], height=info["height"], mime=info["mime"],
                    job_id=output["job_id"], fingerprint=fp, decode_verified=True))
            except (ValueError, KeyError, TypeError):
                missing.append(dict(variant=variant,key=key,code="variant_output_unavailable"))
    if project != before:
        raise RuntimeError("Variant export unexpectedly changed project state.")
    return dict(ok=True, ready=not missing, items=rows, missing=missing,
        requested_count=len(variants)*len(keys), count=len(rows), revision=project.get("revision"),
        active_variant=project.get("vCur","A"), state_unchanged=True)

def compare_rgb(panel_rgb, backend_rgb, width, height):
    """Golden full-frame RGB errors; caller supplies actual panel/backend frame bytes."""
    expected = width * height * 3
    if type(width) is not int or type(height) is not int or min(width,height)<=0 or not isinstance(panel_rgb,bytes) or not isinstance(backend_rgb,bytes) or len(panel_rgb)!=expected or len(backend_rgb)!=expected:
        raise ValueError("Supply equal complete RGB24 frames.")
    errors = sorted(abs(a-b) for a,b in zip(panel_rgb,backend_rgb))
    mae = sum(errors)/expected
    p99 = errors[min(expected-1, int(expected*.99))]
    return dict(width=width,height=height, channels=3, compared_values=expected,
        mae=mae,p99=p99,passed=mae<=2 and p99<=8,
        panel_sha256=hashlib.sha256(panel_rgb).hexdigest(),backend_sha256=hashlib.sha256(backend_rgb).hexdigest())


def consume_audio_reference(request, evidence, raw_pcm, derived_pcm, render_pcm,
                            render_target_sample_count, max_lag=64):
    """Read exact flat capture evidence and actual artifact bytes without mutation.

    Equal-extent signal metrics are descriptive, never a mixed-audio parity gate.
    Unequal observed/Render extents stay explicit; no padding or trimming is applied.
    """
    import math
    import struct
    from ..automation.golden import validate_audio_result
    from .export_audio import inspect_pcm
    if not isinstance(request, dict) or not isinstance(evidence, dict):
        raise ValueError("Pinned request and flat capture evidence are required.")
    validate_audio_result(evidence, request)
    if evidence.get("ok") is not True:
        raise ValueError("A succeeded independent playback capture is required.")
    pinned = request["audio_reference"]
    for field in ("source_asset_ref", "source_sha256"):
        if evidence.get(field) != pinned.get(field) or not pinned.get(field):
            raise ValueError("Capture source identity differs from the pinned request.")
    for actual, saved in (("saved_gain", "saved_volume"),
                          ("saved_fade_in", "saved_fade_in"),
                          ("saved_fade_out", "saved_fade_out"),
                          ("lane_hidden", "lane_hidden")):
        if evidence.get(actual) != pinned.get(saved):
            raise ValueError("Capture playback settings differ from the pinned request.")
    requested = math.ceil((pinned["range_end_seconds"] - pinned["range_start_seconds"]) * 48000)
    if (type(evidence.get("requested_pcm_frame_count")) is not int
            or evidence["requested_pcm_frame_count"] != requested
            or type(evidence.get("requested_pcm_byte_count")) is not int
            or evidence["requested_pcm_byte_count"] != requested * 4):
        raise ValueError("Requested extent differs from the pinned timeline window.")
    for payload, count_key, hash_key in (
            (raw_pcm, "raw_byte_count", "raw_sha256"),
            (derived_pcm, "pcm_byte_count", "pcm_sha256")):
        if (not isinstance(payload, bytes) or len(payload) != evidence[count_key]
                or hashlib.sha256(payload).hexdigest() != evidence[hash_key]):
            raise ValueError("Capture bytes differ from their observed extent or hash.")
    if any(not math.isfinite(value[0]) for value in struct.iter_unpack("<f", raw_pcm)):
        raise ValueError("Raw captured PCM contains nonfinite samples.")
    if evidence.get("padding_frames") != 0 or evidence.get("trimming_frames") != 0:
        raise ValueError("Independent capture must preserve its complete observed extent.")
    if evidence.get("render_target_sample_count") is not None:
        raise ValueError("Capture cannot inherit a Render-derived target extent.")
    if type(render_target_sample_count) is not int or render_target_sample_count <= 0:
        raise ValueError("An independently derived Render sample count is required.")
    observed = inspect_pcm(derived_pcm, evidence["pcm_frame_count"])
    rendered = inspect_pcm(render_pcm, render_target_sample_count)
    if not rendered["sample_count_ok"]:
        raise ValueError("Render bytes differ from the independently derived sample count.")
    equal_extent = observed["sample_count"] == rendered["sample_count"]
    comparison = (inspect_pcm(render_pcm, render_target_sample_count, derived_pcm, max_lag)
                  if equal_extent else None)
    return dict(ok=True, status="measured" if equal_extent else "extent_mismatch",
        capture_id=evidence["capture_id"], request_id=request["id"],
        project_revision=evidence["project_revision"],
        capture_evidence=copy.deepcopy(evidence),
        requested_frame_count=requested,
        raw_observed=dict(asset_ref=evidence["raw_asset_ref"], sha256=evidence["raw_sha256"],
            format=evidence["raw_format"], byte_count=len(raw_pcm),
            frame_count=evidence["recorded_frame_count"], sample_rate=evidence["context_sample_rate"]),
        derived_observed=dict(asset_ref=evidence["pcm_asset_ref"], sha256=evidence["pcm_sha256"],
            format=evidence["pcm_format"], byte_count=len(derived_pcm),
            frame_count=evidence["pcm_frame_count"], sample_rate=evidence["pcm_sample_rate"],
            metrics=observed, resampling_method=evidence["resampling_method"]),
        render_observed=dict(sha256=hashlib.sha256(render_pcm).hexdigest(),
            byte_count=len(render_pcm), target_sample_count=render_target_sample_count,
            metrics=rendered),
        latency_seconds=evidence["latency_seconds"],
        latency_uncertainty_seconds=evidence["latency_uncertainty_seconds"],
        latency_method=evidence["latency_method"],
        timeline_anchor=copy.deepcopy(evidence["timeline_anchor"]),
        playback_stop=copy.deepcopy(evidence["playback_stop"]),
        equal_extent=equal_extent, signal_metrics=comparison,
        alignment_applied=False, padding_frames=0, trimming_frames=0,
        mixed_audio_verified=False, parity_verified=False)


def pcm_selftest():
    """Isolated synthetic adapter checks; these do not prove live playback parity."""
    import struct
    raw = struct.pack("<ffffffff", 0, 0, .25, -.25, 0, 0, 0, 0)
    pcm = struct.pack("<hhhhhhhh", 0, 0, 8192, -8192, 0, 0, 0, 0)
    sha = lambda value: hashlib.sha256(value).hexdigest()
    pinned = dict(project_revision=1, range_start_seconds=0, range_end_seconds=4/48000,
        source_start_seconds=0, source_end_seconds=16/48000, clip_id="c", media_id="m",
        source_asset_ref="source", source_sha256="a"*64, saved_speed=4,
        saved_volume=.5, saved_fade_in=0, saved_fade_out=0, lane_hidden=True,
        transport_kind="original", transport_asset_ref="source", transport_sha256="a"*64)
    request = dict(id="capture", project_id="project", sequence_id="sequence", audio_reference=pinned)
    clock = dict(context=1, monotonic_ms=1000, timeline=0, media=0)
    evidence = dict(ok=True, status="captured", request_id="capture", capture_id="capture",
        project_id="project", sequence_id="sequence", project_revision=1,
        range_start_seconds=0, range_end_seconds=4/48000,
        source_start_seconds=0, source_end_seconds=16/48000, clip_ids=["c"], media_id="m",
        source_asset_ref="source", source_sha256="a"*64,
        actual_playback=True, preservesPitch=True, restored_transient_playback=True,
        transport_kind="original", transport_asset_ref="source", transport_sha256="a"*64,
        requested_pcm_frame_count=4, requested_pcm_byte_count=16,
        raw_asset_ref="raw", raw_sha256=sha(raw), raw_format="stereo-f32le", raw_byte_count=32,
        pcm_asset_ref="pcm", artifact_ref="pcm", pcm_sha256=sha(pcm),
        pcm_format="s16le", pcm_sample_rate=48000, pcm_channels=2,
        pcm_frame_count=4, pcm_byte_count=16, context_sample_rate=48000,
        recorded_frame_count=4, first_recorded_frame=48000,
        first_nonzero=dict(frame=48001,time=1+1/48000),
        clipped_scalar_samples=0, padding_frames=0, trimming_frames=0,
        render_target_sample_count=None, latency_seconds=1/48000,
        latency_uncertainty_seconds=.1, channels_observed=[2], saved_gain=.5,
        saved_fade_in=0, saved_fade_out=0, lane_hidden=True,
        method="synthetic fixture", resampling_method="identity",
        channel_conversion_method="stereo", latency_method="synthetic onset",
        panel_instance="synthetic", timeline_anchor=clock, playback_stop=clock,
        playbackRate_events=[dict(preservesPitch=True,muted=False,
            monotonic_ms=1000,context_seconds=1,timeline_seconds=0,media_seconds=0,
            playbackRate=4,volume=.5)])
    before = copy.deepcopy(evidence)
    measured = consume_audio_reference(request,evidence,raw,pcm,pcm,4)
    assert measured["signal_metrics"]["mae_s16"] == 0
    assert not measured["parity_verified"] and not measured["mixed_audio_verified"]
    assert measured["capture_evidence"] == evidence and evidence == before
    mismatch = consume_audio_reference(request,evidence,raw,pcm,pcm+bytes(4),5)
    assert mismatch["status"] == "extent_mismatch" and mismatch["signal_metrics"] is None
    def rejected(change, raw_bytes=raw, pcm_bytes=pcm, render_bytes=pcm, target=4):
        altered = {**evidence, **change}
        try: consume_audio_reference(request,altered,raw_bytes,pcm_bytes,render_bytes,target)
        except ValueError: return
        raise AssertionError("Invalid PCM evidence was accepted.")
    rejected(dict(pcm_sha256="b"*64))
    rejected(dict(raw_byte_count=24))
    invalid = struct.pack("<ffffffff",float("nan"),0,0,0,0,0,0,0)
    rejected(dict(raw_sha256=sha(invalid)),raw_bytes=invalid)
    rejected(dict(saved_gain=.25))
    rejected(dict(requested_pcm_frame_count=5))
    rejected(dict(padding_frames=1))
    rejected({},render_bytes=pcm,target=5)
    return dict(ok=True,synthetic=True,live_playback_verified=False,
        cases=["flat_schema","separate_extents","hash_corruption","raw_extent",
               "nonfinite_raw","pinned_gain","requested_extent","no_padding",
               "render_extent","no_mutation","no_parity_claim"])

def selftest():
    class Data:
        def __init__(self): self.docs={}
        def get(self,key): return copy.deepcopy(self.docs.get(key))
    class Core:
        @staticmethod
        def safe_id(value):
            if not value: raise ValueError("Missing id.")
            return value
    data=Data(); core=Core()
    a=dict(srcName="A",out={}); b=dict(srcName="B",out={})
    doc=dict(id="p",revision=1,vCur="B",thumbs=b,variants=dict(A=a))
    before=copy.deepcopy(doc)
    result=collect_variant_outputs(doc,data,core,keys=("landArt",))
    assert not result["ready"] and len(result["missing"])==2 and doc==before
    assert spec.variant_state(doc,"A")==a and spec.variant_state(doc,"B")==b
    fp=spec.fingerprint(b)
    b.update(render_fingerprint=fp,out=dict(landArt=dict(asset_ref="x",variant="A",fingerprint=fp,job_id="j")))
    try: _selected(doc,"B","landArt",data,core)
    except ValueError: pass
    else: raise AssertionError("Cross-variant output accepted.")
    b["out"]["landArt"]["variant"]="B"
    data.docs["artworkjob.j"]=dict(project_id="p",variant="A",status="succeeded",fingerprint=fp,outputs=copy.deepcopy(b["out"]))
    try: _selected(doc,"B","landArt",data,core)
    except ValueError: pass
    else: raise AssertionError("Cross-variant job accepted.")
    assert spec.filename("landArt","A",True).endswith("_A.jpg")
    assert spec.filename("landArt","B",True).endswith("_B.jpg")
    assert compare_rgb(bytes(12),bytes(12),2,2)["passed"]
    assert not compare_rgb(bytes(12),bytes([9])*12,2,2)["passed"]
    return dict(ok=True,cases=["active_saved_independence","missing_outputs_no_mutation","cross_variant_output_rejected","cross_variant_job_rejected","filenames","full_rgb_thresholds"],artifact_ready=False)
