"""Scenes change what is really sent. Run: py -3 -m pytest backend/scenes -q"""
import array
import json
import os
import subprocess
import sys
import threading
import time
import types

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.dirname(HERE), os.path.dirname(os.path.dirname(HERE)), os.path.join(os.path.dirname(HERE), "stream", "tests")]
import scenes  # noqa: E402
from scenes import compose, obs, windows  # noqa: E402
from stream import engine, inputs, program  # noqa: E402
from test_stream import FFMPEG, FakeApi, FakeData, Listener, build_actions, pixel, wait_for  # noqa: E402

pytestmark = pytest.mark.skipif(not FFMPEG, reason="ffmpeg not found")
W, H = 320, 180


def picture(tmp_path, name, color, size="64x64"):
    path = tmp_path / (name + ".png")
    subprocess.run([FFMPEG, "-loglevel", "error", "-y", "-f", "lavfi", "-i", "color=%s:s=%s" % (color, size),
                    "-frames:v", "1", str(path)], check=True, creationflags=engine.NO_WINDOW)
    return str(path)


def full(path, **more):
    return dict(kind="picture", path=path, fit="stretch", **more)


def rgb(show, x=.5, y=.5):
    """The colour of the frame going out, at a place in it."""
    frame, w, h = show.last, show.w, show.h
    px, py = int(x * (w - 1)), int(y * (h - 1))
    luma, u, v = frame[py * w + px], frame[w * h + py // 2 * (w // 2) + px // 2], frame[w * h * 5 // 4 + py // 2 * (w // 2) + px // 2]
    a, u, v = (luma - 16) * 1.164, u - 128, v - 128
    return a + 1.793 * v, a - .213 * u - .533 * v, a + 2.112 * u


def near(got, want, off=40):
    return all(abs(a - b) < off for a, b in zip(got, want))


RED, BLUE, GREEN = (255, 0, 0), (0, 0, 255), (0, 255, 0)


@pytest.fixture
def studio(tmp_path):
    core = types.SimpleNamespace(data=FakeData())
    acts = scenes.build(FakeApi(), core)
    show = program.set_main(program.Program(FFMPEG, W, H, 30).start())
    show.cover_spec = lambda: compose.privacy(core, W, H, 30)
    yield types.SimpleNamespace(core=core, show=show, tmp=tmp_path, **acts)
    show.stop()
    assert wait_for(lambda: not [t for t in threading.enumerate() if t.name.startswith("imk-stream")], 5)


def save(studio, name, *sources, **more):
    out = studio.imk_scene_save(scene=dict(name=name, sources=list(sources), **more))
    assert out["ok"], out
    return out["scene"]


def shown(studio, name):
    out = studio.imk_scene_switch(name=name)
    assert out["ok"], out
    return True


def test_switching_changes_the_program(studio):
    save(studio, "Game", full(picture(studio.tmp, "r", "red")))
    save(studio, "Cam", full(picture(studio.tmp, "b", "blue")))
    assert studio.imk_scene_switch(name="Game")["ok"]
    assert wait_for(lambda: near(rgb(studio.show), RED), 3), rgb(studio.show)
    assert studio.imk_scene_switch(name="cam")["program"]["scene"] == "Cam"
    assert wait_for(lambda: near(rgb(studio.show), BLUE), 3), rgb(studio.show)
    assert studio.imk_scene_list()["current"] == "Cam"
    assert not studio.imk_scene_delete(name="Cam")["ok"] and studio.imk_scene_delete(name="Game")["ok"]
    assert studio.imk_scene_switch(name="Game")["code"] == "invalid_arguments"


def test_break_scene_is_there_from_the_start(studio):
    out = studio.imk_scene_switch(name="Break")
    assert out["ok"] and out["scene"] == "Break", out
    time.sleep(.3)
    bright = max(studio.show.last[:W * H])
    assert bright > 180  # its words are drawn


def test_fade_goes_through_the_middle(studio):
    save(studio, "A", full(picture(studio.tmp, "r", "red")))
    save(studio, "B", full(picture(studio.tmp, "b", "blue")))
    studio.imk_scene_switch(name="A")
    seen = []
    studio.show.sinks.append(types.SimpleNamespace(put=lambda f, _p: seen.append(rgb(studio.show))))
    assert studio.imk_scene_switch(name="B", transition="fade", seconds=1)["ok"]
    assert wait_for(lambda: near(rgb(studio.show), BLUE), 4)
    assert any(near(c, (127, 0, 127), 45) for c in seen), seen[-40:]


def test_places_opacity_and_order(studio):
    save(studio, "Mix", full(picture(studio.tmp, "r", "red")),
         full(picture(studio.tmp, "b", "blue"), x=.5, y=0, w=.5, h=.5),
         full(picture(studio.tmp, "g", "lime"), x=0, y=.5, w=.5, h=.5, opacity=.5),
         full(picture(studio.tmp, "k", "black"), on=False))
    assert shown(studio, "Mix")
    time.sleep(.3)
    assert near(rgb(studio.show, .2, .2), RED) and near(rgb(studio.show, .75, .2), BLUE)
    assert near(rgb(studio.show, .2, .8), (127, 127, 0), 45), rgb(studio.show, .2, .8)


def test_a_slower_source_does_not_slow_the_scene(studio):
    slow = studio.tmp / "slow.mp4"
    subprocess.run([FFMPEG, "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=s=160x90:r=10", "-t", "4",
                    "-c:v", engine.pick_encoder(FFMPEG), "-pix_fmt", "yuv420p", "-s", "320x180", str(slow)], check=True,
                   creationflags=engine.NO_WINDOW)
    save(studio, "Slow", dict(kind="video", path=str(slow)))
    assert shown(studio, "Slow")
    feed = studio.show.feed
    time.sleep(1)
    best = 0
    for _ in range(12):  # the best second counts: a busy test PC loses some
        changes, last, end = 0, feed.frames, time.monotonic() + 1
        while time.monotonic() < end:
            changes, last = changes + (feed.frames != last), feed.frames
            time.sleep(.002)
        best = max(best, changes)
        if best > 20:
            return
    assert best > 20, best  # held up by the source it would be 10


class ClockCamera:
    """A 30 fps camera whose picture's brightness is the time it was taken."""

    def __init__(self):
        self.door, self.address = program.listen()
        self.on = True
        threading.Thread(target=self._run, daemon=True).start()

    @staticmethod
    def code(when):
        return 30 + int(when * 50) % 180  # 20 ms steps, 3.6 s round

    def _run(self):
        conn = self.door.accept()[0]
        with conn:
            while self.on:
                try:
                    conn.sendall(bytes([self.code(time.monotonic())]) * (W * H) + b"\x80" * (W * H // 2))
                except OSError:
                    return
                time.sleep(1 / 30)

    def args(self, _device):
        return ["-f", "rawvideo", "-pix_fmt", "yuv420p", "-s", "%dx%d" % (W, H), "-r", "30", "-i", self.address]


def test_a_live_source_is_neither_late_nor_jerky(studio, monkeypatch):
    camera = ClockCamera()
    monkeypatch.setattr(compose, "camera_args", camera.args)
    later = [full(picture(studio.tmp, "p%d" % i, "red"), x=.9, w=.1) for i in range(3)]  # opened after the camera
    save(studio, "Cam", dict(kind="camera", device="Clock"), *later)
    try:
        assert shown(studio, "Cam")
        time.sleep(1.5)
        late, end = [], time.monotonic() + 3
        while time.monotonic() < end:
            late.append((camera.code(time.monotonic()) - studio.show.last[W * 90 + 20]) % 180 * .02)
            time.sleep(.01)
    finally:
        camera.on = False
    late.sort()
    assert late[len(late) // 2] < .3 and late[int(len(late) * .9)] < .6, (late[len(late) // 2], late[-10:])


def clap(studio, name, picture_s, sound_s):
    """A video whose picture turns white and whose tone starts at 1 s, on in the program; what leaves it."""
    clip = studio.tmp / (name + ".mp4")
    subprocess.run([FFMPEG, "-loglevel", "error",
                    "-f", "lavfi", "-t", str(picture_s), "-i", "color=black:s=320x180:r=30,drawbox=c=white:t=fill:enable='gte(t,1)'",
                    "-f", "lavfi", "-t", str(sound_s), "-i", "aevalsrc='gte(t,1)*sin(2*PI*880*t)*0.5':s=48000",
                    "-c:v", engine.pick_encoder(FFMPEG), "-pix_fmt", "yuv420p", "-c:a", "aac", str(clip)], check=True,
                   creationflags=engine.NO_WINDOW)
    save(studio, name, dict(kind="video", path=str(clip)))
    seen, middle = [], H // 2 * W + W // 2
    studio.show.sinks.append(types.SimpleNamespace(
        put=lambda f, pcm: seen.append((f[middle] > 128, max(array.array("h", pcm)) > 3000))))
    assert shown(studio, name)
    return seen


def apart(seen):
    """(frame, how many frames its sound is away) for every time the picture turned white."""
    picture = [i for i in range(1, len(seen)) if seen[i][0] and not seen[i - 1][0]]
    sound = [i for i in range(1, len(seen)) if seen[i][1] and not seen[i - 1][1]]
    assert len(picture) >= 2 and len(sound) >= 2, (picture, sound)
    return [(p, min((s - p for s in sound), key=abs)) for p in picture]


def test_sound_of_a_video_stays_with_its_picture(studio):
    """A flash and a beep at the same moment in the file leave the program together."""
    seen = clap(studio, "Sync", 2, 2)
    time.sleep(5.5)
    gaps = sorted(abs(g) for _, g in apart(seen))
    assert gaps[len(gaps) // 2] <= 5, apart(seen)  # within 170 ms, on a busy PC too


@pytest.mark.parametrize("sound_s", [2, 1.8])
def test_a_loop_still_claps_on_the_picture_after_a_minute(studio, sound_s):
    """Each loop's sound is a little shorter than its picture: nothing of that may add up."""
    seen = clap(studio, "Loop", 2, sound_s)
    time.sleep(60)
    gaps = apart(seen)
    assert len(gaps) >= 20, gaps
    for part in (gaps[:len(gaps) // 3], gaps[-(len(gaps) // 3):]):  # the end is as good as the start
        near_ = sorted(abs(g) for _, g in part)
        assert near_[len(near_) // 2] <= 2, gaps
    assert sum(abs(g) <= 5 for _, g in gaps) >= len(gaps) * .9, gaps  # 170 ms; a busy PC may hold a picture back


def test_text_is_safe_and_counts_down(studio):
    save(studio, "Words", dict(kind="text", text="50% off: it's 'here'\\n {countdown} [x];,", countdown_s=65, x=.5, y=.5,
                               align="center", box=True))
    assert shown(studio, "Words")
    time.sleep(.3)
    first = bytes(studio.show.last)
    assert max(first[:W * H]) > 180
    assert wait_for(lambda: bytes(studio.show.last) != first, 3)


def test_privacy_scene_hides_at_once_and_only_a_choice_ends_it(studio):
    save(studio, "Game", full(picture(studio.tmp, "r", "red")))
    studio.imk_scene_switch(name="Game")
    seen = []
    studio.show.sinks.append(types.SimpleNamespace(put=lambda f, _p: seen.append(rgb(studio.show, .05, .05))))
    out = studio.imk_scene_switch(name="Privacy")
    after = len(seen)
    assert out["program"]["privacy"]
    time.sleep(1)
    assert len(seen) > after + 15 and not any(near(c, RED, 90) for c in seen[after:])
    assert wait_for(lambda: max(studio.show.last[:W * H]) > 180)  # the privacy scene's own words
    assert studio.imk_scene_switch(name="Game")["program"]["privacy"] == ""
    assert wait_for(lambda: near(rgb(studio.show), RED), 3)


def test_a_lost_window_means_privacy(studio, monkeypatch):
    here = {"yes": True}

    def resolve(target):
        if not here["yes"]:
            raise ValueError("The chosen window is gone. Pick it again.")
        return types.SimpleNamespace(id="win:1:2:3:4", pid=2, hwnd=1, game=True)
    # a window that never changes: one picture, then nothing more
    still = ["-f", "lavfi", "-i", "color=red:s=320x180:r=1000000:d=0.000001,tpad=stop=-1:stop_mode=clone,realtime=speed=0.0000001"]
    monkeypatch.setattr(windows, "resolve", resolve)
    monkeypatch.setattr(windows, "picture", lambda b, fps: still)
    monkeypatch.setattr(inputs.sources, "still_there", lambda b: here["yes"])
    ears = []

    class Ear:  # stands in for Capture's listener of one app
        error = ""

        def __init__(self, src, device, pid, push):
            self.src, self.pid, self.open = src, pid, True
            ears.append(self)
            threading.Thread(target=self.talk, args=(push,), daemon=True).start()

        def talk(self, push):
            while self.open:
                push(array.array("h", [8000, 8000] * 480).tobytes())
                time.sleep(.01)

        def close(self):
            self.open = False
    monkeypatch.setattr(inputs.audio, "WINDOWS", True)
    monkeypatch.setattr(inputs.audio, "app_sound_available", lambda: True)
    monkeypatch.setattr(inputs.audio, "Listener", Ear)
    inputs.follow(studio.show, {})
    save(studio, "Win", dict(kind="window", window={"title": "Demo"}))
    assert shown(studio, "Win")
    assert wait_for(lambda: near(rgb(studio.show), RED), 3)
    assert [(e.src, e.pid) for e in ears] == [("app", 2)]  # the window's own sound, nothing else
    assert wait_for(lambda: studio.show.info()["master"]["peak_db"] > -20, 3), studio.show.info()
    best = 0
    for _ in range(12):  # the best try counts: a busy test PC loses some frames
        before = studio.show.feed.frames
        time.sleep(1.5)
        best = max(best, studio.show.feed.frames - before)
        if best > 20:
            break
    assert best > 20 and not studio.show.privacy, best  # the scene runs on
    here["yes"] = False
    assert wait_for(lambda: studio.show.privacy, 1), "the picture must be hidden within a second"
    assert not near(rgb(studio.show), RED)
    assert wait_for(lambda: not ears[0].open, 2)
    assert not studio.imk_scene_switch(name="Win")["ok"] and studio.show.privacy  # still gone: still hidden


def test_same_camera_in_two_scenes_changes_hands(studio, monkeypatch):
    door = {"held": 0, "most": 0}
    real = program.Feed

    class Counting(real):
        def __init__(self, *a):
            door["held"] += 1
            door["most"] = max(door["most"], door["held"])
            super().__init__(*a)

        def stop(self):
            if not self.stopped:
                door["held"] -= 1
            super().stop()
    monkeypatch.setattr(program, "Feed", Counting)
    monkeypatch.setattr(compose, "camera_args", lambda d: ["-re", "-f", "lavfi", "-i", "color=blue:s=320x180:r=30"])
    save(studio, "One", dict(kind="camera", device="Cam"))
    save(studio, "Two", dict(kind="camera", device="Cam", x=.5, w=.5))
    assert studio.imk_scene_switch(name="One")["ok"] and studio.imk_scene_switch(name="Two", transition="fade")["ok"]
    assert door["most"] == 1


def test_a_scene_that_fails_keeps_the_old_one(studio):
    save(studio, "Game", full(picture(studio.tmp, "r", "red")))
    broken = studio.tmp / "broken.png"
    broken.write_bytes(b"not a picture")
    save(studio, "Broken", full(str(broken)))
    studio.imk_scene_switch(name="Game")
    assert studio.imk_scene_switch(name="Broken")["code"] == "scene_failed"
    assert near(rgb(studio.show), RED) and studio.imk_scene_list()["current"] == "Game"


def test_what_a_scene_may_hold(studio):
    page = dict(kind="browser", url="https://example.com")
    assert not studio.imk_scene_save(scene=dict(name="Web", sources=[page]))["ok"]  # no network unless allowed
    made = save(studio, "Web", dict(page, network=True))
    assert made["sources"][0]["on"] is False
    for bad in (dict(name="", sources=[]), dict(name="x", kind="privacy", sources=[dict(kind="screen")]),
                dict(name="x", sources=[dict(kind="window", window="")]), dict(name="x", color="red"),
                dict(name="x", sources=[dict(kind="picture", path="nope.png")]), dict(name="break"), None):
        assert not studio.imk_scene_save(scene=bad)["ok"], bad


def test_html_file_source(studio):
    from backend.edit import export_canvas
    try:
        export_canvas.edge_runtime()
    except ValueError:
        pytest.skip("no Edge")
    page = studio.tmp / "alert.html"
    page.write_text("<body style='margin:0;background:#0000ff'></body>", "utf-8")
    save(studio, "Page", dict(kind="browser", url=str(page), on=True, x=.5, w=.5, refresh_s=2))
    assert shown(studio, "Page")
    assert wait_for(lambda: near(rgb(studio.show, .75, .5), BLUE), 90), rgb(studio.show, .75, .5)
    assert not near(rgb(studio.show, .2, .5), BLUE)


def test_scene_switch_reaches_the_receiver(tmp_path, monkeypatch):
    api, a, store = build_actions(monkeypatch)
    core_data = FakeData()
    import stream
    core = types.SimpleNamespace(data=core_data)
    a = dict(stream.build(api, core), **scenes.build(api, core))
    rx = Listener(tmp_path, "sc")
    a["imk_stream_target_set"](service="custom", enabled=True, server=rx.server)
    store["imk_stream_key_custom"] = rx.key
    for name, color in (("Red", "red"), ("Blue", "blue")):
        assert a["imk_scene_save"](scene=dict(name=name, sources=[full(picture(tmp_path, name, color))]))["ok"]
    try:
        out = a["imk_stream_start"](preset="720p30", source=dict(kind="scene", name="Red"))
        assert out["ok"] and out["live"] == ["custom"], out
        out_time = lambda: a["imk_stream_status"]()["out_time_s"] or 0  # noqa: E731
        assert wait_for(lambda: out_time() > 4)
        assert a["imk_scene_switch"](name="Blue")["ok"]
        at = out_time()
        assert wait_for(lambda: out_time() > at + 5)
        assert a["imk_stream_status"]()["reconnects"] == 0
    finally:
        a["imk_stream_stop"]()
        rx.finish()
    assert near(pixel(rx.out, 640, 360, 1), RED) and near(pixel(rx.out, 640, 360, at + 2), BLUE)


def test_camera_names():
    text = ('[dshow @ 0001] "HD Webcam" (video)\n[dshow @ 0001]   Alternative name "@device_pnp"\n'
            '[dshow @ 0001] "Microphone" (audio)\n[dshow @ 0001] "OBS Virtual Camera" (none)\n')
    assert [c["device"] for c in scenes.parse_cameras(text)] == ["HD Webcam", "OBS Virtual Camera"]


def test_sound_follows_the_scene_unless_it_was_chosen():
    game = dict(own_sound=[dict(kind="app", label="Game", window="win:1")])
    if inputs.audio.WINDOWS:
        assert [r["kind"] for r in inputs.rows_for({}, game)] == ["app"]
    assert inputs.rows_for({}, {}) == []  # a break scene is silent
    mic, app = inputs.clean_sounds([dict(kind="mic"), dict(kind="app")])
    assert inputs.rows_for(dict(audio=[mic, app]), game) == [mic, dict(app, window="win:1")]
    assert inputs.rows_for(dict(audio=[]), game) == []
    rows = inputs.rows_for(dict(audio=[mic, app], mic=dict(on=True, device="USB", muted=True), game_gain_db=-6), game)
    assert [(r["kind"], r["gain_db"], r["mute"], r.get("device")) for r in rows] == [("app", -6, False, None), ("mic", 0, True, "USB")]


def test_the_same_microphone_goes_on_over_a_scene_change(studio):
    tone = ["-re", "-f", "lavfi", "-i", "sine=500"]

    def mic():
        made = program.Input(FFMPEG, tone, id="mic", mic=True)
        made.row = dict(id="mic")
        return made
    studio.show.set_sounds([mic()])
    first = studio.show.sounds["mic"]
    studio.show.set_level("mic", gain_db=-9)
    studio.show.set_sounds([mic()])
    assert studio.show.sounds["mic"] is first and first.gain_db == -9 and first.thread.is_alive()


# ── OBS ──
@pytest.fixture
def fake_obs():
    server = pytest.importorskip("websockets.sync.server")
    state = dict(scene="Main", asked=[])

    def talk(ws):
        ws.send(json.dumps(dict(op=0, d=dict(rpcVersion=1, authentication=dict(challenge="c", salt="s")))))
        said = json.loads(ws.recv())["d"]
        if said.get("authentication") != obs.answer("pass word", "s", "c"):
            ws.close(4009)
            return
        ws.send(json.dumps(dict(op=2, d=dict(negotiatedRpcVersion=1))))
        for raw in ws:
            d = json.loads(raw)["d"]
            kind, data = d["requestType"], d.get("requestData") or {}
            state["asked"].append(kind)
            ok = True
            if kind == "SetCurrentProgramScene":
                ok = data["sceneName"] in ("Main", "Break")
                state["scene"] = data["sceneName"] if ok else state["scene"]
            reply = dict(GetSceneList=dict(currentProgramSceneName=state["scene"], scenes=[
                dict(sceneName="Break"), dict(sceneName="Main")]), GetVersion=dict(obsVersion="31.0"),
                StopRecord=dict(outputPath="take.mkv"), GetSourceScreenshot=dict(imageData="data:image/jpg;base64,AA==")).get(kind, {})
            ws.send(json.dumps(dict(op=7, d=dict(requestType=kind, requestId=d["requestId"],
                                                 requestStatus=dict(result=ok, code=100, comment="No such scene"), responseData=reply))))
    with server.serve(talk, "127.0.0.1", 0) as s:
        threading.Thread(target=s.serve_forever, daemon=True).start()
        state["port"] = s.socket.getsockname()[1]
        yield state
        s.shutdown()


def test_obs_scenes(fake_obs, monkeypatch):
    _, _, store = build_actions(monkeypatch)
    use = scenes.build(FakeApi(), types.SimpleNamespace(data=FakeData()))["imk_scene_obs"]
    port = fake_obs["port"]
    assert "password" in use(port=port)["error"]
    store[obs.SECRET_ID] = "wrong"
    assert "password" in use(port=port)["error"]
    store[obs.SECRET_ID] = "pass word"
    got = use(port=port)
    assert got["ok"] and got["scenes"] == ["Main", "Break"] and got["scene"] == "Main", got
    assert use(action="switch", scene="Break", port=port)["scene"] == "Break"
    assert "No such scene" in use(action="switch", scene="Nope", port=port)["error"]
    assert use(action="preview", port=port)["image"].startswith("data:image")
    assert use(action="record_stop", port=port)["file"] == "take.mkv"
    assert "StartStream" not in fake_obs["asked"] and "pass word" not in repr(got)
    with pytest.raises(obs.ObsError):
        obs.Obs(host="192.168.1.5")
