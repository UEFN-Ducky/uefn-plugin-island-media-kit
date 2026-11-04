"""Isolated export adapter checks using real persisted jobs; no encoder or host data."""
import copy
from .acceptance import Fixture
from ..gateway.export_registration import install
from ..automation import _node_handler


def run(contracts, edit, media, render):
    f = Fixture((contracts, edit, media, render))
    f.clip()
    tools, rpc, nodes = {}, {}, {}

    class CaptureAPI:
        def tool(self, **options):
            def decorate(fn):
                tools[options["name"]] = fn
                assert options["listener"] is False
                return fn
            return decorate
        def register_panel_rpc(self, name, fn):
            rpc[name] = fn
        def register_pipeline_node(self, name):
            def decorate(fn):
                nodes[name] = fn
                return fn
            return decorate

    install(CaptureAPI(), f.actions, _node_handler)
    # An agent's tool is the RPC function itself or its compacting wrapper (automation/compact.py).
    assert all(getattr(tools[name], "__wrapped__", tools[name]) is rpc[name] for name in tools)
    args = dict(project_id=f.pid, sequence_id=f.sid, kind="webm",
                expected_revision=f.doc()["revision"])
    created = tools["imk_render_create"](**args)
    assert created["ok"], created
    jid = created["item"]["id"]
    observed = rpc["imk_render_get"](job_id=jid)
    assert observed == created
    observed["item"]["request"]["output"]["width"] = 1
    assert rpc["imk_render_get"](job_id=jid) == created

    wire = tools["imk_render_create"](**dict(args, expected_revision=str(args["expected_revision"])))
    assert wire["ok"], wire
    assert rpc["imk_render_get"](job_id=wire["item"]["id"]) == wire

    # Empty job ids exercise worker rejection without launching an encoder.
    before = copy.deepcopy(f.data.docs)
    start = tools["imk_render_background_start"](job_id="")
    assert start["ok"] is False, start
    assert rpc["imk_render_background_start"](job_id="") == start
    assert f.data.docs == before

    # Put the real persisted job into an active attempt without launching an encoder.
    claimed = f.actions["imk_render_claim"](job_id=jid, executor="background-fixture",
        request_sha256=created["item"]["request"]["sha256"])
    assert claimed["ok"], claimed
    assert tools["imk_render_get"](job_id=jid) == rpc["imk_render_get"](job_id=jid)
    cancelled = rpc["imk_render_cancel"](job_id=jid)
    assert cancelled["ok"] and cancelled["item"]["status"] == "cancelled"
    assert cancelled["item"]["attempt_token"] == "" and cancelled["item"]["lease_until"] == 0
    assert tools["imk_render_get"](job_id=jid) == cancelled
    assert tools["imk_render_cancel"](job_id=jid)["unchanged"] is True
    assert all(row["inverse"] for row in f.records if row["command"].startswith("imk_render_"))

    invalid = [
        ("imk_render_create", dict(args, expected_revision=True)),
        ("imk_render_create", dict(args, expected_revision="01")),
        ("imk_render_create", dict(args, kind="mp4")),
        ("imk_render_create", dict(args, project_id=[])),
        ("imk_render_create", dict(args, render_context={"bad": float("nan")})),
        ("imk_render_get", dict(job_id={})),
        ("imk_render_cancel", dict(job_id=True)),
        ("imk_render_background_start", dict(job_id=[])),
    ]
    before = copy.deepcopy(f.data.docs)
    for name, params in invalid:
        direct = tools[name](**params)
        assert direct.get("ok") is False, (name, direct)
        assert rpc[name](**params) == direct
        assert nodes["island-media-kit." + name](
            {"inputs": {"arguments": params}}) == direct
        assert f.data.docs == before
    return dict(ok=True, shared_registrations=len(tools), invalid_cases=len(invalid),
        cases=["MCP create to RPC read", "detached frozen snapshot",
               "shared worker invalid-id rejection", "canonical MCP revision string", "active attempt cancellation to MCP read",
               "idempotent terminal cancellation", "invalid input parity without writes"],
        host_data_access=False, encoder_started=False,
        scope="Real domain jobs in MemoryData and captured MCP/RPC/node registrations.")
