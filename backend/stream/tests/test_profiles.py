"""Each service gets settings it takes, whatever the preset and however encodes are shared."""
import itertools
import os
import sys

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from stream import engine, profiles as p  # noqa: E402


def rate(plan, service):
    return next(r["video_kbps"] for r in plan["services"] if r["service"] == service)


def test_no_preset_breaks_a_limit():
    names = list(p.RULES)
    for name, share in itertools.product(p.PRESETS, p.SHARE):
        for n in range(1, len(names) + 1):
            for some in itertools.combinations(names, n):
                plan = p.plan(some, name, share)
                assert all(r["problems"] == [] for r in plan["services"]), plan
                assert sorted(s for e in plan["encodes"] for s in e["services"]) == sorted(some)
                for row in plan["services"]:  # what the encode sends is what the service was promised
                    assert plan["encodes"][row["encode"]]["settings"]["video_kbps"] == row["video_kbps"]


def test_1080p60_rates_and_separate_encodes():
    plan = p.plan(["youtube", "twitch", "kick"], "1080p60")
    assert [rate(plan, s) for s in ("youtube", "twitch", "kick")] == [9000, 6000, 8000]
    assert len(plan["encodes"]) == 3


def test_equal_settings_share_one_encode():
    plan = p.plan(["youtube", "twitch", "kick"], "1080p30")
    assert len(plan["encodes"]) == 1 and plan["encodes"][0]["services"] == ["youtube", "twitch", "kick"]
    assert len(p.plan(["youtube", "twitch"], "1080p30", "separate")["encodes"]) == 2
    common = p.plan(["youtube", "twitch", "kick"], "1080p60", "common")
    assert len(common["encodes"]) == 1 and rate(common, "youtube") == 6000


def test_upload_counts_every_copy():
    plan = p.plan(["youtube", "twitch", "kick"], "1080p30")
    assert plan["upload_kbps"] == 18480 and plan["upload_needed_kbps"] == 23100


def test_custom_limit_is_unknown_until_set():
    row = p.plan(["custom"], "1080p60")["services"][0]
    assert not row["limit_known"] and row["note"] and row["video_kbps"] == 9000
    assert rate(p.plan(["custom"], "1080p60", max_kbps={"custom": 3000}), "custom") == 3000
    assert rate(p.plan(["kick"], "1080p60", max_kbps={"kick": 20000}), "kick") == 8000


def test_problems_name_the_reason():
    sent = dict(p.settings("youtube", "1080p60"))
    assert "8000" in p.problems("kick", sent)[0]
    assert p.problems("kick", dict(sent, video_kbps=5000, codec="hevc", rate="vbr", keyframe_s=4))[2:]
    with pytest.raises(ValueError):
        p.plan(["twitch"], "4k")
    with pytest.raises(ValueError):
        p.plan(["facebook"], "720p30")


@pytest.mark.parametrize("encoder", engine.ENCODERS)
def test_encoder_args_hold_the_rate_and_keyframes(encoder):
    args = engine.encode_args(p.settings("kick", "1080p60"), encoder)
    assert args[args.index("-b:v") + 1] == args[args.index("-maxrate") + 1] == "8000k"
    assert args[args.index("-g") + 1] == "120"
