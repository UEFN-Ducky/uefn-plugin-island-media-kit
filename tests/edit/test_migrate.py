"""Old projects upgrade without losing a value, keep a backup, and roll back when a write fails."""
import copy
import unittest
from unittest import mock

from backend import contracts, edit, media, render
from backend.contracts.acceptance import Fixture
from backend.edit import migrate

PID = "old-project"


def old_records():
    """What version 1 of the plugin stored: odd times, presets, and more keys than an animation may have."""
    clip = dict(id="c1", mediaId="m1", track="V1", start=0.1, speed=1.37, volume=0.83, fadeIn=1 / 3,
                trans="iris", transDur=.41, fx="shake", kf=[dict(t=i * .0371, v=i) for i in range(40)],
                **{"in": 0.0333333, "out": 7.123456789})
    title = dict(id="t1", kind="text", track="T1", start=2.0000001, speed=1, text="Go", oldField=dict(keep=[1, None, "x"]),
                 **{"in": 0, "out": 2.5})
    seq = dict(id="s1", name="Trailer 1", clips=[clip, title], markers=[1.0000001, 3.3], inPt=.2, outPt=None,
               vMode="trailer", target=24, ga={}, lanes=[dict(id="V1", main=True, hide=False, mute=False, lock=False),
               dict(id="T1", hide=False, mute=True, lock=True)], aspect="16:9")
    row = dict(id="m1", name="a.mp4", kind="video", duration=9.987654321, asset_ref="asset-1",
               source_stat=dict(size="10", mtime_ns="1733333333333333333", device="1", inode="2"))
    root = dict(schema_version=1, id=PID, name="Old", created=5, updated=6, revision=7, preview=None,
                thumbs=dict(contracts._thumbs(), vCur="A", variants={}, policy={}), policy={}, variants={}, vCur="A",
                video=dict({k: copy.deepcopy(v) for k, v in seq.items() if k in contracts.SK}, seqCur="s1", exports={},
                           seq_refs=["s1"], media_refs=["m1"]))
    return {"project." + PID: root, "sequence." + PID + ".s1": seq, "media." + PID + ".m1": row}


