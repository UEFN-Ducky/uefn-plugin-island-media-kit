"""Voice-overs spoken by the same voices Ducky's AI uses: Windows voices and plugin voices.

``imk_voices`` lists them (Windows Speech voices installed on this PC, plus every voice a
plugin contributes, static in its manifest or listed live such as an ElevenLabs account).
``imk_voiceover_generate`` speaks a script with one of them and stores the audio in the
project as an ordinary audio clip, so the timeline, the Auto Trailer and exports use it.
Recorded microphone takes arrive through ``imk_voiceover_save`` (base64 audio from the panel).
"""
from __future__ import annotations
import base64
import hashlib
import subprocess
import tempfile
import uuid
from pathlib import Path

CHUNK = 8 * 1024 * 1024
MAX_SCRIPT = 4000
MAX_AUDIO = 64 * 1024 * 1024
AUDIO_MIMES = {"audio/wav": ".wav", "audio/x-wav": ".wav", "audio/mpeg": ".mp3", "audio/mp3": ".mp3",
               "audio/webm": ".webm", "audio/ogg": ".ogg", "audio/mp4": ".m4a", "audio/x-m4a": ".m4a"}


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


def audio_duration(raw, mime):
    """Seconds of audio, read by the managed ffprobe (WAV, MP3, WebM, OGG, M4A)."""
    try:
        from ..render.runtime import _helper, _NO_WINDOW
        binaries, _ = _helper()
        probe = str(binaries()[1])
    except Exception:
        return None
    with tempfile.TemporaryDirectory(prefix="imk-voice-") as folder:
        path = Path(folder) / ("take" + AUDIO_MIMES.get(mime, ".bin"))
        path.write_bytes(raw)
        try:
            out = subprocess.run([probe, "-v", "error", "-show_entries", "format=duration", "-of",
                                  "default=nw=1:nk=1", str(path)], capture_output=True, text=True,
                                 timeout=30, creationflags=_NO_WINDOW)
            value = float((out.stdout or "").strip().splitlines()[0])
            return value if value > 0 else None
        except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
            return None


def build(api, core, actions):
    def store(project_id, raw, mime, name):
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
        mid = uuid.uuid4().hex[:12]
        for _attempt in range(3):
            revision = (core.get_project(pid) or {}).get("revision")
            result = actions["imk_media_put"](project_id=pid, media_id=mid, expected_revision=revision,
                fields=dict(asset_ref=aid, name=name, kind="audio", duration=round(duration, 3), hue=270))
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
            if probed.get("ok"):
                result = dict(probed, item=probed.get("item") or result.get("item"))
        project = core.get_project(pid) or {}
        media = next((m for m in project.get("video", {}).get("media", []) if m.get("id") == mid), None)
        return dict(ok=True, item=media or dict(id=mid, asset_ref=aid, kind="audio", name=name, duration=duration),
                    revision=project.get("revision"))

    def imk_voices():
        """Voices that can speak a voice-over: the Windows voices on this PC and every plugin voice
        Ducky's AI can speak with (for example an ElevenLabs account). Pass an id to imk_voiceover_generate."""
        try:
            voices = list_voices()
        except Exception:
            voices = []
        return dict(ok=True, voices=voices, default=(voices[0]["id"] if voices else ""))

    def imk_voiceover_generate(project_id="", text="", voice="", name=""):
        """Speak a voice-over script with a Ducky voice and add it to the project as an audio clip
        (returns the media row; place it with imk_timeline_place_media or use it in imk_trailer_plan's brief.voice_media_id)."""
        try:
            script = str(text or "").strip()
            if not script:
                raise ValueError("Write the voice-over script first.")
            if len(script) > MAX_SCRIPT:
                raise ValueError("Keep the script under " + str(MAX_SCRIPT) + " characters.")
            raw, mime = synthesize(script, voice)
            label = str(name or "").strip() or ("Voice-over - " + script[:32].strip())
            return store(project_id, raw, mime, label[:80] + AUDIO_MIMES[mime])
        except ValueError as exc:
            return dict(ok=False, code="voiceover_failed", error=str(exc))
        except Exception:
            return dict(ok=False, code="voiceover_failed", error="The voice-over could not be made.")

    def imk_voiceover_save(project_id="", b64="", mime="audio/webm", name=""):
        """Store a recorded voice-over take (base64 audio) in the project as an audio clip."""
        try:
            mime = str(mime or "").split(";")[0].strip().lower()
            if mime not in AUDIO_MIMES:
                raise ValueError("Unsupported recording format " + mime + ".")
            raw = base64.b64decode(str(b64 or ""), validate=True)
            if not raw or len(raw) > MAX_AUDIO:
                raise ValueError("The recording is empty or too long.")
            label = str(name or "").strip() or "Voice-over recording"
            return store(project_id, raw, mime, label[:80] + AUDIO_MIMES[mime])
        except ValueError as exc:
            return dict(ok=False, code="voiceover_failed", error=str(exc))
        except Exception:
            return dict(ok=False, code="voiceover_failed", error="The recording could not be stored.")

    return {"imk_voices": imk_voices, "imk_voiceover_generate": imk_voiceover_generate,
            "imk_voiceover_save": imk_voiceover_save}
