"""Signature-preserving export boundary shared by MCP, panel and workflow adapters.

Root calls wrap_export_actions(actions) before install_actions. Domain functions
remain the sole job writers and readiness authority; no new actions or routes.
"""
from __future__ import annotations
import copy
import functools
import inspect
import json
import re
from . import placeholders
from ..render.spec import digest

EXPORT_ACTIONS = ("imk_render_config", "imk_render_create", "imk_render_get",
                  "imk_render_background_start", "imk_render_cancel")

def _failure(code):
    return dict(ok=False, code=code, error="Export boundary rejected an invalid snapshot or argument.")

def _context(value):
    if value is None:
        return None
    if isinstance(value, str):
        if len(value.encode("utf-8")) > 65536:
            raise ValueError()
        value = json.loads(value, parse_constant=lambda token: (_ for _ in ()).throw(ValueError()))
    if not isinstance(value, dict):
        raise ValueError()
    # Domain canonicalize still validates exact colors, fonts and frozen metrics.
    encoded = json.dumps(value, ensure_ascii=False, allow_nan=False)
    if len(encoded.encode("utf-8")) > 65536:
        raise ValueError()
    return json.loads(encoded)

def _request_valid(request):
    if not isinstance(request, dict):
        return False
    claimed = request.get("sha256")
    if not isinstance(claimed, str) or len(claimed) != 64:
        return False
    payload = {key: value for key, value in request.items() if key != "sha256"}
    return claimed == digest(payload)

def wrap_export_actions(actions):
    """Return a registry copy with identical names/signatures and detached inputs."""
    wrapped = dict(actions)
    for name in EXPORT_ACTIONS:
        fn = actions.get(name)
        if not callable(fn):
            continue
        if getattr(fn, "_imk_export_boundary", False):
            continue
        signature = inspect.signature(fn)
        def make_wrapper(fn, signature, creates=name == "imk_render_create"):
            @functools.wraps(fn)
            def run(*args, **kwargs):
                try:
                    bound = signature.bind(*args, **kwargs)
                except TypeError:
                    return _failure("invalid_arguments")
                try:
                    arguments = copy.deepcopy(bound.arguments)
                    for field in ("project_id", "sequence_id", "job_id", "origin_id"):
                        if field in arguments and (not isinstance(arguments[field], str)
                                or len(arguments[field]) > 128):
                            return _failure("invalid_arguments")
                    if "kind" in arguments and arguments["kind"] not in ("webm", "prores", "mp4"):
                        return _failure("invalid_arguments")
                    if "render_context" in arguments:
                        arguments["render_context"] = _context(arguments["render_context"])
                except (ValueError, TypeError, OverflowError, RecursionError):
                    return _failure("render_context_invalid")
                revision = arguments.get("expected_revision")
                if isinstance(revision, str):
                    if not re.fullmatch(r"(?:0|[1-9][0-9]{0,15})", revision):
                        return _failure("invalid_arguments")
                    revision = arguments["expected_revision"] = int(revision)
                if revision is not None and (type(revision) is not int or revision < 0):
                    return _failure("invalid_arguments")
                if creates and callable(actions.get("imk_project_get")):
                    opened = actions["imk_project_get"](project_id=arguments.get("project_id", ""))
                    refused = placeholders.refusal(opened.get("item"), arguments.get("sequence_id", "")) if opened.get("ok") else None
                    if refused:
                        return refused
                result = fn(**arguments)
                if not isinstance(result, dict):
                    return _failure("invalid_result")
                # Preserve all domain failures, including readiness and unavailable encoders.
                if result.get("ok") is not True:
                    return copy.deepcopy(result)
                try:
                    output = copy.deepcopy(result)
                    item = output.get("item")
                    request = output.get("request")
                    if isinstance(item, dict) and "request" in item:
                        request = item["request"]
                    if request is not None and not _request_valid(request):
                        return _failure("snapshot_mismatch")
                    readiness = output.get("readiness")
                    if request is not None and isinstance(readiness, dict):
                        claimed = readiness.get("request_sha256")
                        if claimed is not None and claimed != request["sha256"]:
                            return _failure("snapshot_mismatch")
                    if request is not None and isinstance(item, dict):
                        source = request.get("source", {})
                        for field, source_field in (("project_id", "project_id"),
                                                    ("sequence_id", "sequence_id"),
                                                    ("source_revision", "revision")):
                            if field in item and item[field] != source.get(source_field):
                                return _failure("snapshot_mismatch")
                    return output
                except (ValueError, TypeError, OverflowError, RecursionError):
                    return _failure("snapshot_mismatch")
            run._imk_export_boundary = True
            return run
        wrapped[name] = make_wrapper(fn, signature)
    return wrapped
