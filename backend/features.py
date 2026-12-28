"""The editor's features, each a package with build(api, core, actions) -> {"imk_name": function}. Every function
becomes an agent tool, a panel call and a workflow node from its own signature and docstring; there is no list
to edit. A function with ``panel_only = True`` is a panel call alone."""
from __future__ import annotations

import importlib

# Named one by one so the compiled build includes them.
LANES = ("transform", "retime", "effects", "transitions", "text", "audio", "speech", "masks", "library",
         "transact", "versions", "delivery", "publish", "generate", "scenes", "edit.migrate")


def _static():
    """Never called: the compiler follows these imports."""
    from . import transform, retime, effects, transitions, text, audio, speech, masks, library  # noqa: F401
    from . import transact, versions, delivery, publish, generate, scenes  # noqa: F401
    from .edit import migrate  # noqa: F401


def modules(log=None):
    found = []
    for name in LANES:
        try:
            module = importlib.import_module("." + name, __package__)
        except ModuleNotFoundError as exc:
            if exc.name and exc.name.endswith("." + name):
                continue  # not in this build
            if not log:
                raise
            log("Feature %s is off: %s" % (name, exc))
            continue
        except Exception as exc:
            if not log:
                raise
            log("Feature %s is off: %s: %s" % (name, type(exc).__name__, exc))
            continue
        if callable(getattr(module, "build", None)):
            found.append((name, module))
    return found


def offer(api, tools, name, fn, node_handler):
    """One function as agent tool, workflow node and panel call; only the panel call with ``panel_only``."""
    if not getattr(fn, "panel_only", False):
        tools.tool(name=name, listener=False)(fn)
        api.register_pipeline_node("island-media-kit." + name)(node_handler(fn))
    api.register_panel_rpc(name, fn)


def install(api, core, actions, node_handler, agent_api=None):
    """Register every feature beside the editor's own actions; returns the names added."""
    tools, added = (agent_api(api) if agent_api else api), []
    for lane, module in modules(api.log):
        try:
            made = module.build(api, core, actions) or {}
        except Exception as exc:
            # One feature that can't start leaves the rest of the kit working.
            api.log("Feature %s is off: %s: %s" % (lane, type(exc).__name__, exc))
            continue
        for name, fn in made.items():
            if name in actions:
                raise ValueError("Feature %s names an action that exists: %s" % (lane, name))
            if not getattr(fn, "panel_only", False):
                actions[name] = fn
            offer(api, tools, name, fn, node_handler)
            added.append(name)
    return added
