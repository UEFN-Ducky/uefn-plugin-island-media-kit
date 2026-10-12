"""Explicit staged acceptance dispatch and read-only correlated results."""
import time
import uuid
import re
import json
import math
import copy
from ..media.linked import resolve_linked_source

_ID = re.compile(r"^[a-zA-Z0-9_-]{1,128}$")


def build(api, core):
    data = api.data

    def admission_terminal(request):
        """Persist explicit admission failure; never invent an acceptance report."""
        ident = request.get("id")
        existing = data.get("qa.lifecycle." + str(ident))
        if isinstance(existing, dict):
            return existing
        now = int(time.time()*1000)
        panels = [r for r in data.items("qa.panel.").values()
            if isinstance(r, dict) and 0 <= now-r.get("observed_at", 0) <= 15000]
        newest = max(panels, key=lambda r:r.get("observed_at", 0), default={})
        receipt = (newest.get("qa_transport") or {}).get("last") or {}
        rejected = (newest.get("qa_protocol") == 2 and newest.get("visible") is True
            and newest.get("request_running") is False
            and receipt.get("request_id") == ident
            and receipt.get("request_time") == request.get("time")
            and receipt.get("running") is False
            and receipt.get("disposition") in ("predates-mount", "expired", "cancelled")
            and not any(r.get("request_id") == ident and r.get("request_running") is True for r in panels))
        cancelled = request.get("cancelled") is True or request.get("cancel_requested") is True or (rejected and receipt.get("disposition") == "cancelled")
        expired = now-request.get("time", now) >= 900000
        if not rejected and not expired and not cancelled:
            return None
        outcome = dict(request_id=ident, status="cancelled" if cancelled else ("rejected" if rejected else "expired"),
            terminal=True, code="panel_admission_rejected" if rejected else "admission_timeout",
            reason=receipt.get("disposition") if rejected else "timeout", finished_at=now)
        data.put("qa.lifecycle." + ident, outcome)
        api.changeset.record(command="imk_qa_request", kind="qa", ident=ident,
            facet="admission", before=None, inverse=[], slot="island-media-kit://qa/admission/" + ident)
        return outcome

    def imk_qa_request(stage="", source_asset_id="", non_native_report_key="", native_scenes=None):
        """Dispatch non-native acceptance first, or native-only with a verified linked original."""
        if stage not in ("non-native", "native"):
            return dict(ok=False, code="invalid_arguments")
        if data.scope().get("readOnly"):
            return dict(ok=False, code="scope_read_only")
        prior = data.get("qa.request")
        if isinstance(prior, dict):
            reports = list(data.items("qa.acceptance.").values())
            terminal = any(isinstance(r, dict) and r.get("request_id") == prior.get("id")
                and r.get("status") in ("completed", "failed") for r in reports)
            if not terminal and admission_terminal(prior) is None:
                return dict(ok=False, code="request_pending", request_id=prior.get("id"))
        payload = {}
        if stage == "native":
            if not isinstance(source_asset_id, str) or not _ID.fullmatch(source_asset_id):
                return dict(ok=False, code="verified_linked_source_required")
            if not isinstance(non_native_report_key, str) or not non_native_report_key.startswith("qa.acceptance."):
                return dict(ok=False, code="non_native_report_required")
            report = data.get(non_native_report_key)
            if not isinstance(report, dict) or report.get("mode") != "non-native" or report.get("status") != "completed":
                return dict(ok=False, code="non_native_report_required")
            if isinstance(native_scenes, str):
                try:
                    native_scenes = json.loads(native_scenes)
                except (ValueError, TypeError):
                    return dict(ok=False, code="actual_scene_analysis_required")
            if not isinstance(native_scenes, list) or not native_scenes or len(native_scenes) > 10000:
                return dict(ok=False, code="actual_scene_analysis_required")
            for row in native_scenes:
                if not isinstance(row, dict) or type(row.get("flag")) is not bool:
                    return dict(ok=False, code="actual_scene_analysis_required")
                if any(type(row.get(k)) not in (int, float) or not math.isfinite(row[k]) for k in ("start", "end")) or row["end"] <= row["start"]:
                    return dict(ok=False, code="actual_scene_analysis_required")
            asset = data.get("asset." + source_asset_id)
            if not isinstance(asset, dict) or asset.get("storage") != "linked" or asset.get("status") != "ready":
                return dict(ok=False, code="verified_linked_source_required")
            try:
                path = resolve_linked_source(data, asset)
            except Exception:
                return dict(ok=False, code="linked_source_unavailable")
            payload = dict(native_only=True, native_source_path=str(path),
                non_native_report_key=non_native_report_key, native_scenes=copy.deepcopy(native_scenes))
        request = dict(id=uuid.uuid4().hex, time=int(time.time()*1000), type="imk_qa_request",
            run_acceptance=True, qa_protocol=2, stage=stage, native_only=stage == "native", **{k:v for k,v in payload.items() if k != "native_only"})
        data.put("qa.request." + request["id"], request)
        data.put("qa.request", request)
        core.emit("imk_qa_request", request)
        api.changeset.record(command="imk_qa_request", kind="qa", ident=request["id"],
            facet="acceptance", before=prior, inverse=[], slot="island-media-kit://qa/acceptance/request")
        return dict(ok=True, request_id=request["id"], status="pending", stage=stage, status_tool="imk_qa_get", scope=data.scope())

    def imk_qa_get(request_id=""):
        """Read one acceptance request and its terminal reports without dispatching another run."""
        if not isinstance(request_id, str) or not _ID.fullmatch(request_id):
            return dict(ok=False, code="invalid_arguments")
        request = data.get("qa.request." + request_id)
        if request is None:
            current = data.get("qa.request")
            if isinstance(current, dict) and current.get("id") == request_id:
                request = current
        if not isinstance(request, dict):
            return dict(ok=False, code="not_found")
        reports = [dict(report, report_key=key) for key, report in data.items("qa.acceptance.").items()
            if isinstance(report, dict) and report.get("request_id") == request_id]
        terminal = [r for r in reports if r.get("status") in ("completed", "failed")]
        latest = max(terminal or reports, key=lambda r:r.get("finished_at") or r.get("started_at") or 0, default={})
        lifecycle = data.get("qa.lifecycle." + request_id) or {}
        if not terminal and not lifecycle and not data.scope().get("readOnly"):
            lifecycle = admission_terminal(request) or {}
        return dict(ok=True, request_id=request_id, stage=request.get("stage", "legacy"),
            status=latest.get("status", lifecycle.get("status", "pending")), terminal=bool(terminal) or lifecycle.get("terminal") is True,
            lifecycle=lifecycle, reports=reports, scope=data.scope())

    from .admission import install
    serialized = install(api, "qa", 900000, imk_qa_request)
    import functools
    serialized = functools.wraps(imk_qa_request)(serialized)
    return dict(imk_qa_request=serialized, imk_qa_get=imk_qa_get)
