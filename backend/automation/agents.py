"""AI work in the panel runs as a Ducky agent chat that the person can watch.

The panel describes the job (make a video from a brief, fix the export checks, make an end-card
picture); this module writes the agent's task in plain words, opens a chat with the model or agent
the person picked, starts the run and brings the chat on screen. The agent works with the imk_*
tools, so the open panel shows every change as it happens and lists it in History as AI steps.
These are panel calls only: an agent never starts another agent through them.
"""
import threading
import time
import uuid

JOBS = ("make_video", "fix_issues", "end_card_picture")
MAX_TEXT = 600


def _clean(value, limit=MAX_TEXT):
    return " ".join(str(value or "").split())[:limit]


def _line(label, value):
    value = _clean(value)
    return "- " + label + ": " + value + "\n" if value else ""


def _media_lines(project, ids):
    rows = {m.get("id"): m for m in (project.get("video") or {}).get("media", [])}
    out = []
    for mid in ids or []:
        m = rows.get(mid)
        if m:
            length = m.get("duration")
            out.append("  - " + _clean(m.get("name"), 120) + " (media_id " + mid + (", %.1f s" % length if isinstance(length, (int, float)) else "") + ")")
    return "\n".join(out)


def _sequence(project, sequence_id):
    video = project.get("video") or {}
    seqs = video.get("seqs") or []
    return next((q for q in seqs if q.get("id") == sequence_id), None) or next((q for q in seqs if q.get("id") == video.get("seqCur")), None) or {}


def _brief_block(project, brief):
    b = brief if isinstance(brief, dict) else {}
    style = b.get("style") if isinstance(b.get("style"), dict) else {}
    gameplay = b.get("video_type") == "gameplay_video"
    text = "Brief:\n"
    text += _line("Video", "gameplay video (one unedited take of real gameplay, no text, music or voice-over)" if gameplay else "trailer")
    text += _line("Title", b.get("title")) + _line("Idea", b.get("idea")) + _line("Island code", b.get("island_code"))
    text += _line("Style", " · ".join(_clean(v, 40) for v in (style.get("type"), style.get("mood"), style.get("look")) if v))
    if b.get("target"):
        text += _line("Length", str(b.get("target")) + " seconds (Discover needs 15 to 30)")
    footage = _media_lines(project, b.get("media_ids"))
    if footage:
        text += "- Footage to use:\n" + footage + "\n"
    if not gameplay:
        music = _media_lines(project, [b.get("music_media_id")] if b.get("music_media_id") else [])
        text += "- Music: " + (music.strip(" -") if music else "none") + "\n"
        logo = _media_lines(project, [b.get("logo_media_id")] if b.get("logo_media_id") else [])
        text += "- End-card logo or picture: " + (logo.strip(" -") if logo else "none") + "\n"
        if b.get("ai_voiceover"):
            text += "- Voice-over: write short lines and speak them with voice " + _clean(b.get("voice"), 200) + "\n"
        else:
            text += "- Voice-over: none\n"
    images = b.get("image_gateway") or ""
    if images and not gameplay:
        text += "- Pictures: you may make ONE end-card picture with image gateway " + _clean(images, 80) + " (it costs money; the person approved one)\n"
    return text, gameplay


def make_video_task(project, brief, name):
    block, gameplay = _brief_block(project, brief)
    pid = project.get("id")
    if gameplay:
        steps = (
            "1. Look at the recordings (imk_media_get shows their thumbnails; open them with your image viewing tool) and find a take that opens at the start of the capture (the lobby) and shows real gameplay with the in-game UI.\n"
            "2. Plan it: imk_trailer_plan(project_id, brief={...video_type: \"gameplay_video\"...}, target, media_ids=[...]) and set the take's media_id and start in the draft if a better one exists.\n"
            "3. Build it into a NEW video: imk_trailer_build(project_id, plan=<the plan>, expected_revision=<current revision>, new_sequence=true, name=\"" + name + "\").\n"
        )
    else:
        steps = (
            "1. Study the footage: run imk_shots_start on every video above and poll imk_shots_get until done; look at the frame thumbnails (imk_media_get) to learn what happens where. Skip lobby, menus and idle moments.\n"
            "2. Plan: imk_trailer_plan(project_id, brief={title, idea, island_code, style, video_type: \"trailer\", music_media_id, logo_media_id, ai_voiceover, voice}, target, media_ids=[...]). Then make it better: the strongest moments for the hook and each feature, energy rising into the montage, shots inside the scenes you found. Pass your edited plan back as draft to imk_trailer_plan to check it.\n"
            "3. Voice-over (only if the brief has one): one short line per section that can be said in the section's length (about 2.5 words a second), as plan.voiceover = [{section_id, text, at}] with brief.ai_voiceover = true and brief.voice set. The montage stays silent.\n"
            "4. Pictures (only if the brief allows one and the project has no end-card logo): imk_gateway_generate(prompt, gateway_id, confirm_spend=true, project_id) for one General Audience safe picture of the island, then use it as the end-card picture.\n"
            "5. Build it into a NEW video: imk_trailer_build(project_id, plan=<the plan>, expected_revision=<current revision>, new_sequence=true, name=\"" + name + "\").\n"
        )
    return (
        "You are making a Fortnite island " + ("gameplay video" if gameplay else "trailer") + " for the person in the Island Media Kit (UEFN Ducky), with the imk_* tools. "
        "Read the island-media-kit skill first. Work step by step and say in one short sentence what you are doing: the person watches this chat, and the Island Media Kit panel shows every change live.\n\n"
        "Project: " + _clean(project.get("name"), 120) + " (project_id " + pid + "). Make a NEW video named \"" + name + "\"; never change or delete the person's other videos or media. "
        "Read the current revision (imk_project_get) before every change and pass it as expected_revision; on revision_conflict read it again and retry.\n\n"
        + block + "\nSteps:\n" + steps +
        "Last: check the new video (length, 16:9, and for a trailer no General Audience flagged moments) and fix what fails. Do not export unless the person asks. "
        "End with three or four sentences: what you made, how long it is, and that the General Audience rules in the Export panel are theirs to confirm."
    )


