import os
import sys

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))
from stream import targets as t  # noqa: E402


class Doc(dict):
    def put(self, k, v):
        self[k] = v


def make():
    secrets = {}
    return t.Targets(Doc(), secrets.get, lambda k, v: secrets.__setitem__(k, v) if v else secrets.pop(k, None)), secrets


def test_keys_go_to_secret_store_only():
    tg, secrets = make()
    row = tg.set("twitch", enabled=True, key="live_123456789_abcdef")
    assert row["has_key"] and secrets == {"imk_stream_key_twitch": "live_123456789_abcdef"}
    assert "live_123" not in repr(tg.data) and "live_123" not in repr(tg.list())
    tg.set("twitch", key="")
    assert not tg.list()[1]["has_key"]


def test_resolve_enabled_and_custom_server():
    tg, _ = make()
    tg.set("youtube", enabled=True, key="yt-key-1")
    tg.set("kick", enabled=False, key="kick-key")
    tg.set("custom", enabled=True, key="ck")  # no server yet: skipped
    names, urls, _ = tg.resolve()
    assert names == ["youtube"] and urls == ["rtmps://a.rtmps.youtube.com:443/live2/yt-key-1"]
    tg.set("custom", server="rtmp://127.0.0.1:1935/live")
    assert tg.resolve(["custom", "kick"])[1] == ["rtmps://fa723fc1b171.global-contribute.live-video.net:443/app/kick-key",
                                                 "rtmp://127.0.0.1:1935/live/ck"]
    with pytest.raises(ValueError):
        tg.set("custom", server="http://x")
    with pytest.raises(ValueError):
        tg.set("facebook")


def test_scrub():
    line = "[flv @ 0x1] Failed to connect to rtmps://live.twitch.tv:443/app/live_99_secret: I/O error"
    assert "live_99_secret" not in t.scrub(line) and "rtmps://live.twitch.tv:443/app/[key]" in t.scrub(line)
    assert t.scrub("tee slave [f=flv:onfail=ignore]rtmp://h/a/abc|[f=flv]rtmp://h/a/def") == \
        "tee slave [f=flv:onfail=ignore]rtmp://h/a/[key]|[f=flv]rtmp://h/a/[key]"
    assert t.scrub("key leaked plainly: s3cr3tk", keys=["s3cr3tk"]) == "key leaked plainly: [key]"
