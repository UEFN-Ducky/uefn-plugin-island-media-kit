"""Shared automation registration; business mutations remain in domain packages.

Root calls build for symmetry, then install_actions once on the combined registry.
Root merges contribution_fragments into the shared manifest before installation.
"""
from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
import inspect
import json
import re

PREFIX = "island-media-kit"
_NAME = re.compile(r"^imk_[a-z][a-z0-9_]*$")


def resolve_awaitable(result):
    """Resolve an async domain result for synchronous host MCP/workflow dispatch."""
    if not inspect.isawaitable(result):
        return result
    async def resolve():
        return await result
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(resolve())
    with ThreadPoolExecutor(max_workers=1) as worker:
        return worker.submit(lambda: asyncio.run(resolve())).result()


def build(api, core) -> dict:
    """No independent domain actions: every adapter delegates to the root registry."""
    from .golden import build as build_golden
    return build_golden(api, core)


def _pin_type(annotation, default=inspect.Parameter.empty) -> str:
    if annotation is inspect.Parameter.empty and default is not inspect.Parameter.empty:
        if type(default) in (str, int, float, bool):
            annotation = type(default)
    text = str(annotation).lower().replace("typing.", "")
    if annotation is bool or text in ("bool", "<class 'bool'>"):
        return "boolean"
    if annotation in (int, float) or text in ("int", "float", "<class 'int'>", "<class 'float'>"):
        return "number"
    if annotation is str or text in ("str", "<class 'str'>"):
        return "text"
    return "json"


def _sample(parameter):
    if parameter.default is not inspect.Parameter.empty:
        try:
            json.dumps(parameter.default, allow_nan=False)
            return parameter.default
        except (TypeError, ValueError):
            return None
    kind = _pin_type(parameter.annotation, parameter.default)
    return {"text": "", "number": 0, "boolean": False}.get(kind, None)


def describe_actions(actions: dict) -> list:
    """JSON-safe specs for the actual registry, never a hypothetical tool catalog."""
    specs = []
    for name, fn in sorted(actions.items()):
        if not _NAME.fullmatch(name) or not callable(fn):
            raise ValueError("Action registry must contain callable imk_* entries.")
        signature = inspect.signature(fn)
        parameters = []
        for parameter in signature.parameters.values():
            if parameter.kind not in (inspect.Parameter.POSITIONAL_OR_KEYWORD,
                                      inspect.Parameter.KEYWORD_ONLY):
                raise ValueError("Actions require explicit keyword-compatible parameters.")
            parameters.append({
                "id": parameter.name,
                "label": parameter.name.replace("_", " ").capitalize(),
                "type": _pin_type(parameter.annotation, parameter.default),
                "required": parameter.default is inspect.Parameter.empty,
                "sample": _sample(parameter),
            })
        specs.append({
            "name": name,
            "label": name[4:].replace("_", " ").capitalize(),
            "description": inspect.getdoc(fn) or name,
            "node_type": PREFIX + "." + name,
            "parameters": parameters,
        })
    return specs


def _failure(code, message) -> dict:
    return {"ok": False, "code": code, "error": message}


def _node_handler(fn):
    signature = inspect.signature(fn)

    def run(ctx: dict) -> dict:
        if not isinstance(ctx, dict):
            return _failure("invalid_context", "Give this action explicit input arguments.")
        inputs = ctx.get("inputs") or {}
        if not isinstance(inputs, dict):
            return _failure("invalid_arguments", "Action inputs must be an object.")
        config = ctx.get("config") or {}
        if not isinstance(config, dict):
            return _failure("invalid_arguments", "Action configuration must be an object.")
        raw = inputs.get("arguments")
        if raw is None:
            raw = config.get("arguments", {})
        if not isinstance(raw, dict):
            return _failure("invalid_arguments", "Wire a JSON object into Arguments.")
        arguments = dict(raw)
        for name in signature.parameters:
            if name in inputs and inputs[name] is not None:
                arguments[name] = inputs[name]
        # Empty-node plugin tests must not create records, render, spend or mutate.
        # Read-only zero-argument actions opt in with an explicit Arguments object
        # containing __invoke__: true; this control never reaches business logic.
        invoke = arguments.pop("__invoke__", False)
        if not arguments and invoke is not True:
            return _failure("missing_arguments", "Supply action arguments; for a zero-argument action set __invoke__ to true.")
        try:
            signature.bind(**arguments)
        except TypeError:
            return _failure("invalid_arguments", "Arguments do not match this action's declared parameters.")
        try:
            result = fn(**arguments)
        except PermissionError:
            return _failure("scope_read_only", "The current plugin data scope is read-only or unavailable.")
        except (ValueError, TypeError, KeyError):
            return _failure("invalid_arguments", "The action rejected these arguments. Check its declared parameters.")
        except Exception:
            return _failure("action_failed", "The action failed. Check the plugin runtime error report.")
        if inspect.isawaitable(result):
            try:
                return finish(resolve_awaitable(result))
            except PermissionError:
                return _failure("scope_read_only", "The current plugin data scope is read-only or unavailable.")
            except (ValueError, TypeError, KeyError):
                return _failure("invalid_arguments", "The action rejected these arguments. Check its declared parameters.")
            except Exception:
                return _failure("action_failed", "The action failed. Check the plugin runtime error report.")
        return finish(result)

    def finish(result):
        if not isinstance(result, dict):
            return _failure("invalid_result", "The action must return a result object.")
        if result.get("ok") is False:
            return result
        output = dict(result)
        output["result"] = dict(result)
        output.setdefault("ok", True)
        output.setdefault("text", str(result.get("message") or "Action returned a result; inspect status and artifacts."))
        # Only propagate actual artifact references returned by the action.
        output.setdefault("files", [])
        return output

    return run