def fix_issues_task(project, sequence, checks):
    pid, sid = project.get("id"), sequence.get("id")
    gameplay = sequence.get("vMode") == "gameplay"
    lines = "".join("- " + _clean(c.get("label"), 120) + (": " + _clean(c.get("detail"), 120) if c.get("detail") else "") + "\n"
                    for c in checks if isinstance(c, dict))
    clips = sequence.get("clips") or []
    empty = not clips
    return (
        "Fix the problems the Island Media Kit found in the video \"" + _clean(sequence.get("name"), 80) + "\" (project_id " + pid + ", sequence_id " + sid + ") so it can be exported for Discover. "
        "Use the imk_* tools and read the island-media-kit skill first. Say in one short sentence what you do at each step: the person watches this chat and the panel updates live.\n\n"
        "Checks that fail:\n" + (lines or "- (none listed)\n") + "\n"
        "Rules: a " + ("gameplay video is ONE unedited take of real gameplay with the in-game UI, opening at the start of the capture (the lobby), 15 to 30 seconds, 16:9, no text, no outside music or voice" if gameplay else
                       "trailer is 15 to 30 seconds, 16:9 footage with real gameplay, no General Audience flagged moments") + ".\n"
        + ("The video is empty: build it from the project's footage. Study the videos (imk_shots_start / imk_shots_get, frame thumbnails from imk_media_get), plan with imk_trailer_plan(project_id, sequence_id, brief, target) and build into this video with imk_trailer_build(project_id, sequence_id, plan, expected_revision).\n"
           if empty else
           "Read the timeline (imk_timeline_get) and the media (imk_project_get), then fix it with the timeline tools (trim, move, delete, place media) or rebuild it with imk_trailer_plan / imk_trailer_build on this sequence_id.\n")
        + "Read the current revision before every change. Never tick the General Audience confirmations (imk_timeline_attest): only the person can confirm those; tell them which ones are left. "
        "Do not export. End with a short list of what you changed and what is left for the person."
    )


def picture_task(project, brief, gateway):
    b = brief if isinstance(brief, dict) else {}
    style = b.get("style") if isinstance(b.get("style"), dict) else {}
    return (
        "Make ONE end-card picture for the Fortnite island \"" + _clean(b.get("title") or project.get("name"), 80) + "\" in the Island Media Kit (project_id " + project.get("id") + "), with the imk_* tools. "
        "Say in one short sentence what you do at each step: the person watches this chat.\n\n"
        + _line("Idea", b.get("idea")) + _line("Style", " · ".join(_clean(v, 40) for v in (style.get("type"), style.get("mood"), style.get("look")) if v)) +
        "\n1. Look at the project's key art and footage thumbnails (imk_project_get, imk_media_get) so the picture matches the island's look.\n"
        "2. Write an image prompt: a bold, General Audience safe picture of the island, no text, no real brands or people, room in the middle for the island code under it.\n"
        "3. Generate it: imk_gateway_generate(prompt, gateway_id=\"" + _clean(gateway, 80) + "\", confirm_spend=true, project_id) — the person approved one paid picture. "
        "If it fails because the account may not use that model (403), try once more with model=\"dall-e-3\"; for any other failure say the reason the tool gave and stop.\n"
        "4. Add it to the project as an image named \"End card picture\": imk_media_put(project_id, media_id=<new short id>, fields={asset_ref: <the returned asset id>, name: \"End card picture\", kind: \"image\"}, expected_revision).\n"
        "End with one sentence saying the picture is in the project's media; the panel puts it on the end card."
    )


