"""Single literal registration owner for existing export lifecycle actions.

Render validates optional context before hashing; adapters never mutate it.
Artifact bytes remain available through the existing imk_asset_get action.
Central registrations installs this helper once and keeps its frozen name census.
"""
from __future__ import annotations

EXPORT_NAMES = ["imk_render_config","imk_render_create","imk_render_background_start","imk_render_get","imk_render_cancel"]


def install(api, actions, handler):
    """Register the existing MCP/RPC/node surfaces exactly once per plugin load."""
    if any(name not in actions for name in EXPORT_NAMES):
        raise ValueError("Export lifecycle actions are incomplete.")

    from .exports import wrap_export_actions
    actions = wrap_export_actions(actions)

    @api.tool(name="imk_render_config", listener=False)
    def imk_render_config(project_id="", sequence_id="", kind="webm", render_context=None, resolution=0):
        """Get the exact immutable source-canvas configuration and current encoder capabilities."""
        return actions["imk_render_config"](project_id=project_id, sequence_id=sequence_id, kind=kind, render_context=render_context, resolution=resolution)

    api.register_panel_rpc("imk_render_config", imk_render_config)

    @api.register_pipeline_node("island-media-kit.imk_render_config")
    def node_imk_render_config(ctx):
        return handler(actions["imk_render_config"])(ctx)

    @api.tool(name="imk_render_create", listener=False)
    def imk_render_create(project_id="", sequence_id="", kind="webm", expected_revision=None, origin_id="", render_context=None, resolution=0):
        """Queue an immutable sequence revision (webm, mp4 or prores) at 480/720/1080/1440/2160 lines (0 = the format's default). An unavailable encoder becomes an explicit failed job."""
        return actions["imk_render_create"](project_id=project_id, sequence_id=sequence_id, kind=kind, expected_revision=expected_revision, origin_id=origin_id, render_context=render_context, resolution=resolution)

    api.register_panel_rpc("imk_render_create", imk_render_create)

    @api.register_pipeline_node("island-media-kit.imk_render_create")
    def node_imk_render_create(ctx):
        return handler(actions["imk_render_create"])(ctx)

    @api.tool(name="imk_render_background_start", listener=False)
    def imk_render_background_start(job_id=""):
        """Schedule a queued render, waiting in the backend when the encoder is busy."""
        return actions["imk_render_background_start"](job_id=job_id)

    api.register_panel_rpc("imk_render_background_start", imk_render_background_start)

    @api.register_pipeline_node("island-media-kit.imk_render_background_start")
    def node_imk_render_background_start(ctx):
        return handler(actions["imk_render_background_start"])(ctx)

    @api.tool(name="imk_render_get", listener=False)
    def imk_render_get(job_id=""):
        """Read a job, immutable render request and artifact provenance."""
        return actions["imk_render_get"](job_id=job_id)

    api.register_panel_rpc("imk_render_get", imk_render_get)

    @api.register_pipeline_node("island-media-kit.imk_render_get")
    def node_imk_render_get(ctx):
        return handler(actions["imk_render_get"])(ctx)

    @api.tool(name="imk_render_cancel", listener=False)
    def imk_render_cancel(job_id=""):
        """Persist cancellation and invalidate the attempt; executors must stop and discard partial output."""
        return actions["imk_render_cancel"](job_id=job_id)

    api.register_panel_rpc("imk_render_cancel", imk_render_cancel)

    @api.register_pipeline_node("island-media-kit.imk_render_cancel")
    def node_imk_render_cancel(ctx):
        return handler(actions["imk_render_cancel"])(ctx)


    return {
        "imk_render_config": imk_render_config,
        "imk_render_create": imk_render_create,
        "imk_render_background_start": imk_render_background_start,
        "imk_render_get": imk_render_get,
        "imk_render_cancel": imk_render_cancel,
    }
