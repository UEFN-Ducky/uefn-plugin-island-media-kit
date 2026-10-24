"""MCP tools for generated music, sound effects and script-to-voice lines."""
from __future__ import annotations
import base64
import hashlib
import uuid

from . import lines, score, sfx, styles, voices

CHUNK = 8 * 1024 * 1024
DUCK_DB = -10.
DUCK_RAMP = .15


def _regions(value):
    out = []
    for region in value or []:
        try:
            start, end = float(region["start"]), float(region["end"])
        except (KeyError, TypeError, ValueError):
            raise ValueError("duck regions are {start, end} in seconds.") from None
        if end > start >= 0:
            out.append(dict(start=start, end=end))
    return out


def build(api, core, actions):
    def store(project_id, raw, name, extra, hue):
        """Keep WAV bytes as an audio media row (same storage path voice-over lines use)."""
        pid = core.safe_id(project_id)
        if not core.get_project(pid):
            raise ValueError("Open a project first.")
        import io
        import wave
        with wave.open(io.BytesIO(raw)) as w:
            duration = w.getnframes() / w.getframerate()
        begun = actions["imk_asset_begin"](project_id=pid, name=name, mime="audio/wav", size=len(raw),
                                           sha256=hashlib.sha256(raw).hexdigest())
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
        mid, result = uuid.uuid4().hex[:12], {}
        for _attempt in range(3):
            revision = (core.get_project(pid) or {}).get("revision")
            result = actions["imk_media_put"](project_id=pid, media_id=mid, expected_revision=revision,
                fields=dict(asset_ref=aid, name=name, kind="audio", duration=round(duration, 3), hue=hue, **extra))
            if result.get("ok") or result.get("code") != "revision_conflict":
                break
        if not result.get("ok"):
            raise ValueError(result.get("error") or "The audio could not be added to the project.")
        probe = actions.get("imk_media_probe")
        if probe:
            for _attempt in range(3):
                revision = (core.get_project(pid) or {}).get("revision")
                probed = probe(project_id=pid, media_id=mid, expected_revision=revision)
                if probed.get("ok") or probed.get("code") != "revision_conflict":
                    break
        media = next((m for m in (core.get_project(pid) or {}).get("video", {}).get("media", []) if m.get("id") == mid), None)
        return dict(ok=True, item=media or dict(id=mid, asset_ref=aid, kind="audio", name=name, duration=duration),
                    duration=round(duration, 6), revision=(core.get_project(pid) or {}).get("revision"))

    def place(result, project_id, sequence_id, at, origin_id):
        if at is None and not sequence_id:
            return result
        placer = actions.get("imk_timeline_place_media")
        if placer is None:
            return dict(result, placed=None, place_error="The timeline is unavailable; place it with imk_timeline_place_media.")
        try:
            placed = placer(project_id=project_id, sequence_id=sequence_id or "", media_id=result["item"]["id"],
                            at=0. if at is None else float(at), origin_id=origin_id)
        except TypeError:
            return dict(result, placed=None, place_error="Place it with imk_timeline_place_media.")
        if not placed.get("ok"):
            return dict(result, placed=None, place_error=placed.get("error") or "It could not be placed.")
        return dict(result, placed=placed, revision=placed.get("revision", result.get("revision")))

    def imk_music_generate(project_id="", style="edm", bpm=128, bars=16, seed=1, name="", score_json=None,
                           duck=None, sequence_id="", at=None, origin_id=""):
        """Generate music and keep it as an audio media row. Give style (edm, lofi, chiptune, cinematic),
        bpm, bars and seed for a seeded score, or score_json for your own scheduled score (tracks of notes in
        beats). 16 bars at 128 bpm is exactly 30 s of 48 kHz WAV. duck=[{start, end}] (seconds of speech)
        lowers the music 10 dB with 150 ms ramps under each region. at/sequence_id place it on the timeline."""
        try:
            sc = score_json if score_json else styles.generate(style, float(bpm), int(bars), int(seed))
            sc = dict(sc, duck=_regions(duck) or sc.get("duck") or [])
            sc = score.normalize(sc)
            raw = score.render_wav(sc)
            label = str(name or "").strip() or ("Music - %s %d bpm" % (str(style or "custom"), round(sc["bpm"])))
            meta = dict(style=str(style or "custom"), bpm=sc["bpm"], bars=sc["bars"], seed=sc["seed"])
            made = store(project_id, raw, label[:80] + ".wav", dict(music=meta), 200)
            return place(dict(made, score=dict(bpm=sc["bpm"], bars=sc["bars"], seconds=score.score_seconds(sc))),
                         project_id, sequence_id, at, origin_id)
        except ValueError as exc:
            return dict(ok=False, code="music_failed", error=str(exc))
        except Exception:
            return dict(ok=False, code="music_failed", error="The music could not be made.")

    def imk_sfx_generate(project_id="", preset="", name="", gain=.8, sequence_id="", at=None, origin_id=""):
        """Make a sound effect from a preset (click, pop, whoosh, swoosh_down, riser, impact, hit, laser, coin,
        success, error, explosion) and keep it as an audio media row; at/sequence_id place it.
        Call with an empty preset to list the presets."""
        if not preset:
            return dict(ok=True, presets=sfx.preset_names())
        try:
            raw = sfx.sfx_wav(preset, gain=float(gain))
            label = str(name or "").strip() or ("SFX - " + str(preset))
            made = store(project_id, raw, label[:80] + ".wav", dict(sfx=dict(preset=str(preset).lower())), 30)
            return place(made, project_id, sequence_id, at, origin_id)
        except ValueError as exc:
            return dict(ok=False, code="sfx_failed", error=str(exc))
        except Exception:
            return dict(ok=False, code="sfx_failed", error="The sound effect could not be made.")

    def imk_voice_script(project_id="", script="", voice="", bpm=128, beats_per_bar=4, start_bar=0,
                         sequence_id="", origin_id="", dry_run=False):
        """Turn a script into voice-over lines that each start on a bar line (downbeat) of the music at bpm.
        Each line is spoken with imk_voiceover_generate; the next line starts on the first downbeat after the
        spoken one ends. Returns the lines with their start times and duck regions for imk_music_generate.
        dry_run only plans the lines with estimated lengths."""
        try:
            bpm = float(bpm)
            if dry_run:
                plan = lines.plan_lines(script, bpm, int(beats_per_bar), int(start_bar))
                return dict(ok=True, lines=plan, duck=[dict(start=p["at"], end=p["end"]) for p in plan])
            speak = actions["imk_voiceover_generate"]
            bar_seconds = score.beat_seconds(bpm) * int(beats_per_bar)
            cursor, done = max(0, int(start_bar)) * bar_seconds, []
            for text in lines.split_script(script):
                at = score.next_downbeat(cursor, bpm, int(beats_per_bar))
                made = speak(project_id=project_id, text=text, voice=voice, sequence_id=sequence_id, at=at, origin_id=origin_id)
                if not made.get("ok"):
                    return dict(ok=False, code="voice_script_failed", error=made.get("error") or "A line could not be spoken.", lines=done)
                dur = float((made.get("item") or {}).get("duration") or lines.estimate_seconds(text))
                done.append(dict(text=text, at=round(at, 6), bar=int(round(at / bar_seconds)), duration=dur,
                                 end=round(at + dur, 6), media_id=(made.get("item") or {}).get("id")))
                cursor = at + dur + lines.GAP
            return dict(ok=True, lines=done, duck=[dict(start=d["at"], end=d["end"]) for d in done])
        except ValueError as exc:
            return dict(ok=False, code="voice_script_failed", error=str(exc))
        except Exception:
            return dict(ok=False, code="voice_script_failed", error="The script could not be voiced.")

    def imk_voices():
        """Voices that can speak a voice-over: Windows voices, plugin voices, and one default row for every
        registered text-to-speech plugin. Pass an id to imk_voiceover_generate or imk_voice_script."""
        try:
            rows = voices.list_all_voices()
        except Exception:
            rows = []
        return dict(ok=True, voices=rows, default=(rows[0]["id"] if rows else ""))

    return {"imk_music_generate": imk_music_generate, "imk_sfx_generate": imk_sfx_generate,
            "imk_voice_script": imk_voice_script, "imk_voices": imk_voices}
