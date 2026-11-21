"""Isolated acceptance runner. Root bridge passes real compiled package modules.
No host data, filesystem, decoder, browser, provider, or network is accessed.
"""
import base64
import copy
import hashlib
import traceback
from types import SimpleNamespace

# Explicit intended contracts/edit/media/render actions. Update alongside new actions.
BASE_DOMAIN_ACTIONS = frozenset((
    "imk_asset_begin",
    "imk_asset_commit",
    "imk_asset_get",
    "imk_asset_bundle",
    "imk_asset_list",
    "imk_asset_putchunk",
    "imk_asset_remove",
    "imk_asset_undo",
    "imk_storage_cleanup",
    "imk_edit_presets",
    "imk_media_get",
    "imk_media_ingest_get",
    "imk_media_ingest_retry",
    "imk_media_demo",
    "imk_trailer_plan",
    "imk_trailer_get",
    "imk_trailer_build",
    "imk_export_folder",
    "imk_voices",
    "imk_media_frames",
    "imk_media_add_picture",
    "imk_voiceover_generate",
    "imk_voiceover_update",
    "imk_voiceover_save",
    "imk_export_save",
    "imk_export_reveal",
    "imk_media_link",
    "imk_media_list",
    "imk_media_probe",
    "imk_media_put",
    "imk_media_remove",
    "imk_project_create",
    "imk_project_delete",
    "imk_project_duplicate",
    "imk_project_get",
    "imk_project_list",
    "imk_project_rename",
    "imk_project_restore",
    "imk_project_save",
    "imk_render_background_start",
    "imk_render_cancel",
    "imk_render_claim",
    "imk_render_complete",
    "imk_render_config",
    "imk_render_create",
    "imk_render_fail",
    "imk_render_get",
    "imk_render_list",
    "imk_render_native_execute",
    "imk_render_progress",
    "imk_render_recover",
    "imk_render_restore",
    "imk_render_runtime_install",
    "imk_render_runtime_status",
    "imk_sequence_apply",
    "imk_sequence_delete",
    "imk_sequence_new",
    "imk_sequence_rename",
    "imk_sequence_switch",
    "imk_sequence_tag",
    "imk_shots_cancel",
    "imk_shots_get",
    "imk_shots_start",
    "imk_timeline_apply",
    "imk_timeline_aspect",
    "imk_timeline_attest",
    "imk_timeline_clip_patch",
    "imk_timeline_close_gap",
    "imk_timeline_delete",
    "imk_timeline_duplicate",
    "imk_timeline_effect",
    "imk_timeline_filter",
    "imk_timeline_get",
    "imk_timeline_history_clear",
    "imk_timeline_marker_add",
    "imk_timeline_marker_remove",
    "imk_timeline_mode",
    "imk_timeline_move",
    "imk_timeline_navigation",
    "imk_timeline_place_media",
    "imk_timeline_place_text",
    "imk_timeline_preview",
    "imk_timeline_range_clear",
    "imk_timeline_range_in",
    "imk_timeline_range_out",
    "imk_timeline_redo",
    "imk_timeline_remove_media",
    "imk_timeline_selection",
    "imk_timeline_split",
    "imk_timeline_target",
    "imk_timeline_track_toggle",
    "imk_timeline_transition",
    "imk_timeline_trim_left",
    "imk_timeline_trim_right",
    "imk_timeline_undo",
    "imk_variant_get",
    "imk_variant_remove_b",
    "imk_variant_switch",
))

def assert_registry(actions, expected_actions=BASE_DOMAIN_ACTIONS):
    expected = tuple(expected_actions)
    assert len(set(expected)) == len(expected), "Duplicate expected action"
    missing, extra = set(expected) - set(actions), set(actions) - set(expected)
    assert not missing and not extra, dict(missing=sorted(missing), extra=sorted(extra))
    assert all(n.startswith("imk_") and callable(fn) for n, fn in actions.items())

class MemoryData:
    def __init__(self):
        self.docs, self.files = {}, {}
        self.read_only = False
    def scope(self):
        return dict(kind="personal", spaceId="qa-isolated", label="qa", readOnly=self.read_only)
    def get(self, key):
        return copy.deepcopy(self.docs.get(key))
    def items(self, prefix=""):
        return copy.deepcopy({k:v for k,v in self.docs.items() if k.startswith(prefix)})
    def keys(self, prefix=""):
        return [k for k in self.docs if k.startswith(prefix)]
    def put(self, key, value):
        if self.read_only: raise PermissionError("isolated scope is read-only")
        self.docs[key] = copy.deepcopy(value)
    def delete(self, key):
        if self.read_only: raise PermissionError("isolated scope is read-only")
        self.docs.pop(key, None)
    def put_file(self, path, raw):
        if self.read_only: raise PermissionError("isolated scope is read-only")
        self.files[path] = bytes(raw)
    def get_file(self, path):
        return self.files.get(path)
    def delete_file(self, path):
        if self.read_only: raise PermissionError("isolated scope is read-only")
        self.files.pop(path, None)

