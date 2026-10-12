"""Internal panel request ownership; process-local serialization, scoped records."""
import threading
import time
import re

_LOCK = threading.RLock()
_ID = re.compile(r"^[A-Za-z0-9_-]{1,128}$")

def install(api, prefix, ttl_ms, request_fn):
    data = api.data
    base = "qa.request" if prefix == "qa" else "qa.golden.request"
    life = "qa.lifecycle." if prefix == "qa" else "qa.golden.lifecycle."
    owner = base + ".claim."
    def terminal(ident, status, code):
        outcome = dict(request_id=ident,status=status,code=code,terminal=True,finished_at=int(time.time()*1000))
        data.put(life+ident,outcome)
        api.changeset.record(command="imk_"+prefix+"_finish",kind="qa",ident=ident,
            facet="admission",before=None,inverse=[],slot="island-media-kit://"+prefix+"/admission/"+ident)
        return outcome
    def claim(request_id="", panel_instance=""):
        if not all(isinstance(v,str) and _ID.fullmatch(v) for v in (request_id,panel_instance)):
            return dict(ok=False,claimed=False,code="invalid_arguments")
        with _LOCK:
            if data.scope().get("readOnly"):
                return dict(ok=False,claimed=False,code="scope_read_only")
            request=data.get(base)
            if not isinstance(request,dict) or request.get("id") != request_id:
                return dict(ok=False,claimed=False,code="not_current")
            if data.get(life+request_id):
                return dict(ok=False,claimed=False,code="terminal")
            if request.get("cancelled") is True or request.get("cancel_requested") is True:
                terminal(request_id,"cancelled","cancelled")
                return dict(ok=False,claimed=False,code="cancelled")
            if int(time.time()*1000)-request.get("time",0) >= ttl_ms:
                terminal(request_id,"expired","admission_timeout")
                return dict(ok=False,claimed=False,code="expired")
            prior=data.get(owner+request_id)
            if prior:
                return dict(ok=True,claimed=False,code="already_claimed",owner=prior.get("panel_instance"))
            data.put(owner+request_id,dict(request_id=request_id,panel_instance=panel_instance,
                claimed_at=int(time.time()*1000)))
            return dict(ok=True,claimed=True,item=request)
    def finish(request_id="", panel_instance="", status="failed", code=""):
        if status not in ("completed","failed","unavailable"):
            return dict(ok=False,code="invalid_status")
        with _LOCK:
            if data.scope().get("readOnly"):
                return dict(ok=False,code="scope_read_only")
            prior=data.get(owner+request_id)
            if not isinstance(prior,dict) or prior.get("panel_instance") != panel_instance:
                return dict(ok=False,code="not_owner")
            existing=data.get(life+request_id)
            if existing:
                return dict(ok=True,item=existing)
            return dict(ok=True,item=terminal(request_id,status,str(code)[:128]))
    api.register_panel_rpc("imk_"+prefix+"_claim",claim)
    api.register_panel_rpc("imk_"+prefix+"_finish",finish)
    def dispatch(**kwargs):
        with _LOCK:
            return request_fn(**kwargs)
    return dispatch
