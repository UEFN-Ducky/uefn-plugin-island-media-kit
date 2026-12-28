"""Island Media Kit shared action registration; domain owners use one registry."""
import copy
import sys
import time
import uuid

from . import contracts, edit, media, render, artwork, gateway, capture, stream, limits, studio
from .motion import build as build_motion
from .music import build as build_music
from .automation import install_actions, describe_actions, contribution_fragments, golden
from .contracts.acceptance import run_acceptance, MemoryData
from .contracts.registration_acceptance import run_registration_acceptance, MANIFEST
from .render.codec_fixture import codec_selftest
from .render.native import execute as execute_native
from .render import original

def unload():
    """Host unload hook: stop planned posts, every recording, replay buffer and live stream; no ffmpeg is left."""
    publish = sys.modules.get(__name__ + ".publish")  # a feature: missing when it could not start
    if publish:
        publish.shutdown()
    return dict(captures=capture.shutdown(), streams=stream.shutdown())


def register(api, agent_jobs=True, with_features=True):
    core = contracts.Core(api)
    # Enabled after live MOV, lossless AVI orientation/PCM and production executor fixtures passed.
    core.native_render_executor = lambda job, inputs, cancel=None, heartbeat=None: execute_native(
        core.data, job, inputs, cancel=cancel, heartbeat=heartbeat)
    actions = {}
    for module in (contracts, edit, media, render, artwork, gateway, original, golden, capture, stream, limits):
        for name, fn in module.build(api, core).items():
            if name in actions:
                raise ValueError("Duplicate Island Media Kit action.")
            actions[name] = fn
    actions.update(build_motion(api, core, actions))
    # Music's imk_voices replaces the voice-over one: it also lists every registered TTS plugin.
    actions.update(build_music(api, core, dict(actions, imk_timeline_place_media=studio.place_at(actions, core))))
    actions.update(studio.build(api, core, actions))
    from .media import artwork_materialize
    actions.update(artwork_materialize.build(api, core, actions["imk_media_link"]))
    from .automation import export as export_workflow
    actions.update(export_workflow.build(api, core, actions))
    from .automation import qa as qa_dispatch
    actions.update(qa_dispatch.build(api, core))
    panel_handlers = {}
    class RegistrationAPI:
        def __getattr__(self, name):
            return getattr(api, name)
        def register_panel_rpc(self, name, fn):
            api.register_panel_rpc(name, fn)
            panel_handlers[name] = fn
    def refresh_panel_handlers():
        for name, handler in panel_handlers.items():
            api.register_panel_rpc(name, handler)
        return len(panel_handlers)
    domain_names = tuple(sorted(actions))
    def studio_manifest():
        """The frozen manifest plus the workflow contributions of actions added after it."""
        manifest = copy.deepcopy(MANIFEST)
        auto = manifest["contributes"]["automations"]
        have = {n["id"] for n in auto["nodes"]}
        extra = contribution_fragments({n: actions[n] for n in core_names if "island-media-kit." + n not in have
                                        and n not in ("imk_artwork_materialize", "imk_shots_start", "imk_shots_get", "imk_shots_cancel")})
        auto["nodes"].extend(extra["nodes"])
        auto["templates"].extend(extra["templates"])
        return manifest
    def imk_selftest(codec=False, panel=False):
        """Run independent isolated acceptance cases without host data or provider access."""
        if type(codec) is not bool or type(panel) is not bool:
            return dict(ok=False, code="invalid_arguments", error="Codec and panel flags must be booleans.")
        result = run_acceptance(contracts, edit, media, render)
        try:
            result["registration"] = run_registration_acceptance(
                # Without the features: building them again would take the running ones' queue and folders.
                lambda capture: register(capture, agent_jobs=False, with_features=False), studio_manifest(), MemoryData, core_names)
        except Exception as exc:
            result["registration"] = dict(ok=False, error=str(exc))
        result["features"] = dict(ok=not features_off, actions=len(actions) - len(core_names), off=list(features_off))
        result["ok"] = result["ok"] and result["registration"]["ok"] and result["features"]["ok"]
        try:
            from .media import export_audio
            result["audio_export"] = export_audio.selftest()
        except Exception as exc:
            result["audio_export"] = dict(ok=False, error=type(exc).__name__)
        result["ok"] = result["ok"] and result["audio_export"].get("ok", False)
        try:
            from .media import export_variants
            result["variant_export"] = export_variants.selftest()
        except Exception as exc:
            result["variant_export"] = dict(ok=False, error=type(exc).__name__)
        result["ok"] = result["ok"] and result["variant_export"].get("ok", False)
        try:
            from .contracts import export_acceptance
            result["export_adapters"] = export_acceptance.run(contracts, edit, media, render)
        except Exception as exc:
            result["export_adapters"] = dict(ok=False, error=type(exc).__name__, detail=str(exc)[:256])
        result["ok"] = result["ok"] and result["export_adapters"].get("ok", False)
        if codec:
            result["codecs"] = [codec_selftest("webm"), codec_selftest("mov")]
            result["ok"] = result["ok"] and all(row.get("ok") for row in result["codecs"])
        if panel:
            reports = list(core.data.items("qa.panel.").values())
            acceptance = list(core.data.items("qa.acceptance.").values())
            request = core.data.get("qa.request")
            if not isinstance(request, dict):
                request = {}
            request_id = request.get("id")
            matching = [r for r in reports if r.get("request_id") == request_id and request_id]
            completed = [r for r in matching if r.get("request_status") in ("completed", "failed") and r.get("request_running") is False]
            posted = False
            now_ms = int(time.time()*1000)
            newest = max(reports, key=lambda r: r.get("observed_at", 0), default={})
            receipt = newest.get("qa_transport", {}).get("last", {})
            rejected = (
                bool(request_id) and newest.get("qa_protocol") == 2
                and newest.get("visible") is True and newest.get("request_running") is False
                and not any(r.get("request_id") == request_id and r.get("request_running") is True for r in reports)
                and 0 <= now_ms - newest.get("observed_at", 0) <= 15000
                and receipt.get("request_id") == request_id and receipt.get("running") is False
                and receipt.get("disposition") in ("predates-mount", "expired")
                and receipt.get("request_time") == request.get("time")
                and receipt.get("observed_at", 0) >= request.get("time", 0)
            )
            superseded = dict(id=request_id, reason=receipt.get("disposition")) if rejected else None
            # A fresh panel rejection proves that this request never started.
            # Supersede one legacy request once; the old UI could never report its ID.
            # Return a terminal run once before a later call may start another run.
            # Observation only: staged runs are explicitly dispatched by imk_qa_request.
            # Polling selftest never creates, supersedes or repeats an acceptance run.
            latest = sorted(matching or reports, key=lambda r: r.get("observed_at", 0))[-1:]
            observations = []
            for report in latest:
                dom = report.get("dom", {})
                fonts = report.get("fonts", {})
                observations.append(dict(
                    panel_instance=report.get("panel_instance"), observed_at=report.get("observed_at"),
                    reason=report.get("reason"), phase=report.get("phase"), feature_checks=report.get("feature_checks"),
                    visible=report.get("visible"), tab=report.get("tab"),
                    viewport=report.get("viewport"), root=report.get("root"),
                    dom=dict(element_count=dom.get("element_count"), visible_count=dom.get("visible_count"),
                        custom_template_nodes=dom.get("custom_template_nodes"), control_count=len(dom.get("controls", []))),
                    fonts=dict(ready=fonts.get("ready"), error=fonts.get("error"),
                        document_status=fonts.get("document_status"), face_count=len(fonts.get("faces", []))),
                    bindings=dict(declared_count=len(report.get("bindings", {}).get("declared", [])),
                        live=report.get("bindings", {}).get("live", []), invoked=report.get("bindings", {}).get("invoked", [])),
                    canvases=report.get("canvases"), errors=report.get("errors"),
                    panel_state=report.get("panel_state"),
                    qa_transport=report.get("qa_transport"), request_id=report.get("request_id"),
                    request_running=report.get("request_running"), request_status=report.get("request_status")))
            result["panel"] = dict(ok=bool(reports), count=len(reports), observations=observations,
                claim="Passive actual observations only; no interaction or screenshot coverage claim.")
            matched_acceptance = [r for r in acceptance if r.get("request_id") == request_id]
            result["panel"]["acceptance"] = sorted(matched_acceptance, key=lambda r: r.get("started_at", 0))[-1:]
            result["panel"]["request"] = dict(id=request_id, posted=posted,
                in_flight=not bool(completed), completed=bool(completed),
                matching_reports=len(matching), protocol=2, superseded=superseded)
            result["host_data_access"] = True
            result["ok"] = result["ok"] and bool(reports)
        return result
    def imk_action_catalog(action="", offset=0, limit=5, contributions=False):
        """Return the actual registered signatures and matching workflow contributions."""
        specs = describe_actions(actions)
        if type(offset) is not int or type(limit) is not int or offset < 0 or not 1 <= limit <= 10 or type(contributions) is not bool:
            return dict(ok=False, code="invalid_arguments", error="Give a nonnegative offset and limit 1 through 10.")
        page = [s for s in specs if s["name"] == action] if action else specs[offset:offset+limit]
        result = dict(ok=True, total=len(specs), names=[s["name"] for s in specs], actions=page,
            panel_registration=dict(names=refresh_panel_handlers(), method="register_panel_rpc"))
        if contributions:
            result["contributions"] = contribution_fragments(page)
        return result
    actions.update(imk_selftest=imk_selftest, imk_action_catalog=imk_action_catalog)
    install_actions(RegistrationAPI(), actions)
    core_names, features_off = tuple(actions), []
    if not with_features:
        return

    class FeatureAPI(RegistrationAPI):
        def log(self, message):
            if " is off: " in message:
                features_off.append(message)
            api.log(message)
    # The features (effects, mixer, captions, delivery…) register themselves: see features.py.
    from . import features
    from .automation import _node_handler
    from .automation.compact import agent_api
    features.install(FeatureAPI(), core, actions, _node_handler, agent_api)
    # AI jobs started from the panel run as a Ducky agent chat; panel calls only, not agent tools.
    # The selftest's isolated registration capture checks agent tools only, so it skips these.
    if not agent_jobs:
        return
    from .automation import agents
    registration = RegistrationAPI()
    for name, fn in agents.build(api, core).items():
        registration.register_panel_rpc(name, fn)
    # Links for the panel's own pictures: an agent reads projects with imk_project_get.
    from .media import panel_open
    for name, fn in panel_open.build(api, core, actions).items():
        registration.register_panel_rpc(name, fn)
