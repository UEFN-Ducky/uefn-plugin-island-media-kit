"""What each connected maker offers, what a request costs, and which settings it takes.

A maker is a row a provider plugin registered with the host (media_generators(kind)):
``{plugin_id, kind, fn, label, paid?, cost?, estimate?, models?}``. A provider that can be asked about
a job later adds ``submit(prompt, client_id=, **options) -> {id}`` and
``status(id) -> {state, path|b64, mime, cost_usd?, charged?, error?}``, and optionally
``find(client_id) -> {id} | None`` and ``cancel(id) -> {charged?, cost_usd?}``. ``capabilities`` is an
object, or a function of the model: ``{modes, durations, max_duration, aspects, seed, audio}``.
``terms`` and ``retention`` are short texts. Whatever a provider does not say is reported as not stated.
"""
from __future__ import annotations

import inspect
import asyncio
import re

from ..gateway import media_gen

KINDS = ("video", "image", "music")
FIELDS = ("modes", "durations", "max_duration", "aspects", "seed", "audio")
NOT_STATED = "not stated by the provider"


def _picture_makers():
    """The host's picture gateways that are no media generator yet, as maker rows."""
    try:
        from backend.uefn_plugins.host import resolve_gateway_credential
        from .. import gateway
        rows = gateway.image_rows()
    except Exception:
        return []

    def maker(row, handler):
        def make(prompt, model="", **_options):
            result = handler(dict(config=dict(prompt=prompt, model=model or row["model"]), payload={}))
            if inspect.isawaitable(result):
                result = asyncio.run(result)
            if not isinstance(result, dict) or result.get("ok") is not True:
                raise RuntimeError(gateway.gateway_failure(result, model or row["model"]))
            path = str(result.get("path") or "")
            kind = "jpeg" if path.lower().endswith((".jpg", ".jpeg")) else "png"
            return dict(path=path, mime="image/" + kind)
        return make

    out = []
    for row, handler in rows:
        try:
            ready = callable(handler) and bool(resolve_gateway_credential(row["key"]))
        except Exception:
            ready = False
        if ready:
            out.append(dict(plugin_id=row["plugin_id"], kind="image", fn=maker(row, handler), label=row["label"],
                            models=[row["model"]] if row.get("model") else [], capabilities=dict(modes=["text"])))
    return out


def makers(kind):
    """The connected makers of one kind, the person's default first."""
    try:
        rows = list(media_gen._registry(kind))
    except ImportError:  # hosts older than register_media_generator
        rows = []
    if kind == "image":
        have = {r["plugin_id"] for r in rows}
        rows += [r for r in _picture_makers() if r["plugin_id"] not in have]
    return rows


def maker(kind, provider=""):
    return next((r for r in makers(kind) if provider in ("", r["plugin_id"])), None)


def paid(row):
    return media_gen._paid(row)


def by_job(row):
    """True when the provider hands out a job id that can be asked about later."""
    return callable(row.get("submit")) and callable(row.get("status"))


def capabilities(row, model=""):
    declared = row.get("capabilities")
    if callable(declared):
        try:
            declared = declared(model)
        except Exception:
            declared = None
    declared = declared if isinstance(declared, dict) else {}
    out = {k: declared[k] for k in FIELDS if k in declared}
    out["cancel"] = by_job(row) and callable(row.get("cancel"))
    out["finds_lost_jobs"] = by_job(row) and callable(row.get("find"))
    out["not_stated"] = [k for k in FIELDS if k not in declared]
    return out


def offers(kind):
    """Picker rows: never the callables or a credential."""
    return [dict(id=r["plugin_id"], kind=kind, label=str(r.get("label") or r["plugin_id"]),
                 models=list(r.get("models") or []), paid=paid(r), capabilities=capabilities(r),
                 terms=str(r.get("terms") or NOT_STATED), retention=str(r.get("retention") or NOT_STATED))
            for r in makers(kind)]


def price(value):
    """A provider's price as ``{amount, unit, text}``; amount is None when it cannot be known up front."""
    amount, unit = None, "USD"
    if isinstance(value, bool) or value is None:
        pass
    elif isinstance(value, (int, float)):
        amount = float(value)
    elif isinstance(value, dict):
        for key, name in (("usd", "USD"), ("cost_usd", "USD"), ("credits", "credits"), ("amount", str(value.get("unit") or "USD"))):
            if isinstance(value.get(key), (int, float)) and not isinstance(value.get(key), bool):
                amount, unit = float(value[key]), name
                break
    else:
        text = str(value).strip()[:200]
        found = re.findall(r"\$\s*(\d+(?:\.\d+)?)|(\d+(?:\.\d+)?)\s*(credits?|usd)\b", text, re.I)
        # A rate ("0.10 USD per second") is no total, and two prices are no single one.
        if len(found) == 1 and not re.search(r"\bper\b|/|\beach\b|-\s*\$?\d", text, re.I):
            dollars, number, name = found[0]
            amount, unit = float(dollars or number), "credits" if name.lower().startswith("credit") else "USD"
        else:
            return dict(amount=None, unit=unit, text=text)
    if amount is None or not 0 <= amount < 1e6:
        return dict(amount=None, unit=unit, text="Price not known before the provider bills it")
    return dict(amount=round(amount, 4), unit=unit, text=amount_text(amount, unit))


def amount_text(amount, unit):
    return ("%.2f USD" % amount) if unit == "USD" and round(amount, 2) else "%g %s" % (round(amount, 4), unit)


def estimate(row, prompt, options):
    """The price of one request; never a paid call."""
    if not paid(row):
        return dict(amount=0., unit="USD", text="Free")
    return price(media_gen.cost_of(row, prompt, options))


def settled(answer):
    """The bill a provider reported with a job, or None."""
    if not isinstance(answer, dict):
        return None
    if answer.get("charged") is False:
        return dict(amount=0., unit="USD", text="Not charged")
    for value in (answer.get("cost_usd"), answer.get("cost")):
        found = price(value)
        if found["amount"] is not None:
            return found
    return None


def settings(row, model="", duration=0., aspect_ratio="", seed=0, reference=False):
    """(options to send, settings left out). Raises ValueError for one the provider says it lacks."""
    can = capabilities(row, model)
    label = str(row.get("label") or row["plugin_id"])
    if model and row.get("models") and model not in row["models"]:
        raise ValueError(label + " offers these models: " + ", ".join(map(str, row["models"])) + ".")
    if duration and can.get("durations") and float(duration) not in [float(d) for d in can["durations"]]:
        raise ValueError(label + " makes shots of " + ", ".join("%g" % float(d) for d in can["durations"]) + " seconds.")
    if duration and can.get("max_duration") and float(duration) > float(can["max_duration"]):
        raise ValueError(label + " makes shots of up to %g seconds." % float(can["max_duration"]))
    if aspect_ratio and can.get("aspects") and aspect_ratio not in can["aspects"]:
        raise ValueError(label + " offers these shapes: " + ", ".join(can["aspects"]) + ".")
    if reference and "modes" in can and "image" not in can["modes"]:
        raise ValueError(label + " cannot start from a picture.")
    options, left_out = {}, []
    if model:
        options["model"] = model
    if duration:
        options["duration"] = int(duration) if float(duration).is_integer() else float(duration)
    if aspect_ratio:
        options["aspect_ratio"] = aspect_ratio
    if seed:
        if can.get("seed") is True:
            options["seed"] = int(seed)
        else:
            left_out.append("seed")
    return options, left_out
