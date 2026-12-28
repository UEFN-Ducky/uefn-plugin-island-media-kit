"""Literal MCP, RPC and node adapters; signatures copied from domain sources."""
import functools
import inspect

REGISTERED_NAMES = ["imk_shots_start","imk_shots_get","imk_shots_cancel","imk_artwork_materialize","imk_qa_request", "imk_qa_get","imk_export_sequence","imk_golden_get","imk_golden_request","imk_action_catalog","imk_artwork_adjust","imk_artwork_box","imk_artwork_clear","imk_artwork_complete","imk_artwork_execute","imk_artwork_exports","imk_artwork_get","imk_artwork_job_get","imk_artwork_job_restore","imk_artwork_layout","imk_artwork_overlay","imk_artwork_override","imk_artwork_render","imk_artwork_runtime","imk_artwork_source","imk_artwork_specs","imk_artwork_variant","imk_asset_begin","imk_asset_commit","imk_asset_get","imk_asset_bundle","imk_asset_list","imk_asset_putchunk","imk_asset_remove","imk_asset_undo","imk_storage_cleanup","imk_edit_presets","imk_gateway_capabilities","imk_gateway_generate","imk_gateway_operation","imk_media_get","imk_media_ingest_get","imk_media_ingest_retry","imk_media_demo","imk_media_link","imk_trailer_plan","imk_trailer_get","imk_trailer_build","imk_voices","imk_media_frames","imk_media_add_picture","imk_voiceover_generate","imk_voiceover_update","imk_voiceover_save","imk_export_folder","imk_export_save","imk_export_reveal","imk_media_list","imk_media_probe","imk_media_put","imk_media_remove","imk_policy_attest","imk_project_create","imk_project_delete","imk_project_duplicate","imk_project_get","imk_project_list","imk_project_rename","imk_project_restore","imk_project_save","imk_render_background_start","imk_render_cancel","imk_render_claim","imk_render_complete","imk_render_config","imk_render_create","imk_render_fail","imk_render_get","imk_render_list","imk_render_native_execute","imk_render_progress","imk_render_recover","imk_render_restore","imk_render_runtime_install","imk_render_runtime_status","imk_render_source_decode","imk_render_source_get","imk_render_source_url","imk_rules_get","imk_selftest","imk_sequence_apply","imk_sequence_delete","imk_sequence_new","imk_sequence_rename","imk_sequence_switch","imk_sequence_tag","imk_submission_readiness","imk_timeline_apply","imk_timeline_aspect","imk_timeline_attest","imk_timeline_clip_patch","imk_timeline_close_gap","imk_timeline_delete","imk_timeline_duplicate","imk_timeline_effect","imk_timeline_filter","imk_timeline_get","imk_timeline_history_clear","imk_timeline_marker_add","imk_timeline_marker_remove","imk_timeline_mode","imk_timeline_move","imk_timeline_navigation","imk_timeline_place_media","imk_timeline_place_text","imk_timeline_preview","imk_timeline_range_clear","imk_timeline_range_in","imk_timeline_range_out","imk_timeline_redo","imk_timeline_remove_media","imk_timeline_selection","imk_timeline_split","imk_timeline_target","imk_timeline_track_toggle","imk_timeline_transition","imk_timeline_trim_left","imk_timeline_trim_right","imk_timeline_undo","imk_variant_get","imk_variant_remove_b","imk_variant_switch"]
from .studio_registration import NAMES as STUDIO_NAMES
REGISTERED_NAMES = REGISTERED_NAMES + STUDIO_NAMES


class OwnArguments:
    """The adapters below are written by hand; an action that has other arguments by now is offered with its own."""

    def __init__(self, api, find):
        self._api, self._find = api, find

    def __getattr__(self, name):
        return getattr(self._api, name)

    def tool(self, name, **options):
        from . import resolve_awaitable
        register = self._api.tool(name=name, **options)

        def add(adapter):
            own = self._find(name)
            if parameters(own) != parameters(adapter):
                @functools.wraps(own)
                def current(**arguments):
                    return resolve_awaitable(self._find(name)(**arguments))
                current.__doc__ = own.__doc__ or adapter.__doc__
                adapter = current
            register(adapter)
            return adapter
        return add


def parameters(fn):
    return [(p.name, p.kind, p.default) for p in inspect.signature(fn).parameters.values()]