class Fixture:
    def __init__(self, modules):
        self.data = MemoryData()
        self.records = []
        self.api = SimpleNamespace(data=self.data, plugin_id="island-media-kit",
            changeset=SimpleNamespace(record=lambda **kw:self.records.append(copy.deepcopy(kw))))
        self.core = modules[0].Core(self.api)
        # Disable UI events: this runner must have no live panel effects.
        self.core.emit = lambda *args, **kw: None
        self.actions = {}
        for module in modules:
            rows = module.build(self.api, self.core)
            assert not set(rows).intersection(self.actions), "Duplicate public action"
            assert all(callable(fn) for fn in rows.values())
            self.actions.update(rows)
        self.core.inspect_render_artifact = None
        created = self.call("imk_project_create", name="Independent QA")
        self.pid = created["item"]["id"]
        self.sid = created["item"]["video"]["seqCur"]
    def call(self, action_name, **kw):
        result = self.actions[action_name](**kw)
        assert isinstance(result, dict), (name, result)
        return result
    def doc(self):
        return self.core.get_project(self.pid)
    def edit(self, action, payload=None, context=None):
        kwargs=dict(project_id=self.pid, sequence_id=self.sid,
            expected_revision=self.doc()["revision"])
        if action not in ("undo", "redo"):
            kwargs.update(payload=payload or {}, context=context or {})
        return self.call("imk_timeline_"+action, **kwargs)
    def upload(self, raw):
        sha = hashlib.sha256(raw).hexdigest()
        row = self.call("imk_asset_begin", project_id=self.pid, name="qa.webm",
            mime="video/webm", size=len(raw), sha256=sha)
        assert row["ok"], row
        aid = row["item"]["id"]
        for index, start in enumerate(range(0,len(raw),8388608)):
            chunk = raw[start:start+8388608]
            result = self.call("imk_asset_putchunk",asset_id=aid,index=index,
                b64=base64.b64encode(chunk).decode("ascii"),sha256=hashlib.sha256(chunk).hexdigest())
            assert result["ok"], result
        committed = self.call("imk_asset_commit",asset_id=aid)
        assert committed["ok"], committed
        return aid, committed["item"]
    def clip(self):
        aid, _ = self.upload(b"\x1a\x45\xdf\xa3"+bytes(124))
        result = self.call("imk_media_put",project_id=self.pid,media_id="qa-video",
            fields=dict(asset_ref=aid,name="qa.webm",kind="video",w=1920,h=1080,duration=20),
            expected_revision=self.doc()["revision"])
        assert result["ok"], result
        placed = self.edit("place_media",dict(media_id="qa-video",track="V1",time=2))
        assert placed["ok"], placed
        return self.doc()["video"]["clips"][0]["id"]

