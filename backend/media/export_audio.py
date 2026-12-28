"""Sample-aligned original-source audio graph and independent PCM observations."""
from __future__ import annotations
import math
import struct
from fractions import Fraction
from ..render import hooks
from ..render.spec import CLIP_DEFAULTS

SR = 48000
SPEED = (.05, 100)   # the same ends as PROPERTY_LIMITS in edit/presets.py
MAX_VOLUME = 10

def _n(value):
    if isinstance(value, bool) or not math.isfinite(float(value)):
        raise ValueError("Audio values must be finite numbers.")
    return format(float(value), ".12g")

def _tempo(speed):
    parts = []
    while speed < .5:
        parts.append("atempo=0.5")
        speed *= 2
    while speed > 2:
        parts.append("atempo=2")
        speed /= 2
    parts.append("atempo=" + _n(speed))
    return parts

def compile_audio(request, source_inputs, sample_count, extent, input_offsets=None, loudness=None):
    """Return clauses ending in aout. Hidden lanes remain audible, muted lanes do not.
    
    HTMLMediaElement preservesPitch defaults to true: use atempo, not asetrate.
    Fade gain is evaluated per sample at clip-local time after trim and speed.
    """
    if type(sample_count) is not int or sample_count <= 0:
        raise ValueError("Positive integer output sample count is required.")
    _n(extent)
    if float(extent) <= 0:
        raise ValueError("Positive finite audio extent is required.")
    if abs(float(extent) * SR - sample_count) > 1.01:
        raise ValueError("Audio extent and sample count disagree.")
    _n(request["range"]["start"])
    origin = float(request["range"]["start"])
    if origin < 0:
        raise ValueError("Nonnegative audio range start is required.")
    from ..audio import route  # here, not above: the editor's modules import this one
    routed, soft = route.in_use(request["sequence"]), (request["sequence"].get("audio") or {}).get("softCuts")
    loudness = route.loudness(request, loudness)
    every = [{**CLIP_DEFAULTS, **raw} for raw in request["sequence"]["clips"]]
    media = {m["id"]: m for m in request["media"]}
    lanes = {l["id"]: l for l in request["sequence"]["lanes"]}
    input_offsets = input_offsets or {}
    graph = ["anullsrc=r=48000:cl=stereo,atrim=end_sample=" + str(sample_count) + "[ex_silence]"]
    selected, uses, observations = [], {}, []
    ids = set()
    for c in every:
        if c["id"] in ids:
            raise ValueError("Clip identities must be unique.")
        ids.add(c["id"])
        if c.get("kind") == "text":
            continue
        m, lane = media.get(c.get("mediaId")), lanes.get(c.get("track"))
        if not m or not lane:
            raise ValueError("Audio clip source or lane is missing.")
        speed = float(c["speed"]); _n(speed)
        if not SPEED[0] <= speed <= SPEED[1]:
            raise ValueError("Clip speed is outside 0.05 through 100.")
        for field in ("start", "in", "out", "volume", "fadeIn", "fadeOut"):
            _n(c[field])
        if c["out"] <= c["in"] or min(c["start"], c["in"], c["fadeIn"], c["fadeOut"]) < 0 or not 0 <= c["volume"] <= MAX_VOLUME:
            raise ValueError("Invalid audio clip interval or gain.")
        clock = hooks.clock_of(c)
        length = hooks.clip_length(c)
        a = max(origin, c["start"])
        b = min(origin + extent, c["start"] + length)
        if b <= a or m["kind"] not in ("video", "audio") or c["muted"] or lane.get("mute") or not c["volume"] or m.get("has_audio") is False:
            continue
        if m.get("has_audio") is not True:
            raise ValueError("Verified source audio metadata is required.")
        input_key = "clip:" + str(c["id"]) if ("clip:" + str(c["id"])) in source_inputs else m["id"]
        if input_key not in source_inputs:
            raise ValueError("Verified original stream index is missing.")
        offset = float(input_offsets.get(input_key, 0))
        delay = round(Fraction(str(a - origin)) * SR)
        end_sample = min(sample_count, round(Fraction(str(b - origin)) * SR))
        if end_sample <= delay:
            continue
        local = a - c["start"]
        row = dict(clip=c, media=m, local=local, source_start=c["in"] + local * speed,
            source_end=c["in"] + (b - c["start"]) * speed, input_offset=offset,
            delay_samples=delay, active_samples=end_sample-delay, length=length, clock=clock)
        if clock:
            row.update(source_start=c["in"], source_end=c["out"])  # its own filters pick what plays when
        selected.append(row)
        uses.setdefault(input_key, []).append(len(selected)-1)
        observations.append(dict(clip_id=c["id"], media_id=m["id"], hidden_lane=bool(lane.get("hide")),
            source_start=row["source_start"], source_end=row["source_end"], speed=speed,
            start_sample=delay, end_sample=end_sample, volume=c["volume"],
            fade_in=c["fadeIn"], fade_out=c["fadeOut"], pitch_preserved=True))
    labels = {}
    for input_key, indices in uses.items():
        outs = ["ex_src" + str(i) for i in indices]
        graph.append("[" + str(source_inputs[input_key]) + ":a:0]asplit=" + str(len(outs)) + "".join("[" + s + "]" for s in outs))
        labels.update(zip(indices, outs))
    mix, placed = ["ex_silence"], []
    for i, row in enumerate(selected):
        c = row["clip"]
        gain = _n(c["volume"])
        if c["fadeIn"]:
            gain += "*" + route.curved(c.get("fadeInCurve"), "min(1,max(0,(n/48000+" + _n(row["local"]) + ")/" + _n(c["fadeIn"]) + "))")
        if c["fadeOut"]:
            gain += "*" + route.curved(c.get("fadeOutCurve"), "min(1,max(0,(" + _n(row["length"]-row["local"]) + "-n/48000)/" + _n(c["fadeOut"]) + "))")
        gain = "min(" + _n(max(1, c["volume"])) + ",max(0," + gain + "))"
        gain += route.clip_volume(c, row["length"], row["local"], _n)
        if soft:
            gain += route.soft_edges(c, every, row["length"], row["local"], _n)
        filters = ["atrim=start=" + _n(row["source_start"]) + ":end=" + _n(row["source_end"]),
            "asetpts=PTS-STARTPTS", "aresample=48000"]
        # WebAudio speakers upmix copies a mono channel at unity to L and R.
        # FFmpeg default mono-to-stereo rematrix attenuates both by sqrt(1/2).
        # Keep the observed panel gain before applying clip volume and fades.
        if row["media"].get("audio_channels") == 1:
            filters.append("pan=stereo|c0=c0|c1=c0")
        filters.append("aformat=sample_fmts=fltp:channel_layouts=stereo")
        ctx = hooks.Context(prefix="audio" + str(i), num=_n, length=row["length"], local=row["local"], media=row["media"],
            sample_rate=SR, samples=row["active_samples"], origin=origin, extent=float(extent), request=request)
        clock = row["clock"]
        filters += clock["audio"](c, ctx) if clock and clock["audio"] else _tempo(float(c["speed"]))
        filters += ["atrim=end_sample=" + str(row["active_samples"]),
            "aeval=exprs='val(0)*(" + gain + ")|val(1)*(" + gain + ")'",
            *hooks.audio_items("clip", c, ctx), *route.clip_filters(c, ctx),
            "adelay=" + str(row["delay_samples"]) + "S:all=1"]
        label = "ex_audio" + str(i)
        hooks.chain(graph, labels[i], filters, label, ctx.label)
        mix.append(label)
        placed.append((c, label))
    if routed and placed:
        ctx = hooks.Context(prefix="mix", num=_n, sample_rate=SR, samples=sample_count, origin=origin, extent=float(extent), request=request)
        mixed = route.mix(graph, placed, request, ctx)
        mix = ["ex_silence"] + ([mixed] if mixed else [])
    final = ("".join("[" + s + "]" for s in mix) + "amix=inputs=" + str(len(mix)) +
        ":duration=first:normalize=0,atrim=end_sample=" + str(sample_count) +
        ",apad=whole_len=" + str(sample_count))
    ctx = hooks.Context(prefix="master", num=_n, length=float(extent), local=0., media=None, sample_rate=SR, samples=sample_count,
        origin=origin, extent=float(extent), request=request)
    for step in hooks.audio_items("master", request, ctx):
        final += "," + step
    if isinstance(loudness, dict) and selected:
        # EBU R128 loudness target (Epic's social spec is -14 LUFS); the sample
        # extent is re-pinned after loudnorm's internal 192 kHz pass. A timeline with
        # nothing audible stays plain silence: loudnorm turns pure silence into NaN,
        # which the AAC encoder refuses (a silent MP4 export used to fail outright).
        final += (",loudnorm=I=" + _n(loudness.get("integrated", -14)) + ":TP=" + _n(loudness.get("true_peak", -1.5))
            + ":LRA=" + _n(loudness.get("lra", 11)) + ",aresample=48000:first_pts=0,atrim=end_sample="
            + str(sample_count) + ",apad=whole_len=" + str(sample_count))
    graph.append(final + "[aout]")
    return dict(clauses=graph, graph=graph, clip_observations=observations, output_label="aout", sample_count=sample_count,
        sample_rate=SR, channels=2, clips=observations, pitch_preserved=True)

