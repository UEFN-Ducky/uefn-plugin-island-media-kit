"""Literal MCP, RPC and node adapters for the studio actions: limits, motion, music, record, stream."""
import functools

NAMES = ["imk_limits_get", "imk_motion_generate", "imk_motion_edit", "imk_motion_list", "imk_motion_render",
         "imk_motion_place", "imk_motion_frame_claim", "imk_motion_frame_put", "imk_music_generate",
         "imk_sfx_generate", "imk_voice_script", "imk_record_start", "imk_record_stop", "imk_record_list",
         "imk_record_save_replay", "imk_stream_targets", "imk_stream_target_set", "imk_stream_start",
         "imk_stream_stop", "imk_stream_status", "imk_timeline_batch"]


def install(api, actions, handler):
    @api.tool(name="imk_limits_get", listener=False)
    def imk_limits_get():
        """Read the preview, render, record and stream limits from Settings (max seconds, height, fps, MB, jobs)."""
        return actions["imk_limits_get"]()
    api.register_panel_rpc("imk_limits_get", imk_limits_get)
    @api.register_pipeline_node("island-media-kit.imk_limits_get")
    def node_imk_limits_get(ctx):
        return handler(actions["imk_limits_get"])(ctx)

    @api.tool(name="imk_motion_generate", listener=False)
    def imk_motion_generate(project_id="", prompt="", template="", params=None, html="", name="", fps=30):
        """Make a code-drawn motion graphics scene from one of 22 templates (title card, lower third, countdown, logo reveal, a whole narrated story film...) or your own validated render(t) html (its code, or the full path of a .html file). imk_motion_list gives the templates' fields; a picture field takes the full path of a file."""
        return actions["imk_motion_generate"](project_id=project_id, prompt=prompt, template=template, params=params, html=html, name=name, fps=fps)
    api.register_panel_rpc("imk_motion_generate", imk_motion_generate)
    @api.register_pipeline_node("island-media-kit.imk_motion_generate")
    def node_imk_motion_generate(ctx):
        return handler(actions["imk_motion_generate"])(ctx)

    @api.tool(name="imk_motion_edit", listener=False)
    def imk_motion_edit(project_id="", scene_id="", params=None, replace=None, html="", name="", fps=30):
        """Change a motion scene's params, code (replace=[{find, replace}]) or whole html (text, or the full path of a .html file); it is validated before it is kept."""
        return actions["imk_motion_edit"](project_id=project_id, scene_id=scene_id, params=params, replace=replace, html=html, name=name, fps=fps)
    api.register_panel_rpc("imk_motion_edit", imk_motion_edit)
    @api.register_pipeline_node("island-media-kit.imk_motion_edit")
    def node_imk_motion_edit(ctx):
        return handler(actions["imk_motion_edit"])(ctx)

    @api.tool(name="imk_motion_list", listener=False)
    def imk_motion_list(project_id="", scene_id="", include_html=False, save_to=""):
        """List a project's motion scenes (or one, with its html) and the motion templates. save_to writes one scene's code to a .html file (full path), to edit there and give back to imk_motion_edit."""
        return actions["imk_motion_list"](project_id=project_id, scene_id=scene_id, include_html=include_html, save_to=save_to)
    api.register_panel_rpc("imk_motion_list", imk_motion_list)
    @api.register_pipeline_node("island-media-kit.imk_motion_list")
    def node_imk_motion_list(ctx):
        return handler(actions["imk_motion_list"])(ctx)

    @api.tool(name="imk_motion_render", listener=False)
    def imk_motion_render(project_id="", scene_id="", fps=30, out_path=""):
        """Render a motion scene to a frame-exact mp4 (5 s at 30 fps is 150 frames); works with the Media Kit panel hidden."""
        return actions["imk_motion_render"](project_id=project_id, scene_id=scene_id, fps=fps, out_path=out_path)
    api.register_panel_rpc("imk_motion_render", imk_motion_render)
    @api.register_pipeline_node("island-media-kit.imk_motion_render")
    def node_imk_motion_render(ctx):
        return handler(actions["imk_motion_render"])(ctx)

    @api.tool(name="imk_motion_place", listener=False)
    def imk_motion_place(project_id="", scene_id="", sequence_id="", at=None, fps=30, origin_id="", track="", transparent=False, job_id="", wait_seconds=100, clip_id=""):
        """Put a motion scene on the timeline at `at` seconds (works with the panel hidden). transparent=true renders it with alpha as an overlay; track="__top" puts it on a new lane above the others, or name a lane id. clip_id: give a clip that shows this scene its new picture instead; place, length and effects stay. A long scene answers status "running" with a job_id: call again with only that job_id until it is placed."""
        return actions["imk_motion_place"](project_id=project_id, scene_id=scene_id, sequence_id=sequence_id, at=at, fps=fps, origin_id=origin_id, track=track, transparent=transparent, job_id=job_id, wait_seconds=wait_seconds, clip_id=clip_id)
    api.register_panel_rpc("imk_motion_place", imk_motion_place)
    @api.register_pipeline_node("island-media-kit.imk_motion_place")
    def node_imk_motion_place(ctx):
        @functools.wraps(actions["imk_motion_place"])
        def placed(**kw):  # a workflow goes on when the clip is there
            out = actions["imk_motion_place"](**kw)
            while out.get("status") == "running":
                out = actions["imk_motion_place"](job_id=out["job_id"])
            return out
        return handler(placed)(ctx)

    @api.tool(name="imk_motion_frame_claim", listener=False)
    def imk_motion_frame_claim():
        """Panel helper: the batch of motion frames a render is waiting for (scene html, size, frames [{id, index, t}]), or none."""
        return actions["imk_motion_frame_claim"]()
    api.register_panel_rpc("imk_motion_frame_claim", imk_motion_frame_claim)
    @api.register_pipeline_node("island-media-kit.imk_motion_frame_claim")
    def node_imk_motion_frame_claim(ctx):
        return handler(actions["imk_motion_frame_claim"])(ctx)

    @api.tool(name="imk_motion_frame_put", listener=False)
    def imk_motion_frame_put(job_id="", rgba_b64=""):
        """Panel helper: hand back one drawn motion frame (its frame id) as a base64 PNG, or raw RGBA."""
        return actions["imk_motion_frame_put"](job_id=job_id, rgba_b64=rgba_b64)
    api.register_panel_rpc("imk_motion_frame_put", imk_motion_frame_put)
    @api.register_pipeline_node("island-media-kit.imk_motion_frame_put")
    def node_imk_motion_frame_put(ctx):
        return handler(actions["imk_motion_frame_put"])(ctx)

    @api.tool(name="imk_timeline_batch", listener=False)
    def imk_timeline_batch(project_id="", sequence_id="", steps=None, origin_id=""):
        """Many timeline edits in one call, in order: steps=[{action, payload, context}] with imk_timeline_apply's actions; "$N" in a payload is the clip step N made and "$N.track" its lane. Returns ok, revision and the clip ids each step made."""
        return actions["imk_timeline_batch"](project_id=project_id, sequence_id=sequence_id, steps=steps, origin_id=origin_id)
    api.register_panel_rpc("imk_timeline_batch", imk_timeline_batch)
    @api.register_pipeline_node("island-media-kit.imk_timeline_batch")
    def node_imk_timeline_batch(ctx):
        return handler(actions["imk_timeline_batch"])(ctx)

    @api.tool(name="imk_music_generate", listener=False)
    def imk_music_generate(project_id="", style="edm", bpm=128, bars=16, seed=1, name="", score_json=None,
                           duck=None, sequence_id="", at=None, origin_id=""):
        """Generate background music (edm, lofi, chiptune, cinematic) as a 48 kHz WAV in the project's media; `at` puts it on the timeline."""
        return actions["imk_music_generate"](project_id=project_id, style=style, bpm=bpm, bars=bars, seed=seed, name=name, score_json=score_json, duck=duck, sequence_id=sequence_id, at=at, origin_id=origin_id)
    api.register_panel_rpc("imk_music_generate", imk_music_generate)
    @api.register_pipeline_node("island-media-kit.imk_music_generate")
    def node_imk_music_generate(ctx):
        return handler(actions["imk_music_generate"])(ctx)

    @api.tool(name="imk_sfx_generate", listener=False)
    def imk_sfx_generate(project_id="", preset="", name="", gain=.8, sequence_id="", at=None, origin_id=""):
        """Make a sound effect (click, pop, whoosh, riser, impact, coin, explosion and more) as audio media; an empty preset lists them."""
        return actions["imk_sfx_generate"](project_id=project_id, preset=preset, name=name, gain=gain, sequence_id=sequence_id, at=at, origin_id=origin_id)
    api.register_panel_rpc("imk_sfx_generate", imk_sfx_generate)
    @api.register_pipeline_node("island-media-kit.imk_sfx_generate")
    def node_imk_sfx_generate(ctx):
        return handler(actions["imk_sfx_generate"])(ctx)

    @api.tool(name="imk_voice_script", listener=False)
    def imk_voice_script(project_id="", script="", voice="", bpm=128, beats_per_bar=4, start_bar=0,
                         sequence_id="", origin_id="", dry_run=False):
        """Speak a script as voice-over lines that each start on a bar line of the music; returns duck regions for imk_music_generate."""
        return actions["imk_voice_script"](project_id=project_id, script=script, voice=voice, bpm=bpm, beats_per_bar=beats_per_bar, start_bar=start_bar, sequence_id=sequence_id, origin_id=origin_id, dry_run=dry_run)
    api.register_panel_rpc("imk_voice_script", imk_voice_script)
    @api.register_pipeline_node("island-media-kit.imk_voice_script")
    def node_imk_voice_script(ctx):
        return handler(actions["imk_voice_script"])(ctx)

    @api.tool(name="imk_record_start", listener=False)
    def imk_record_start(mode="record", target="screen", title="", fps: int | None = None, audio: str | None = None,
                         max_seconds: int | None = None, replay_seconds: int | None = None, label="", project_id: str | None = None):
        """Start recording the screen, a window, UEFN or Fortnite (mode=record), or a replay buffer of the last seconds (mode=replay); max_seconds=0 records until stopped. The take is added to project_id however it ends. A value you give is used as given; one you leave out comes from imk_record_settings. The answer names both."""
        return actions["imk_record_start"](mode=mode, target=target, title=title, fps=fps, audio=audio, max_seconds=max_seconds, replay_seconds=replay_seconds, label=label, project_id=project_id)
    api.register_panel_rpc("imk_record_start", imk_record_start)
    @api.register_pipeline_node("island-media-kit.imk_record_start")
    def node_imk_record_start(ctx):
        return handler(actions["imk_record_start"])(ctx)

    @api.tool(name="imk_record_stop", listener=False)
    def imk_record_stop(record_id="", save_seconds=None, project_id=""):
        """Stop a recording; with project_id the file is added to that project's media."""
        return actions["imk_record_stop"](record_id=record_id, save_seconds=save_seconds, project_id=project_id)
    api.register_panel_rpc("imk_record_stop", imk_record_stop)
    @api.register_pipeline_node("island-media-kit.imk_record_stop")
    def node_imk_record_stop(ctx):
        return handler(actions["imk_record_stop"])(ctx)

    @api.tool(name="imk_record_list", listener=False)
    def imk_record_list():
        """List screen recordings and replay buffers running or finished this session."""
        return actions["imk_record_list"]()
    api.register_panel_rpc("imk_record_list", imk_record_list)
    @api.register_pipeline_node("island-media-kit.imk_record_list")
    def node_imk_record_list(ctx):
        return handler(actions["imk_record_list"])(ctx)

    @api.tool(name="imk_record_save_replay", listener=False)
    def imk_record_save_replay(record_id="", seconds=None, project_id=""):
        """Save the last seconds of a running replay buffer (it keeps buffering); with project_id it joins that project's media."""
        return actions["imk_record_save_replay"](record_id=record_id, seconds=seconds, project_id=project_id)
    api.register_panel_rpc("imk_record_save_replay", imk_record_save_replay)
    @api.register_pipeline_node("island-media-kit.imk_record_save_replay")
    def node_imk_record_save_replay(ctx):
        return handler(actions["imk_record_save_replay"])(ctx)

    @api.tool(name="imk_stream_targets", listener=False)
    def imk_stream_targets():
        """List live-stream targets (YouTube, Twitch, Kick, custom): on/off, server and whether a key is saved."""
        return actions["imk_stream_targets"]()
    api.register_panel_rpc("imk_stream_targets", imk_stream_targets)
    @api.register_pipeline_node("island-media-kit.imk_stream_targets")
    def node_imk_stream_targets(ctx):
        return handler(actions["imk_stream_targets"])(ctx)

    @api.tool(name="imk_stream_target_set", listener=False)
    def imk_stream_target_set(service, enabled=None, server=None):
        """Turn a live-stream target on or off or change its RTMP(S) server; stream keys are set in Settings, never here."""
        return actions["imk_stream_target_set"](service=service, enabled=enabled, server=server)
    api.register_panel_rpc("imk_stream_target_set", imk_stream_target_set)
    @api.register_pipeline_node("island-media-kit.imk_stream_target_set")
    def node_imk_stream_target_set(ctx):
        return handler(actions["imk_stream_target_set"])(ctx)

    @api.tool(name="imk_stream_start", listener=False)
    def imk_stream_start(preset="1080p30", source=None, overlay=None, services=None):
        """Go live to every enabled target at 720p30, 1080p30 or 1080p60, with an optional motion-scene overlay."""
        return actions["imk_stream_start"](preset=preset, source=source, overlay=overlay, services=services)
    api.register_panel_rpc("imk_stream_start", imk_stream_start)
    @api.register_pipeline_node("island-media-kit.imk_stream_start")
    def node_imk_stream_start(ctx):
        return handler(actions["imk_stream_start"])(ctx)

    @api.tool(name="imk_stream_stop", listener=False)
    def imk_stream_stop():
        """End the live stream on every target."""
        return actions["imk_stream_stop"]()
    api.register_panel_rpc("imk_stream_stop", imk_stream_stop)
    @api.register_pipeline_node("island-media-kit.imk_stream_stop")
    def node_imk_stream_stop(ctx):
        return handler(actions["imk_stream_stop"])(ctx)

    @api.tool(name="imk_stream_status", listener=False)
    def imk_stream_status():
        """Live-stream health: state, fps, bitrate, dropped frames, reconnects and each target's state."""
        return actions["imk_stream_status"]()
    api.register_panel_rpc("imk_stream_status", imk_stream_status)
    @api.register_pipeline_node("island-media-kit.imk_stream_status")
    def node_imk_stream_status(ctx):
        return handler(actions["imk_stream_status"])(ctx)

    # One locals() snapshot: a compiled (Nuitka) comprehension has its own empty locals().
    found = locals()
    return {name: found[name] for name in NAMES}
