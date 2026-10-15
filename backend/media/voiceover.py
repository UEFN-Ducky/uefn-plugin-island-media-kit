"""Voice-overs spoken by the same voices Ducky's AI uses: Windows voices and plugin voices.

A voice-over line is an audio media row that keeps its words: ``vo = {text, voice, source}``
(``source`` is ``tts`` for a spoken line, ``mic`` for a microphone take). A video has as many
lines as it needs, each a clip on the sequence's voice-over track (a lane flagged ``vo``).

``imk_voices`` lists the voices (Windows Speech voices installed on this PC, plus every voice a
plugin contributes, static in its manifest or listed live such as an ElevenLabs account).
``imk_voiceover_generate`` speaks a line and stores it, and with ``at`` (or ``sequence_id``) puts
it on the voice-over track. ``imk_voiceover_update`` re-speaks a line in place: new audio, same
row, its clips keep their start and take the new length. Microphone takes arrive through
``imk_voiceover_save`` (base64 audio from the panel).
"""
from __future__ import annotations
import base64
import hashlib
import io
import math
import re
import subprocess
import tempfile
import uuid
import wave
from pathlib import Path

CHUNK = 8 * 1024 * 1024
MAX_SCRIPT = 4000
MAX_AUDIO = 64 * 1024 * 1024
MAX_AT = 36000
AUDIO_MIMES = {"audio/wav": ".wav", "audio/x-wav": ".wav", "audio/mpeg": ".mp3", "audio/mp3": ".mp3",
               "audio/webm": ".webm", "audio/ogg": ".ogg", "audio/mp4": ".m4a", "audio/x-m4a": ".m4a"}
ISLAND_CODE = re.compile(r"\b(\d{4})-(\d{4})-(\d{4})\b")


def speakable(text):
    """The words a voice reads: an island code (1234-5678-9012) is read digit by digit, by group."""
    return ISLAND_CODE.sub(lambda m: ", ".join(" ".join(group) for group in m.groups()), str(text or ""))


def _windows_voices():
    try:
        from backend.voice.windows_tts import _run
    except ImportError:
        return []
    result = _run()
    rows = []
    for voice in (result or {}).get("voices") or []:
        vid = str((voice or {}).get("id") or "").strip()
        if vid:
            rows.append(dict(id="windows:" + vid, label=str(voice.get("label") or vid), provider="Windows",
                             lang=str(voice.get("lang") or "")))
    return rows


def _plugin_voices():
    try:
        from backend.uefn_plugins.host import (get_contributions, get_tts_synthesizer,
                                               get_tts_voices_lister, is_plugin_enabled)
    except ImportError:
        return []
    contributions = get_contributions() or {}
    rows = []
    for row in contributions.get("tts_voices") or []:
        pid, vid = str(row.get("plugin_id") or ""), str(row.get("id") or "")
        if pid and vid and is_plugin_enabled(pid) and get_tts_synthesizer(pid):
            rows.append(dict(id="plugin:" + pid + ":" + vid, label=str(row.get("label") or vid), provider=pid, lang=""))
    for pid in contributions.get("tts_voice_plugins") or []:
        lister = get_tts_voices_lister(pid)
        if not lister or not get_tts_synthesizer(pid):
            continue
        try:
            listed = lister() or []
        except Exception:
            continue
        for item in listed[:300]:
            vid = str((item or {}).get("id") or "").strip()
            if vid:
                rows.append(dict(id="plugin:" + pid + ":" + vid, label=str(item.get("label") or vid), provider=pid, lang=""))
    return rows


def list_voices():
    seen, out = set(), []
    for row in _windows_voices() + _plugin_voices():
        if row["id"] not in seen:
            seen.add(row["id"])
            out.append(row)
    return out


def synthesize(text, voice):
    """Speak ``text``; returns (bytes, mime). Raises ValueError with a sentence the person can act on."""
    voice = str(voice or "")
    if voice.startswith("plugin:"):
        _, pid, vid = (voice.split(":", 2) + ["", ""])[:3]
        from backend.uefn_plugins.host import get_tts_synthesizer, is_plugin_enabled
        synth = get_tts_synthesizer(pid)
        if not synth or not is_plugin_enabled(pid):
            raise ValueError("The " + pid + " voice plugin is not turned on.")
        result = synth(text, vid)
    else:
        from backend.voice.windows_tts import _run
        result = _run(text, voice[len("windows:"):] if voice.startswith("windows:") else "")
    if not isinstance(result, dict) or result.get("ok") is False or not result.get("audio_base64"):
        raise ValueError(str((result or {}).get("error") or "The voice could not speak this script."))
    raw = base64.b64decode(result["audio_base64"])
    mime = str(result.get("mime") or "audio/wav").lower()
    if mime not in AUDIO_MIMES:
        raise ValueError("The voice returned an audio format the editor cannot use (" + mime + ").")
    if not raw or len(raw) > MAX_AUDIO:
        raise ValueError("The voice returned no audio, or too much.")
    return raw, mime