def inspect_pcm(raw, expected_samples, reference=None, max_lag=64):
    """Measure decoded interleaved stereo s16 PCM; no fabricated audibility claim."""
    if not isinstance(raw, bytes) or len(raw) % 4:
        raise ValueError("Provide decoded stereo s16 PCM bytes.")
    if type(expected_samples) is not int or expected_samples < 0:
        raise ValueError("Invalid expected sample count.")
    values = [v[0] for v in struct.iter_unpack("<h", raw)]
    count = len(values)//2
    power = sum(v*v for v in values)
    result = dict(sample_count=count, expected_samples=expected_samples,
        sample_count_ok=count==expected_samples, rms=math.sqrt(power/max(1,len(values)))/32768,
        peak=max((abs(v) for v in values),default=0)/32768,
        nonzero_samples=sum(any(values[i:i+2]) for i in range(0,len(values),2)),
        first_audible_sample=next((i//2 for i in range(0,len(values),2) if any(values[i:i+2])),None))
    if reference is not None:
        if not isinstance(reference,bytes) or len(reference)!=len(raw):
            raise ValueError("Reference PCM must have identical sample extent.")
        refs=[v[0] for v in struct.iter_unpack("<h",reference)]
        errors=[abs(a-b) for a,b in zip(values,refs)]
        result.update(mae_s16=sum(errors)/max(1,len(errors)),
            p99_s16=sorted(errors)[min(len(errors)-1,int(len(errors)*.99))] if errors else 0)
        if type(max_lag) is not int or not 0<=max_lag<=4096:
            raise ValueError("Invalid lag bound.")
        # Use every channel at a bounded set of evenly spaced frames.
        stride=max(1,count//4096)
        def score(lag):
            pairs=[(values[2*i+ch],refs[2*(i-lag)+ch]) for i in range(max(0,lag),min(count,count+lag),stride) for ch in (0,1)]
            return sum((a-b)**2 for a,b in pairs)/max(1,len(pairs))
        result["best_lag_samples"]=min(range(-max_lag,max_lag+1),key=lambda lag:(score(lag),abs(lag)))
    return result

def selftest():
    r=dict(range=dict(start=2), media=[dict(id="m",kind="video",has_audio=True)],
        sequence=dict(lanes=[dict(id="V",hide=True)],clips=[dict(id="c",mediaId="m",track="V",start=1,**{"in":3,"out":11},speed=2,fadeIn=2,fadeOut=1,volume=.5)]))
    p=compile_audio(r,{"m":0},96000,2)
    assert p["clips"][0]["source_start"]==5 and p["clips"][0]["source_end"]==9
    assert p["clips"][0]["hidden_lane"] and "atempo=2" in ";".join(p["clauses"])
    assert "aeval=" in ";".join(p["clauses"]) and "asetrate=" not in ";".join(p["clauses"])
    r["sequence"]["lanes"][0]["mute"]=True
    assert not compile_audio(r,{"m":0},96000,2)["clips"]
    assert _tempo(.25)==["atempo=0.5","atempo=0.5"]
    assert _tempo(4)==["atempo=2","atempo=2"]
    raw=struct.pack("<hhhhhhhh",0,0,1000,-1000,0,0,0,0)
    o=inspect_pcm(raw,4,raw)
    assert o["sample_count_ok"] and o["first_audible_sample"]==1 and o["mae_s16"]==0 and o["best_lag_samples"]==0
    r["sequence"]["lanes"][0]["mute"]=False
    r["sequence"]["clips"].append(dict(id="c2",mediaId="m",track="V",start=2,
        **{"in":0,"out":2},speed=1,volume=.25))
    mixed=compile_audio(r,{"m":0},96000,2)
    assert len(mixed["clips"])==2 and "asplit=2" in ";".join(mixed["clauses"])
    assert "amix=inputs=3:duration=first:normalize=0" in ";".join(mixed["clauses"])
    assert mixed["clips"][1]["start_sample"]==0 and mixed["clips"][1]["end_sample"]==96000
    r["media"][0]["audio_channels"]=1
    mono=compile_audio(r,{"m":0},96000,2)
    assert ";".join(mono["clauses"]).count("pan=stereo|c0=c0|c1=c0")==2
    r["media"][0]["audio_channels"]=2
    stereo=compile_audio(r,{"m":0},96000,2)
    assert "pan=stereo" not in ";".join(stereo["clauses"])
    return dict(ok=True,cases=["mono_unity_stereo_upmix","stereo_no_rematrix","mixed_overlap_repeated_source","trim_speed_hidden_audio","mute_lane","sample_gain","tempo_extremes","pcm_extent_audibility_alignment"],codec=False)
