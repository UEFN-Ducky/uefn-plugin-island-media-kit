"""One shot made again: quote, approve, make once, find a lost answer, compare, use.

A job is saved before its provider is called, so a timeout or a restart never loses what may have been
paid: the job is asked for again under its own id, and the same request is refused while the first one
is unsettled. Every result is a take kept beside the original; using one only swaps the clip's media.
Records: ``generate.<project>.<job>`` and ``genshot.<project>.<clip>``.
"""
from __future__ import annotations

import asyncio
import copy
import functools
import hashlib
import inspect
import json
import math
import threading
import time
import uuid
from pathlib import Path

from ..edit import timeline as tl
from ..gateway import media_gen
from ..gateway.placeholders import is_placeholder
from . import providers

ACTIVE = ("submitting", "running", "saving")   # work is, or may be, going on at the provider
UNSETTLED = ACTIVE + ("unknown",)              # paying again now could pay twice
FOUND_AFTER = 60          # seconds until a provider's "never heard of it" counts
SILENT_AFTER = 30 * 60    # seconds until a job of another Ducky without news counts as lost
DONE = ("done", "completed", "complete", "succeeded", "success", "finished")
FAILED = ("failed", "error", "rejected", "expired")
CANCELLED = ("cancelled", "canceled")


# What makes a clip a text clip; a placeholder drops it when a shot goes in.
TEXT_KEYS = ("kind", "text", "font", "weight", "size", "color", "outline", "outlineColor", "bg", "align", "ty", "glow",
             "tanim", "gradient", "tracking", "leading", "shadows")


