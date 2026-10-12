"""Bounded internal panel QA transport; no selftest or provider invocation."""
import math
import re
import time
import uuid
import copy

_ID = re.compile(r"^[A-Za-z0-9_-]{1,128}$")


def normalize_mcp_request(times, width, height):
    """Decode generated MCP strings; native RPC values stay domain-validated."""
    import json
    def dimension(value):
        if isinstance(value, str):
            if not re.fullmatch(r"(?:0|[1-9][0-9]{0,3})", value):
                raise ValueError("Dimensions must be canonical integer strings.")
            return int(value)
        return value
    def reject_constant(value):
        raise ValueError("Times must contain finite JSON numbers.")
    if isinstance(times, str):
        if len(times) > 65536:
            raise ValueError("Times JSON is too large.")
        times = json.loads(times, parse_constant=reject_constant)
        if not isinstance(times, list):
            raise ValueError("Times JSON must be an array.")
    return times, dimension(width), dimension(height)


def audio_reference_request(core, project_id, sequence_id, times, _single=False):
    """Resolve a single audible saved clip before creating any capture request."""
    project = core.get_project(project_id)
    if not isinstance(project, dict):
        raise ValueError("Saved audio-reference project was not found.")
    video = project.get("video") or {}
    sequences = [s for s in video.get("seqs", []) if isinstance(s, dict) and s.get("id") == sequence_id]
    if len(sequences) != 1:
        raise ValueError("Saved audio-reference sequence was not found uniquely.")
    sequence = sequences[0]
    for key, bound in (("inPt", times[0]), ("outPt", times[1])):
        value = sequence.get(key)
        if value is not None and (type(value) not in (int, float) or not math.isfinite(value) or (key == "inPt" and bound < value) or (key == "outPt" and bound > value)):
            raise ValueError("Timeline audio range exceeds saved sequence playback bounds.")
    lanes = sequence.get("lanes") or []
    media = video.get("media") or []
    def number(value, label):
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError("Saved " + label + " must be finite.")
        return value
    start, end = times
    candidates = []
    for clip in sequence.get("clips") or []:
        if not isinstance(clip, dict) or clip.get("kind") == "text":
            continue
        sources = [m for m in media if isinstance(m, dict) and m.get("id") == clip.get("mediaId")]
        if len(sources) != 1:
            raise ValueError("Every media clip must resolve a unique saved source.")
        source = sources[0]
        if source.get("kind") not in ("audio", "video"):
            continue
        tracks = [lane for lane in lanes if isinstance(lane, dict) and lane.get("id") == clip.get("track")]
        if len(tracks) != 1:
            raise ValueError("Audio clip must resolve a unique saved lane.")
        lane = tracks[0]
        if type(clip.get("muted", False)) is not bool or type(lane.get("mute", False)) is not bool:
            raise ValueError("Saved audio mute flags must be boolean.")
        volume = number(clip.get("volume", 1), "volume")
        if not 0 <= volume <= 1:
            raise ValueError("Saved audio volume must be within 0..1.")
        if clip.get("muted", False) or lane.get("mute", False) or volume == 0:
            continue
        speed = number(clip.get("speed", 1), "speed")
        clip_start = number(clip.get("start"), "clip start")
        source_in = number(clip.get("in"), "clip in")
        source_out = number(clip.get("out"), "clip out")
        if not .25 <= speed <= 4 or clip_start < 0 or source_in < 0 or source_out <= source_in:
            raise ValueError("Saved audio clip timing is invalid.")
        clip_end = clip_start + (source_out - source_in) / speed
        if clip_start < end and clip_end > start:
            candidates.append((clip, source, lane, speed, clip_start, clip_end, source_in, source_out))
    if not candidates:
        raise ValueError("Audio reference requires audible intersecting saved clips.")
    if not _single and (len(candidates) != 1 or start < candidates[0][4] or end > candidates[0][5]):
        rows = []
        for candidate in candidates:
            clip, source, lane, speed, clip_start, clip_end, source_in, source_out = candidate
            isolated = copy.deepcopy(project)
            selected = next(s for s in isolated["video"]["seqs"] if s["id"] == sequence_id)
            selected["clips"] = [copy.deepcopy(clip)]
            class SavedCore:
                api = core.api
                def get_project(self, ident):
                    return isolated if ident == project_id else None
            rows.append(audio_reference_request(SavedCore(), project_id, sequence_id,
                [max(start, clip_start), min(end, clip_end)], _single=True))
        return dict(schema_version=2, project_id=project_id, sequence_id=sequence_id,
            project_revision=rows[0]["project_revision"], range_start_seconds=start,
            range_end_seconds=end, clips=rows, clip_ids=[r["clip_id"] for r in rows],
            requested_max_seconds=30, observed_max_seconds=32, pcm_sample_rate=48000,
            pcm_channels=2, pcm_format="s16le", pcm_max_frame_count=1536000,
            pcm_max_byte_count=6144000)
    if len(candidates) != 1:
        raise ValueError("Isolated audio reference requires one clip.")
    clip, source, lane, speed, clip_start, clip_end, source_in, source_out = candidates[0]
    if start < clip_start or end > clip_end:
        raise ValueError("Timeline audio range must be wholly contained in the selected clip.")
    mapped_start = source_in + (start - clip_start) * speed
    mapped_end = source_in + (end - clip_start) * speed
    if source.get("metadata_verified") is not True or source.get("has_audio") is not True:
        raise ValueError("Selected source must have verified audio metadata.")
    duration = number(source.get("duration"), "source duration")
    if mapped_start < source_in or mapped_end > source_out or mapped_end > duration:
        raise ValueError("Mapped audio range exceeds saved source bounds.")
    revision = project.get("revision")
    if type(revision) is not int or revision < 0:
        raise ValueError("Saved project revision is invalid.")
    fades = [number(clip.get(key, 0), key) for key in ("fadeIn", "fadeOut")]
    if any(value < 0 or value > 3 for value in fades):
        raise ValueError("Saved audio fades are invalid.")
    source_ref, source_hash = source.get("asset_ref"), source.get("sha256")
    if not isinstance(source_ref, str) or not _ID.fullmatch(source_ref) or not isinstance(source_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", source_hash):
        raise ValueError("Saved source identity/hash is invalid.")
    transport = dict(source="original", asset_ref=source_ref, sha256=source_hash)
    if source.get("source_kind") == "linked":
        try:
            resolved = core.api.call_tool("imk_media_ingest_get", {"job_id": source.get("ingest_job_id")})
        except Exception as exc:
            raise ValueError("Saved live transport cannot be resolved.") from exc
        if not isinstance(resolved, dict) or resolved.get("ok") is not True:
            raise ValueError("Saved live transport cannot be resolved.")
        transport = next((resolved.get(key) for key in ("proxy_transport", "original_transport")
                          if isinstance(resolved.get(key), dict) and resolved[key].get("ok") is True
                          and resolved[key].get("playable") is True and resolved[key].get("url")), None)
        if transport is None:
            raise ValueError("Saved live transport is not playable.")
        transport = dict(transport)
        if transport.get("source") == "original" and not transport.get("sha256"):
            transport["sha256"] = source_hash
    if transport.get("source") not in ("original", "proxy") or not isinstance(transport.get("asset_ref"), str) or not _ID.fullmatch(transport["asset_ref"]) or not isinstance(transport.get("sha256"), str) or not re.fullmatch(r"[0-9a-f]{64}", transport["sha256"]):
        raise ValueError("Saved live transport identity/hash is invalid.")
    return dict(schema_version=1, project_id=project_id, sequence_id=sequence_id,
                transport_kind=transport["source"], transport_asset_ref=transport["asset_ref"],
                transport_sha256=transport["sha256"], project_revision=revision,
                range_start_seconds=start, range_end_seconds=end,
                source_start_seconds=mapped_start, source_end_seconds=mapped_end,
                clip_id=clip.get("id"), media_id=source.get("id"),
                source_asset_ref=source.get("asset_ref"), source_sha256=source.get("sha256"),
                saved_speed=speed, saved_volume=clip.get("volume", 1),
                saved_fade_in=fades[0], saved_fade_out=fades[1],
                lane_id=lane.get("id"), lane_hidden=lane.get("hide", False),
                requested_max_seconds=30, observed_max_seconds=32,
                pcm_sample_rate=48000, pcm_channels=2, pcm_format="s16le",
                pcm_max_frame_count=1536000, pcm_max_byte_count=6144000)



def validate_audio_result(result, request):
    """Check compact UI evidence structurally; this is not a signal-parity test."""
    if type(result.get("ok")) is not bool:
        raise ValueError("Audio result needs an explicit success flag.")
    if result.get("request_id") != request.get("id"):
        raise ValueError("Audio result identity differs from request.")
    if result["ok"] is False:
        if not result.get("error") and not result.get("code"):
            raise ValueError("Terminal audio failure needs an explicit reason.")
        return
    pinned = request.get("audio_reference") or {}
    def finite(key, minimum=None):
        value = result.get(key)
        if type(value) not in (int, float) or not math.isfinite(value) or (minimum is not None and value < minimum):
            raise ValueError("Invalid audio evidence number: " + key)
        return value
    def integer(key, minimum=0):
        value = result.get(key)
        if type(value) is not int or value < minimum:
            raise ValueError("Invalid audio evidence count: " + key)
        return value
    for key in ("project_id", "sequence_id"):
        if result.get(key) != request.get(key):
            raise ValueError("Audio evidence project or sequence differs from request.")
    mixed = pinned.get("schema_version") == 2
    for key in (("project_revision", "range_start_seconds", "range_end_seconds") if mixed else ("project_revision", "range_start_seconds", "range_end_seconds", "source_start_seconds", "source_end_seconds")):
        if type(result.get(key)) not in (int, float) or result.get(key) != pinned.get(key):
            raise ValueError("Audio evidence differs from pinned saved range or revision.")
    if result.get("clip_ids") != (pinned.get("clip_ids") if mixed else [pinned.get("clip_id")]) or (not mixed and result.get("media_id") != pinned.get("media_id")):
        raise ValueError("Audio evidence source differs from pinned clip.")
    if result.get("capture_id") != request.get("id") or result.get("request_id") != request.get("id"):
        raise ValueError("Audio capture identity differs from request.")
    if result.get("actual_playback") is not True or result.get("preservesPitch") is not True or result.get("status") != "captured":
        raise ValueError("Actual captured playback and preservesPitch evidence are required.")
    if result.get("restored_transient_playback") is not True:
        raise ValueError("Transient playback restoration evidence is required.")
    for key in (() if mixed else ("source_asset_ref", "source_sha256", "transport_kind", "transport_asset_ref", "transport_sha256")):
        if result.get(key) != pinned.get(key):
            raise ValueError("Audio evidence transport/source differs from pinned request.")
    if mixed:
        observed = result.get("clips")
        if not isinstance(observed, list) or len(observed) != len(pinned["clips"]):
            raise ValueError("Mixed capture must report every pinned clip.")
        for actual, saved in zip(observed, pinned["clips"]):
            if not isinstance(actual, dict):
                raise ValueError("Invalid mixed clip evidence.")
            for key in ("clip_id", "media_id", "source_asset_ref", "source_sha256",
                        "transport_kind", "transport_asset_ref", "transport_sha256",
                        "source_start_seconds", "source_end_seconds", "range_start_seconds",
                        "range_end_seconds", "saved_speed", "saved_fade_in", "saved_fade_out",
                        "lane_id", "lane_hidden"):
                if actual.get(key) != saved.get(key):
                    raise ValueError("Mixed source evidence differs from pinned clip: " + key)
            if actual.get("saved_gain") != saved["saved_volume"]:
                raise ValueError("Mixed gain differs from saved clip.")
    requested_frames = math.ceil((pinned["range_end_seconds"] - pinned["range_start_seconds"]) * 48000)
    if integer("requested_pcm_frame_count", 1) != requested_frames or integer("requested_pcm_byte_count", 1) != requested_frames * 4:
        raise ValueError("Requested PCM extent differs from timeline range.")
    for key, saved in (() if mixed else (("saved_gain", "saved_volume"), ("saved_fade_in", "saved_fade_in"), ("saved_fade_out", "saved_fade_out"))):
        if finite(key, 0) != pinned.get(saved):
            raise ValueError("Audio evidence settings differ from pinned request.")
    if not mixed and (type(result.get("lane_hidden")) is not bool or result["lane_hidden"] != pinned.get("lane_hidden")):
        raise ValueError("Audio evidence lane visibility differs from pinned request.")
    if not mixed and result.get("transport_kind") not in ("original", "proxy"):
        raise ValueError("Audio transport kind is required.")
    for key in (("raw_asset_ref", "pcm_asset_ref") if mixed else ("transport_asset_ref", "raw_asset_ref", "pcm_asset_ref")):
        value = result.get(key)
        if not isinstance(value, str) or not _ID.fullmatch(value):
            raise ValueError("Audio evidence needs compact asset references.")
    for key in (("raw_sha256", "pcm_sha256") if mixed else ("transport_sha256", "raw_sha256", "pcm_sha256")):
        value = result.get(key)
        if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
            raise ValueError("Audio evidence needs exact SHA256 identities.")
    if result["raw_asset_ref"] == result["pcm_asset_ref"] or result.get("artifact_ref") != result["pcm_asset_ref"]:
        raise ValueError("Raw and derived audio artifacts must remain distinct.")
    if result.get("raw_format") != "stereo-f32le" or result.get("pcm_format") != "s16le" or type(result.get("pcm_sample_rate")) is not int or result.get("pcm_sample_rate") != 48000 or type(result.get("pcm_channels")) is not int or result.get("pcm_channels") != 2:
        raise ValueError("Audio artifact formats must be explicit.")
    rate = finite("context_sample_rate", 1)
    frames = integer("recorded_frame_count", 1)
    derived_frames = integer("pcm_frame_count", 1)
    if frames / rate > 32 or derived_frames > 1536000 or integer("pcm_byte_count", 1) != derived_frames * 4 or integer("raw_byte_count", 1) != frames * 8:
        raise ValueError("Observed PCM extent or byte counts are invalid.")
    if derived_frames != math.floor(frames * 48000 / rate):
        raise ValueError("Derived extent differs from reported conversion.")
    integer("first_recorded_frame")
    if integer("clipped_scalar_samples") > derived_frames * 2 or integer("padding_frames") != 0 or integer("trimming_frames") != 0:
        raise ValueError("Audio clipping or padding/trimming counts are inconsistent.")
    if result.get("render_target_sample_count") is not None:
        raise ValueError("Independent capture must not invent Render target extent.")
    onset = result.get("first_nonzero")
    if not isinstance(onset, dict) or type(onset.get("frame")) is not int or not integer("first_recorded_frame") <= onset["frame"] < result["first_recorded_frame"] + frames or type(onset.get("time")) not in (int, float) or not math.isfinite(onset["time"]):
        raise ValueError("Observed nonzero onset must lie within captured extent.")
    finite("latency_seconds")
    finite("latency_uncertainty_seconds", 0)
    channels = result.get("channels_observed")
    if not isinstance(channels, list) or not channels or any(type(v) is not int or v < 1 or v > 32 for v in channels):
        raise ValueError("Observed stream channels are required.")
    for key in ("method", "resampling_method", "channel_conversion_method", "latency_method", "panel_instance"):
        if not isinstance(result.get(key), str) or not result[key]:
            raise ValueError("Explicit capture/conversion provenance is required.")
    for key in ("timeline_anchor", "playback_stop"):
        clock = result.get(key)
        if not isinstance(clock, dict) or any(type(clock.get(k)) not in (int, float) or not math.isfinite(clock[k]) for k in ("context", "monotonic_ms", "timeline", "media")):
            raise ValueError("Actual media and monotonic clocks are required.")
    events = result.get("playbackRate_events")
    if not isinstance(events, list) or not events or len(events) > 10000:
        raise ValueError("Observed playback events are required.")
    for event in events:
        if not isinstance(event, dict) or event.get("preservesPitch") is not True or event.get("muted") is not False:
            raise ValueError("Observed playback pitch/mute evidence is invalid.")
        for key in ("monotonic_ms", "context_seconds", "timeline_seconds", "media_seconds", "playbackRate", "volume"):
            if type(event.get(key)) not in (int, float) or not math.isfinite(event[key]):
                raise ValueError("Observed playback clocks/rate must be finite.")
        if not 0 <= event["volume"] <= 1:
            raise ValueError("Observed volume is invalid.")
        event_pin = pinned
        if mixed:
            event_pin = next((row for row in pinned["clips"] if row["clip_id"] == event.get("clip_id")), None)
            if event_pin is None:
                raise ValueError("Mixed playback event needs a pinned clip identity.")
        if abs(event["playbackRate"] - event_pin["saved_speed"]) > .001:
            raise ValueError("Observed playback rate differs from saved clip.")


def build(api, core):
    data = api.data
    def fail(message):
        return dict(ok=False, code="invalid_arguments", error=message)

    def imk_golden_request(project_id="", sequence_id="", times=None, width=0, height=0, action="frames"):
        if not isinstance(project_id, str) or not _ID.fullmatch(project_id):
            return fail("Supply a saved project ID.")
        if not isinstance(sequence_id, str) or not _ID.fullmatch(sequence_id):
            return fail("Supply a saved sequence ID.")
        if action not in ("frames", "context", "export-flow", "export-rpc", "audio-reference"):
            return fail("Action must be frames, context, export-flow, export-rpc or audio-reference.")
        if type(width) is not int or type(height) is not int or not (0 <= width <= 4096 and 0 <= height <= 4096) or bool(width) != bool(height):
            return fail("Supply paired output dimensions 1..4096 or both zero.")
        if times is None:
            times = []
        if not isinstance(times, list) or len(times) > 32 or any(type(t) not in (int, float) or not math.isfinite(t) or t < 0 or t > 86400 for t in times):
            return fail("Times must contain at most 32 finite seconds in 0..86400.")
        if len(set(times)) != len(times):
            return fail("Times must be unique.")
        audio_reference = None
        if action == "audio-reference":
            if width != 0 or height != 0 or len(times) != 2 or times[0] >= times[1] or times[1] - times[0] > 30:
                return fail("Audio reference needs two increasing timeline seconds, duration <=30s and zero dimensions.")
            try:
                audio_reference = audio_reference_request(core, project_id, sequence_id, times)
            except (ValueError, TypeError, KeyError):
                return fail("Audio reference range or saved audio mix state is invalid.")
        previous = data.get("qa.golden.request")
        if isinstance(previous, dict) and previous.get("id") and time.time()*1000 - previous.get("time", 0) < 120000 and data.get("qa.golden.result." + previous["id"]) is None and data.get("qa.golden.lifecycle." + previous["id"]) is None:
            return dict(ok=False, code="request_pending", error="A golden request is still pending.", request_id=previous["id"])
        request = dict(id=uuid.uuid4().hex, time=int(time.time()*1000), project_id=project_id, sequence_id=sequence_id, times=list(times), width=width, height=height, action=action)
        if audio_reference is not None:
            request["audio_reference"] = audio_reference
        data.put("qa.golden.request." + request["id"], request)
        data.put("qa.golden.request", request)
        api.changeset.record(command="imk_golden_request", kind="qa", ident=request["id"], facet="golden", before=previous, inverse=[], slot="island-media-kit://qa/golden/request")
        return dict(ok=True, request_id=request["id"], item=request, status="pending")

    def imk_golden_get(request_id=""):
        if not isinstance(request_id, str) or not _ID.fullmatch(request_id):
            return fail("Supply the golden request ID.")
        lifecycle = data.get("qa.golden.lifecycle." + request_id)
        result = data.get("qa.golden.result." + request_id)
        if result is None and isinstance(lifecycle, dict):
            return dict(ok=True, request_id=request_id, status=lifecycle["status"], terminal=True, lifecycle=lifecycle, item=None)
        if result is None:
            request = data.get("qa.golden.request." + request_id) or data.get("qa.golden.request")
            if not isinstance(request, dict) or request.get("id") != request_id:
                return dict(ok=False, code="not_found", error="Golden request was not found.")
            return dict(ok=True, request_id=request_id, status="pending", item=None)
        if not isinstance(result, dict):
            return dict(ok=False, code="invalid_result", error="Golden result must be an object.")
        request = data.get("qa.golden.request." + request_id)
        if request is None:
            current = data.get("qa.golden.request")
            if isinstance(current, dict) and current.get("id") == request_id:
                request = current
        if not isinstance(request, dict):
            return dict(ok=False, code="invalid_result", error="Pinned golden request was not found.", request_id=request_id)
        if request.get("action") == "audio-reference":
            try:
                validate_audio_result(result, request)
            except (ValueError, TypeError, KeyError):
                return dict(ok=False, code="invalid_result", error="Audio reference evidence is incomplete or inconsistent.", request_id=request_id)
        return dict(ok=True, request_id=request_id, status="completed", item=result)

    from .admission import install
    import functools
    serialized = functools.wraps(imk_golden_request)(install(api, "golden", 120000, imk_golden_request))
    return dict(imk_golden_request=serialized, imk_golden_get=imk_golden_get)