def _wav_seconds(raw):
    try:
        with wave.open(io.BytesIO(raw)) as take:
            frames, rate = take.getnframes(), take.getframerate()
    except (wave.Error, EOFError, ValueError, OSError):
        return None
    return frames / rate if frames > 0 and rate > 0 else None


def audio_duration(raw, mime):
    """Seconds of audio, read by the managed ffprobe (WAV, MP3, WebM, OGG, M4A). A microphone take
    (WebM without a duration in its header) is timed by its last packet; a WAV without the
    managed runtime is timed from its header."""
    try:
        from ..render.runtime import _helper, _NO_WINDOW
        binaries, _ = _helper()
        probe = str(binaries()[1])
    except Exception:
        probe = None
    if probe:
        with tempfile.TemporaryDirectory(prefix="imk-voice-") as folder:
            path = Path(folder) / ("take" + AUDIO_MIMES.get(mime, ".bin"))
            path.write_bytes(raw)
            try:
                out = subprocess.run([probe, "-v", "error", "-show_entries", "format=duration", "-of",
                                      "default=nw=1:nk=1", str(path)], capture_output=True, text=True,
                                     timeout=30, creationflags=_NO_WINDOW)
                value = float((out.stdout or "").strip().splitlines()[0])
                if math.isfinite(value) and value > 0:
                    return value
            except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
                pass
            try:
                out = subprocess.run([probe, "-v", "error", "-select_streams", "a:0", "-show_entries",
                                      "packet=pts_time,duration_time", "-of", "csv=p=0", str(path)],
                                     capture_output=True, text=True, timeout=60, creationflags=_NO_WINDOW)
                last = 0.
                for row in (out.stdout or "").splitlines():
                    parts = [p for p in row.strip().split(",") if p and p != "N/A"]
                    if parts:
                        last = max(last, sum(float(p) for p in parts[:2]))
                if math.isfinite(last) and last > 0:
                    return last
            except (OSError, ValueError, subprocess.TimeoutExpired):
                pass
    if mime in ("audio/wav", "audio/x-wav"):
        return _wav_seconds(raw)
    return None


def _at(value):
    """None when no time was given; otherwise seconds from the start of the video."""
    if value is None or value == "":
        return None
    try:
        at = float(value)
    except (TypeError, ValueError):
        raise ValueError("at must be seconds from the start of the video.") from None
    if not math.isfinite(at) or at < 0 or at > MAX_AT:
        raise ValueError("at must be seconds from the start of the video.")
    return at