def run_acceptance(contracts, edit, media, render, expected_actions=None):
    """Return per-case evidence. Modules must be ordinary compiled relative imports."""
    modules = (contracts,edit,media,render)
    cases = []
    def case(name, fn):
        try:
            fn()
            cases.append(dict(name=name,status="passed"))
        except Exception as exc:
            cases.append(dict(name=name,status="failed",error=str(exc),trace=traceback.format_exc(limit=6)))
    def registry():
        f=Fixture(modules)
        assert_registry(f.actions, BASE_DOMAIN_ACTIONS if expected_actions is None else expected_actions)
    case("actual_build_registry",registry)
    def arithmetic():
        f=Fixture(modules); cid=f.clip()
        assert f.edit("clip_patch",dict(clip_id=cid,patch={"in":4,"out":12,"speed":2}))["ok"]
        assert f.edit("split",dict(clip_ids=[cid],time=4))["ok"]
        clips=sorted(f.doc()["video"]["clips"],key=lambda c:c["start"])
        assert [(c["start"],c["in"],c["out"],c["speed"]) for c in clips]==[(2,4,8,2),(4,8,12,2)]
        assert sum((c["out"]-c["in"])/c["speed"] for c in clips)==4
        assert f.edit("undo")["ok"]
        assert len(f.doc()["video"]["clips"])==1
        assert f.edit("redo")["ok"]
        assert len(f.doc()["video"]["clips"])==2
    case("persisted_speed_split_undo_redo",arithmetic)
    def edges():
        for at in (2,2.03,5.97,6):
            f=Fixture(modules);cid=f.clip()
            assert f.edit("clip_patch",dict(clip_id=cid,patch={"in":4,"out":12,"speed":2}))["ok"]
            before=f.doc()["video"]
            assert not f.edit("split",dict(clip_ids=[cid],time=at))["ok"]
            assert f.doc()["video"]==before
    case("split_strict_30ms_edges",edges)
    def locks():
        payloads=[("move",dict(delta=2)),("trim_left",dict(delta=1)),
            ("trim_right",dict(delta=-1)),("split",dict(time=10)),
            ("delete",dict(ripple=True)),("duplicate",{}),
            ("clip_patch",dict(patch={"speed":2}))]
        for action,p in payloads:
            f=Fixture(modules);cid=f.clip()
            assert f.edit("track_toggle",dict(track="V1",key="lock"))["ok"]
            before=copy.deepcopy(f.data.docs)
            p.update(clip_id=cid,clip_ids=[cid])
            assert not f.edit(action,p,dict(snap=False))["ok"], action
            assert f.data.docs==before, action
    case("locked_mutations_zero_persistence",locks)
    def integrity():
        f=Fixture(modules)
        raw=b"\x1a\x45\xdf\xa3"+bytes(range(256))*32769
        aid,manifest=f.upload(raw)
        assert [c["size"] for c in manifest["chunks"]]==[8388608,len(raw)-8388608]
        rebuilt=b""
        for i,row in enumerate(manifest["chunks"]):
            got=f.call("imk_asset_get",asset_id=aid,index=i)
            assert got["ok"]
            chunk=base64.b64decode(got["b64"])
            assert len(chunk)==row["size"]
            assert hashlib.sha256(chunk).hexdigest()==row["sha256"]
            rebuilt+=chunk
        assert rebuilt==raw and hashlib.sha256(rebuilt).hexdigest()==manifest["sha256"]
        path=manifest["chunks"][0]["path"]
        f.data.files[path]=b"x"+f.data.files[path][1:]
        assert not f.call("imk_asset_get",asset_id=aid,index=0)["ok"]
        assert not f.call("imk_asset_commit",asset_id=aid)["ok"]
    case("actual_two_chunk_roundtrip_corruption",integrity)
    def stale_access():
        f=Fixture(modules);cid=f.clip();revision=f.doc()["revision"]
        assert f.edit("marker_add",dict(time=1))["ok"]
        before=copy.deepcopy(f.data.docs)
        stale=f.call("imk_timeline_split",project_id=f.pid,sequence_id=f.sid,
            payload=dict(clip_ids=[cid],time=10),expected_revision=revision)
        assert stale.get("code")=="revision_conflict"
        assert f.data.docs==before
        f.data.read_only=True
        denied=f.edit("delete",dict(clip_ids=[cid]))
        assert not denied["ok"] and f.data.docs==before
    case("stale_revision_and_readonly_no_writes",stale_access)
    def missing_revision():  # an edit naming no revision says what to send, and writes nothing
        f=Fixture(modules);revision=f.doc()["revision"];before=copy.deepcopy(f.data.docs)
        missing=f.call("imk_project_rename",project_id=f.pid,name="Renamed")
        assert missing.get("code")=="revision_conflict" and missing.get("needs")=="expected_revision", missing
        assert missing.get("revision")==revision and str(revision) in missing["error"] and "changed" not in missing["error"]
        assert f.data.docs==before
        assert f.call("imk_project_rename",project_id=f.pid,name="Renamed",expected_revision=revision)["ok"]
    case("missing_revision_says_what_to_send",missing_revision)
    def attestations():
        f=Fixture(modules);f.clip()
        assert f.edit("mode",dict(value="gameplay"))["ok"]
        assert f.doc()["video"]["ga"]=={}
        assert not f.edit("attest",dict(index=0,value="true"))["ok"]
        assert f.edit("attest",dict(index=0,value=True))["ok"]
        assert f.doc()["video"]["ga"]=={"0":True}
        assert f.edit("mode",dict(value="trailer"))["ok"]
        assert f.doc()["video"]["ga"]=={}
    case("manual_boolean_attestation_mode_reset",attestations)
    def provenance():
        f=Fixture(modules);f.clip()
        created=f.call("imk_render_create",project_id=f.pid,sequence_id=f.sid,
            kind="webm",expected_revision=f.doc()["revision"])
        assert created["ok"],created
        job=created["item"];jid=job["id"]
        assert job["status"]=="queued" and not job["outputs"]
        wrong=f.call("imk_render_claim",job_id=jid,executor="qa",request_sha256="0"*64)
        assert not wrong["ok"]
        claimed=f.call("imk_render_claim",job_id=jid,executor="qa",request_sha256=job["request"]["sha256"])
        assert claimed["ok"],claimed
        aid,_=f.upload(b"\x1a\x45\xdf\xa3"+bytes(124))
        complete=f.call("imk_render_complete",job_id=jid,executor="qa",
            attempt_token=claimed["item"]["attempt_token"],asset_id=aid)
        assert not complete["ok"] and complete.get("code")=="verification_unavailable",complete
        assert not f.call("imk_render_get",job_id=jid)["item"]["outputs"]
        assert f.call("imk_render_cancel",job_id=jid)["ok"]
        assert not f.call("imk_render_claim",job_id=jid,executor="qa",request_sha256=job["request"]["sha256"])["ok"]
    case("no_decoder_no_fake_completion_cancel_terminal",provenance)
    return dict(ok=all(c["status"]=="passed" for c in cases),cases=cases,
        isolation="fresh MemoryData per scenario; Core.emit disabled; real build registries",
        provider_calls=0,host_data_access=False,
        pending=["live UI 91 binding pairs","MCP/RPC/node/template registration parity",
                 "decoded video duration/aspect readiness","six actual artwork bytes",
                 "browser rendering and live theme","real trusted codec execution"])