def install(api, actions, handler):
    from . import resolve_awaitable
    missing = set(REGISTERED_NAMES) - set(actions)
    if missing:
        raise ValueError("Actions without a function: " + ", ".join(sorted(missing)))
    # Agents get compact answers (no hashes, preview refs or default-valued clip fields);
    # panel RPCs and workflow nodes registered below keep the full documents.
    from .compact import agent_api
    from ..features import offer
    from ..gateway.exports import EXPORT_ACTIONS, wrap_export_actions
    checked = wrap_export_actions(actions)
    plain, tools = api, agent_api(api)
    api = OwnArguments(tools, lambda name: (checked if name in EXPORT_ACTIONS else actions)[name])
    # Actions a package added since: no adapter to write.
    added = {name: fn for name, fn in actions.items() if name not in REGISTERED_NAMES}
    for name, fn in added.items():
        offer(plain, tools, name, fn, handler)

    from . import studio_registration
    installed_studio = studio_registration.install(api, actions, handler)
    from ..gateway import export_registration
    installed_exports = export_registration.install(api, actions, handler)
    from ..gateway import artwork_materialize_registration
    installed_artwork = artwork_materialize_registration.install(api, actions, handler)

    @api.tool(name="imk_shots_start", listener=False)
    def imk_shots_start(project_id: str="", media_id: str="", threshold: float=.3, start: float=0, end: float=0):
        """Queue bounded visual scene-change analysis of a ready linked original, optionally only start..end source seconds."""
        return actions["imk_shots_start"](project_id=project_id, media_id=media_id, threshold=threshold, start=start, end=end)
    api.register_panel_rpc("imk_shots_start", imk_shots_start)
    @api.register_pipeline_node("island-media-kit.imk_shots_start")
    def node_imk_shots_start(ctx):
        return handler(actions["imk_shots_start"])(ctx)

    @api.tool(name="imk_shots_get", listener=False)
    def imk_shots_get(job_id=""):
        """Read measured cut timestamps and background visual-analysis status."""
        return actions["imk_shots_get"](job_id=job_id)
    api.register_panel_rpc("imk_shots_get", imk_shots_get)
    @api.register_pipeline_node("island-media-kit.imk_shots_get")
    def node_imk_shots_get(ctx):
        return handler(actions["imk_shots_get"])(ctx)

    @api.tool(name="imk_shots_cancel", listener=False)
    def imk_shots_cancel(job_id=""):
        """Cancel queued/running visual analysis; completed evidence remains unchanged."""
        return actions["imk_shots_cancel"](job_id=job_id)
    api.register_panel_rpc("imk_shots_cancel", imk_shots_cancel)
    @api.register_pipeline_node("island-media-kit.imk_shots_cancel")
    def node_imk_shots_cancel(ctx):
        return handler(actions["imk_shots_cancel"])(ctx)

    @api.tool(name="imk_qa_request", listener=False)
    def imk_qa_request(stage="", source_asset_id="", non_native_report_key="", native_scenes=None):
        """Dispatch non-native acceptance first, or native-only with a verified linked original."""
        return actions["imk_qa_request"](stage=stage, source_asset_id=source_asset_id, non_native_report_key=non_native_report_key, native_scenes=native_scenes)
    api.register_panel_rpc("imk_qa_request", imk_qa_request)
    @api.register_pipeline_node("island-media-kit.imk_qa_request")
    def node_imk_qa_request(ctx):
        return handler(actions["imk_qa_request"])(ctx)

    @api.tool(name="imk_qa_get", listener=False)
    def imk_qa_get(request_id=""):
        """Read one acceptance request and its terminal reports without dispatching another run."""
        return actions["imk_qa_get"](request_id=request_id)
    api.register_panel_rpc("imk_qa_get", imk_qa_get)
    @api.register_pipeline_node("island-media-kit.imk_qa_get")
    def node_imk_qa_get(ctx):
        return handler(actions["imk_qa_get"])(ctx)

    @api.tool(name="imk_export_sequence", listener=False)
    def imk_export_sequence(project_id="", sequence_id="", kind="webm", expected_revision=None, render_context=None, job_id="", wait_seconds=0, resolution=0, save_to=""):
        """Export a sequence (trailer or gameplay video) as an MP4, WebM or ProRes MOV file: starts or resumes a background render and returns the files when done."""
        return actions["imk_export_sequence"](project_id=project_id, sequence_id=sequence_id, kind=kind,
            expected_revision=expected_revision, render_context=render_context, job_id=job_id, wait_seconds=wait_seconds, resolution=resolution, save_to=save_to)
    api.register_panel_rpc("imk_export_sequence", imk_export_sequence)

    @api.register_pipeline_node("island-media-kit.imk_export_sequence")
    def node_imk_export_sequence(ctx):
        return handler(actions["imk_export_sequence"])(ctx)

    @api.tool(name="imk_asset_begin", listener=False)
    def imk_asset_begin(project_id="", name="", mime="", size=0, sha256="", chunk_bytes=0):
        """Reserve a scoped asset; bytes stream in bounded, verified chunks (8 MiB, or smaller with chunk_bytes)."""
        return actions["imk_asset_begin"](project_id=project_id, name=name, mime=mime, size=size, sha256=sha256, chunk_bytes=chunk_bytes)

    api.register_panel_rpc("imk_asset_begin", imk_asset_begin)

    @api.register_pipeline_node("island-media-kit.imk_asset_begin")
    def node_imk_asset_begin(ctx):
        return handler(actions["imk_asset_begin"])(ctx)

    @api.tool(name="imk_asset_commit", listener=False)
    def imk_asset_commit(asset_id=""):
        """Verify all chunk hashes, total size, full SHA-256 and container signature before readiness."""
        return actions["imk_asset_commit"](asset_id=asset_id)

    api.register_panel_rpc("imk_asset_commit", imk_asset_commit)

    @api.register_pipeline_node("island-media-kit.imk_asset_commit")
    def node_imk_asset_commit(ctx):
        return handler(actions["imk_asset_commit"])(ctx)

    @api.tool(name="imk_asset_bundle", listener=False)
    def imk_asset_bundle(asset_ids=None, max_bytes=0):
        """Several small stored assets in one call (base64, hash-checked); larger or linked ones are skipped."""
        return actions["imk_asset_bundle"](asset_ids=asset_ids, max_bytes=max_bytes)

    api.register_panel_rpc("imk_asset_bundle", imk_asset_bundle)

    @api.register_pipeline_node("island-media-kit.imk_asset_bundle")
    def node_imk_asset_bundle(ctx):
        return handler(actions["imk_asset_bundle"])(ctx)

    @api.tool(name="imk_asset_get", listener=False)
    def imk_asset_get(asset_id="", index=None, offset=0, length=0):
        """Get a manifest, one integrity-checked chunk, or (length=) a hash-checked slice of a chunk."""
        return actions["imk_asset_get"](asset_id=asset_id, index=index, offset=offset, length=length)

    api.register_panel_rpc("imk_asset_get", imk_asset_get)

    @api.register_pipeline_node("island-media-kit.imk_asset_get")
    def node_imk_asset_get(ctx):
        return handler(actions["imk_asset_get"])(ctx)

    @api.tool(name="imk_asset_list", listener=False)
    def imk_asset_list(project_id=""):
        """List active manifests in the selected scope, optionally for one project."""
        return actions["imk_asset_list"](project_id=project_id)

    api.register_panel_rpc("imk_asset_list", imk_asset_list)

    @api.register_pipeline_node("island-media-kit.imk_asset_list")
    def node_imk_asset_list(ctx):
        return handler(actions["imk_asset_list"])(ctx)

    @api.tool(name="imk_asset_putchunk", listener=False)
    def imk_asset_putchunk(asset_id="", index=0, b64="", sha256=""):
        """Write one exact 8 MiB (or final remainder) chunk with an independently checked hash."""
        return actions["imk_asset_putchunk"](asset_id=asset_id, index=index, b64=b64, sha256=sha256)

    api.register_panel_rpc("imk_asset_putchunk", imk_asset_putchunk)

    @api.register_pipeline_node("island-media-kit.imk_asset_putchunk")
    def node_imk_asset_putchunk(ctx):
        return handler(actions["imk_asset_putchunk"])(ctx)

    @api.tool(name="imk_asset_remove", listener=False)
    def imk_asset_remove(asset_id=""):
        """Remove an unreferenced asset logically; immutable bytes remain for Changes undo."""
        return actions["imk_asset_remove"](asset_id=asset_id)

    api.register_panel_rpc("imk_asset_remove", imk_asset_remove)

    @api.register_pipeline_node("island-media-kit.imk_asset_remove")
    def node_imk_asset_remove(ctx):
        return handler(actions["imk_asset_remove"])(ctx)

    @api.tool(name="imk_storage_cleanup", listener=False)
    def imk_storage_cleanup(confirm=False):
        """Free storage: delete for good the bytes of every asset no project or job uses (removed media, deleted
        projects, old thumbnails). Without confirm=true it only counts what would go."""
        return actions["imk_storage_cleanup"](confirm=confirm in (True, "true", "1", 1))

    api.register_panel_rpc("imk_storage_cleanup", imk_storage_cleanup)

    @api.register_pipeline_node("island-media-kit.imk_storage_cleanup")
    def node_imk_storage_cleanup(ctx):
        return handler(actions["imk_storage_cleanup"])(ctx)

    @api.tool(name="imk_asset_undo", listener=False)
    def imk_asset_undo(undo_id=""):
        """Restore a host-scoped inverse snapshot recorded by a media mutation."""
        return actions["imk_asset_undo"](undo_id=undo_id)

    api.register_panel_rpc("imk_asset_undo", imk_asset_undo)

    @api.register_pipeline_node("island-media-kit.imk_asset_undo")
    def node_imk_asset_undo(ctx):
        return handler(actions["imk_asset_undo"])(ctx)

    @api.tool(name="imk_edit_presets", listener=False)
    def imk_edit_presets():
        """Read all exact source timeline, text, effect, transition and filter presets."""
        return actions["imk_edit_presets"]()

    api.register_panel_rpc("imk_edit_presets", imk_edit_presets)

    @api.register_pipeline_node("island-media-kit.imk_edit_presets")
    def node_imk_edit_presets(ctx):
        return handler(actions["imk_edit_presets"])(ctx)

    @api.tool(name="imk_media_get", listener=False)
    def imk_media_get(project_id="", media_id=""):
        """Read one source-shaped media record from the hydrated project."""
        return actions["imk_media_get"](project_id=project_id, media_id=media_id)

    api.register_panel_rpc("imk_media_get", imk_media_get)

    @api.register_pipeline_node("island-media-kit.imk_media_get")
    def node_imk_media_get(ctx):
        return handler(actions["imk_media_get"])(ctx)

    @api.tool(name="imk_media_list", listener=False)
    def imk_media_list(project_id="", query=""):
        """List (query= finds by name) a project's media: its videos, pictures and sounds."""
        return actions["imk_media_list"](project_id=project_id, query=query)

    api.register_panel_rpc("imk_media_list", imk_media_list)

    @api.register_pipeline_node("island-media-kit.imk_media_list")
    def node_imk_media_list(ctx):
        return handler(actions["imk_media_list"])(ctx)

    @api.tool(name="imk_media_put", listener=False)
    def imk_media_put(project_id="", media_id="", fields=None, expected_revision=0, origin_id=""):
        """Persist validated browser-probe fields and source scene rows through the project revision lock."""
        return actions["imk_media_put"](project_id=project_id, media_id=media_id, fields=fields, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_media_put", imk_media_put)

    @api.register_pipeline_node("island-media-kit.imk_media_put")
    def node_imk_media_put(ctx):
        return handler(actions["imk_media_put"])(ctx)

    @api.tool(name="imk_media_remove", listener=False)
    def imk_media_remove(project_id="", media_id="", expected_revision=0, origin_id=""):
        """Remove media and every sequence's dependent clips before logically retiring unused assets."""
        return actions["imk_media_remove"](project_id=project_id, media_id=media_id, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_media_remove", imk_media_remove)

    @api.register_pipeline_node("island-media-kit.imk_media_remove")
    def node_imk_media_remove(ctx):
        return handler(actions["imk_media_remove"])(ctx)

    @api.tool(name="imk_project_create", listener=False)
    def imk_project_create(name="", fields=None):
        """Create a media project; optional source-shaped initial fields must reference persisted assets."""
        return actions["imk_project_create"](name=name, fields=fields)

    api.register_panel_rpc("imk_project_create", imk_project_create)

    @api.register_pipeline_node("island-media-kit.imk_project_create")
    def node_imk_project_create(ctx):
        return handler(actions["imk_project_create"])(ctx)

    @api.tool(name="imk_project_delete", listener=False)
    def imk_project_delete(project_id="", expected_revision=None):
        """Delete the named project record. Retain referenced asset bytes so changeset restore can recover it."""
        return actions["imk_project_delete"](project_id=project_id, expected_revision=expected_revision)

    api.register_panel_rpc("imk_project_delete", imk_project_delete)

    @api.register_pipeline_node("island-media-kit.imk_project_delete")
    def node_imk_project_delete(ctx):
        return handler(actions["imk_project_delete"])(ctx)

    @api.tool(name="imk_project_duplicate", listener=False)
    def imk_project_duplicate(project_id="", name=""):
        """Duplicate a project's independent editing state; immutable asset data remains referenced."""
        return actions["imk_project_duplicate"](project_id=project_id, name=name)

    api.register_panel_rpc("imk_project_duplicate", imk_project_duplicate)

    @api.register_pipeline_node("island-media-kit.imk_project_duplicate")
    def node_imk_project_duplicate(ctx):
        return handler(actions["imk_project_duplicate"])(ctx)

    @api.tool(name="imk_project_get", listener=False)
    def imk_project_get(project_id=""):
        """Open a source-compatible project with its separate sequences and media records."""
        return actions["imk_project_get"](project_id=project_id)

    api.register_panel_rpc("imk_project_get", imk_project_get)

    @api.register_pipeline_node("island-media-kit.imk_project_get")
    def node_imk_project_get(ctx):
        return handler(actions["imk_project_get"])(ctx)

    @api.tool(name="imk_project_list", listener=False)
    def imk_project_list(query=""):
        """List (query= finds by name) the island media projects in the current scope (Local or a team)."""
        return actions["imk_project_list"](query=query)

    api.register_panel_rpc("imk_project_list", imk_project_list)

    @api.register_pipeline_node("island-media-kit.imk_project_list")
    def node_imk_project_list(ctx):
        return handler(actions["imk_project_list"])(ctx)

    @api.tool(name="imk_project_rename", listener=False)
    def imk_project_rename(project_id="", name="", expected_revision=None, origin_id=""):
        """Rename one project without changing its artwork or sequences."""
        return actions["imk_project_rename"](project_id=project_id, name=name, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_project_rename", imk_project_rename)

    @api.register_pipeline_node("island-media-kit.imk_project_rename")
    def node_imk_project_rename(ctx):
        return handler(actions["imk_project_rename"])(ctx)

    @api.tool(name="imk_project_restore", listener=False)
    def imk_project_restore(project_id="", snapshot=None, expected_revision=None):
        """Restore a complete changeset snapshot, or remove a creation. Reject overwriting a newer revision."""
        return actions["imk_project_restore"](project_id=project_id, snapshot=snapshot, expected_revision=expected_revision)

    api.register_panel_rpc("imk_project_restore", imk_project_restore)

    @api.register_pipeline_node("island-media-kit.imk_project_restore")
    def node_imk_project_restore(ctx):
        return handler(actions["imk_project_restore"])(ctx)

    @api.tool(name="imk_project_save", listener=False)
    def imk_project_save(project_id="", fields=None, expected_revision=None, origin_id=""):
        """Save a project at its current revision. Persist binary media first using asset tools."""
        return actions["imk_project_save"](project_id=project_id, fields=fields, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_project_save", imk_project_save)

    @api.register_pipeline_node("island-media-kit.imk_project_save")
    def node_imk_project_save(ctx):
        return handler(actions["imk_project_save"])(ctx)

    @api.tool(name="imk_render_claim", listener=False)
    def imk_render_claim(job_id="", executor="", request_sha256=""):
        """Claim a queued/interrupted job on this PC; no cross-PC atomic lease is promised."""
        return actions["imk_render_claim"](job_id=job_id, executor=executor, request_sha256=request_sha256)

    api.register_panel_rpc("imk_render_claim", imk_render_claim)

    @api.register_pipeline_node("island-media-kit.imk_render_claim")
    def node_imk_render_claim(ctx):
        return handler(actions["imk_render_claim"])(ctx)

    @api.tool(name="imk_render_complete", listener=False)
    def imk_render_complete(job_id="", executor="", attempt_token="", asset_id=""):
        """Verify stored bytes through the trusted decoder; only then persist succeeded with provenance."""
        return actions["imk_render_complete"](job_id=job_id, executor=executor, attempt_token=attempt_token, asset_id=asset_id)

    api.register_panel_rpc("imk_render_complete", imk_render_complete)

    @api.register_pipeline_node("island-media-kit.imk_render_complete")
    def node_imk_render_complete(ctx):
        return handler(actions["imk_render_complete"])(ctx)

    @api.tool(name="imk_render_fail", listener=False)
    def imk_render_fail(job_id="", executor="", attempt_token="", code="render_failed"):
        """Fail only the current attempt with a safe structured error; partial files never become outputs."""
        return actions["imk_render_fail"](job_id=job_id, executor=executor, attempt_token=attempt_token, code=code)

    api.register_panel_rpc("imk_render_fail", imk_render_fail)

    @api.register_pipeline_node("island-media-kit.imk_render_fail")
    def node_imk_render_fail(ctx):
        return handler(actions["imk_render_fail"])(ctx)

    @api.tool(name="imk_render_list", listener=False)
    def imk_render_list(project_id="", status="", limit=100):
        """List scoped render jobs; no renderer or provider is invoked."""
        return actions["imk_render_list"](project_id=project_id, status=status, limit=limit)

    api.register_panel_rpc("imk_render_list", imk_render_list)

    @api.register_pipeline_node("island-media-kit.imk_render_list")
    def node_imk_render_list(ctx):
        return handler(actions["imk_render_list"])(ctx)

    @api.tool(name="imk_render_progress", listener=False)
    def imk_render_progress(job_id="", executor="", attempt_token="", progress=0, phase="rendering"):
        """Heartbeat the current attempt. Progress cannot establish readiness or overwrite cancellation."""
        return actions["imk_render_progress"](job_id=job_id, executor=executor, attempt_token=attempt_token, progress=progress, phase=phase)

    api.register_panel_rpc("imk_render_progress", imk_render_progress)

    @api.register_pipeline_node("island-media-kit.imk_render_progress")
    def node_imk_render_progress(ctx):
        return handler(actions["imk_render_progress"])(ctx)

    @api.tool(name="imk_render_recover", listener=False)
    def imk_render_recover(job_id="", retry=False):
        """Invalidate an expired worker; optionally requeue the same immutable input snapshot."""
        return actions["imk_render_recover"](job_id=job_id, retry=retry)

    api.register_panel_rpc("imk_render_recover", imk_render_recover)

    @api.register_pipeline_node("island-media-kit.imk_render_recover")
    def node_imk_render_recover(ctx):
        return handler(actions["imk_render_recover"])(ctx)

    @api.tool(name="imk_render_restore", listener=False)
    def imk_render_restore(job_id="", undo_id="", expected_revision=None):
        """Restore a ledger-owned snapshot. Never resurrect a live worker or bypass artifact verification."""
        return actions["imk_render_restore"](job_id=job_id, undo_id=undo_id, expected_revision=expected_revision)

    api.register_panel_rpc("imk_render_restore", imk_render_restore)

    @api.register_pipeline_node("island-media-kit.imk_render_restore")
    def node_imk_render_restore(ctx):
        return handler(actions["imk_render_restore"])(ctx)

    @api.tool(name="imk_sequence_apply", listener=False)
    def imk_sequence_apply(project_id='',action='',payload=None,expected_revision=0,origin_id=''):
        """Create/switch/delete/rename/tag a source sequence. Delete confirmation belongs to caller. Source gameplay/trailer defaults, names, migration and current-sequence flushing are preserved."""
        return actions["imk_sequence_apply"](project_id=project_id, action=action, payload=payload, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_sequence_apply", imk_sequence_apply)

    @api.register_pipeline_node("island-media-kit.imk_sequence_apply")
    def node_imk_sequence_apply(ctx):
        return handler(actions["imk_sequence_apply"])(ctx)

    @api.tool(name="imk_sequence_delete", listener=False)
    def imk_sequence_delete(project_id='',payload=None,expected_revision=0,origin_id=''):
        """Apply source sequence delete through the shared project coordinator."""
        return actions["imk_sequence_delete"](project_id=project_id, payload=payload, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_sequence_delete", imk_sequence_delete)

    @api.register_pipeline_node("island-media-kit.imk_sequence_delete")
    def node_imk_sequence_delete(ctx):
        return handler(actions["imk_sequence_delete"])(ctx)

    @api.tool(name="imk_sequence_new", listener=False)
    def imk_sequence_new(project_id='',payload=None,expected_revision=0,origin_id=''):
        """Apply source sequence new through the shared project coordinator."""
        return actions["imk_sequence_new"](project_id=project_id, payload=payload, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_sequence_new", imk_sequence_new)

    @api.register_pipeline_node("island-media-kit.imk_sequence_new")
    def node_imk_sequence_new(ctx):
        return handler(actions["imk_sequence_new"])(ctx)

    @api.tool(name="imk_sequence_rename", listener=False)
    def imk_sequence_rename(project_id='',payload=None,expected_revision=0,origin_id=''):
        """Apply source sequence rename through the shared project coordinator."""
        return actions["imk_sequence_rename"](project_id=project_id, payload=payload, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_sequence_rename", imk_sequence_rename)

    @api.register_pipeline_node("island-media-kit.imk_sequence_rename")
    def node_imk_sequence_rename(ctx):
        return handler(actions["imk_sequence_rename"])(ctx)

    @api.tool(name="imk_sequence_switch", listener=False)
    def imk_sequence_switch(project_id='',payload=None,expected_revision=0,origin_id=''):
        """Apply source sequence switch through the shared project coordinator."""
        return actions["imk_sequence_switch"](project_id=project_id, payload=payload, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_sequence_switch", imk_sequence_switch)

    @api.register_pipeline_node("island-media-kit.imk_sequence_switch")
    def node_imk_sequence_switch(ctx):
        return handler(actions["imk_sequence_switch"])(ctx)

    @api.tool(name="imk_sequence_tag", listener=False)
    def imk_sequence_tag(project_id='',payload=None,expected_revision=0,origin_id=''):
        """Apply source sequence tag through the shared project coordinator."""
        return actions["imk_sequence_tag"](project_id=project_id, payload=payload, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_sequence_tag", imk_sequence_tag)

    @api.register_pipeline_node("island-media-kit.imk_sequence_tag")
    def node_imk_sequence_tag(ctx):
        return handler(actions["imk_sequence_tag"])(ctx)

    @api.tool(name="imk_timeline_apply", listener=False)
    def imk_timeline_apply(project_id='', sequence_id='', action='', payload=None, context=None, expected_revision=0, origin_id=''):
        """Apply one exact source edit transaction. context carries selection/tNow/snap/pps/ripple. Gesture previews stay in the panel; submit one delta relative to the original baseline. Inspector calls within 600ms share one undo entry. Locked tracks refuse edits."""
        return actions["imk_timeline_apply"](project_id=project_id, sequence_id=sequence_id, action=action, payload=payload, context=context, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_timeline_apply", imk_timeline_apply)

    @api.register_pipeline_node("island-media-kit.imk_timeline_apply")
    def node_imk_timeline_apply(ctx):
        return handler(actions["imk_timeline_apply"])(ctx)

    @api.tool(name="imk_timeline_aspect", listener=False)
    def imk_timeline_aspect(project_id='',sequence_id='',payload=None,context=None,expected_revision=0,origin_id=''):
        """Apply source timeline aspect; uses common payload/context transaction contract."""
        return actions["imk_timeline_aspect"](project_id=project_id, sequence_id=sequence_id, payload=payload, context=context, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_timeline_aspect", imk_timeline_aspect)

    @api.register_pipeline_node("island-media-kit.imk_timeline_aspect")
    def node_imk_timeline_aspect(ctx):
        return handler(actions["imk_timeline_aspect"])(ctx)

    @api.tool(name="imk_timeline_attest", listener=False)
    def imk_timeline_attest(project_id='',sequence_id='',payload=None,context=None,expected_revision=0,origin_id=''):
        """Apply source timeline attest; uses common payload/context transaction contract."""
        return actions["imk_timeline_attest"](project_id=project_id, sequence_id=sequence_id, payload=payload, context=context, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_timeline_attest", imk_timeline_attest)

    @api.register_pipeline_node("island-media-kit.imk_timeline_attest")
    def node_imk_timeline_attest(ctx):
        return handler(actions["imk_timeline_attest"])(ctx)

    @api.tool(name="imk_timeline_clip_patch", listener=False)
    def imk_timeline_clip_patch(project_id='',sequence_id='',payload=None,context=None,expected_revision=0,origin_id=''):
        """Apply source timeline clip_patch; uses common payload/context transaction contract."""
        return actions["imk_timeline_clip_patch"](project_id=project_id, sequence_id=sequence_id, payload=payload, context=context, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_timeline_clip_patch", imk_timeline_clip_patch)

    @api.register_pipeline_node("island-media-kit.imk_timeline_clip_patch")
    def node_imk_timeline_clip_patch(ctx):
        return handler(actions["imk_timeline_clip_patch"])(ctx)

    @api.tool(name="imk_timeline_close_gap", listener=False)
    def imk_timeline_close_gap(project_id='',sequence_id='',payload=None,context=None,expected_revision=0,origin_id=''):
        """Apply source timeline close_gap; uses common payload/context transaction contract."""
        return actions["imk_timeline_close_gap"](project_id=project_id, sequence_id=sequence_id, payload=payload, context=context, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_timeline_close_gap", imk_timeline_close_gap)

    @api.register_pipeline_node("island-media-kit.imk_timeline_close_gap")
    def node_imk_timeline_close_gap(ctx):
        return handler(actions["imk_timeline_close_gap"])(ctx)

    @api.tool(name="imk_timeline_delete", listener=False)
    def imk_timeline_delete(project_id='',sequence_id='',payload=None,context=None,expected_revision=0,origin_id=''):
        """Apply source timeline delete; uses common payload/context transaction contract."""
        return actions["imk_timeline_delete"](project_id=project_id, sequence_id=sequence_id, payload=payload, context=context, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_timeline_delete", imk_timeline_delete)

    @api.register_pipeline_node("island-media-kit.imk_timeline_delete")
    def node_imk_timeline_delete(ctx):
        return handler(actions["imk_timeline_delete"])(ctx)

    @api.tool(name="imk_timeline_duplicate", listener=False)
    def imk_timeline_duplicate(project_id='',sequence_id='',payload=None,context=None,expected_revision=0,origin_id=''):
        """Apply source timeline duplicate; uses common payload/context transaction contract."""
        return actions["imk_timeline_duplicate"](project_id=project_id, sequence_id=sequence_id, payload=payload, context=context, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_timeline_duplicate", imk_timeline_duplicate)

    @api.register_pipeline_node("island-media-kit.imk_timeline_duplicate")
    def node_imk_timeline_duplicate(ctx):
        return handler(actions["imk_timeline_duplicate"])(ctx)

    @api.tool(name="imk_timeline_effect", listener=False)
    def imk_timeline_effect(project_id='',sequence_id='',payload=None,context=None,expected_revision=0,origin_id=''):
        """Apply source timeline effect; uses common payload/context transaction contract."""
        return actions["imk_timeline_effect"](project_id=project_id, sequence_id=sequence_id, payload=payload, context=context, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_timeline_effect", imk_timeline_effect)

    @api.register_pipeline_node("island-media-kit.imk_timeline_effect")
    def node_imk_timeline_effect(ctx):
        return handler(actions["imk_timeline_effect"])(ctx)

    @api.tool(name="imk_timeline_filter", listener=False)
    def imk_timeline_filter(project_id='',sequence_id='',payload=None,context=None,expected_revision=0,origin_id=''):
        """Apply source timeline filter; uses common payload/context transaction contract."""
        return actions["imk_timeline_filter"](project_id=project_id, sequence_id=sequence_id, payload=payload, context=context, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_timeline_filter", imk_timeline_filter)

    @api.register_pipeline_node("island-media-kit.imk_timeline_filter")
    def node_imk_timeline_filter(ctx):
        return handler(actions["imk_timeline_filter"])(ctx)

    @api.tool(name="imk_timeline_get", listener=False)
    def imk_timeline_get(project_id='', sequence_id='', origin_id=''):
        """Read a hydrated sequence and its transient undo/redo availability."""
        return actions["imk_timeline_get"](project_id=project_id, sequence_id=sequence_id, origin_id=origin_id)

    api.register_panel_rpc("imk_timeline_get", imk_timeline_get)

    @api.register_pipeline_node("island-media-kit.imk_timeline_get")
    def node_imk_timeline_get(ctx):
        return handler(actions["imk_timeline_get"])(ctx)

    @api.tool(name="imk_timeline_history_clear", listener=False)
    def imk_timeline_history_clear(project_id='',origin_id=''):
        """Clear transient source history when a project is opened or its UI session ends."""
        return actions["imk_timeline_history_clear"](project_id=project_id, origin_id=origin_id)

    api.register_panel_rpc("imk_timeline_history_clear", imk_timeline_history_clear)

    @api.register_pipeline_node("island-media-kit.imk_timeline_history_clear")
    def node_imk_timeline_history_clear(ctx):
        return handler(actions["imk_timeline_history_clear"])(ctx)

    @api.tool(name="imk_timeline_marker_add", listener=False)
    def imk_timeline_marker_add(project_id='',sequence_id='',payload=None,context=None,expected_revision=0,origin_id=''):
        """Apply source timeline marker_add; uses common payload/context transaction contract."""
        return actions["imk_timeline_marker_add"](project_id=project_id, sequence_id=sequence_id, payload=payload, context=context, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_timeline_marker_add", imk_timeline_marker_add)

    @api.register_pipeline_node("island-media-kit.imk_timeline_marker_add")
    def node_imk_timeline_marker_add(ctx):
        return handler(actions["imk_timeline_marker_add"])(ctx)

    @api.tool(name="imk_timeline_marker_remove", listener=False)
    def imk_timeline_marker_remove(project_id='',sequence_id='',payload=None,context=None,expected_revision=0,origin_id=''):
        """Apply source timeline marker_remove; uses common payload/context transaction contract."""
        return actions["imk_timeline_marker_remove"](project_id=project_id, sequence_id=sequence_id, payload=payload, context=context, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_timeline_marker_remove", imk_timeline_marker_remove)

    @api.register_pipeline_node("island-media-kit.imk_timeline_marker_remove")
    def node_imk_timeline_marker_remove(ctx):
        return handler(actions["imk_timeline_marker_remove"])(ctx)

    @api.tool(name="imk_timeline_mode", listener=False)
    def imk_timeline_mode(project_id='',sequence_id='',payload=None,context=None,expected_revision=0,origin_id=''):
        """Apply source timeline mode; uses common payload/context transaction contract."""
        return actions["imk_timeline_mode"](project_id=project_id, sequence_id=sequence_id, payload=payload, context=context, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_timeline_mode", imk_timeline_mode)

    @api.register_pipeline_node("island-media-kit.imk_timeline_mode")
    def node_imk_timeline_mode(ctx):
        return handler(actions["imk_timeline_mode"])(ctx)

    @api.tool(name="imk_timeline_move", listener=False)
    def imk_timeline_move(project_id='',sequence_id='',payload=None,context=None,expected_revision=0,origin_id=''):
        """Apply source timeline move; uses common payload/context transaction contract."""
        return actions["imk_timeline_move"](project_id=project_id, sequence_id=sequence_id, payload=payload, context=context, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_timeline_move", imk_timeline_move)

    @api.register_pipeline_node("island-media-kit.imk_timeline_move")
    def node_imk_timeline_move(ctx):
        return handler(actions["imk_timeline_move"])(ctx)

    @api.tool(name="imk_timeline_navigation", listener=False)
    def imk_timeline_navigation(project_id='',sequence_id='',action='seek',time=0,context=None):
        """Query exact source seek/snap/edit/frame navigation without persisting transient playback."""
        return actions["imk_timeline_navigation"](project_id=project_id, sequence_id=sequence_id, action=action, time=time, context=context)

    api.register_panel_rpc("imk_timeline_navigation", imk_timeline_navigation)

    @api.register_pipeline_node("island-media-kit.imk_timeline_navigation")
    def node_imk_timeline_navigation(ctx):
        return handler(actions["imk_timeline_navigation"])(ctx)

    @api.tool(name="imk_timeline_place_media", listener=False)
    def imk_timeline_place_media(project_id='',sequence_id='',payload=None,context=None,expected_revision=0,origin_id=''):
        """Apply source timeline place_media; uses common payload/context transaction contract."""
        return actions["imk_timeline_place_media"](project_id=project_id, sequence_id=sequence_id, payload=payload, context=context, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_timeline_place_media", imk_timeline_place_media)

    @api.register_pipeline_node("island-media-kit.imk_timeline_place_media")
    def node_imk_timeline_place_media(ctx):
        return handler(actions["imk_timeline_place_media"])(ctx)

    @api.tool(name="imk_timeline_place_text", listener=False)
    def imk_timeline_place_text(project_id='',sequence_id='',payload=None,context=None,expected_revision=0,origin_id=''):
        """Apply source timeline place_text; uses common payload/context transaction contract."""
        return actions["imk_timeline_place_text"](project_id=project_id, sequence_id=sequence_id, payload=payload, context=context, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_timeline_place_text", imk_timeline_place_text)

    @api.register_pipeline_node("island-media-kit.imk_timeline_place_text")
    def node_imk_timeline_place_text(ctx):
        return handler(actions["imk_timeline_place_text"])(ctx)

    @api.tool(name="imk_timeline_preview", listener=False)
    def imk_timeline_preview(state=None,action='',payload=None,context=None):
        """Run a pure edit for gesture preview or diagnostics without persisting project state."""
        return actions["imk_timeline_preview"](state=state, action=action, payload=payload, context=context)

    api.register_panel_rpc("imk_timeline_preview", imk_timeline_preview)

    @api.register_pipeline_node("island-media-kit.imk_timeline_preview")
    def node_imk_timeline_preview(ctx):
        return handler(actions["imk_timeline_preview"])(ctx)

    @api.tool(name="imk_timeline_range_clear", listener=False)
    def imk_timeline_range_clear(project_id='',sequence_id='',payload=None,context=None,expected_revision=0,origin_id=''):
        """Apply source timeline range_clear; uses common payload/context transaction contract."""
        return actions["imk_timeline_range_clear"](project_id=project_id, sequence_id=sequence_id, payload=payload, context=context, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_timeline_range_clear", imk_timeline_range_clear)

    @api.register_pipeline_node("island-media-kit.imk_timeline_range_clear")
    def node_imk_timeline_range_clear(ctx):
        return handler(actions["imk_timeline_range_clear"])(ctx)

    @api.tool(name="imk_timeline_range_in", listener=False)
    def imk_timeline_range_in(project_id='',sequence_id='',payload=None,context=None,expected_revision=0,origin_id=''):
        """Apply source timeline range_in; uses common payload/context transaction contract."""
        return actions["imk_timeline_range_in"](project_id=project_id, sequence_id=sequence_id, payload=payload, context=context, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_timeline_range_in", imk_timeline_range_in)

    @api.register_pipeline_node("island-media-kit.imk_timeline_range_in")
    def node_imk_timeline_range_in(ctx):
        return handler(actions["imk_timeline_range_in"])(ctx)

    @api.tool(name="imk_timeline_range_out", listener=False)
    def imk_timeline_range_out(project_id='',sequence_id='',payload=None,context=None,expected_revision=0,origin_id=''):
        """Apply source timeline range_out; uses common payload/context transaction contract."""
        return actions["imk_timeline_range_out"](project_id=project_id, sequence_id=sequence_id, payload=payload, context=context, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_timeline_range_out", imk_timeline_range_out)

    @api.register_pipeline_node("island-media-kit.imk_timeline_range_out")
    def node_imk_timeline_range_out(ctx):
        return handler(actions["imk_timeline_range_out"])(ctx)

    @api.tool(name="imk_timeline_redo", listener=False)
    def imk_timeline_redo(project_id='',sequence_id='',expected_revision=0,origin_id=''):
        """Redo a source editor transaction."""
        return actions["imk_timeline_redo"](project_id=project_id, sequence_id=sequence_id, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_timeline_redo", imk_timeline_redo)

    @api.register_pipeline_node("island-media-kit.imk_timeline_redo")
    def node_imk_timeline_redo(ctx):
        return handler(actions["imk_timeline_redo"])(ctx)

    @api.tool(name="imk_timeline_remove_media", listener=False)
    def imk_timeline_remove_media(project_id='',sequence_id='',payload=None,context=None,expected_revision=0,origin_id=''):
        """Apply source timeline remove_media; uses common payload/context transaction contract."""
        return actions["imk_timeline_remove_media"](project_id=project_id, sequence_id=sequence_id, payload=payload, context=context, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_timeline_remove_media", imk_timeline_remove_media)

    @api.register_pipeline_node("island-media-kit.imk_timeline_remove_media")
    def node_imk_timeline_remove_media(ctx):
        return handler(actions["imk_timeline_remove_media"])(ctx)

    @api.tool(name="imk_timeline_selection", listener=False)
    def imk_timeline_selection(project_id='',sequence_id='',action='replace',payload=None,current=None):
        """Select/toggle/add/all/clear clips, including locked clips as in the source."""
        return actions["imk_timeline_selection"](project_id=project_id, sequence_id=sequence_id, action=action, payload=payload, current=current)

    api.register_panel_rpc("imk_timeline_selection", imk_timeline_selection)

    @api.register_pipeline_node("island-media-kit.imk_timeline_selection")
    def node_imk_timeline_selection(ctx):
        return handler(actions["imk_timeline_selection"])(ctx)

    @api.tool(name="imk_timeline_split", listener=False)
    def imk_timeline_split(project_id='',sequence_id='',payload=None,context=None,expected_revision=0,origin_id=''):
        """Apply source timeline split; uses common payload/context transaction contract."""
        return actions["imk_timeline_split"](project_id=project_id, sequence_id=sequence_id, payload=payload, context=context, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_timeline_split", imk_timeline_split)

    @api.register_pipeline_node("island-media-kit.imk_timeline_split")
    def node_imk_timeline_split(ctx):
        return handler(actions["imk_timeline_split"])(ctx)

    @api.tool(name="imk_timeline_target", listener=False)
    def imk_timeline_target(project_id='',sequence_id='',payload=None,context=None,expected_revision=0,origin_id=''):
        """Apply source timeline target; uses common payload/context transaction contract."""
        return actions["imk_timeline_target"](project_id=project_id, sequence_id=sequence_id, payload=payload, context=context, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_timeline_target", imk_timeline_target)

    @api.register_pipeline_node("island-media-kit.imk_timeline_target")
    def node_imk_timeline_target(ctx):
        return handler(actions["imk_timeline_target"])(ctx)

    @api.tool(name="imk_timeline_track_toggle", listener=False)
    def imk_timeline_track_toggle(project_id='',sequence_id='',payload=None,context=None,expected_revision=0,origin_id=''):
        """Apply source timeline track_toggle; uses common payload/context transaction contract."""
        return actions["imk_timeline_track_toggle"](project_id=project_id, sequence_id=sequence_id, payload=payload, context=context, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_timeline_track_toggle", imk_timeline_track_toggle)

    @api.register_pipeline_node("island-media-kit.imk_timeline_track_toggle")
    def node_imk_timeline_track_toggle(ctx):
        return handler(actions["imk_timeline_track_toggle"])(ctx)

    @api.tool(name="imk_timeline_transition", listener=False)
    def imk_timeline_transition(project_id='',sequence_id='',payload=None,context=None,expected_revision=0,origin_id=''):
        """Apply source timeline transition; uses common payload/context transaction contract."""
        return actions["imk_timeline_transition"](project_id=project_id, sequence_id=sequence_id, payload=payload, context=context, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_timeline_transition", imk_timeline_transition)

    @api.register_pipeline_node("island-media-kit.imk_timeline_transition")
    def node_imk_timeline_transition(ctx):
        return handler(actions["imk_timeline_transition"])(ctx)

    @api.tool(name="imk_timeline_trim_left", listener=False)
    def imk_timeline_trim_left(project_id='',sequence_id='',payload=None,context=None,expected_revision=0,origin_id=''):
        """Apply source timeline trim_left; uses common payload/context transaction contract."""
        return actions["imk_timeline_trim_left"](project_id=project_id, sequence_id=sequence_id, payload=payload, context=context, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_timeline_trim_left", imk_timeline_trim_left)

    @api.register_pipeline_node("island-media-kit.imk_timeline_trim_left")
    def node_imk_timeline_trim_left(ctx):
        return handler(actions["imk_timeline_trim_left"])(ctx)

    @api.tool(name="imk_timeline_trim_right", listener=False)
    def imk_timeline_trim_right(project_id='',sequence_id='',payload=None,context=None,expected_revision=0,origin_id=''):
        """Apply source timeline trim_right; uses common payload/context transaction contract."""
        return actions["imk_timeline_trim_right"](project_id=project_id, sequence_id=sequence_id, payload=payload, context=context, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_timeline_trim_right", imk_timeline_trim_right)

    @api.register_pipeline_node("island-media-kit.imk_timeline_trim_right")
    def node_imk_timeline_trim_right(ctx):
        return handler(actions["imk_timeline_trim_right"])(ctx)

    @api.tool(name="imk_timeline_undo", listener=False)
    def imk_timeline_undo(project_id='',sequence_id='',expected_revision=0,origin_id=''):
        """Undo a source editor transaction, including media needed by restored clips."""
        return actions["imk_timeline_undo"](project_id=project_id, sequence_id=sequence_id, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_timeline_undo", imk_timeline_undo)

    @api.register_pipeline_node("island-media-kit.imk_timeline_undo")
    def node_imk_timeline_undo(ctx):
        return handler(actions["imk_timeline_undo"])(ctx)

    @api.tool(name="imk_action_catalog", listener=False)
    def imk_action_catalog(action="", offset=0, limit=5, contributions=False):
        """Return the actual registered signatures and matching workflow contributions."""
        return actions["imk_action_catalog"](action=action, offset=offset, limit=limit, contributions=contributions)

    api.register_panel_rpc("imk_action_catalog", imk_action_catalog)

    @api.register_pipeline_node("island-media-kit.imk_action_catalog")
    def node_imk_action_catalog(ctx):
        return handler(actions["imk_action_catalog"])(ctx)

    @api.tool(name="imk_selftest", listener=False)
    def imk_selftest(codec=False, panel=False):
        """Run independent isolated acceptance cases without host data or provider access."""
        return actions["imk_selftest"](codec=codec, panel=panel)

    api.register_panel_rpc("imk_selftest", imk_selftest)

    @api.register_pipeline_node("island-media-kit.imk_selftest")
    def node_imk_selftest(ctx):
        return handler(actions["imk_selftest"])(ctx)

    @api.tool(name="imk_render_runtime_status", listener=False)
    def imk_render_runtime_status():
        """Read-only bounded version/codec probes of existing managed FFmpeg; never install by default."""
        return actions["imk_render_runtime_status"]()

    api.register_panel_rpc("imk_render_runtime_status", imk_render_runtime_status)

    @api.register_pipeline_node("island-media-kit.imk_render_runtime_status")
    def node_imk_render_runtime_status(ctx):
        return handler(actions["imk_render_runtime_status"])(ctx)

    @api.tool(name="imk_render_runtime_install", listener=False)
    def imk_render_runtime_install(confirm=False):
        """Explicitly start Ducky's pinned managed encoder installation; empty-input tests never install."""
        return actions["imk_render_runtime_install"](confirm=confirm)

    api.register_panel_rpc("imk_render_runtime_install", imk_render_runtime_install)

    @api.register_pipeline_node("island-media-kit.imk_render_runtime_install")
    def node_imk_render_runtime_install(ctx):
        return handler(actions["imk_render_runtime_install"])(ctx)

    @api.tool(name="imk_render_native_execute", listener=False)
    def imk_render_native_execute(job_id="", executor="", attempt_token="", inputs=None):
        """Encode approved deterministic lossless inputs, then independently verify stored bytes."""
        return actions["imk_render_native_execute"](job_id=job_id, executor=executor, attempt_token=attempt_token, inputs=inputs)

    api.register_panel_rpc("imk_render_native_execute", imk_render_native_execute)

    @api.register_pipeline_node("island-media-kit.imk_render_native_execute")
    def node_imk_render_native_execute(ctx):
        return handler(actions["imk_render_native_execute"])(ctx)

    @api.tool(name="imk_variant_get", listener=False)
    def imk_variant_get(project_id=""):
        """Read active artwork and the other independent A/B snapshot without loading file bytes."""
        return actions["imk_variant_get"](project_id=project_id)

    api.register_panel_rpc("imk_variant_get", imk_variant_get)

    @api.register_pipeline_node("island-media-kit.imk_variant_get")
    def node_imk_variant_get(ctx):
        return handler(actions["imk_variant_get"])(ctx)

    @api.tool(name="imk_variant_switch", listener=False)
    def imk_variant_switch(project_id="", variant="", expected_revision=None, origin_id=""):
        """Switch A/B artwork, keeping the outgoing snapshot and independently copying a new B."""
        return actions["imk_variant_switch"](project_id=project_id, variant=variant, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_variant_switch", imk_variant_switch)

    @api.register_pipeline_node("island-media-kit.imk_variant_switch")
    def node_imk_variant_switch(ctx):
        return handler(actions["imk_variant_switch"])(ctx)

    @api.tool(name="imk_variant_remove_b", listener=False)
    def imk_variant_remove_b(project_id="", expected_revision=None, origin_id=""):
        """Remove variant B and restore A when B is active; retain artwork bytes for undo."""
        return actions["imk_variant_remove_b"](project_id=project_id, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_variant_remove_b", imk_variant_remove_b)

    @api.register_pipeline_node("island-media-kit.imk_variant_remove_b")
    def node_imk_variant_remove_b(ctx):
        return handler(actions["imk_variant_remove_b"])(ctx)

    @api.tool(name="imk_media_probe", listener=False)
    def imk_media_probe(project_id="", media_id="", expected_revision=0, origin_id="", relink_original: bool=False):
        """Persist actual managed ffprobe observations under the project revision guard."""
        return actions["imk_media_probe"](project_id=project_id, media_id=media_id, expected_revision=expected_revision, origin_id=origin_id, relink_original=relink_original)

    api.register_panel_rpc("imk_media_probe", imk_media_probe)

    @api.register_pipeline_node("island-media-kit.imk_media_probe")
    def node_imk_media_probe(ctx):
        return handler(actions["imk_media_probe"])(ctx)

    @api.tool(name="imk_artwork_specs", listener=False)
    def imk_artwork_specs():
        """Read the six exact export sizes, preview size, adjustment defaults and source policy statements."""
        return actions["imk_artwork_specs"]()

    api.register_panel_rpc("imk_artwork_specs", imk_artwork_specs)

    @api.register_pipeline_node("island-media-kit.imk_artwork_specs")
    def node_imk_artwork_specs(ctx):
        return handler(actions["imk_artwork_specs"])(ctx)

    @api.tool(name="imk_artwork_get", listener=False)
    def imk_artwork_get(project_id="", variant=""):
        """Read persisted current or A/B artwork settings; image bytes remain asset references."""
        return actions["imk_artwork_get"](project_id=project_id, variant=variant)

    api.register_panel_rpc("imk_artwork_get", imk_artwork_get)

    @api.register_pipeline_node("island-media-kit.imk_artwork_get")
    def node_imk_artwork_get(ctx):
        return handler(actions["imk_artwork_get"])(ctx)

    @api.tool(name="imk_artwork_source", listener=False)
    def imk_artwork_source(project_id="", asset_id="", name="", expected_revision=None, origin_id=""):
        """Use an uploaded PNG/JPEG source thumbnail; dimensions are read from actual bytes."""
        return actions["imk_artwork_source"](project_id=project_id, asset_id=asset_id, name=name, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_artwork_source", imk_artwork_source)

    @api.register_pipeline_node("island-media-kit.imk_artwork_source")
    def node_imk_artwork_source(ctx):
        return handler(actions["imk_artwork_source"])(ctx)

    @api.tool(name="imk_artwork_clear", listener=False)
    def imk_artwork_clear(project_id="", expected_revision=None, origin_id=""):
        """Clear source and derived output references; retained assets remain available for undo."""
        return actions["imk_artwork_clear"](project_id=project_id, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_artwork_clear", imk_artwork_clear)

    @api.register_pipeline_node("island-media-kit.imk_artwork_clear")
    def node_imk_artwork_clear(ctx):
        return handler(actions["imk_artwork_clear"])(ctx)

    @api.tool(name="imk_artwork_override", listener=False)
    def imk_artwork_override(project_id="", kind="", asset_id="", expected_revision=None, origin_id=""):
        """Set or clear own art/logo overrides from persisted image assets."""
        return actions["imk_artwork_override"](project_id=project_id, kind=kind, asset_id=asset_id, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_artwork_override", imk_artwork_override)

    @api.register_pipeline_node("island-media-kit.imk_artwork_override")
    def node_imk_artwork_override(ctx):
        return handler(actions["imk_artwork_override"])(ctx)

    @api.tool(name="imk_artwork_box", listener=False)
    def imk_artwork_box(project_id="", box=None, expected_revision=None, origin_id=""):
        """Set the normalized logo extraction/removal box used by the exact source compositor."""
        return actions["imk_artwork_box"](project_id=project_id, box=box, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_artwork_box", imk_artwork_box)

    @api.register_pipeline_node("island-media-kit.imk_artwork_box")
    def node_imk_artwork_box(ctx):
        return handler(actions["imk_artwork_box"])(ctx)

    @api.tool(name="imk_artwork_adjust", listener=False)
    def imk_artwork_adjust(project_id="", adjustments=None, reset=False, expected_revision=None, origin_id=""):
        """Set exposure, contrast, saturation, warmth, vignette, zoom, logo outline/shadow and offsets."""
        return actions["imk_artwork_adjust"](project_id=project_id, adjustments=adjustments, reset=reset, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_artwork_adjust", imk_artwork_adjust)

    @api.register_pipeline_node("island-media-kit.imk_artwork_adjust")
    def node_imk_artwork_adjust(ctx):
        return handler(actions["imk_artwork_adjust"])(ctx)

    @api.tool(name="imk_artwork_layout", listener=False)
    def imk_artwork_layout(project_id="", fields=None, expected_revision=None, origin_id=""):
        """Set source focal points, logo position/scale, lobby logo and background key threshold."""
        return actions["imk_artwork_layout"](project_id=project_id, fields=fields, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_artwork_layout", imk_artwork_layout)

    @api.register_pipeline_node("island-media-kit.imk_artwork_layout")
    def node_imk_artwork_layout(ctx):
        return handler(actions["imk_artwork_layout"])(ctx)

    @api.tool(name="imk_artwork_overlay", listener=False)
    def imk_artwork_overlay(project_id="", overlay_id="", fields=None, remove=False, expected_revision=None, origin_id=""):
        """Add/edit/remove a persisted text or image overlay for the canvas artwork executor."""
        return actions["imk_artwork_overlay"](project_id=project_id, overlay_id=overlay_id, fields=fields, remove=remove, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_artwork_overlay", imk_artwork_overlay)

    @api.register_pipeline_node("island-media-kit.imk_artwork_overlay")
    def node_imk_artwork_overlay(ctx):
        return handler(actions["imk_artwork_overlay"])(ctx)

    @api.tool(name="imk_artwork_variant", listener=False)
    def imk_artwork_variant(project_id="", variant="", remove_b=False, expected_revision=None, origin_id=""):
        """Switch/snapshot independent A/B artwork state, or remove B using reversible project changes."""
        return actions["imk_artwork_variant"](project_id=project_id, variant=variant, remove_b=remove_b, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_artwork_variant", imk_artwork_variant)

    @api.register_pipeline_node("island-media-kit.imk_artwork_variant")
    def node_imk_artwork_variant(ctx):
        return handler(actions["imk_artwork_variant"])(ctx)

    @api.tool(name="imk_artwork_render", listener=False)
    def imk_artwork_render(project_id="", expected_revision=None, origin_id=""):
        """Create a canvas executor request; returns actual image refs only after imk_artwork_complete."""
        return actions["imk_artwork_render"](project_id=project_id, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_artwork_render", imk_artwork_render)

    @api.register_pipeline_node("island-media-kit.imk_artwork_render")
    def node_imk_artwork_render(ctx):
        return handler(actions["imk_artwork_render"])(ctx)

    @api.tool(name="imk_artwork_job_get", listener=False)
    def imk_artwork_job_get(job_id=""):
        """Read artwork executor status and persisted output refs without treating a queued job as ready."""
        return actions["imk_artwork_job_get"](job_id=job_id)

    api.register_panel_rpc("imk_artwork_job_get", imk_artwork_job_get)

    @api.register_pipeline_node("island-media-kit.imk_artwork_job_get")
    def node_imk_artwork_job_get(ctx):
        return handler(actions["imk_artwork_job_get"])(ctx)

    @api.tool(name="imk_artwork_job_restore", listener=False)
    def imk_artwork_job_restore(job_id="", snapshot=None):
        """Restore a scoped changeset artwork-job snapshot, or cancel a job creation."""
        return actions["imk_artwork_job_restore"](job_id=job_id, snapshot=snapshot)

    api.register_panel_rpc("imk_artwork_job_restore", imk_artwork_job_restore)

    @api.register_pipeline_node("island-media-kit.imk_artwork_job_restore")
    def node_imk_artwork_job_restore(ctx):
        return handler(actions["imk_artwork_job_restore"])(ctx)

    @api.tool(name="imk_artwork_complete", listener=False)
    def imk_artwork_complete(job_id="", outputs=None, crops=None, contrast=None, expected_revision=None, origin_id=""):
        """Inspect persisted canvas PNG/JPEG bytes against every exact output spec before saving refs."""
        return actions["imk_artwork_complete"](job_id=job_id, outputs=outputs, crops=crops, contrast=contrast, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_artwork_complete", imk_artwork_complete)

    @api.register_pipeline_node("island-media-kit.imk_artwork_complete")
    def node_imk_artwork_complete(ctx):
        return handler(actions["imk_artwork_complete"])(ctx)

    @api.tool(name="imk_artwork_runtime", listener=False)
    def imk_artwork_runtime():
        """Read local image decoder/compositor availability without installing anything."""
        return actions["imk_artwork_runtime"]()

    api.register_panel_rpc("imk_artwork_runtime", imk_artwork_runtime)

    @api.register_pipeline_node("island-media-kit.imk_artwork_runtime")
    def node_imk_artwork_runtime(ctx):
        return handler(actions["imk_artwork_runtime"])(ctx)

    @api.tool(name="imk_artwork_execute", listener=False)
    def imk_artwork_execute(job_id="", expected_revision=None, origin_id=""):
        """Produce and persist six actual native image exports plus preview for a current artwork job."""
        return actions["imk_artwork_execute"](job_id=job_id, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_artwork_execute", imk_artwork_execute)

    @api.register_pipeline_node("island-media-kit.imk_artwork_execute")
    def node_imk_artwork_execute(ctx):
        return handler(actions["imk_artwork_execute"])(ctx)

    @api.tool(name="imk_artwork_exports", listener=False)
    def imk_artwork_exports(project_id="", variant=""):
        """Return integrity-checked download manifests/filenames for one variant; no fake exports."""
        return actions["imk_artwork_exports"](project_id=project_id, variant=variant)

    api.register_panel_rpc("imk_artwork_exports", imk_artwork_exports)

    @api.register_pipeline_node("island-media-kit.imk_artwork_exports")
    def node_imk_artwork_exports(ctx):
        return handler(actions["imk_artwork_exports"])(ctx)

    @api.tool(name="imk_policy_attest", listener=False)
    def imk_policy_attest(project_id="", index=-1, confirmed=False, expected_revision=None, origin_id=""):
        """Record one explicit manual source policy attestation; AI analysis never sets these."""
        return actions["imk_policy_attest"](project_id=project_id, index=index, confirmed=confirmed, expected_revision=expected_revision, origin_id=origin_id)

    api.register_panel_rpc("imk_policy_attest", imk_policy_attest)

    @api.register_pipeline_node("island-media-kit.imk_policy_attest")
    def node_imk_policy_attest(ctx):
        return handler(actions["imk_policy_attest"])(ctx)

    @api.tool(name="imk_rules_get", listener=False)
    def imk_rules_get():
        """Read exact reference artwork, GA trailer and unedited-gameplay checklist statements."""
        return actions["imk_rules_get"]()

    api.register_panel_rpc("imk_rules_get", imk_rules_get)

    @api.register_pipeline_node("island-media-kit.imk_rules_get")
    def node_imk_rules_get(ctx):
        return handler(actions["imk_rules_get"])(ctx)

    @api.tool(name="imk_submission_readiness", listener=False)
    def imk_submission_readiness(project_id=""):
        """Inspect actual current A/B files and verified video jobs; never count truthy placeholders as ready."""
        return actions["imk_submission_readiness"](project_id=project_id)

    api.register_panel_rpc("imk_submission_readiness", imk_submission_readiness)

    @api.register_pipeline_node("island-media-kit.imk_submission_readiness")
    def node_imk_submission_readiness(ctx):
        return handler(actions["imk_submission_readiness"])(ctx)

    @api.tool(name="imk_gateway_capabilities", listener=False)
    def imk_gateway_capabilities():
        """Inspect actual installed image handlers and chat factories without network or spend."""
        return actions["imk_gateway_capabilities"]()

    api.register_panel_rpc("imk_gateway_capabilities", imk_gateway_capabilities)

    @api.register_pipeline_node("island-media-kit.imk_gateway_capabilities")
    def node_imk_gateway_capabilities(ctx):
        return handler(actions["imk_gateway_capabilities"])(ctx)

    @api.tool(name="imk_gateway_generate", listener=False)
    def imk_gateway_generate(prompt="", model="", size="", quality="", gateway_id="", confirm_spend=False, project_id="",
                             kind="image", confirm=False, duration=0, aspect_ratio="", image=""):
        """Make a picture (kind='image'), video or music with a connected provider and keep it in the project; a paid video/music call answers {needs_confirm, cost} until confirm=true."""
        return resolve_awaitable(actions["imk_gateway_generate"](prompt=prompt, model=model, size=size, quality=quality, gateway_id=gateway_id, confirm_spend=confirm_spend, project_id=project_id,
                                                                 kind=kind, confirm=confirm, duration=duration, aspect_ratio=aspect_ratio, image=image))

    api.register_panel_rpc("imk_gateway_generate", imk_gateway_generate)

    @api.register_pipeline_node("island-media-kit.imk_gateway_generate")
    def node_imk_gateway_generate(ctx):
        return handler(actions["imk_gateway_generate"])(ctx)

    @api.tool(name="imk_gateway_operation", listener=False)
    def imk_gateway_operation(operation=""):
        """Report absent registered edit/vision adapters honestly; local blur is not AI inpainting."""
        return actions["imk_gateway_operation"](operation=operation)

    api.register_panel_rpc("imk_gateway_operation", imk_gateway_operation)

    @api.register_pipeline_node("island-media-kit.imk_gateway_operation")
    def node_imk_gateway_operation(ctx):
        return handler(actions["imk_gateway_operation"])(ctx)

    @api.tool(name="imk_media_link", listener=False)
    def imk_media_link(project_id="", path=""):
        """Link a local original immediately; queue metadata, thumbnails, waveform and720p proxy."""
        return actions["imk_media_link"](project_id=project_id, path=path)

    api.register_panel_rpc("imk_media_link", imk_media_link)

    @api.register_pipeline_node("island-media-kit.imk_media_link")
    def node_imk_media_link(ctx):
        return handler(actions["imk_media_link"])(ctx)

    @api.tool(name="imk_media_ingest_get", listener=False)
    def imk_media_ingest_get(job_id=""):
        """Read background ingest stage and progress without waiting; a job orphaned by an app restart is resumed."""
        return actions["imk_media_ingest_get"](job_id=job_id)

    api.register_panel_rpc("imk_media_ingest_get", imk_media_ingest_get)

    @api.register_pipeline_node("island-media-kit.imk_media_ingest_get")
    def node_imk_media_ingest_get(ctx):
        return handler(actions["imk_media_ingest_get"])(ctx)

    @api.tool(name="imk_media_ingest_retry", listener=False)
    def imk_media_ingest_retry(project_id="", media_id=""):
        """Requeue a failed or stalled linked-media ingest for one media row."""
        return actions["imk_media_ingest_retry"](project_id=project_id, media_id=media_id)

    api.register_panel_rpc("imk_media_ingest_retry", imk_media_ingest_retry)

    @api.register_pipeline_node("island-media-kit.imk_media_ingest_retry")
    def node_imk_media_ingest_retry(ctx):
        return handler(actions["imk_media_ingest_retry"])(ctx)

    @api.tool(name="imk_media_demo", listener=False)
    def imk_media_demo(project_id=""):
        """Add real demo footage (three rendered clips and a music bed) to a project as linked originals."""
        return actions["imk_media_demo"](project_id=project_id)

    api.register_panel_rpc("imk_media_demo", imk_media_demo)

    @api.register_pipeline_node("island-media-kit.imk_media_demo")
    def node_imk_media_demo(ctx):
        return handler(actions["imk_media_demo"])(ctx)

    def with_pictures(result, paths):
        """An agent's tool result carries the pictures themselves, as Ducky's view_image does."""
        if not (isinstance(result, dict) and result.get("ok") and paths):
            return result
        try:
            import json
            from mcp.server.fastmcp import Image
            return [json.dumps(result)] + [Image(path=path) for path in paths]
        except Exception:
            return result

    def imk_media_frames(project_id="", media_id="", times=None, count=6, width=640):
        return actions["imk_media_frames"](project_id=project_id, media_id=media_id, times=times, count=count, width=width)

    @api.tool(name="imk_media_frames", listener=False)
    def imk_media_frames_tool(project_id="", media_id="", times=None, count=8, width=640):
        """Look at a video: frames at the given source times in seconds, else `count` frames spread over it (one per analysed scene when it has few). Shows you the frames; each also has its time and JPEG path (a reference for an image model)."""
        out = imk_media_frames(project_id=project_id, media_id=media_id, times=times, count=count, width=width)
        return with_pictures(out, [f["path"] for f in out.get("frames", [])] if isinstance(out, dict) else [])

    api.register_panel_rpc("imk_media_frames", imk_media_frames)

    @api.register_pipeline_node("island-media-kit.imk_media_frames")
    def node_imk_media_frames(ctx):
        return handler(actions["imk_media_frames"])(ctx)

    def imk_media_add_picture(project_id="", path="", name="", minutes=60, asset_ref=""):
        return actions["imk_media_add_picture"](project_id=project_id, path=path, name=name, minutes=minutes, asset_ref=asset_ref)

    @api.tool(name="imk_media_add_picture", listener=False)
    def imk_media_add_picture_tool(project_id="", path="", name="", minutes=60, asset_ref=""):
        """Add a picture to the project's media: the PNG/JPEG file at `path`, a stored picture (`asset_ref`, e.g. from imk_gateway_generate), or else the newest picture you made yourself in the last `minutes` (your own image generation, or Ducky's image tools). Shows you the picture; put the returned item.id in brief.logo_media_id for the end card."""
        out = imk_media_add_picture(project_id=project_id, path=path, name=name, minutes=minutes, asset_ref=asset_ref)
        return with_pictures(out, [out["path"]] if isinstance(out, dict) and out.get("path") else [])

    api.register_panel_rpc("imk_media_add_picture", imk_media_add_picture)

    @api.register_pipeline_node("island-media-kit.imk_media_add_picture")
    def node_imk_media_add_picture(ctx):
        return handler(actions["imk_media_add_picture"])(ctx)

    @api.tool(name="imk_voices", listener=False)
    def imk_voices():
        """Voices for voice-overs: Windows voices on this PC and every plugin voice Ducky's AI speaks with."""
        return actions["imk_voices"]()

    api.register_panel_rpc("imk_voices", imk_voices)

    @api.register_pipeline_node("island-media-kit.imk_voices")
    def node_imk_voices(ctx):
        return handler(actions["imk_voices"])(ctx)

    @api.tool(name="imk_voiceover_generate", listener=False)
    def imk_voiceover_generate(project_id="", text="", voice="", name="", sequence_id="", at=None, origin_id=""):
        """Speak one voice-over line with a Ducky voice (id from imk_voices) and keep it as a voice-over line
        (audio media row with vo={text, voice, source}). at = seconds from the video start puts it on the
        voice-over track of sequence_id (default the current video); sequence_id alone appends it after the last line."""
        return actions["imk_voiceover_generate"](project_id=project_id, text=text, voice=voice, name=name, sequence_id=sequence_id, at=at, origin_id=origin_id)

    api.register_panel_rpc("imk_voiceover_generate", imk_voiceover_generate)

    @api.register_pipeline_node("island-media-kit.imk_voiceover_generate")
    def node_imk_voiceover_generate(ctx):
        return handler(actions["imk_voiceover_generate"])(ctx)

    @api.tool(name="imk_voiceover_update", listener=False)
    def imk_voiceover_update(project_id="", media_id="", text="", voice="", origin_id=""):
        """Re-speak a voice-over line in place (new words and/or voice; same media row). Its clips in every
        video keep their start and take the new length."""
        return actions["imk_voiceover_update"](project_id=project_id, media_id=media_id, text=text, voice=voice, origin_id=origin_id)

    api.register_panel_rpc("imk_voiceover_update", imk_voiceover_update)

    @api.register_pipeline_node("island-media-kit.imk_voiceover_update")
    def node_imk_voiceover_update(ctx):
        return handler(actions["imk_voiceover_update"])(ctx)

    @api.tool(name="imk_voiceover_save", listener=False)
    def imk_voiceover_save(project_id="", b64="", mime="audio/webm", name="", text="", sequence_id="", at=None, origin_id=""):
        """Store a recorded voice-over take (base64 audio) as a voice-over line with its words in text;
        at (seconds) and/or sequence_id put it on the voice-over track."""
        return actions["imk_voiceover_save"](project_id=project_id, b64=b64, mime=mime, name=name, text=text, sequence_id=sequence_id, at=at, origin_id=origin_id)

    api.register_panel_rpc("imk_voiceover_save", imk_voiceover_save)

    @api.register_pipeline_node("island-media-kit.imk_voiceover_save")
    def node_imk_voiceover_save(ctx):
        return handler(actions["imk_voiceover_save"])(ctx)

    @api.tool(name="imk_export_folder", listener=False)
    def imk_export_folder(folder=""):
        """Read, or set with folder=, where finished exports are copied (default Videos\\Island Media Kit)."""
        return actions["imk_export_folder"](folder=folder)

    api.register_panel_rpc("imk_export_folder", imk_export_folder)

    @api.register_pipeline_node("island-media-kit.imk_export_folder")
    def node_imk_export_folder(ctx):
        return handler(actions["imk_export_folder"])(ctx)

    @api.tool(name="imk_export_save", listener=False)
    def imk_export_save(job_id="", folder="", filename=""):
        """Copy a finished export into the export folder (or folder=) and return the saved file's path."""
        return actions["imk_export_save"](job_id=job_id, folder=folder, filename=filename)

    api.register_panel_rpc("imk_export_save", imk_export_save)

    @api.register_pipeline_node("island-media-kit.imk_export_save")
    def node_imk_export_save(ctx):
        return handler(actions["imk_export_save"])(ctx)

    @api.tool(name="imk_export_reveal", listener=False)
    def imk_export_reveal(path=""):
        """Show a saved export in File Explorer."""
        return actions["imk_export_reveal"](path=path)

    api.register_panel_rpc("imk_export_reveal", imk_export_reveal)

    @api.register_pipeline_node("island-media-kit.imk_export_reveal")
    def node_imk_export_reveal(ctx):
        return handler(actions["imk_export_reveal"])(ctx)

    @api.tool(name="imk_trailer_plan", listener=False)
    def imk_trailer_plan(project_id='', sequence_id='', brief=None, target=24, seed=0, media_ids=None, draft=None, origin_id=''):
        """Plan an Auto Trailer (hook, features, action montage, end card) from analysed footage; pass a draft to validate it."""
        return actions["imk_trailer_plan"](project_id=project_id, sequence_id=sequence_id, brief=brief, target=target, seed=seed, media_ids=media_ids, draft=draft, origin_id=origin_id)

    api.register_panel_rpc("imk_trailer_plan", imk_trailer_plan)

    @api.register_pipeline_node("island-media-kit.imk_trailer_plan")
    def node_imk_trailer_plan(ctx):
        return handler(actions["imk_trailer_plan"])(ctx)

    @api.tool(name="imk_trailer_get", listener=False)
    def imk_trailer_get(project_id='', sequence_id=''):
        """Read the Auto Trailer plan stored for a sequence."""
        return actions["imk_trailer_get"](project_id=project_id, sequence_id=sequence_id)

    api.register_panel_rpc("imk_trailer_get", imk_trailer_get)

    @api.register_pipeline_node("island-media-kit.imk_trailer_get")
    def node_imk_trailer_get(ctx):
        return handler(actions["imk_trailer_get"])(ctx)

    @api.tool(name="imk_trailer_build", listener=False)
    def imk_trailer_build(project_id='', sequence_id='', plan=None, expected_revision=0, origin_id='', new_sequence=False, name=''):
        """Lay the plan on a sequence (shots, text, end card, voice-over, music; or one gameplay take).
        new_sequence=True creates the trailer/gameplay video first and builds into it; otherwise it replaces the sequence's clips (undoable)."""
        return actions["imk_trailer_build"](project_id=project_id, sequence_id=sequence_id, plan=plan, expected_revision=expected_revision, origin_id=origin_id, new_sequence=new_sequence, name=name)

    api.register_panel_rpc("imk_trailer_build", imk_trailer_build)

    @api.register_pipeline_node("island-media-kit.imk_trailer_build")
    def node_imk_trailer_build(ctx):
        return handler(actions["imk_trailer_build"])(ctx)

    @api.tool(name="imk_render_source_decode", listener=False)
    def imk_render_source_decode(job_id="", executor="", attempt_token="", media_id="", kind="prepare", start=0, duration=0):
        """Queue original verification, full-resolution frame, or <=5s stereo PCM segment."""
        return actions["imk_render_source_decode"](job_id=job_id, executor=executor, attempt_token=attempt_token, media_id=media_id, kind=kind, start=start, duration=duration)

    api.register_panel_rpc("imk_render_source_decode", imk_render_source_decode)

    @api.register_pipeline_node("island-media-kit.imk_render_source_decode")
    def node_imk_render_source_decode(ctx):
        return handler(actions["imk_render_source_decode"])(ctx)

    @api.tool(name="imk_render_source_get", listener=False)
    def imk_render_source_get(source_job_id=""):
        """Poll one scoped original decode result; no paths or source bytes returned."""
        return actions["imk_render_source_get"](source_job_id=source_job_id)

    api.register_panel_rpc("imk_render_source_get", imk_render_source_get)

    @api.register_pipeline_node("island-media-kit.imk_render_source_get")
    def node_imk_render_source_get(ctx):
        return handler(actions["imk_render_source_get"])(ctx)

    @api.tool(name="imk_render_source_url", listener=False)
    def imk_render_source_url(job_id="", executor="", attempt_token="", media_id=""):
        """Resolve a verified ORIGINAL stream for export only; never a proxy URL."""
        return actions["imk_render_source_url"](job_id=job_id, executor=executor, attempt_token=attempt_token, media_id=media_id)

    api.register_panel_rpc("imk_render_source_url", imk_render_source_url)

    @api.register_pipeline_node("island-media-kit.imk_render_source_url")
    def node_imk_render_source_url(ctx):
        return handler(actions["imk_render_source_url"])(ctx)

    @api.tool(name="imk_golden_request", listener=False)
    def imk_golden_request(project_id="", sequence_id="", times=None, width=0, height=0, action="frames"):
        """Ask the open Media Kit panel to capture reference frames, context, the export flow or an audio reference of a saved sequence, for checking output."""
        from .golden import normalize_mcp_request
        try:
            times, width, height = normalize_mcp_request(times, width, height)
        except (ValueError, TypeError):
            return dict(ok=False, code="invalid_arguments", error="Supply canonical integer dimensions and a finite JSON array of times.")
        return actions["imk_golden_request"](project_id=project_id, sequence_id=sequence_id, times=times, width=width, height=height, action=action)

    api.register_panel_rpc("imk_golden_request", imk_golden_request)

    @api.register_pipeline_node("island-media-kit.imk_golden_request")
    def node_imk_golden_request(ctx):
        return handler(actions["imk_golden_request"])(ctx)

    @api.tool(name="imk_golden_get", listener=False)
    def imk_golden_get(request_id=""):
        """Read a reference capture request's status and the frames or evidence the Media Kit panel returned."""
        return actions["imk_golden_get"](request_id=request_id)

    api.register_panel_rpc("imk_golden_get", imk_golden_get)

    @api.register_pipeline_node("island-media-kit.imk_golden_get")
    def node_imk_golden_get(ctx):
        return handler(actions["imk_golden_get"])(ctx)

    return {
        "imk_golden_request": imk_golden_request,
        "imk_golden_get": imk_golden_get,
        **installed_exports,
        "imk_export_sequence": imk_export_sequence,
        "imk_qa_request": imk_qa_request,
        "imk_qa_get": imk_qa_get,
        "imk_render_source_decode": imk_render_source_decode,
        "imk_render_source_get": imk_render_source_get,
        "imk_render_source_url": imk_render_source_url,
        "imk_media_link": imk_media_link,
        "imk_media_demo": imk_media_demo,
        "imk_trailer_plan": imk_trailer_plan,
        "imk_export_folder": imk_export_folder,
        "imk_voices": imk_voices,
        "imk_media_frames": imk_media_frames,
        "imk_media_add_picture": imk_media_add_picture,
        "imk_voiceover_generate": imk_voiceover_generate,
        "imk_voiceover_update": imk_voiceover_update,
        "imk_voiceover_save": imk_voiceover_save,
        "imk_export_save": imk_export_save,
        "imk_export_reveal": imk_export_reveal,
        "imk_trailer_get": imk_trailer_get,
        "imk_trailer_build": imk_trailer_build,
        "imk_media_ingest_get": imk_media_ingest_get,
        "imk_artwork_specs": imk_artwork_specs,
        "imk_artwork_get": imk_artwork_get,
        "imk_artwork_source": imk_artwork_source,
        "imk_artwork_clear": imk_artwork_clear,
        "imk_artwork_override": imk_artwork_override,
        "imk_artwork_box": imk_artwork_box,
        "imk_artwork_adjust": imk_artwork_adjust,
        "imk_artwork_layout": imk_artwork_layout,
        "imk_artwork_overlay": imk_artwork_overlay,
        "imk_artwork_variant": imk_artwork_variant,
        "imk_artwork_render": imk_artwork_render,
        "imk_artwork_job_get": imk_artwork_job_get,
        "imk_artwork_job_restore": imk_artwork_job_restore,
        "imk_artwork_complete": imk_artwork_complete,
        "imk_artwork_runtime": imk_artwork_runtime,
        "imk_artwork_execute": imk_artwork_execute,
        "imk_artwork_exports": imk_artwork_exports,
        "imk_policy_attest": imk_policy_attest,
        "imk_rules_get": imk_rules_get,
        "imk_submission_readiness": imk_submission_readiness,
        "imk_gateway_capabilities": imk_gateway_capabilities,
        "imk_gateway_generate": imk_gateway_generate,
        "imk_gateway_operation": imk_gateway_operation,
        "imk_media_probe": imk_media_probe,
        "imk_variant_get": imk_variant_get,
        "imk_variant_switch": imk_variant_switch,
        "imk_variant_remove_b": imk_variant_remove_b,
        "imk_action_catalog": imk_action_catalog,
        "imk_asset_begin": imk_asset_begin,
        "imk_asset_commit": imk_asset_commit,
        "imk_asset_get": imk_asset_get,
        "imk_asset_bundle": imk_asset_bundle,
        "imk_asset_list": imk_asset_list,
        "imk_asset_putchunk": imk_asset_putchunk,
        "imk_asset_remove": imk_asset_remove,
        "imk_asset_undo": imk_asset_undo,
        "imk_storage_cleanup": imk_storage_cleanup,
        "imk_edit_presets": imk_edit_presets,
        "imk_media_get": imk_media_get,
        "imk_media_list": imk_media_list,
        "imk_media_put": imk_media_put,
        "imk_media_remove": imk_media_remove,
        "imk_project_create": imk_project_create,
        "imk_project_delete": imk_project_delete,
        "imk_project_duplicate": imk_project_duplicate,
        "imk_project_get": imk_project_get,
        "imk_project_list": imk_project_list,
        "imk_project_rename": imk_project_rename,
        "imk_project_restore": imk_project_restore,
        "imk_project_save": imk_project_save,
        "imk_render_claim": imk_render_claim,
        "imk_render_complete": imk_render_complete,
        "imk_render_fail": imk_render_fail,
        "imk_render_list": imk_render_list,
        "imk_render_native_execute": imk_render_native_execute,
        "imk_render_progress": imk_render_progress,
        "imk_render_recover": imk_render_recover,
        "imk_render_restore": imk_render_restore,
        "imk_render_runtime_install": imk_render_runtime_install,
        "imk_render_runtime_status": imk_render_runtime_status,
        "imk_selftest": imk_selftest,
        "imk_sequence_apply": imk_sequence_apply,
        "imk_sequence_delete": imk_sequence_delete,
        "imk_sequence_new": imk_sequence_new,
        "imk_sequence_rename": imk_sequence_rename,
        "imk_sequence_switch": imk_sequence_switch,
        "imk_sequence_tag": imk_sequence_tag,
        "imk_timeline_apply": imk_timeline_apply,
        "imk_timeline_aspect": imk_timeline_aspect,
        "imk_timeline_attest": imk_timeline_attest,
        "imk_timeline_clip_patch": imk_timeline_clip_patch,
        "imk_timeline_close_gap": imk_timeline_close_gap,
        "imk_timeline_delete": imk_timeline_delete,
        "imk_timeline_duplicate": imk_timeline_duplicate,
        "imk_timeline_effect": imk_timeline_effect,
        "imk_timeline_filter": imk_timeline_filter,
        "imk_timeline_get": imk_timeline_get,
        "imk_timeline_history_clear": imk_timeline_history_clear,
        "imk_timeline_marker_add": imk_timeline_marker_add,
        "imk_timeline_marker_remove": imk_timeline_marker_remove,
        "imk_timeline_mode": imk_timeline_mode,
        "imk_timeline_move": imk_timeline_move,
        "imk_timeline_navigation": imk_timeline_navigation,
        "imk_timeline_place_media": imk_timeline_place_media,
        "imk_timeline_place_text": imk_timeline_place_text,
        "imk_timeline_preview": imk_timeline_preview,
        "imk_timeline_range_clear": imk_timeline_range_clear,
        "imk_timeline_range_in": imk_timeline_range_in,
        "imk_timeline_range_out": imk_timeline_range_out,
        "imk_timeline_redo": imk_timeline_redo,
        "imk_timeline_remove_media": imk_timeline_remove_media,
        "imk_timeline_selection": imk_timeline_selection,
        "imk_timeline_split": imk_timeline_split,
        "imk_timeline_target": imk_timeline_target,
        "imk_timeline_track_toggle": imk_timeline_track_toggle,
        "imk_timeline_transition": imk_timeline_transition,
        "imk_timeline_trim_left": imk_timeline_trim_left,
        "imk_timeline_trim_right": imk_timeline_trim_right,
        "imk_timeline_undo": imk_timeline_undo,
        "imk_shots_start": imk_shots_start,
        "imk_media_ingest_retry": imk_media_ingest_retry,
        "imk_shots_get": imk_shots_get,
        "imk_shots_cancel": imk_shots_cancel,
        **installed_artwork,
        **installed_studio,
        **added,
    }