class MigrationTests(unittest.TestCase):
    def setUp(self):
        self.f = Fixture((contracts, edit, media, render))
        self.old = old_records()
        self.f.data.docs.update(copy.deepcopy(self.old))
        self.core = self.f.core

    def stored(self):
        return {k: v for k, v in self.f.data.docs.items() if k in self.old}

    def save(self, revision=7, **fields):
        return self.core.save_project(PID, fields or dict(name="New name"), revision, "imk_project_save")

    def restore(self, revision, version=1):
        return migrate.build(self.f.api, self.core, {})["imk_project_version_restore"](PID, version, revision)

    def test_opening_upgrades_in_memory_only(self):
        docs = copy.deepcopy(self.f.data.docs)
        doc = self.core.get_project(PID)
        self.assertEqual(doc["schema_version"], 2)
        self.assertEqual(doc["video"]["seqs"], [self.old["sequence." + PID + ".s1"]])
        self.assertEqual(doc["video"]["media"], [self.old["media." + PID + ".m1"]])
        self.assertEqual(self.f.data.docs, docs)

    def test_saving_keeps_every_time_and_value(self):
        self.assertTrue(self.save()["ok"])
        now = self.stored()
        self.assertEqual(now["project." + PID]["schema_version"], 2)
        self.assertEqual(now["sequence." + PID + ".s1"], self.old["sequence." + PID + ".s1"])
        self.assertEqual(now["media." + PID + ".m1"], self.old["media." + PID + ".m1"])
        self.assertEqual(now["project." + PID]["video"], self.old["project." + PID]["video"])

    def test_restores_as_version_1_after_edits(self):
        saved = self.save()
        doc = saved["item"]
        doc["video"]["seqs"][0]["clips"] = []
        doc["video"]["media"] = []
        edited = self.save(8, video=doc["video"])
        self.assertTrue(edited["ok"], edited)
        self.assertEqual(self.restore(8)["code"], "revision_conflict")
        back = self.restore(9)
        self.assertTrue(back["ok"], back)
        now = self.stored()
        root = now.pop("project." + PID)
        old = copy.deepcopy(self.old)
        old_root = old.pop("project." + PID)
        self.assertEqual(now, old)
        self.assertEqual((root["schema_version"], root["revision"]), (1, 10))
        self.assertEqual({k: v for k, v in root.items() if k not in ("revision", "updated")},
                         {k: v for k, v in old_root.items() if k not in ("revision", "updated")})
        # The restore itself can be undone from Changes.
        inverse = self.f.records[-1]["inverse"][0]
        undone = self.f.call(inverse["command"], **inverse["params"])
        self.assertTrue(undone["ok"], undone)
        self.assertEqual(undone["item"]["video"]["seqs"][0]["clips"], [])

    def test_backup_is_written_once(self):
        self.save()
        key = migrate.backup_key(PID, 1)
        first = copy.deepcopy(self.f.data.docs[key])
        self.assertTrue(self.save(8, name="Again")["ok"])
        self.assertEqual(self.f.data.docs[key], first)
        self.assertEqual(self.restore(9, version=5)["code"], "not_found")

    def test_new_project_has_no_backup(self):
        made = self.f.call("imk_project_create", name="Fresh")
        self.assertEqual(made["item"]["schema_version"], 2)
        self.assertFalse([k for k in self.f.data.docs if ".backup." in k])

    def test_a_failed_write_puts_everything_back(self):
        docs = copy.deepcopy(self.f.data.docs)
        put = self.f.data.put
        for bad in (migrate.backup_key(PID, 1), "sequence." + PID + ".s1", "project." + PID):
            failed = []

            def broken(key, value):
                put(key, value)
                if key == bad and not failed:
                    failed.append(key)
                    raise OSError("disk full")
            doc = self.core.get_project(PID)
            doc["video"]["seqs"][0]["markers"] = [9]
            with self.subTest(bad=bad), mock.patch.object(self.f.data, "put", broken):
                self.assertFalse(self.save(video=doc["video"])["ok"])
                self.assertTrue(failed)
                self.assertEqual(self.f.data.docs, docs)

    def test_a_bad_step_never_touches_the_project(self):
        docs = copy.deepcopy(self.f.data.docs)

        def moves(doc):
            doc["video"]["seqs"][0]["clips"][0]["start"] = .1333
            return doc

        def crashes(doc):
            raise KeyError("x")
        for step in (moves, crashes):
            with self.subTest(step=step.__name__), mock.patch.dict(migrate.STEPS, {1: step}):
                self.assertEqual(self.core.get_project(PID)["schema_version"], 1)
                self.assertEqual(self.core.get_project(PID)["video"]["seqs"][0]["clips"][0]["start"], .1)
                self.assertFalse(self.save()["ok"])
                self.assertEqual(self.f.data.docs, docs)
        with mock.patch.dict(migrate.STEPS, {1: moves}), self.assertRaisesRegex(
                migrate.MigrationError, r"video\.seqs\[0\]\.clips\[0\]\.start"):
            migrate.upgrade(self.core.get_project(PID))

    def test_a_newer_project_opens_but_is_not_overwritten(self):
        self.f.data.docs["project." + PID]["schema_version"] = 3
        docs = copy.deepcopy(self.f.data.docs)
        self.assertEqual(self.core.get_project(PID)["schema_version"], 3)
        for fields in (dict(name="x"), dict(name="x", schema_version=1)):
            result = self.save(**fields)
            self.assertFalse(result["ok"])
            self.assertIn("newer", result["error"])
        self.assertEqual(self.f.data.docs, docs)

    def test_damaged_backup_is_refused(self):
        self.save()
        key = migrate.backup_key(PID, 1)
        self.f.data.docs[key]["data"] = self.f.data.docs[key]["data"][:-8]
        docs = copy.deepcopy(self.f.data.docs)
        self.assertFalse(self.restore(8)["ok"])
        self.assertEqual(self.f.data.docs, docs)

    def test_long_backup_is_split(self):
        with mock.patch.object(migrate, "PART_CHARS", 100):
            self.save()
        self.assertGreater(self.f.data.docs[migrate.backup_key(PID, 1)]["parts"], 2)
        self.assertEqual(migrate.read_backup(self.f.data, PID, 1), self.old)


class FrameTests(unittest.TestCase):
    def test_rates(self):
        self.assertEqual(migrate.rate(30), 30)
        self.assertEqual(migrate.rate(12.5), 12.5)
        for given, whole in ((29.97, 30), (23.976, 24), (59.94, 60), ("60000/1001", 60)):
            self.assertEqual(migrate.rate(given), migrate.Fraction(whole * 1000, 1001))
        for bad in (0, -1, True, None, "x", float("nan"), float("inf")):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                migrate.rate(bad)

    def test_ranges_are_half_open(self):
        self.assertEqual(list(migrate.frames_in(3, 3.5, 30)), list(range(90, 105)))
        self.assertEqual(len(migrate.frames_in(3, 3.5, 60)), 30)
        cut = 1.2345
        left, right = migrate.frames_in(0, cut, 29.97), migrate.frames_in(cut, 3, 29.97)
        self.assertEqual(left.stop, right.start)

    def test_rounding_never_drifts(self):
        for fps in (24, 30, 60, 29.97, 59.94):
            for frame in (0, 1, 107, 107892, 5000001):
                self.assertEqual(migrate.frame_at(migrate.seconds_at(frame, fps), fps), frame)
        self.assertEqual(migrate.frame_at(.5, 1), 1)
        self.assertEqual(migrate.snap(.1, 30), .1)
        self.assertTrue(migrate.within_frame(1, 1.033, 30))
        self.assertFalse(migrate.within_frame(1, 1.034, 30))


if __name__ == "__main__":
    unittest.main()