def guard(fn):
    """Refusals as results: tools and the panel show the sentence."""
    @functools.wraps(fn)
    def run(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except PermissionError as exc:
            return dict(ok=False, code="read_only", error=str(exc))
        except (ValueError, KeyError, TypeError) as exc:
            return dict(ok=False, code="invalid_input", error=str(exc)[:300])
    return run


def yes(value):
    return value is True or str(value).strip().lower() in ("true", "1", "yes")


def now():
    return int(time.time())


def letter(index):
    """0 is the original, A; the first take is B."""
    return chr(65 + index) if index < 26 else "T" + str(index + 1)


def find_clip(video, clip_id):
    """(state that holds the clip, clip); the open sequence's live copy wins over its stored one."""
    states = [video] + [q for q in video.get("seqs") or [] if q.get("id") != video.get("seqCur")]
    for state in states:
        clip = next((c for c in state.get("clips") or [] if c.get("id") == clip_id), None)
        if clip:
            return state, clip
    raise ValueError("That shot is not in this project.")


def media_row(video, media_id):
    return next((m for m in video.get("media") or [] if m.get("id") == media_id), None)


def swap(state, clip_id, row, start, wanted):
    """Play media ``row`` from ``start`` in the clip, ``wanted`` source seconds long at most, without
    moving the clip or anything after it. Changes ``state``; returns the clip."""
    clip = next(c for c in state["clips"] if c["id"] == clip_id)
    if tl.lane(state, clip["track"]).get("lock"):
        raise ValueError("Track is locked")
    speed = float(clip.get("speed") or 1)
    following = [c["start"] for c in state["clips"] if c["track"] == clip["track"] and c["id"] != clip_id
                 and c["start"] >= clip["start"] + 1e-6]
    room = (min(following) - clip["start"]) * speed if following else math.inf
    length = min(wanted, max(room, clip["out"] - clip["in"]))
    if row.get("kind") in ("video", "audio"):
        length = min(length, float(row.get("duration") or 0) - start)
    if start < 0 or length < .1:
        raise ValueError("The take has no picture at that start time.")
    if is_placeholder(clip):
        for name in TEXT_KEYS:
            clip.pop(name, None)
    clip.update({"mediaId": row["id"], "in": start, "out": start + length})
    return clip


def build(api, core, actions, rules=lambda pid, clip_id: {}):
    """``rules(project, clip)`` is what a storyboard says about a clip: {keep, allow_paid}."""
    data = api.data
    lock = threading.RLock()      # never held while a provider is asked
    session = uuid.uuid4().hex[:12]
    working = set()               # jobs a thread of this Ducky is on

    # --- records

    def key(pid, job_id):
        return "generate." + pid + "." + core.safe_id(job_id)

    def load(pid, job_id):
        job = data.get(key(pid, job_id))
        if not isinstance(job, dict):
            raise ValueError("That generation job is not in this project.")
        return copy.deepcopy(job)

    def save(job, **fields):
        """Merge fields into the job as it is stored now, so other changes to it stay."""
        with lock:
            stored = data.get(key(job["project_id"], job["id"]))
            merged = dict(stored if isinstance(stored, dict) else job, **fields, updated=now())
            data.put(key(job["project_id"], job["id"]), copy.deepcopy(merged))
            job.clear()
            job.update(copy.deepcopy(merged))
        core.emit("imk_generate_changed", dict(project_id=job["project_id"], clip_id=job["clip_id"], job_id=job["id"], status=job["status"]))
        return job

    def jobs_of(pid, clip_id=""):
        rows = [copy.deepcopy(j) for j in data.items("generate." + pid + ".").values()
                if isinstance(j, dict) and clip_id in ("", j.get("clip_id"))]
        return sorted(rows, key=lambda j: (j.get("take") or 0, j.get("created") or 0, j["id"]))

    def shot_key(pid, clip_id):
        return "genshot." + pid + "." + str(clip_id)

    def shot_of(pid, clip_id):
        found = data.get(shot_key(pid, clip_id))
        return copy.deepcopy(found) if isinstance(found, dict) else None

    def remember_shot(pid, clip_id, keep=None):
        """The shot as it was before its first take; later calls only change what must stay the same."""
        with lock:
            shot = shot_of(pid, clip_id)
            if shot is None:
                video = project(pid)["video"]
                _, clip = find_clip(video, clip_id)
                row = media_row(video, clip.get("mediaId"))
                if row is None and not is_placeholder(clip):
                    raise ValueError("Pick a video, picture or sound clip.")
                span = {"media_id": row["id"] if row else None, "in": clip["in"], "out": clip["out"]}
                shot = dict(project_id=pid, clip_id=clip_id, created=now(), keep="",
                            original=dict(span, media=copy.deepcopy(row or {}), **({} if row else {"clip": copy.deepcopy(clip)})),
                            used=span, length=clip["out"] - clip["in"])
            if keep is not None:
                shot["keep"] = str(keep).strip()[:2000]
            data.put(shot_key(pid, clip_id), copy.deepcopy(shot))
            return shot

    def project(project_id):
        doc = core.get_project(core.safe_id(project_id))
        if not doc:
            raise ValueError("Choose an existing project first.")
        return doc

    def writable():
        if data.scope().get("readOnly"):
            raise PermissionError("Plugin data scope is read-only.")

    def view(job):
        """A job as tools and the panel see it."""
        out = {k: copy.deepcopy(job.get(k)) for k in (
            "id", "clip_id", "kind", "provider", "provider_label", "model", "prompt", "options", "reference", "status",
            "error", "created", "submitted_at", "media_id", "sends", "left_out", "rights", "retention", "mark", "note", "progress")}
        bill, guess = job.get("settled"), job["estimate"]
        out["take"] = letter(job["take"]) if job.get("take") else ""
        if bill:
            text = bill["text"]
        elif job["status"] in ("quoted", "submitting", "running", "saving"):
            text = ("about " if guess["amount"] else "") + guess["text"]
        elif job.get("charge") == "none":
            text = "Not charged"
        else:
            text = guess["text"] + ", the provider reported no bill"
        out["cost"] = dict(estimated=guess, ceiling=job["ceiling"], reserved=job["ceiling"] if job["status"] in UNSETTLED else None,
                           settled=bill, included_retries=0, text=text,
                           over_ceiling=bool(bill and job["ceiling"] and bill["unit"] == job["ceiling"]["unit"]
                                             and bill["amount"] > job["ceiling"]["amount"]))
        out["may_have_paid"] = job["status"] == "unknown"
        return out

    # --- the picture a shot starts from

    def reference_of(video, clip, wanted):
        wanted = str(wanted or "").strip()
        if not wanted:
            return None
        if wanted == "first_frame":
            row = media_row(video, clip.get("mediaId"))
            if not row or row.get("kind") not in ("video", "image"):
                raise ValueError("This shot has no picture to start from.")
            return dict(media_id=row["id"], time=round(float(clip["in"]), 3), name=row.get("name", ""), what="the first frame of the shot")
        row = media_row(video, wanted)
        if not row or row.get("kind") != "image":
            raise ValueError("reference is first_frame or the media id of a picture in this project.")
        return dict(media_id=row["id"], time=0., name=row.get("name", ""), what="a picture")

    def reference_file(pid, reference):
        if not reference:
            return ""
        got = actions["imk_media_frames"](project_id=pid, media_id=reference["media_id"], times=[reference["time"]], count=1, width=1280)
        if not got.get("ok"):
            raise ValueError(got.get("error") or "The start picture could not be read.")
        return got["frames"][0]["path"]

    # --- the paid work

    def raw_file(job):
        folder = Path(api.local_dir("generate"))
        folder.mkdir(parents=True, exist_ok=True)
        return folder / (job["id"] + ".bin")

    def collect(job, made):
        """Keep a finished result on this PC first, so nothing after it can lose paid work."""
        bill = providers.settled(made) or (None if job["paid"] else dict(amount=0., unit="USD", text="Free"))
        try:
            raw, mime, name = media_gen.result_bytes(made, job["kind"])
        except (ValueError, OSError) as exc:
            return save(job, status="failed", charge="settled" if bill else "estimated", settled=bill,
                        error="The provider finished, but its file could not be read: " + str(exc)[:200])
        raw_file(job).write_bytes(raw)
        save(job, status="saving", settled=bill, charge="settled" if bill else "estimated", file=dict(mime=mime, name=name))
        return attach(job)

    def attach(job):
        """Add the kept result to the project's media as a take."""
        path = raw_file(job)
        if not path.exists():
            if job.get("external_id"):  # another PC fetched it; ask the provider again
                return save(job, status="running")
            return save(job, error="The finished file is on the PC that made it.")
        pid = job["project_id"]
        mime, name = job["file"]["mime"], job["file"]["name"]
        label = "Take " + letter(job["take"]) + " - " + job["prompt"][:60] + "." + name.rsplit(".", 1)[-1]
        try:
            mid = media_gen.store(actions, core, pid, path.read_bytes(), mime, label, {})
        except Exception as exc:
            return save(job, error="The take is made but not in the project yet: " + str(exc)[:200])
        row = media_row(project(pid)["video"], mid) or {}
        save(job, status="done", media_id=mid, media=row, error="")
        path.unlink(missing_ok=True)
        return job

    def lost(job, message=""):
        """No answer: never "failed", because the provider may have been paid."""
        charge = "unknown" if job["paid"] else "none"
        return save(job, status="unknown" if job["paid"] else "failed", charge=charge, error=str(message or "The provider gave no answer.")[:300])

    def advance(job):
        """One step of finding out what became of a job. Never starts or pays for anything."""
        if job["status"] == "saving":
            return attach(job)
        if job["status"] not in UNSETTLED:
            return job
        age = now() - (job.get("submitted_at") or 0)
        row = providers.maker(job["kind"], job["provider"])
        if row is None:
            return save(job, error=job["provider_label"] + " is not connected; connect it to find this job.")
        if not job.get("external_id"):
            if job["status"] == "submitting" and job.get("session") != session and age < FOUND_AFTER:
                return job  # another Ducky is sending it right now
            if not (providers.by_job(row) and callable(row.get("find"))):
                if job["status"] == "unknown" or (job.get("session") != session and age < SILENT_AFTER):
                    return job
                return lost(job, "This provider cannot be asked about an earlier job. Look at its own history before making it again.")
            try:
                found = row["find"](job["id"])
            except Exception as exc:
                return lost(job, exc)
            external = found.get("id") if isinstance(found, dict) else found
            if not external:
                if age < FOUND_AFTER:
                    return lost(job, "The provider does not list the job yet.")
                return save(job, status="failed", charge="none", error="The provider never received it. Nothing was charged.")
            save(job, external_id=str(external), status="running", error="")
        if not providers.by_job(row):
            return job
        try:
            answer = row["status"](job["external_id"])
        except Exception as exc:
            return save(job, error="No news from the provider: " + str(exc)[:200])
        answer = answer if isinstance(answer, dict) else {}
        state = str(answer.get("state") or "").lower()
        with lock:
            if load(job["project_id"], job["id"])["status"] == "cancelled":
                return load(job["project_id"], job["id"])
            if state in FAILED or state in CANCELLED:
                bill = providers.settled(answer)
                return save(job, status="cancelled" if state in CANCELLED else "failed", settled=bill,
                            charge="none" if bill and not bill["amount"] else "settled" if bill else "unknown",
                            error=str(answer.get("error") or "The provider could not make this shot.")[:300])
            if state not in DONE:
                return save(job, status="running", progress=answer.get("progress"), error="")
        return collect(job, answer)

    def submit(job, row, options):
        """The one call that may cost money. It runs once per job, whatever it answers."""
        try:
            if providers.by_job(row):
                answer = row["submit"](job["sent_prompt"], client_id=job["id"], **options)
                external = answer.get("id") if isinstance(answer, dict) else answer
                if not external:
                    raise RuntimeError("The provider gave no job id.")
                return save(job, external_id=str(external), status="running")
            made = row["fn"](job["sent_prompt"], **options)
            if inspect.isawaitable(made):
                made = asyncio.run(made)
        except Exception as exc:
            if getattr(exc, "charged", None) is False:
                return save(job, status="failed", charge="none", error=str(exc)[:300])
            return lost(job, exc)
        return collect(job, made)

    def work(job, row, options):
        try:
            job = submit(job, row, options)
            pause, until = 1., time.monotonic() + SILENT_AFTER
            while job["status"] in UNSETTLED and providers.by_job(row) and time.monotonic() < until:
                # As stored: after a reload of the plugin another worker may have finished the job.
                job = advance(load(job["project_id"], job["id"]))
                if job["status"] not in UNSETTLED or not (job.get("external_id") or callable(row.get("find"))):
                    break
                time.sleep(pause * build.pace)
                pause = min(10., pause * 1.5)
        except Exception:
            pass  # the job record says how far it got; imk_generate_status carries on from there
        finally:
            with lock:
                working.discard(job["id"])

    def refresh(job):
        """Ask about a job nobody here is working on."""
        with lock:
            if job["id"] in working or job["status"] not in UNSETTLED:
                return job
            working.add(job["id"])
        try:
            return advance(job)
        finally:
            with lock:
                working.discard(job["id"])

    # --- actions

    def imk_generate_options(kind=""):
        """What each connected maker offers for a shot (kind = video, image or music; empty = all): models,
        lengths, shapes, whether it is paid, and whether it can find a job whose answer was lost."""
        kinds = [kind] if kind else list(providers.KINDS)
        if any(k not in providers.KINDS for k in kinds):
            return dict(ok=False, code="unsupported_kind", error="kind is video, image or music.")
        rows = [offer for k in kinds for offer in providers.offers(k)]
        return dict(ok=True, items=rows, count=len(rows),
                    note="" if rows else "No maker is connected. Everything else still works with your own media.")

    @guard
    def imk_generate_quote(project_id="", clip_id="", prompt="", kind="video", provider="", model="", duration=0.0,
                           aspect_ratio="", reference="", seed=0, ceiling=0.0, keep=""):
        """The price of making one shot again; nothing is made or sent. clip_id is the timeline clip.
        reference = "first_frame" of the shot, or the media id of a picture. keep = what must stay the same
        (colours, clothes, light, camera direction); it is remembered for the shot, " " forgets it. ceiling = the most it may
        cost, in the quote's unit; empty = the quoted price. Returns the job to pass to imk_generate_make."""
        writable()
        pid = core.safe_id(project_id)
        video = project(pid)["video"]
        state, clip = find_clip(video, clip_id)
        source = media_row(video, clip.get("mediaId"))
        if source is None and not is_placeholder(clip):
            raise ValueError("Pick a video, picture or sound clip.")
        if kind not in providers.KINDS:
            return dict(ok=False, code="unsupported_kind", error="kind is video, image or music.")
        if ((source or {}).get("kind") == "audio") != (kind == "music"):
            raise ValueError("A sound clip takes music, a picture or video clip takes a video or picture.")
        prompt = str(prompt or "").strip()
        if not 1 <= len(prompt) <= 16000:
            raise ValueError("Describe the shot in 1 to 16000 characters.")
        row = providers.maker(kind, str(provider or ""))
        if row is None:
            return dict(ok=False, code="gateway_unavailable", available=[r["plugin_id"] for r in providers.makers(kind)],
                        error="No connected " + kind + " maker" + (" '" + provider + "'" if provider else "") + ". Connect one, or use your own media.")
        story = rules(pid, clip_id)
        if providers.paid(row) and story.get("allow_paid") is False:
            return dict(ok=False, code="local_only", error="This storyboard uses no paid makers. Put your own shot in, or allow paid making for it.")
        shot = shot_of(pid, clip_id)
        given = bool(keep)  # a blank text means nothing any more, no text means as before
        own = str(keep or "").strip()[:2000]
        keep = own if given else (shot or {}).get("keep", "") or story.get("keep", "")
        picture = reference_of(video, clip, reference)
        lengths = sorted(float(d) for d in providers.capabilities(row, str(model or "")).get("durations") or [])
        if not float(duration or 0) and lengths:  # the shortest one that covers the shot
            duration = next((d for d in lengths if d >= tl.length(clip) - .01), lengths[-1])
        options, left_out = providers.settings(row, str(model or ""), float(duration or 0), str(aspect_ratio or ""), int(seed or 0), bool(picture))
        sent = prompt + ("\nKeep the same: " + keep if keep else "")
        cost = providers.estimate(row, sent, options)
        ceiling = float(ceiling or 0)
        if not 0 <= ceiling < 1e6:
            raise ValueError("ceiling is zero or a positive amount.")
        if ceiling:
            limit = dict(amount=ceiling, unit=cost["unit"], text=providers.amount_text(ceiling, cost["unit"]))
        else:
            limit = copy.deepcopy(cost) if cost["amount"] is not None else None
        label = str(row.get("label") or row["plugin_id"])
        offer = next(o for o in providers.offers(kind) if o["id"] == row["plugin_id"])
        sends = ["your description" + (" and what must stay the same" if keep else "")]
        if picture:
            sends.append(picture["what"] + (" (" + picture["name"] + ")" if picture["name"] else ""))
        same = json.dumps([clip_id, kind, row["plugin_id"], sent, options, picture], sort_keys=True)
        job = dict(id="g" + uuid.uuid4().hex[:15], project_id=pid, clip_id=clip_id, sequence_id=state.get("seqCur") or state.get("id"),
                   kind=kind, provider=row["plugin_id"], provider_label=label, model=str(model or ""), prompt=prompt, sent_prompt=sent,
                   options=options, left_out=left_out, reference=picture, paid=providers.paid(row), estimate=cost, ceiling=limit,
                   settled=None, charge="none", status="quoted", take=0, created=now(), error="", sends=sends, retention=offer["retention"],
                   request=hashlib.sha256(same.encode()).hexdigest(),
                   rights=dict(origin="generated", provider=label, model=str(model or ""), terms=offer["terms"], made_from=clip.get("mediaId"), note=""))
        if given:  # what the storyboard says stays with the storyboard
            remember_shot(pid, clip_id, own)
        save(job)
        return dict(ok=True, job=view(job), needs_confirm=job["paid"], price_known=cost["amount"] is not None,
                    over_ceiling=bool(limit and cost["amount"] is not None and cost["amount"] > limit["amount"]))

    @guard
    def imk_generate_make(project_id="", job_id="", confirm=False, accept_unknown_price=False, again=False, wait=0):
        """Make a quoted shot, once. confirm=true only after the person saw the price and said yes;
        accept_unknown_price=true when they also agreed to a price the provider cannot name. Calling it again
        returns the same job and never pays twice. again=true makes the same request although an earlier one
        has no known end (it may be paid twice: ask first). Returns at once, or after up to `wait` seconds;
        follow it with imk_generate_status."""
        writable()
        pid = core.safe_id(project_id)
        job = load(pid, job_id)
        if job["status"] != "quoted":
            return dict(ok=True, job=view(refresh(job)), already=True)
        find_clip(project(pid)["video"], job["clip_id"])
        row = providers.maker(job["kind"], job["provider"])
        if row is None:
            return dict(ok=False, code="gateway_unavailable", error=job["provider_label"] + " is not connected any more.")
        if job["paid"] != providers.paid(row):
            return dict(ok=False, code="quote_changed", error="The provider changed its price. Ask for a new quote.")
        if job["paid"]:
            cost, limit = providers.estimate(row, job["sent_prompt"], job["options"]), job["ceiling"]
            if cost != job["estimate"]:
                save(job, estimate=cost)
            asked = dict(ok=False, needs_confirm=True, job=view(job))
            if cost["amount"] is None and not yes(accept_unknown_price):
                return dict(asked, code="price_unknown", error="The provider names no price before it bills. Ask whether that is fine, then pass accept_unknown_price=true.")
            if cost["amount"] is not None and (limit is None or limit["unit"] != cost["unit"] or cost["amount"] > limit["amount"]):
                return dict(asked, code="over_ceiling", error="It costs " + cost["text"] + ", more than the "
                            + (limit["text"] if limit else "agreed amount") + " allowed. Ask, then quote again with a higher ceiling.")
            if not yes(confirm):
                return dict(asked, code="spend_confirmation_required", error="This is a paid call: show the price, ask, then call again with confirm=true.")
        for other in jobs_of(pid, job["clip_id"]):
            if other["request"] == job["request"] and other["id"] != job["id"] and other["status"] in UNSETTLED:
                refresh(other)
        picture = reference_file(pid, job["reference"])
        remember_shot(pid, job["clip_id"])
        with lock:
            job = load(pid, job_id)
            if job["status"] != "quoted":
                return dict(ok=True, job=view(job), already=True)
            rows = jobs_of(pid, job["clip_id"])
            twin = next((j for j in rows if j["request"] == job["request"] and j["status"] in UNSETTLED), None)
            if twin and not yes(again):
                return dict(ok=False, code="may_pay_twice", job=view(twin),
                            error="The same shot was already ordered and its end is not known yet. Check it with imk_generate_status before paying again.")
            save(job, status="submitting", session=session, submitted_at=now(), charge="reserved" if job["paid"] else "none",
                 take=max([j.get("take") or 0 for j in rows] + [0]) + 1)
            working.add(job["id"])
        options = dict(job["options"], **({"image": picture} if picture else {}), **({"confirm_spend": True} if job["paid"] else {}))
        thread = threading.Thread(target=work, args=(copy.deepcopy(job), row, options), name="imk-generate", daemon=True)
        thread.start()
        if wait:
            thread.join(max(0., min(60., float(wait))))
        return dict(ok=True, job=view(load(pid, job_id)))

    @guard
    def imk_generate_status(project_id="", job_id="", clip_id=""):
        """How far a job is (or every job of a clip or project). It asks the provider about unfinished jobs, so
        this is what finds a paid job whose answer was lost. It never pays."""
        pid = core.safe_id(project_id)
        project(pid)
        rows = [load(pid, job_id)] if job_id else [j for j in jobs_of(pid, clip_id) if j["status"] != "quoted"]
        if not data.scope().get("readOnly"):
            rows = [refresh(j) for j in rows]
        items = [view(j) for j in rows]
        return dict(ok=True, items=items, count=len(items), unfinished=sum(j["status"] in ACTIVE for j in rows),
                    unknown=sum(j["status"] == "unknown" for j in rows), **({"job": items[0]} if job_id else {}))

    @guard
    def imk_generate_cancel(project_id="", job_id=""):
        """Stop a job. A job already at the provider may still be charged; the answer says what is known."""
        writable()
        pid = core.safe_id(project_id)
        with lock:
            job = load(pid, job_id)
            if job["status"] == "quoted":
                return dict(ok=True, job=view(save(job, status="cancelled", charge="none")))
        if job["status"] not in ("running", "unknown", "submitting"):
            return dict(ok=False, code="not_running", error="This job is not running.", job=view(job))
        row = providers.maker(job["kind"], job["provider"])
        if not job.get("external_id") or not row or not callable(row.get("cancel")):
            return dict(ok=False, code="cannot_cancel", job=view(job),
                        error=job["provider_label"] + " cannot stop this job. If it finishes, the take is kept.")
        try:
            answer = row["cancel"](job["external_id"])
        except Exception as exc:
            return dict(ok=False, code="cancel_unknown", job=view(job), error="The provider did not confirm the cancel: " + str(exc)[:200])
        bill = providers.settled(answer)
        with lock:
            job = load(pid, job_id)
            if job["status"] in ("done", "saving"):
                return dict(ok=False, code="not_running", error="It had already finished; the take is kept.", job=view(job))
            save(job, status="cancelled", settled=bill, charge="none" if bill and not bill["amount"] else "settled" if bill else "unknown", error="")
        return dict(ok=True, job=view(job), note="" if bill else "The provider may still charge for it.")

    def picture_of(video, clip, at):
        if not clip:
            return None
        row = media_row(video, clip.get("mediaId")) or {}
        return dict(clip_id=clip["id"], media_id=row.get("id"), name=row.get("name") or str(clip.get("text") or ""), time=round(max(0., at), 3),
                    frame_refs=row.get("frame_refs") or [])

    @guard
    def imk_generate_takes(project_id="", clip_id=""):
        """A shot's original and its takes side by side: length, cost, rights, which one is in use, and the
        shots before and after it, to check that a take still fits between them."""
        pid = core.safe_id(project_id)
        video = project(pid)["video"]
        state, clip = find_clip(video, clip_id)
        shot, using = shot_of(pid, clip_id), clip.get("mediaId")
        first = (shot or {}).get("original") or {"media_id": using, "in": clip["in"], "out": clip["out"], "media": media_row(video, using) or {}}

        def side(take, media, **more):
            return dict(take=take, media_id=media.get("id"), name=media.get("name", ""), kind=media.get("kind"), duration=media.get("duration"),
                        w=media.get("w"), h=media.get("h"), frame_refs=media.get("frame_refs") or [], in_use=bool(using) and media.get("id") == using, **more)

        takes = [side("A", media_row(video, first["media_id"]) or first["media"], original=True, readable=True, start=first["in"],
                      cost=dict(text="Original" if first["media_id"] else "Placeholder"), rights=dict(origin="original", note=""), mark="", note="")]
        if not first["media_id"]:
            takes[0].update(name="Placeholder", in_use=is_placeholder(clip))
        for job in jobs_of(pid, clip_id):
            if job["status"] == "done":
                media = media_row(video, job["media_id"]) or job.get("media") or {}
                shown = view(job)
                takes.append(side(shown["take"], media, original=False, readable=readable(media), start=0., job_id=job["id"], prompt=job["prompt"],
                                  cost=shown["cost"], rights=job["rights"], mark=job.get("mark") or "", note=job.get("note") or ""))
        track = sorted((c for c in state["clips"] if c["track"] == clip["track"]), key=lambda c: c["start"])
        index = next(i for i, c in enumerate(track) if c["id"] == clip_id)
        before = track[index - 1] if index else None
        after = track[index + 1] if index + 1 < len(track) else None
        spent = {}
        for job in jobs_of(pid, clip_id):
            if job.get("settled") and job["settled"]["amount"]:
                unit = job["settled"]["unit"]
                spent[unit] = round(spent.get(unit, 0) + job["settled"]["amount"], 4)
        return dict(ok=True, clip_id=clip_id, seconds=round(tl.length(clip), 3), keep=(shot or {}).get("keep", ""), items=takes, count=len(takes),
                    spent=[providers.amount_text(v, k) for k, v in spent.items()],
                    before=picture_of(video, before, before["out"] - .05 if before else 0), after=picture_of(video, after, after["in"] if after else 0),
                    placeholder=is_placeholder(clip), other_in_use=bool(using) and not any(t["in_use"] for t in takes))

    def readable(media):
        """The file really decoded; an unread take has a made-up length."""
        return media.get("metadata_verified") is True or media.get("kind") == "image"

    @guard
    def imk_generate_use(project_id="", clip_id="", take="", start=0.0, origin_id=""):
        """Put a take in its shot: take = its letter or job id, "A" or "original" for the shot as it was. The clip
        keeps its place, length and look, nothing after it moves, and every other take stays. start = where in
        the take to begin (seconds). A take shorter than the shot answers short_by."""
        writable()
        pid = core.safe_id(project_id)
        shot, wanted = shot_of(pid, clip_id), str(take or "").strip()
        if shot is None:
            raise ValueError("This shot has no takes yet.")
        original = wanted.lower() in ("a", "original")
        if original:
            media, begin = shot["original"]["media"], float(shot["original"]["in"])
        else:
            job = next((j for j in jobs_of(pid, clip_id) if j.get("take") and wanted in (j["id"], letter(j["take"]))), None)
            if job is None or job["status"] != "done":
                raise ValueError("That take is not ready.")
            media, begin = job["media"], float(start or 0)
        row = media_row(project(pid)["video"], media.get("id"))
        blank = shot["original"].get("clip") if original else None
        if blank:
            pass
        elif row is None:  # removed from the media list: bring it back
            fields = {k: media.get(k) for k in ("asset_ref", "name", "kind", "duration", "w", "h", "hue", "frame_refs", "wave_ref") if media.get(k) is not None}
            back = media_gen._retry(actions["imk_media_put"], core, pid, media_id=media["id"], fields=fields)
            if not back.get("ok"):
                return back
            media_gen._retry(actions["imk_media_probe"], core, pid, media_id=media["id"])
        elif not original and not readable(row):
            media_gen._retry(actions["imk_media_probe"], core, pid, media_id=media["id"])
        done = {}

        def change(doc):
            video = doc["video"]
            state, clip = find_clip(video, clip_id)
            row = media_row(video, media.get("id"))
            if not original and not readable(row):
                return dict(ok=False, code="take_not_readable", error="This take could not be played, so it was not put in the shot.")
            now_at = {"media_id": clip.get("mediaId"), "in": clip["in"], "out": clip["out"]}
            # A short take shortened the clip: the shot's own length counts until the person trims it.
            length = shot["length"] if now_at == shot["used"] else clip["out"] - clip["in"]
            if blank:
                if tl.lane(state, clip["track"]).get("lock"):
                    raise ValueError("Track is locked")
                place = {k: clip[k] for k in ("id", "track", "start", "speed")}
                clip.clear()
                clip.update(copy.deepcopy(blank), **place)
                clip.update({"in": 0, "out": length})
                state["clips"] = tl.resolve(state["clips"])
                clip = next(c for c in state["clips"] if c["id"] == clip_id)
            else:
                swap(state, clip_id, row, begin, length)
            tl.validate(dict(state, media=video["media"], lanes=state.get("lanes") or video.get("lanes")))
            exports = dict(video.get("exports") or {})
            exports.pop(state.get("vMode", "trailer"), None)
            video["exports"] = exports
            if state is video and video.get("seqs"):
                video["seqs"] = tl.sequence_list(video)
            done.update(clip=copy.deepcopy(clip), length=length)
            return doc

        result = media_gen._retry(functools.partial(use_once, change, origin_id), core, pid)
        if not result.get("ok"):
            return result
        clip = done["clip"]
        with lock:
            shot = shot_of(pid, clip_id)
            shot.update(length=done["length"], used={"media_id": clip.get("mediaId"), "in": clip["in"], "out": clip["out"]})
            data.put(shot_key(pid, clip_id), shot)
        short = (done["length"] - (clip["out"] - clip["in"])) / float(clip.get("speed") or 1)
        return dict(ok=True, clip=clip, take="A" if original else letter(job["take"]), short_by=round(short, 3) if short > .01 else 0,
                    revision=result.get("revision"))

    def use_once(change, origin_id, project_id="", expected_revision=0):
        return core.mutate(project_id, expected_revision, "imk_generate_use", change, origin_id=origin_id)

    @guard
    def imk_generate_note(project_id="", job_id="", mark="", note="", rights=""):
        """Mark a take as "good" or "rejected" (empty clears it), say why in note, and note rights (who may use
        it, where, until when). A rejected take is kept."""
        writable()
        if mark not in ("", "good", "rejected"):
            raise ValueError("mark is good, rejected or empty.")
        with lock:
            job = load(core.safe_id(project_id), job_id)
            save(job, mark=mark, note=str(note or "").strip()[:1000],
                 rights=dict(job["rights"], **({"note": str(rights).strip()[:1000]} if rights else {})))
        return dict(ok=True, job=view(job))

    return {fn.__name__: fn for fn in (imk_generate_options, imk_generate_quote, imk_generate_make, imk_generate_status,
                                       imk_generate_cancel, imk_generate_takes, imk_generate_use, imk_generate_note)}


build.pace = 1.  # tests poll without waiting
