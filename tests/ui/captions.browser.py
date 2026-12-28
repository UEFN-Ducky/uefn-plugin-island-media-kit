"""The Captions tab in the real panel (hidden Edge), worked with mouse and keyboard.

Run: py -3 tests/ui/captions.browser.py [folder for screenshots]
"""
import copy
import importlib.util
import json
from pathlib import Path
from playwright.sync_api import sync_playwright

spec = importlib.util.spec_from_file_location("timeline_browser", Path(__file__).with_name("timeline.browser.py"))
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)

SAID = "Welcome to the island. Today we build a tower. Um, first we need forty coins. Then jump into the water!".split()


def words():
    out, t = [], .5
    for i, w in enumerate(SAID):
        out.append(dict(index=i, count=1, start=round(t, 2), end=round(t + .3, 2), text=w, confidence=35 if w == "forty" else 92, speaker="Speaker 1"))
        t += .32 + (1.6 if w.endswith((".", "!")) else 0)
    return out


def cues(rows):
    out, group = [], []
    for w in rows:
        group.append(w)
        if w["text"][-1] in ".!":
            s = int(group[0]["start"] * 1000)
            out.append(dict(id="c%d" % len(out), m="au", s=s, e=int(group[-1]["end"] * 1000) + 300, text=" ".join(q["text"] for q in group), w=[int(q["start"] * 1000) - s for q in group]))
            group = []
    return out


WORDS = words()
PROJECT = copy.deepcopy(base.PROJECT)
SEQ = PROJECT["video"]["seqs"][0]
SEQ["clips"] = [base.clip("a", "m0", "V1", 0, 16), base.clip("talk", "au", "A1", 0, 16)]
SEQ["lanes"] = [base.lane("V1", main=True), base.lane("A1")]
SEQ["captions"] = dict(tracks=[dict(id="t1", name="Captions", lang="en", kind="verbatim", show=True, style=dict(weight=800, size=44, mode="word", chars=26, y=.8), cues=cues(WORDS))])
PROJECT["video"]["media"][2]["name"] = "Talk"
base.PARENT = base.PARENT.replace(json.dumps(base.PROJECT), json.dumps(PROJECT), 1).replace(
    " say({ok:true,items:[]", " if(method==='imk_transcript_get')return say({ok:true,item:{},words:%s,next_offset:null});\n say({ok:true,items:[]" % json.dumps(WORDS), 1)


def tab(p, view):
    p.js("()=>new Promise(r=>c.setState({lTab:'captions',lOpen:true,cpView:'%s'},r))" % view)
    p.page.wait_for_timeout(250)


def talk(p):
    return p.js("c.state.clips.filter(q=>q.track==='A1').map(q=>[q.start,q.in,q.out].map(v=>Math.round(v*100)/100))")


def text_cuts_the_video(p):
    tab(p, "text")
    p.f.get_by_text("tower.", exact=True).click()
    assert abs(p.js("c.state.t") - next(w["start"] for w in WORDS if w["text"] == "tower.")) < .01, "a click goes there"
    p.shot("transcript_word")
    p.f.get_by_title("Take the whole sentence").nth(1).click()
    assert p.f.get_by_text("5 words", exact=False).count() == 1, "the sentence is picked"
    p.shot("transcript_sentence")
    p.page.keyboard.press("Delete")
    first, after = WORDS[4]["start"], WORDS[8]["end"] + .5
    assert talk(p) == [[0, 0, round(first, 2)], [round(first, 2), round(after, 2), 16]], talk(p)
    assert p.js("c.state.clips.find(q=>q.id==='a').out") == 16, "the other track stays"
    assert p.f.get_by_text("tower.", exact=True).count() == 0
    p.page.keyboard.press("Control+z")
    p.page.wait_for_timeout(100)
    assert talk(p) == [[0, 0, 16]], "one undo brings it back"
    p.f.get_by_text("Remove 3 pauses", exact=False).click()
    assert len(talk(p)) == 4
    p.shot("transcript_pauses")
    p.page.keyboard.press("Control+z")
    p.page.wait_for_timeout(100)
    assert talk(p) == [[0, 0, 16]]
    # Only the spelling, typed into its own field: Delete in there is a letter, not a cut.
    p.f.get_by_text("forty", exact=True).click()
    p.f.get_by_role("button", name="Correct").click()
    p.f.get_by_label("Correct spelling").press("Delete")
    assert talk(p) == [[0, 0, 16]]


def captions_are_edited(p):
    tab(p, "cues")
    p.js("()=>new Promise(r=>{IMK.fontsReady=true;c.seek(1.3);c.setState({},r)})")
    p.js("()=>c.draw(c.tNow)")
    p.shot("captions")
    before, field = talk(p), p.f.get_by_label("Caption", exact=True).nth(0)
    field.fill("Welcome to my island.")
    field.press("Enter")
    cue = p.js("c.cpTrack().cues[0]")
    assert cue["text"] == "Welcome to my island." and cue["lock"] is True and talk(p) == before
    p.f.get_by_role("button", name="Box", exact=True).click()
    assert p.js("c.cpTrack().style.mode") is None and p.js("!!c.cpTrack().style.bg")
    p.f.get_by_label("Show in the video").uncheck()
    assert p.js("c.cpTrack().show") is False
    for _ in range(3):
        p.undo()
    assert p.js("c.cpTrack()") == PROJECT["video"]["seqs"][0]["captions"]["tracks"][0], "undone, everything is as it was"


if __name__ == "__main__":
    with sync_playwright() as play:
        browser = play.chromium.launch(headless=True, channel="msedge", args=["--disable-features=IsolateSandboxedIframes", "--disable-site-isolation-trials"])
        for check in (text_cuts_the_video, captions_are_edited):
            panel = base.Panel(browser)
            check(panel)
            assert not panel.errors, (check.__name__, panel.errors)
            panel.page.close()
            print("PASS", check.__name__, flush=True)
        browser.close()
