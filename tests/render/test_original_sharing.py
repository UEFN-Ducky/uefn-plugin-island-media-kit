import sys as _sys, types as _types
from pathlib import Path as _Path
if "imk_runtime" not in _sys.modules:
    _pkg = _types.ModuleType("imk_runtime")
    _pkg.__path__ = [str(_Path(__file__).resolve().parents[2] / "backend")]
    _sys.modules["imk_runtime"] = _pkg
"""Regression coverage for scoped immutable originals retained by project duplication."""
import copy
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from imk_runtime.render.original import build
from imk_runtime.render.spec import digest


class SharedOriginalTests(unittest.TestCase):
    def setUp(self):
        stat = dict(size=4, mtime_ns=1, device=1, inode=1)
        media = dict(id="media", asset_ref="asset", proxy_asset_ref="proxy",
                     source_kind="linked", ingest_status="ready", metadata_verified=True,
                     linked_source_id="link", source_stat=stat, sha256="a"*64)
        job = dict(id="job", project_id="duplicate", scope_identity=dict(kind="local", teamId=None),
                   status="running", executor="worker", attempt_token="token",
                   lease_until=int(time.time()*1000)+60000,
                   request=dict(sha256="b"*64, media=[media]))
        self.docs = {
            "job.job": job,
            "asset.asset": dict(id="asset", project_id="original", status="ready",
                                storage="linked", linked_source_id="link", source_stat=stat,
                                sha256="a"*64),
            "link.link": dict(path="fixture.webm", source_stat=stat),
        }
        session_key = "original."+digest(dict(job_id="job", attempt_token="token",
                                             request_sha256="b"*64, media_id="media"))
        self.docs[session_key] = dict(sha256="a"*64, source_stat=stat, finalized=False,
                                      asset_ref="asset", request_sha256="b"*64)
        self.scope = dict(kind="local", teamId=None, readOnly=False)
        self.sensitive_reads = []
        def get(key, default=None, sensitive=False):
            if key.startswith("link."):
                self.sensitive_reads.append(sensitive)
            return copy.deepcopy(self.docs.get(key, default))
        data = SimpleNamespace(get=get, scope=lambda: self.scope,
                               put=lambda key, value: self.docs.update({key: copy.deepcopy(value)}))
        api = SimpleNamespace(data=data, media_url=lambda path: "http://fixture/original")
        self.action = build(api, SimpleNamespace(safe_id=lambda value: value))["imk_render_source_url"]
        self.stat_patch = patch("imk_runtime.media.linked._identity",
                                return_value=copy.deepcopy(stat))
        self.stat_patch.start()
        self.addCleanup(self.stat_patch.stop)

    def call(self):
        return self.action("job", "worker", "token", "media")

    def test_duplicate_retains_original_and_sensitive_link_validation(self):
        result = self.call()
        self.assertTrue(result["ok"])
        self.assertEqual(result["original_asset_ref"], "asset")
        self.assertTrue(self.sensitive_reads)
        self.assertTrue(all(self.sensitive_reads))

    def test_missing_sensitive_link_is_rejected(self):
        self.docs.pop("link.link")
        self.assertFalse(self.call()["ok"])

    def test_changed_file_stat_is_rejected(self):
        with patch("imk_runtime.media.linked._identity",
                   return_value=dict(size=5)):
            self.assertFalse(self.call()["ok"])

    def test_changed_frozen_identity_is_rejected(self):
        for field, value in (("id", "other"), ("sha256", "c"*64),
                             ("source_stat", dict(size=5)), ("linked_source_id", "other")):
            with self.subTest(field=field):
                before = copy.deepcopy(self.docs["asset.asset"])
                self.docs["asset.asset"][field] = value
                self.assertFalse(self.call()["ok"])
                self.docs["asset.asset"] = before

    def test_scope_access_and_attempt_loss_are_rejected(self):
        for change in (dict(kind="team"), dict(readOnly=True)):
            with self.subTest(change=change):
                before = dict(self.scope)
                self.scope.update(change)
                self.assertFalse(self.call()["ok"])
                self.scope = before
        self.docs["job.job"]["attempt_token"] = "ended"
        self.assertFalse(self.call()["ok"])

    def test_proxy_substitution_is_rejected(self):
        self.docs["job.job"]["request"]["media"][0]["proxy_asset_ref"] = "asset"
        self.assertFalse(self.call()["ok"])


class FrozenStatTests(unittest.TestCase):
    def test_exact_lossless_identity(self):
        from imk_runtime.render.identity import frozen_stat_matches
        exact = dict(device=9256038997414536686, inode=134263563891032149, size=12765124)
        strings = {key: str(value) for key, value in exact.items()}
        self.assertTrue(frozen_stat_matches(exact, exact))
        self.assertTrue(frozen_stat_matches(exact, strings))
        self.assertTrue(frozen_stat_matches(strings, exact))
        self.assertTrue(frozen_stat_matches(strings, strings))

    def test_rounded_and_adjacent_identities_are_rejected(self):
        from imk_runtime.render.identity import frozen_stat_matches
        exact = dict(device=9256038997414536686, inode=134263563891032149, size=12765124)
        rounded = dict(device=9256038997414537000, inode=134263563891032140, size=12765124)
        self.assertFalse(frozen_stat_matches(exact, rounded))
        self.assertFalse(frozen_stat_matches(dict(inode=9007199254740993),
                                           dict(inode=9007199254740992)))
        for bad in (dict(exact, size=12765125), dict(exact, size=True),
                    dict(exact, inode=float(exact["inode"])), dict(size=12765124),
                    dict(exact, size="012765124"), dict(exact, size="12765124.0"),
                    dict(exact, size=" 12765124"), dict(exact, size="+12765124")):
            with self.subTest(bad=bad):
                self.assertFalse(frozen_stat_matches(exact, bad))
