import sys as _sys, types as _types
from pathlib import Path as _Path
if "imk_runtime" not in _sys.modules:
    _pkg = _types.ModuleType("imk_runtime")
    _pkg.__path__ = [str(_Path(__file__).resolve().parents[2] / "backend")]
    _sys.modules["imk_runtime"] = _pkg
"""Deterministic source checks and golden fixture recipes; no parity claims.

QA must render each recipe through the saved panel and background WebM worker.
Pure checks establish clock semantics only, never codec or pixel equivalence.
"""
from copy import deepcopy
from imk_runtime.edit import export_timing as timing

def timing_checks():
    c = dict(id="trim-fast", track="V1", start=3., **{"in":2., "out":6.}, speed=2.)
    assert timing.length(c) == 2.
    assert timing.end(c) == 5.
    assert [timing.source_time(c,t) for t in (3.,3.5,4.,4.5)] == [2.,3.,4.,5.]
    assert timing.active(c,3.) and timing.active(c,4.999)
    assert not timing.active(c,2.999) and not timing.active(c,5.)
    w = timing.window(c,3.5,1.)
    assert (w["start"],w["end"],w["local"],w["source_start"],w["source_end"]) == (3.5,4.5,.5,3.,5.)
    assert timing.window(c,5.,1.) is None
    assert timing.window(c,0.,3.) is None
    assert timing.browser_hold_source(c,5.) == 5.96
    assert timing.browser_hold_source(c,2.) == 2.
    assert timing.browser_hold_source(c,1.) is None
    assert timing.browser_hold_source(c,7.) is None
    faded = dict(c, opacity=.8, fadeIn=1.5, fadeOut=1.5)
    assert abs(timing.opacity(faded,1.) - .8*2/3*2/3) < 1e-12
    clips = [
        dict(c,id="top-b",track="top",start=1.),
        dict(c,id="bottom",track="bottom",start=5.),
        dict(c,id="top-a",track="top",start=0.),
        dict(c,id="top-tie",track="top",start=1.),
        dict(c,id="hidden",track="hidden",start=0.)]
    s = dict(clips=clips,lanes=[dict(id="top"),dict(id="hidden",hide=True),dict(id="bottom")])
    assert [x["id"] for x in timing.ordered_clips(s)] == ["bottom","top-a","top-b","top-tie"]
    for speed in (.25,.5,1.,1.5,2.,4.):
        v = dict(c,speed=speed)
        assert abs(timing.source_time(v,timing.end(v))-6.) < 1e-12
    for speed in (0.,-1.,float("inf"),float("nan")):
        try:
            timing.length(dict(c,speed=speed))
        except ValueError:
            continue
        raise AssertionError("Invalid speed accepted")
    return dict(ok=True, checks=["trim_2_to_6_at_2x","half_open_active_interval",
        "partial_range_source_clock","browser_hold_vs_effect_clock",
        "overlapping_fades_multiply","reverse_visible_lanes_stable_ties",
        "speed_presets","invalid_speed_rejection"], pixel_parity_verified=False)

def golden_recipes():
    """Declarative QA coverage, not persisted projects or fabricated results."""
    return deepcopy(dict(
        timing=[
            dict(id="trim-fast",source_range=[2,6],speed=2,duration=2,times=[.5,1,1.5]),
            dict(id="fractional-trim",source_range=[2.03,6.03],speed=1.5,
                 duration=8/3,times=[2/3,4/3,2]),
            dict(id="lane-order",features=["reverse-visible-lanes","equal-start-stable-order","hidden-lane"],
                 duration=4,times=[1,2,3]),
            dict(id="range-offset",range_start=3.5,range_duration=1,
                 source_range=[2,6],clip_start=3,speed=2,times=[3.75,4,4.25])],
        transitions=dict(names=["cross","dipBlack","dipWhite","wipe","slide","zoom"],
            duration=1,sample_local_times=[.25,.5,.75],
            predecessor_cases=["contiguous","gap-below-.05","gap-at-.05","low-source-fps","speed-2x"],
            features=["incoming-fade","predecessor-opacity-without-fade","resolved-appearance-dip",
                      "transformed-full-layer","transition-longer-than-clip"]),
        text=dict(families=["Geist","Bungee","Anton","Geist Mono"],
            alignments=["left","center","right"],
            features=["multiline","blank-line","outline","background","glow","rotation",
                      "scale-and-offset","unicode-subsets","overlapping-fades"],
            rejected_until_supported=["animated-text-zoom","mixed-subset-line-shaping"]),
        comparison=dict(channels="RGB8",full_frame=True,masks=False,max_mae=2,max_p99=8),
        required_evidence=["saved-project-revision","panel-frame-assets","background-job-id",
                           "webm-artifact-id","panel-playback-observation"]))

def selftest():
    return timing_checks()