def install_actions(api, actions: dict) -> list:
    """Install author-time literal registrations once on the combined registry."""
    from .registrations import install
    for name in [n for n, fn in actions.items() if getattr(fn, "panel_only", False)]:
        api.register_panel_rpc(name, actions.pop(name))
    specs = describe_actions(actions)
    installed = install(api, actions, _node_handler)
    if set(installed) != set(actions):
        raise ValueError("Installed adapters differ from the action registry.")
    for name, wrapper in installed.items():
        actual = inspect.signature(actions[name])
        declared = inspect.signature(wrapper)
        actual_params = [(p.name, p.kind, p.default) for p in actual.parameters.values()]
        declared_params = [(p.name, p.kind, p.default) for p in declared.parameters.values()]
        if actual_params != declared_params:
            raise ValueError("Adapter signature differs from domain action: " + name)
    return specs


def contribution_fragments(actionspec) -> dict:
    """Manifest automations nodes/templates for specs or a callable registry.

    Arguments are configured as JSON or wired into typed parameter pins.
    The Agent's prose is context only; it is never parsed into mutator kwargs.
    """
    specs = describe_actions(actionspec) if isinstance(actionspec, dict) else list(actionspec)
    nodes, templates = [], []
    for spec in specs:
        name = spec["name"]
        parameters = spec["parameters"]
        pins = [{"id": "arguments", "label": "Arguments", "type": "json",
                 "description": "Exact action keyword arguments. __invoke__: true invokes a zero-argument action."}]
        pins.extend({"id": p["id"], "label": p["label"], "type": p["type"],
                     "required": False, "description": "Required in action arguments." if p["required"] else "Optional action argument."}
                    for p in parameters if p["id"] != "arguments")
        nodes.append({
            "id": spec["node_type"], "label": spec["label"],
            "group": "Island Media Kit", "description": spec["description"],
            "inputs": pins,
            "outputs": [
                {"id": "result", "label": "Result", "type": "json"},
                {"id": "text", "label": "Summary", "type": "text"},
                {"id": "files", "label": "Files", "type": "any"},
            ],
            "config_fields": [],
        })
        # The template has no valid target/default side effect. Users fill Arguments.
        example = {p["id"]: p["sample"] for p in parameters if p["required"]}
        if not parameters:
            example = {"__invoke__": False}
        templates.append({
            "id": PREFIX + "-" + name,
            "label": spec["label"], "category": "Island Media Kit",
            "description": "Set Arguments to the exact " + name + " parameters before running. Empty inputs perform no work.",
            "graph": {
                "nodes": [
                    {"id": "start", "type": "start.chat", "x": 0, "y": 0, "config": {}},
                    {"id": "agent", "type": "pipeline.agent", "x": 240, "y": 0,
                     "config": {"prompt": "Explain the requested Island Media Kit action briefly. The explicit Arguments input controls the action; do not execute tools or claim artifacts exist."}},
                    {"id": "arguments", "type": "input.json", "x": 240, "y": 180,
                     "config": {"value": json.dumps(example, ensure_ascii=False)}},
                    {"id": "action", "type": spec["node_type"], "x": 480, "y": 0, "config": {}},
                    {"id": "finish", "type": "pipeline.finish", "x": 720, "y": 0,
                     "config": {"message": "{{text}}"}},
                ],
                "edges": [
                    {"source": "start", "target": "agent", "kind": "main"},
                    {"source": "agent", "target": "action", "kind": "main"},
                    {"source": "action", "target": "finish", "kind": "main"},
                    {"source": "arguments", "target": "action", "kind": "data",
                     "source_pin": "value", "target_pin": "arguments"},
                ],
            },
        })
    return {"nodes": nodes, "templates": templates}
