"""Durable render queue. Registration is owned by the root, never this package."""
from __future__ import annotations
import copy
import functools
import json
import threading
import time
import uuid

from .spec import make_request, digest
from .context import RenderContextError
from .readiness import video_readiness
from .artifacts import inspect_asset, verify_output
from .runtime import runtime_status, runtime_install, cached_capabilities

KINDS = ("webm", "prores", "mp4")
from .verifier import inspect as native_inspect

TERMINAL = {"succeeded", "failed", "cancelled"}
LEASE_MS = 120000
_LOCK = threading.RLock()

def _now():
    return int(time.time() * 1000)

def _uid():
    return uuid.uuid4().hex

def build(api, core):
    data = api.data
    if not callable(getattr(core, "render_capabilities", None)):
        core.render_capabilities = lambda: cached_capabilities(core)
    if not callable(getattr(core, "inspect_render_artifact", None)):
        core.inspect_render_artifact = lambda asset, request, cancel=None: native_inspect(data, asset, request, cancel)

    def scope_id():
        s = data.scope()
        return dict(kind=s.get("kind"), teamId=(s.get("spaceId") or s.get("teamId")))

    def guard(fn):
        @functools.wraps(fn)
        def wrapped(*args, **kwargs):
            try:
                if fn.__name__ in ("imk_render_complete", "imk_render_native_execute"):
                    # Media decoding may take time; cancellation must remain responsive.
                    return fn(*args, **kwargs)
                with _LOCK:
                    return fn(*args, **kwargs)
            except PermissionError as exc:
                return dict(ok=False, code="scope_locked", error=str(exc))
            except RenderContextError as exc:
                return dict(ok=False, code="render_context_invalid", error=str(exc))
            except ValueError as exc:
                # Request validation speaks plain sentences ("Export range must lie within the
                # timeline."); show them instead of a generic refusal.
                return dict(ok=False, code="invalid_input",
                    error=str(exc) or "Give valid job ids, revisions, render options and persisted media references.")
            except (TypeError, KeyError, OverflowError):
                return dict(ok=False, code="invalid_input",
                    error="Give valid job ids, revisions, render options and persisted media references.")
            except Exception:
                return dict(ok=False, code="render_error",
                    error="The render job could not be updated. Check the data scope and renderer connection.")
        return wrapped

    def get_job(job_id):
        jid = core.safe_id(job_id)
        item = data.get("job." + jid)
        if not isinstance(item, dict):
            raise ValueError("Job not found.")
        if item.get("scope_identity") != scope_id():
            raise PermissionError("This job belongs to a different data scope.")
        return copy.deepcopy(item)

    def save(item, command, before=None, ledger=True):
        if data.scope().get("readOnly"):
            raise PermissionError("This plugin data scope is read-only.")
        item["updated"] = _now()
        item["revision"] = int((before or {}).get("revision", 0)) + 1
        encoded = json.dumps(item, allow_nan=False, ensure_ascii=False).encode("utf-8")
        if len(encoded) > 950000:
            raise ValueError("Job document exceeds the storage limit.")
        # One undo snapshot per job, overwritten: restore only accepts the snapshot whose
        # after_revision is the job's current revision, so older ones were never usable and
        # each one became another synced team document.
        undo_id = item["id"]
        if ledger:
            data.put("jobundo." + undo_id, dict(job_id=item["id"], snapshot=before,
                after_revision=item["revision"], scope_identity=scope_id()))
        data.put("job." + item["id"], item)
        if ledger:
            api.changeset.record(command=command, kind="render_job", ident=item["id"], facet="record",
                before=before, inverse=[dict(command="imk_render_restore", params=dict(
                    job_id=item["id"], undo_id=undo_id, expected_revision=item["revision"]))],
                slot=api.plugin_id + "://render_job/" + item["id"] + "/record")
        core.emit("imk_job_changed", dict(job_id=item["id"], project_id=item["project_id"],
            status=item["status"], progress=item["progress"], revision=item["revision"]))
        return dict(ok=True, item=copy.deepcopy(item))

    def capabilities(refresh=False):
        # A stale observation is not a missing encoder: before queueing or claiming a
        # native export, re-run the bounded version/codec probes (well under a second).
        if refresh:
            from .runtime import observed_runtime
            observed = observed_runtime()
            if not observed or int(time.time()*1000)-observed.get("checked_at", 0) > 240000:
                runtime_status()
        adapter = getattr(core, "render_capabilities", None)
        result = adapter() if callable(adapter) else {}
        result = result if isinstance(result, dict) else {}
        return dict(webm=dict(available=True, executor_kind="browser",
                    description="Source canvas MediaRecorder, 30 FPS, actual stored output required."),
            prores=result.get("prores") if isinstance(result.get("prores"), dict) else
                dict(available=False, code="encoder_unavailable",
                     description="No approved native ProRes encoder has been provisioned."),
            mp4=result.get("mp4") if isinstance(result.get("mp4"), dict) else
                dict(available=False, code="encoder_unavailable",
                     description="No managed H.264 encoder has been observed."),
            verification_available=callable(getattr(core, "inspect_render_artifact", None)))

    def owned(item, executor, attempt_token):
        if item.get("cancel_requested") or item["status"] == "cancelled":
            return dict(ok=False, code="cancelled", error="Stop this render; cancellation was requested.")
        if item["status"] != "running" or item.get("executor") != executor or item.get("attempt_token") != attempt_token:
            return dict(ok=False, code="stale_attempt", error="This renderer no longer owns the job.")
        if item.get("lease_until", 0) <= _now():
            return dict(ok=False, code="lease_expired", error="The renderer lease expired. Recover and claim a new attempt.")
        return None

    @guard
    def imk_render_config(project_id="", sequence_id="", kind="webm", render_context=None, resolution=0, fps=0, video_bitrate=0):
        """Get the exact immutable source-canvas configuration and current encoder capabilities.
        fps and video_bitrate as in imk_render_create."""
        if kind not in KINDS:
            raise ValueError("Unsupported export kind.")
        project = core.get_project(project_id)
        if not project:
            return dict(ok=False, code="not_found", error="Project not found.")
        request = make_request(project, core.safe_id(sequence_id), kind, render_context, resolution, fps, video_bitrate)
        return dict(ok=True, request=request, capabilities=capabilities(), readiness=video_readiness(request))

    @guard
    def imk_render_create(project_id="", sequence_id="", kind="webm", expected_revision=None, origin_id="", render_context=None, resolution=0, fps=0, video_bitrate=0):
        """Queue an immutable sequence revision (webm, mp4 or prores) at 480/720/1080/1440/2160 lines
        (0 = the format's default). fps 1 to 240 (0 = the recording's own); video_bitrate in bits a second,
        100000 to 400000000, for mp4 only (0 = best quality). An unavailable encoder becomes an explicit failed job."""
        if kind not in KINDS:
            raise ValueError("Unsupported export kind.")
        pid, sid = core.safe_id(project_id), core.safe_id(sequence_id)
        project = core.get_project(pid)
        if not project:
            return dict(ok=False, code="not_found", error="Project not found.")
        if expected_revision is None or int(expected_revision) != project["revision"]:
            return dict(ok=False, code="revision_conflict", error="Reload the project before rendering.",
                revision=project["revision"])
        request = make_request(project, sid, kind, render_context, resolution, fps, video_bitrate)
        readiness = video_readiness(request)
        if kind == "prores" and not readiness["ready"]:
            return dict(ok=False, code="readiness_failed", error="Fix submission checks and confirm every rule before master export.", readiness=readiness)
        now = _now()
        item = dict(id=_uid(), kind=kind, project_id=pid, sequence_id=sid,
            source_revision=project["revision"], status="queued", progress=0,
            created=now, updated=now, request=request, outputs=[], error=None,
            cancel_requested=False, executor="", attempt_token="", attempt=0, lease_until=0,
            scope_identity=scope_id(), origin_id=str(origin_id or "")[:128])
        if kind in ("prores", "mp4") and capabilities(refresh=True)[kind].get("available") is not True:
            item.update(status="failed", error=dict(code="encoder_unavailable",
                message=("A real ProRes 422 HQ encoder is unavailable; no MOV was created." if kind == "prores"
                         else "No managed H.264 encoder is available; no MP4 was created.")))
        result = save(item, "imk_render_create")
        if item["status"] == "failed":
            result.update(ok=False, code="encoder_unavailable", error=item["error"]["message"])
        return result

    @guard
    def imk_render_get(job_id=""):
        """Read a job, immutable render request and artifact provenance."""
        return dict(ok=True, item=get_job(job_id))

    @guard
    def imk_render_list(project_id="", status="", limit=100):
        """List scoped render jobs; no renderer or provider is invoked."""
        pid = core.safe_id(project_id) if project_id else ""
        if status and status not in TERMINAL | {"queued", "running", "interrupted"}:
            raise ValueError("Unsupported job status.")
        limit = max(1, min(200, int(limit)))
        rows = [copy.deepcopy(v) for v in data.items("job.").values()
            if isinstance(v, dict) and v.get("scope_identity") == scope_id()
            and (not pid or v.get("project_id") == pid) and (not status or v.get("status") == status)]
        rows.sort(key=lambda v: (v.get("created", 0), v.get("id", "")), reverse=True)
        # Avoid returning many immutable source snapshots through one RPC.
        summaries = [{k: v.get(k) for k in ("id", "kind", "project_id", "sequence_id", "source_revision",
            "status", "progress", "created", "updated", "error", "cancel_requested", "executor",
            "lease_until", "revision", "outputs")} for v in rows[:limit]]
        return dict(ok=True, items=summaries, count=len(summaries), total=len(rows))

    @guard
    def imk_render_cancel(job_id=""):
        """Persist cancellation and invalidate the attempt; executors must stop and discard partial output."""
        before = get_job(job_id)
        if before["status"] in TERMINAL:
            return dict(ok=True, item=before, unchanged=True)
        item = copy.deepcopy(before)
        item.update(status="cancelled", cancel_requested=True, lease_until=0, attempt_token="", outputs=[])
        return save(item, "imk_render_cancel", before)

    @guard
    def imk_render_claim(job_id="", executor="", request_sha256=""):
        """Claim a queued/interrupted job on this PC; no cross-PC atomic lease is promised."""
        executor = core.safe_id(executor)
        before = get_job(job_id)
        if before["status"] not in ("queued", "interrupted") or before.get("cancel_requested"):
            return dict(ok=False, code="not_claimable", error="Job is not queued for execution.")
        if request_sha256 != before["request"]["sha256"]:
            return dict(ok=False, code="snapshot_mismatch", error="Renderer must load the frozen job request.")
        if before["kind"] in ("prores", "mp4") and capabilities(refresh=True)[before["kind"]].get("available") is not True:
            return dict(ok=False, code="encoder_unavailable", error="No approved native encoder is available for this export.")
        item = copy.deepcopy(before)
        item.update(status="running", executor=executor, attempt_token=_uid(),
            attempt=int(before.get("attempt", 0))+1, lease_until=_now()+LEASE_MS,
            progress=0, phase="preparing", error=None, outputs=[])
        return save(item, "imk_render_claim", before)

    @guard
    def imk_render_progress(job_id="", executor="", attempt_token="", progress=0, phase="rendering"):
        """Heartbeat the current attempt. Progress cannot establish readiness or overwrite cancellation."""
        before = get_job(job_id)
        error = owned(before, executor, attempt_token)
        if error:
            return error
        if phase not in ("preparing", "rendering", "encoding", "uploading", "verifying"):
            raise ValueError("Invalid render phase.")
        percent = float(progress)
        if not 0 <= percent <= 100:
            raise ValueError("Invalid progress.")
        new_progress = max(before["progress"], min(99, percent))
        # Heartbeats arrive every few frames. Persist only a phase change, a 5% step or a lease
        # that is about to run out; each write is a synced document revision.
        if (phase == before.get("phase") and new_progress - before["progress"] < 5
                and before.get("lease_until", 0) - _now() > LEASE_MS // 2):
            return dict(ok=True, item=before, unchanged=True)
        item = copy.deepcopy(before)
        item.update(progress=new_progress, phase=phase, lease_until=_now()+LEASE_MS)
        # Progress is not an undoable user action: no undo snapshot, no changeset row.
        return save(item, "imk_render_progress", before, ledger=False)

    @guard
    def imk_render_complete(job_id="", executor="", attempt_token="", asset_id=""):
        """Verify stored bytes through the trusted decoder; only then persist succeeded with provenance."""
        with _LOCK:
            before = get_job(job_id)
            error = owned(before, executor, attempt_token)
            if error:
                return error
        aid = core.safe_id(asset_id)
        cancellation = dict(checked=0.0, stopped=False)
        cancellation_lock = threading.Lock()
        def cancelled():
            # Bound scoped document polling during a long decode; never swallow scope loss.
            with cancellation_lock:
                now = time.monotonic()
                if now-cancellation["checked"] < .25:
                    return cancellation["stopped"]
                cancellation["checked"] = now
                try:
                    current = data.get("job." + before["id"])
                    cancellation["stopped"] = (
                        scope_id() != before["scope_identity"] or not isinstance(current, dict)
                        or current.get("status") != "running" or current.get("cancel_requested")
                        or current.get("executor") != executor or current.get("attempt_token") != attempt_token
                        or current.get("lease_until", 0) <= _now())
                except Exception:
                    cancellation["stopped"] = True
                return cancellation["stopped"]
        asset, integrity = inspect_asset(data, aid, before["project_id"], cancel=cancelled)
        checked = verify_output(core, asset, integrity, before["request"], cancel=cancelled)
        if not checked.get("ok"):
            return checked
        # Reject a manifest changed during verification; uploaded assets are immutable.
        if digest(data.get("asset." + aid)) != digest(asset):
            return dict(ok=False, code="artifact_changed", error="Artifact manifest changed during verification.")
        with _LOCK:
            current = get_job(job_id)
            error = owned(current, executor, attempt_token)
            if error:
                return error
            # Heartbeats may advance revision during inspection, but a new attempt cannot.
            if current["request"]["sha256"] != before["request"]["sha256"]:
                return dict(ok=False, code="snapshot_mismatch", error="Frozen request changed during verification.")
            item = copy.deepcopy(current)
            item.update(status="succeeded", progress=100, phase="complete", lease_until=0,
                outputs=[dict(asset_ref=aid, **checked["proof"], provenance=dict(
                    job_id=item["id"], executor=executor, attempt=item["attempt"],
                    attempt_token=attempt_token, request_sha256=item["request"]["sha256"],
                    source_revision=item["source_revision"], verified_at=_now()))], error=None)
            return save(item, "imk_render_complete", current)

    @guard
    def imk_render_fail(job_id="", executor="", attempt_token="", code="render_failed"):
        """Fail only the current attempt with a safe structured error; partial files never become outputs."""
        before = get_job(job_id)
        error = owned(before, executor, attempt_token)
        if error:
            return error
        why = str((before.get("renderer_failure") or {}).get("detail") or "")
        messages = dict(render_failed=("The export failed and no file was made. " + why).strip(),
            source_moved=why or "A recording is not where it was. Put it back or find it again in Media.",
            encoder_unavailable="The approved encoder is unavailable; no output file was produced.",
            source_unavailable="Persisted source media is unavailable.",
            artifact_invalid="Rendered artifact failed inspection.",
            memory_limit="Rendering exceeded the bounded memory budget.",
            interrupted="The renderer was interrupted before completion.")
        if code not in messages:
            raise ValueError("Unsupported error code.")
        item = copy.deepcopy(before)
        item.update(status="failed", lease_until=0, outputs=[], error=dict(code=code, message=messages[code]))
        return save(item, "imk_render_fail", before)

    @guard
    def imk_render_recover(job_id="", retry=False):
        """Invalidate an expired worker; optionally requeue the same immutable input snapshot."""
        before = get_job(job_id)
        if before["status"] == "running" and before.get("lease_until", 0) > _now():
            return dict(ok=False, code="lease_active", error="An executor still owns this job.")
        if before["status"] == "cancelled" or before.get("cancel_requested"):
            return dict(ok=False, code="cancelled", error="Cancelled jobs cannot be resumed.")
        if before["status"] not in ("running", "interrupted", "failed"):
            return dict(ok=False, code="not_recoverable", error="Job is not interrupted or failed.")
        if retry and before["kind"] in ("prores", "mp4") and capabilities(refresh=True)[before["kind"]].get("available") is not True:
            return dict(ok=False, code="encoder_unavailable", error="Provision an approved real encoder before retrying.")
        item = copy.deepcopy(before)
        item.update(status="queued" if retry else "interrupted", progress=0, phase="preparing",
            executor="", attempt_token="", lease_until=0, outputs=[], error=None)
        item.pop("renderer_failure", None)  # the next attempt fails for its own reason
        return save(item, "imk_render_recover", before)

    @guard
    def imk_render_restore(job_id="", undo_id="", expected_revision=None):
        """Restore a ledger-owned snapshot. Never resurrect a live worker or bypass artifact verification."""
        before = get_job(job_id)
        uid = core.safe_id(undo_id)
        undo = data.get("jobundo." + uid)
        if not isinstance(undo, dict) or undo.get("job_id") != before["id"] or undo.get("scope_identity") != scope_id():
            raise ValueError("Changeset snapshot not found.")
        if expected_revision is None or int(expected_revision) != before["revision"] or undo["after_revision"] != before["revision"]:
            return dict(ok=False, code="revision_conflict", error="Job changed after this changeset.")
        old = copy.deepcopy(undo.get("snapshot"))
        if old is None:
            # Reverting creation cancels, retaining audit/provenance and asset bytes.
            return imk_render_cancel(job_id)
        if old.get("status") == "succeeded":
            aid = old["outputs"][0]["asset_ref"]
            asset, integrity = inspect_asset(data, aid, old["project_id"])
            checked = verify_output(core, asset, integrity, old["request"])
            if not checked.get("ok"):
                return checked
        if old.get("status") == "running":
            old.update(status="interrupted", executor="", attempt_token="", lease_until=0, progress=0)
        return save(old, "imk_render_restore", before)

    @guard
    def imk_render_native_execute(job_id="", executor="", attempt_token="", inputs=None):
        """Encode approved deterministic lossless inputs, then independently verify stored bytes."""
        with _LOCK:
            before = get_job(job_id)
            error = owned(before, executor, attempt_token)
            if error:
                return error
            adapter = getattr(core, "native_render_executor", None)
            if not callable(adapter):
                return dict(ok=False, code="renderer_unavailable",
                    error="The native lossless compositor transport has not passed acceptance.")
            if before["kind"] != "prores" or not isinstance(inputs, dict):
                raise ValueError("Native master requires lossless input references.")
        def cancelled():
            with _LOCK:
                try:
                    return scope_id() != before["scope_identity"] or bool(owned(get_job(job_id), executor, attempt_token))
                except Exception:
                    return True
        def heartbeat(progress, phase):
            result = imk_render_progress(job_id, executor, attempt_token, progress, phase)
            return result.get("ok") is True
        result = adapter(copy.deepcopy(before), copy.deepcopy(inputs), cancel=cancelled, heartbeat=heartbeat)
        if not isinstance(result, dict) or result.get("ok") is not True:
            return result if isinstance(result, dict) else dict(ok=False, code="native_encode_failed")
        aid = core.safe_id(result["asset_ref"])
        checked = imk_render_complete(job_id, executor, attempt_token, aid)
        if checked.get("ok") is not True:
            checked.update(review_asset_ref=aid, ready=False)
        return checked

    def imk_render_runtime_status():
        """Read-only bounded version/codec probes of existing managed FFmpeg; never install by default."""
        return runtime_status()

    def imk_render_runtime_install(confirm=False):
        """Explicitly start Ducky's pinned managed encoder installation; empty-input tests never install."""
        result = runtime_install(confirm)
        if result.get("ok"):
            api.changeset.record(command="imk_render_runtime_install", kind="render_runtime",
                ident="managed", facet="installation", before=None, inverse=[],
                slot=api.plugin_id + "://render_runtime/managed/installation")
        return result

    def compact():
        """Drop the per-save undo snapshots older versions left behind (thousands of synced docs)."""
        try:
            if data.scope().get("readOnly"):
                return
            jobs = {k[len("job."):] for k in data.keys("job.")}
            for k in data.keys("jobundo."):
                if k[len("jobundo."):] not in jobs:
                    data.delete(k)
            for k in data.keys("artworkhistory."):
                data.delete(k)
        except Exception:
            pass
    threading.Thread(target=compact, name="imk-compact", daemon=True).start()

    actions = {fn.__name__: fn for fn in (imk_render_native_execute, imk_render_runtime_status, imk_render_runtime_install, imk_render_config, imk_render_create, imk_render_get,
        imk_render_list, imk_render_cancel, imk_render_claim, imk_render_progress,
        imk_render_complete, imk_render_fail, imk_render_recover, imk_render_restore)}
    from .background import build as build_background
    actions.update(build_background(api, core, actions))
    return actions