def build(api, core):
    def ducky():
        from frontend.ui_web import panel_api as pa
        from frontend.ui_web.agent_modes import run_message, is_agent_running
        return pa, run_message, is_agent_running

    def show_chat(conv_id):
        # Opening the chat goes through the panel's own HTTP server: never block this call on it.
        def go():
            try:
                from backend.tools.panel.panel_ui import _navigate
                _navigate("chat", conv_id)
            except Exception:
                pass
        threading.Thread(target=go, daemon=True).start()

    def imk_agent_start(project_id="", job="", brief=None, sequence_id="", model="", checks=None, name="", gateway_id=""):
        """Start a Ducky agent chat that does an AI job in this project and show it."""
        try:
            pid = core.safe_id(project_id)
            project = core.get_project(pid)
            if not project:
                return dict(ok=False, code="not_found", error="Open a project first.")
            if job not in JOBS:
                return dict(ok=False, code="invalid_job", error="Unknown AI job.")
            b = dict(brief) if isinstance(brief, dict) else {}
            if gateway_id:
                b["image_gateway"] = str(gateway_id)
            if job == "make_video":
                video_name = _clean(name or ((b.get("title") or project.get("name") or "Island") + (" · gameplay" if b.get("video_type") == "gameplay_video" else " · trailer")), 60)
                task, title = make_video_task(project, b, video_name), "Island Media Kit · " + video_name
            elif job == "fix_issues":
                sequence = _sequence(project, sequence_id)
                if not sequence:
                    return dict(ok=False, code="not_found", error="That video is not in this project.")
                task, title = fix_issues_task(project, sequence, checks if isinstance(checks, list) else []), "Island Media Kit · fix " + _clean(sequence.get("name"), 40)
            else:
                if not gateway_id:
                    return dict(ok=False, code="invalid_arguments", error="Pick the image model first.")
                task, title = picture_task(project, b, gateway_id), "Island Media Kit · end-card picture"
            pa, run_message, _ = ducky()
            config = {"title": title[:120]}
            if str(model or "").strip() and str(model).strip().lower() != "default":
                config["favorite_models"] = [str(model).strip()]
            chat = pa.shared_panel_api().create_conversation("", config=config)
            conv_id = str(chat.get("id") or "")
            if not conv_id:
                return dict(ok=False, code="chat_failed", error="Ducky could not open a chat for the agent.")
            if not (chat.get("model") or "").strip() and (chat.get("coding_agent") or "ducky") == "ducky":
                return dict(ok=False, code="model_required", chat_id=conv_id,
                            error="Pick a model for the agent, or set a Default Model in Settings → LLMs.")
            run_message(conv_id, task, "agent", "")
            show_chat(conv_id)
            record = dict(id=uuid.uuid4().hex[:12], chat_id=conv_id, job=job, project_id=pid, sequence_id=sequence_id or "",
                          title=title, model=chat.get("model") or "", agent=chat.get("coding_agent") or "ducky", started=int(time.time() * 1000))
            core.data.put("agentjob." + conv_id, record)
            return dict(ok=True, item=record)
        except ValueError as exc:
            return dict(ok=False, code="agent_failed", error=str(exc))
        except Exception as exc:
            return dict(ok=False, code="agent_failed", error="The agent could not be started: " + type(exc).__name__)

    def imk_agent_status(chat_id=""):
        """Whether an agent chat started from the panel is still working."""
        try:
            cid = core.safe_id(chat_id)
            record = core.data.get("agentjob." + cid)
            _, _, is_agent_running = ducky()
            return dict(ok=True, chat_id=cid, running=bool(is_agent_running(cid)), item=record if isinstance(record, dict) else None)
        except Exception as exc:
            return dict(ok=False, code="status_failed", error=type(exc).__name__)

    def imk_agent_open(chat_id=""):
        """Bring an agent chat on screen."""
        try:
            show_chat(core.safe_id(chat_id))
            return dict(ok=True)
        except Exception as exc:
            return dict(ok=False, code="open_failed", error=type(exc).__name__)

    def imk_agent_stop(chat_id=""):
        """Stop an agent chat that is still working."""
        try:
            pa, _, is_agent_running = ducky()
            cid = core.safe_id(chat_id)
            if is_agent_running(cid):
                pa.cancel_agent(cid)
            return dict(ok=True, running=bool(is_agent_running(cid)))
        except Exception as exc:
            return dict(ok=False, code="stop_failed", error=type(exc).__name__)

    return {"imk_agent_start": imk_agent_start, "imk_agent_status": imk_agent_status,
            "imk_agent_open": imk_agent_open, "imk_agent_stop": imk_agent_stop}
