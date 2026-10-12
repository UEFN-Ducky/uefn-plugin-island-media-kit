import sys as _sys, types as _types
from pathlib import Path as _Path
if "imk_runtime" not in _sys.modules:
    _pkg = _types.ModuleType("imk_runtime")
    _pkg.__path__ = [str(_Path(__file__).resolve().parents[2] / "backend")]
    _sys.modules["imk_runtime"] = _pkg
"""Transition timing and predecessor regression tests."""
import unittest
from imk_runtime.edit.export_transitions import transition, previous_hold, frame_layers

def clip(ident, start=0, span=1, **fields):
    return dict(id=ident,track="v",start=start,speed=1,**{"in":0,"out":span},**fields)

class TransitionTests(unittest.TestCase):
    def test_cross_midpoint_and_half_open_boundary(self):
        c=clip("incoming",trans="cross",transDur=1)
        self.assertEqual(transition(c,.5,100,60)["alpha"],.5)
        self.assertEqual(transition(c,1,100,60)["name"],"none")

    def test_cubic_geometry(self):
        for name in ("wipe","slide","zoom"):
            c=clip("incoming",trans=name,transDur=1)
            t=transition(c,.5,100,60)
            self.assertEqual(t["ease"],.875)
            if name=="wipe": self.assertEqual(t["clip_rect"],(0,0,87.5,60))
            if name=="slide": self.assertEqual(t["translate_x"],12.5)
            if name=="zoom": self.assertAlmostEqual(t["scale"],.95)

    def test_held_predecessor_ignores_fade(self):
        p=clip("previous",opacity=.7,fadeOut=1)
        c=clip("incoming",start=1,trans="cross",transDur=1)
        sequence=dict(lanes=[dict(id="v")],clips=[p,c])
        held=previous_hold(sequence,c,.5)
        self.assertEqual(held["opacity"],.7)
        self.assertEqual(held["held_video_source"],.96)
        self.assertEqual([row["hold"] for row in frame_layers(sequence,1.5,100,60)],[True,False])

    def test_gap_and_dip_do_not_hold(self):
        p=clip("previous")
        c=clip("incoming",start=1.06,trans="cross",transDur=1)
        sequence=dict(lanes=[dict(id="v")],clips=[p,c])
        self.assertIsNone(previous_hold(sequence,c,.5))
        for name in ("dipBlack","dipWhite"):
            c.update(start=1,trans=name)
            self.assertIsNone(previous_hold(sequence,c,.5))
            self.assertEqual(transition(c,.5,100,60)["dip_alpha"],.5)

    def test_opacity_cutoff_keeps_only_held_predecessor(self):
        p=clip("previous")
        c=clip("incoming",start=1,trans="cross",transDur=1,opacity=.001)
        sequence=dict(lanes=[dict(id="v")],clips=[p,c])
        self.assertEqual([row["hold"] for row in frame_layers(sequence,1.5,100,60)],[True])
        c["opacity"]=.0011
        self.assertEqual([row["hold"] for row in frame_layers(sequence,1.5,100,60)],[True,False])

    def test_transition_longer_than_clip_stops_at_clip_end(self):
        c=clip("incoming",span=.25,trans="cross",transDur=1)
        sequence=dict(lanes=[dict(id="v")],clips=[c])
        self.assertEqual(len(frame_layers(sequence,.2,100,60)),1)
        self.assertEqual(frame_layers(sequence,.25,100,60),[])

if __name__=="__main__": unittest.main()