def build(api, core, actions):
    def store(project_id, raw, mime, name, vo, media_id=None, hue=270):
        pid = core.safe_id(project_id)
        project = core.get_project(pid)
        if not project:
            raise ValueError("Open a project first.")
        duration = audio_duration(raw, mime)
        if not duration:
            raise ValueError("The audio could not be read back; try another voice or take.")
        digest = hashlib.sha256(raw).hexdigest()
        begun = actions["imk_asset_begin"](project_id=pid, name=name, mime=mime, size=len(raw), sha256=digest)
        if not begun.get("ok"):
            raise ValueError(begun.get("error") or "The audio could not be stored.")
        aid = (begun.get("item") or {}).get("id") or begun.get("asset_id")
        for index in range(0, (len(raw) + CHUNK - 1) // CHUNK):
            part = raw[index * CHUNK:(index + 1) * CHUNK]
            put = actions["imk_asset_putchunk"](asset_id=aid, index=index, b64=base64.b64encode(part).decode("ascii"),
                                                sha256=hashlib.sha256(part).hexdigest())
            if not put.get("ok"):
                raise ValueError(put.get("error") or "The audio could not be stored.")
        done = actions["imk_asset_commit"](asset_id=aid)
        if not done.get("ok"):
            raise ValueError(done.get("error") or "The audio could not be stored.")
        mid = media_id or uuid.uuid4().hex[:12]
        for _attempt in range(3):
            revision = (core.get_project(pid) or {}).get("revision")
            result = actions["imk_media_put"](project_id=pid, media_id=mid, expected_revision=revision,
                fields=dict(asset_ref=aid, name=name, kind="audio", duration=round(duration, 3), hue=hue, vo=vo))
            if result.get("ok") or result.get("code") != "revision_conflict":
                break
        if not result.get("ok"):
            raise ValueError(result.get("error") or "The audio could not be added to the project.")
        # Exports need verified audio details (channels, sample rate): probe the stored take now.
        probe = actions.get("imk_media_probe")
        if probe:
            for _attempt in range(3):
                revision = (core.get_project(pid) or {}).get("revision")
                probed = probe(project_id=pid, media_id=mid, expected_revision=revision)
                if probed.get("ok") or probed.get("code") != "revision_conflict":
                    break
        project = core.get_project(pid) or {}
        media = next((m for m in project.get("video", {}).get("media", []) if m.get("id") == mid), None)
        return dict(ok=True, item=media or dict(id=mid, asset_ref=aid, kind="audio", name=name, duration=duration, vo=vo),
                    revision=project.get("revision"))

    def place(result, project_id, sequence_id, at, origin_id):
        """Put a just-stored line on the voice-over track when a sequence or a time was given."""
        if at is None and not sequence_id:
            return result
        placer = getattr(core, "voiceover_place", None)
        if placer is None:
            return dict(result, placed=None, place_error="The timeline is unavailable; place the line with imk_timeline_place_media.")
        placed = placer(project_id=project_id, sequence_id=sequence_id or "", media_id=result["item"]["id"], at=at, origin_id=origin_id)
        if not placed.get("ok"):
            return dict(result, placed=None, place_error=placed.get("error") or "The line could not be placed.")
        return dict(result, revision=placed.get("revision", result.get("revision")),
                    placed=dict(clip_id=placed["clip_id"], start=placed["start"], track=placed["track"], sequence_id=placed["sequence_id"]))

    def script_of(text):
        script = str(text or "").replace("\r\n", "\n").replace("\r", "\n").strip()
        if not script:
            raise ValueError("Write the voice-over line first.")
        if len(script) > MAX_SCRIPT:
            raise ValueError("Keep the line under " + str(MAX_SCRIPT) + " characters.")
        return script

    def refit(pid, mid, duration, origin_id):
        """Every clip that plays the line keeps its start and takes the new length, in every video."""
        from ..edit.timeline import refit_voiceover
        doc = core.get_project(pid) or {}
        video = doc.get("video") or {}
        if not any(c.get("mediaId") == mid for c in video.get("clips", []) + [c for q in video.get("seqs", []) for c in q.get("clips", [])]):
            return 0, doc.get("revision")
        count = dict(n=0)
        def change(doc):
            video = doc.setdefault("video", {})
            video["clips"], top = refit_voiceover(video.get("clips", []), mid, duration)
            inside = 0
            for q in video.get("seqs", []):
                q["clips"], n = refit_voiceover(q.get("clips", []), mid, duration)
                inside += n
            count["n"] = inside if video.get("seqs") else top
            video["exports"] = {}
            return doc
        result = {}
        for _attempt in range(3):
            revision = (core.get_project(pid) or {}).get("revision")
            result = core.mutate(pid, revision, "imk_voiceover_update", change, origin_id=origin_id)
            if result.get("code") != "revision_conflict":
                break
        if not result.get("ok"):
            raise ValueError(result.get("error") or "The line's clips could not be updated.")
        return count["n"], result.get("revision")

    def imk_voices():
        """Voices that can speak a voice-over: the Windows voices on this PC and every plugin voice
        Ducky's AI can speak with (for example an ElevenLabs account). Pass an id to imk_voiceover_generate."""
        try:
            voices = list_voices()
        except Exception:
            voices = []
        return dict(ok=True, voices=voices, default=(voices[0]["id"] if voices else ""))

    def imk_voiceover_generate(project_id="", text="", voice="", name="", sequence_id="", at=None, origin_id=""):
        """Speak one voice-over line with a Ducky voice (id from imk_voices) and keep it as a voice-over
        line: an audio media row with vo={text, voice, source:"tts"}. Give at (seconds from the start
        of the video) to put it on the voice-over track of sequence_id (default: the current video);
        sequence_id alone puts it after the last line. Call once per line to voice a whole video."""
        try:
            script = script_of(text)
            placing = _at(at)
            raw, mime = synthesize(speakable(script), voice)
            label = str(name or "").strip() or ("Voice-over - " + script[:32].strip())
            made = store(project_id, raw, mime, label[:80] + AUDIO_MIMES[mime], dict(text=script, voice=str(voice or "")[:200], source="tts"))
            return place(made, project_id, sequence_id, placing, origin_id)
        except ValueError as exc:
            return dict(ok=False, code="voiceover_failed", error=str(exc))
        except Exception:
            return dict(ok=False, code="voiceover_failed", error="The voice-over could not be made.")

    def imk_voiceover_update(project_id="", media_id="", text="", voice="", origin_id=""):
        """Re-speak a voice-over line in place: new audio for the same media row (new words in text,
        or another voice; either defaults to the line's own). Every clip of the line, in every video,
        keeps its start and takes the new length; lines after a longer one move along."""
        try:
            pid, mid = core.safe_id(project_id), core.safe_id(media_id)
            project = core.get_project(pid)
            if not project:
                raise ValueError("Open a project first.")
            row = next((m for m in project.get("video", {}).get("media", []) if m.get("id") == mid), None)
            if row is None:
                raise ValueError("That voice-over line is not in this project.")
            if row.get("kind") != "audio" or row.get("source_kind") == "linked":
                raise ValueError("Only voice-over lines (stored audio) can be re-spoken.")
            vo = row.get("vo") if isinstance(row.get("vo"), dict) else {}
            script = script_of(text or vo.get("text"))
            speaker = str(voice or (vo.get("voice") if vo.get("source", "tts") == "tts" else "") or "")[:200]
            raw, mime = synthesize(speakable(script), speaker)
            label = "Voice-over - " + script[:32].strip()
            made = store(pid, raw, mime, label[:80] + AUDIO_MIMES[mime], dict(text=script, voice=speaker, source="tts"),
                         media_id=mid, hue=min(359, max(0, row["hue"])) if isinstance(row.get("hue"), int) else 270)
            count, revision = refit(pid, mid, float(made["item"]["duration"]), origin_id)
            # The old audio is retired once nothing uses it; its bytes stay for undo.
            old = row.get("asset_ref")
            if old and old != made["item"].get("asset_ref") and actions.get("imk_asset_remove"):
                try:
                    actions["imk_asset_remove"](asset_id=old)
                except Exception:
                    pass
            return dict(made, clips_refit=count, revision=revision or made.get("revision"))
        except ValueError as exc:
            return dict(ok=False, code="voiceover_failed", error=str(exc))
        except Exception:
            return dict(ok=False, code="voiceover_failed", error="The voice-over line could not be re-spoken.")

    def imk_voiceover_save(project_id="", b64="", mime="audio/webm", name="", text="", sequence_id="", at=None, origin_id=""):
        """Store a recorded voice-over take (base64 audio) as a voice-over line with its words in text
        (vo.source "mic"). Give at (seconds) and/or sequence_id to put it on the voice-over track."""
        try:
            mime = str(mime or "").split(";")[0].strip().lower()
            if mime not in AUDIO_MIMES:
                raise ValueError("Unsupported recording format " + mime + ".")
            words = str(text or "").replace("\r\n", "\n").replace("\r", "\n").strip()
            if len(words) > MAX_SCRIPT:
                raise ValueError("Keep the line under " + str(MAX_SCRIPT) + " characters.")
            placing = _at(at)
            raw = base64.b64decode(str(b64 or ""), validate=True)
            if not raw or len(raw) > MAX_AUDIO:
                raise ValueError("The recording is empty or too long.")
            label = str(name or "").strip() or ("Voice-over - " + words[:32].strip() if words else "Voice-over recording")
            made = store(project_id, raw, mime, label[:80] + AUDIO_MIMES[mime], dict(text=words, voice="", source="mic"))
            return place(made, project_id, sequence_id, placing, origin_id)
        except ValueError as exc:
            return dict(ok=False, code="voiceover_failed", error=str(exc))
        except Exception:
            return dict(ok=False, code="voiceover_failed", error="The recording could not be stored.")

    # The Auto Trailer build speaks its plan's lines through this (same storage, no placement).
    core.voiceover_line = lambda project_id, text, voice: imk_voiceover_generate(project_id=project_id, text=text, voice=voice)

    return {"imk_voices": imk_voices, "imk_voiceover_generate": imk_voiceover_generate,
            "imk_voiceover_update": imk_voiceover_update, "imk_voiceover_save": imk_voiceover_save}
