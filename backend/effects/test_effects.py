"""Effects: presets and favorites. Run: py -3 -m unittest discover -s backend/effects -p test_effects.py"""
from copy import deepcopy
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from backend import effects  # noqa: E402


class Data:
    def __init__(self):
        self.docs, self.read_only = {}, False

    def get(self, key):
        return deepcopy(self.docs.get(key))

    def put(self, key, value):
        self.docs[key] = deepcopy(value)

    def delete(self, key):
        self.docs.pop(key, None)

    def items(self, prefix=""):
        return {k: deepcopy(v) for k, v in self.docs.items() if k.startswith(prefix)}

    def scope(self):
        return dict(readOnly=self.read_only)


class Saved(unittest.TestCase):
    def setUp(self):
        self.data = Data()
        self.call = effects.build(SimpleNamespace(data=self.data), None, {})

    def test_a_preset_is_kept_replaced_by_name_and_deleted(self):
        impact = [dict(id="shake", params=dict(amount=2)), dict(id="flash", mix=.5)]
        self.assertEqual(self.call["imk_effect_preset_save"](" Impact ", impact)["presets"], [dict(name="Impact", fx=impact)])
        self.call["imk_effect_preset_save"]("Dream", [dict(id="glow")])
        rows = self.call["imk_effect_preset_save"]("impact", impact[:1])["presets"]
        self.assertEqual([(r["name"], len(r["fx"])) for r in rows], [("Dream", 1), ("impact", 1)])
        self.assertEqual([r["name"] for r in self.call["imk_effect_preset_delete"]("IMPACT")["presets"]], ["Dream"])
        self.assertFalse(self.call["imk_effect_preset_delete"]("Impact")["ok"])

    def test_what_is_not_a_stack_is_refused(self):
        save = self.call["imk_effect_preset_save"]
        for name, fx in (("", [dict(id="glow")]), ("A", []), ("A", None), ("A", [dict(on=True)]), ("A", [dict(id="glow", path="x")]), ("A", [dict(id="glow")] * 17)):
            self.assertEqual(save(name, fx).get("code"), "invalid_arguments", (name, fx))
        self.assertEqual(self.data.docs, {})

    def test_a_clip_keeps_its_stack_and_an_empty_one_is_not_stored(self):
        from backend.edit import fields
        clip = fields.apply("clip", dict(id="a"), dict(fx=[dict(id="glow", mix=.4)]))
        self.assertEqual(clip["fx"], [dict(id="glow", mix=.4)])
        self.assertNotIn("fx", fields.apply("clip", clip, dict(fx=[])))
        with self.assertRaises(ValueError):
            fields.apply("clip", clip, dict(fx=[dict(id="glow", script="x")]))

    def test_favorites_and_read_only(self):
        mark = self.call["imk_effect_favorite"]
        mark("glow")
        self.assertEqual(mark("shake")["favorites"], ["glow", "shake"])
        self.assertEqual(mark("glow", False)["favorites"], ["shake"])
        self.data.read_only = True
        self.assertEqual(mark("glow")["code"], "read_only")
        self.assertEqual(self.call["imk_effect_saved"]()["favorites"], ["shake"])


if __name__ == "__main__":
    unittest.main()
