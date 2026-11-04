"""Capture the real root register() through an isolated automation API.
Root supplies manifest as parsed bundled JSON; no file/path loading is used.
"""
import copy
from types import SimpleNamespace

def run_registration_acceptance(register, manifest, MemoryData, expected_actions):
    tools, rpc, nodes, options = {}, {}, {}, {}
    def add(target, name, fn):
        assert name not in target, "Duplicate registration: "+name
        assert callable(fn), name
        target[name]=fn
        return fn
    class CaptureAPI:
        plugin_id="island-media-kit"
        def __init__(self):
            self.data=MemoryData()
            self.changeset=SimpleNamespace(record=lambda **kw:None)
        def tool(self, fn=None, **kw):
            def decorate(f):
                name=kw.get("name",f.__name__)
                options[name]=copy.deepcopy(kw)
                return add(tools,name,f)
            return decorate(fn) if fn is not None else decorate
        def register_panel_rpc(self,name,fn):
            return add(rpc,name,fn)
        def register_pipeline_node(self,name):
            return lambda fn:add(nodes,name,fn)
    api=CaptureAPI()
    register(api)
    expected=set(expected_actions)
    assert len(expected)==len(expected_actions), "Duplicate expected action"
    assert set(tools)==expected, dict(missing=sorted(expected-set(tools)),extra=sorted(set(tools)-expected))
    assert set(rpc)==expected, "RPC set differs"
    expected_nodes={"island-media-kit."+name for name in expected}
    assert set(nodes)==expected_nodes, "Registered automation set differs"
    for name in expected:
        assert getattr(tools[name], "__wrapped__", tools[name]) is rpc[name], "MCP and RPC use different functions: "+name
        assert options[name].get("listener") is False, "Unexpected listener: "+name
    automation=manifest["contributes"]["automations"]
    declared=[row["id"] for row in automation["nodes"]]
    assert len(declared)==len(set(declared)) and set(declared)==expected_nodes
    covered=set()
    for template in automation["templates"]:
        graph=template["graph"]
        graph_nodes={n["id"]:n for n in graph["nodes"]}
        for node in graph_nodes.values():
            if node["type"] in expected_nodes:
                covered.add(node["type"])
                # A declared action must have an incoming and outgoing graph edge.
                assert any(e["target"]==node["id"] for e in graph["edges"])
                assert any(e["source"]==node["id"] for e in graph["edges"])
                assert any(e.get("kind")=="data" and e["target"]==node["id"]
                    and e.get("source_pin")=="value" and e.get("target_pin")=="arguments"
                    and graph_nodes[e["source"]]["type"]=="input.json"
                    for e in graph["edges"]), "Missing explicit JSON argument edge"
    assert covered==expected_nodes, dict(missing_templates=sorted(expected_nodes-covered))
    # Exercise the actual root invoke adapter, all supported parameter sources.
    # Pure read actions cannot invoke providers, codecs, installation, or UI events.
    samples=("imk_project_list","imk_asset_list","imk_render_list","imk_edit_presets")
    evidence=[]
    for name in samples:
        before=copy.deepcopy(api.data.docs)
        direct=tools[name]()
        assert rpc[name]()==direct
        node=nodes["island-media-kit."+name]
        empty=node({"inputs":{},"config":{}})
        assert empty.get("ok") is False and empty.get("code")=="missing_arguments"
        args={"project_id":""} if name in ("imk_asset_list","imk_render_list") else {"__invoke__":True}
        contexts=[{"inputs":{"arguments":args}},{"config":{"arguments":args}}]
        if "__invoke__" not in args:
            contexts.append({"inputs":args})
        else:
            # No typed pins exist for zero-argument actions; explicit opt-in remains required.
            contexts.append({"inputs":{"arguments":{"__invoke__":True}},"config":{}})
        for ctx in contexts:
            result=node(ctx)
            assert result.get("result")==direct, (name,ctx,result)
            for key,value in direct.items():
                assert result.get(key)==value, (name,key)
        for ctx in ({"inputs":{"arguments":[]}},{"config":{"arguments":[]}}):
            assert node(ctx).get("code")=="invalid_arguments"
        assert api.data.docs==before, "Read action mutated isolated storage"
        evidence.append(name)
    return dict(ok=True,tool_count=len(tools),rpc_count=len(rpc),node_count=len(nodes),
        template_coverage=len(covered),invoked_pure_actions=evidence,
        isolation="CaptureAPI and fresh MemoryData; runtime/install/selftest/catalog never invoked",
        pending=["host tool exposure","live RPC transport","actual workflow execution"],
        provider_calls=0,host_data_access=False)
