"""Registered Ducky gateway adapters; no invented routes or exposed credentials."""
from __future__ import annotations
import base64
import copy
import inspect
from ..artwork.assets import persist_image
from .. import media
from . import media_gen

def gateway_failure(result, model=""):
    """The image provider's own reason, and what to do about it."""
    reason = str((result or {}).get("error") or "").strip()[:200] if isinstance(result, dict) else ""
    code = next((c for c in ("401", "403", "400", "429", "500", "503") if c in reason), "")
    hint = {"401": " The saved key was refused: check it in Settings → LLMs.",
            "403": " This account may not use " + (model or "this model") + " yet (OpenAI asks for a verified organization for gpt-image models). Try dall-e-3, or verify the organization on platform.openai.com.",
            "400": " The prompt or a setting was refused; try a simpler picture description.",
            "429": " The account is out of credit or hit its rate limit.",
            "500": " The image service failed; try again later.", "503": " The image service is busy; try again later."}.get(code, "")
    return "The image model did not make a picture" + (": " + reason if reason else ".") + hint


def image_rows():
    from backend.automations.media import gateway_image_nodes, _gateway, node_fn
    return [(row,node_fn(node)) for node,pid in gateway_image_nodes() for row in [_gateway(pid,node)]]

def catalog():
    from backend.agent.providers import gateway_providers
    from backend.uefn_plugins.host import get_llm_provider_registration
    from backend.uefn_plugins.host import resolve_gateway_credential
    images=[]
    for row,handler in image_rows():
        # Credential presence only; never return or persist credentials.
        try: ready=bool(resolve_gateway_credential(row["key"]))
        except Exception: ready=False
        images.append(dict(id=row["id"],provider=row["plugin_id"],node=row["node"],
            label=row["label"],model=row["model"],registered=callable(handler),
            credential_available=ready,available=callable(handler) and ready,
            config_fields=copy.deepcopy(row["config_fields"]),paid=True))
    chat=[]
    for pid in gateway_providers():
        reg=get_llm_provider_registration(pid)
        try: ready=bool(resolve_gateway_credential(pid)) or bool(reg.get("key_optional"))
        except Exception: ready=False
        chat.append(dict(id=pid,registered=bool(reg),credential_available=ready,
            vision="unknown",image_edit="unknown",available=ready))
    return dict(ok=True,catalog_state="registered_host_runtime",image_gateways=images,chat_gateways=chat,**media_gen.listing(),
        image_edit=dict(available=False,code="registered_edit_adapter_unavailable"),
        background_removal=dict(available=False,code="registered_edit_adapter_unavailable"),
        note="Read-only registry and saved credential-presence observation; no model/provider calls.")

def build(api,core):
    def imk_gateway_capabilities():
        """Inspect actual installed image handlers and chat factories without network or spend."""
        try:return catalog()
        except ImportError:return dict(ok=False,code="host_gateway_facade_unavailable",error="This build does not expose the registered gateway facade.")
        except Exception:return dict(ok=False,code="gateway_catalog_unavailable",error="Registered gateway catalog could not be read.")

    media_actions = {}

    async def imk_gateway_generate(prompt="", model="", size="", quality="", gateway_id="", confirm_spend=False, project_id="",
                                   kind="image", confirm=False, duration=0, aspect_ratio="", image=""):
        """Make media with a connected provider. kind='image' (default) persists a picture asset; kind='video' or
        'music' runs a provider's registered maker and adds the file to the project's media library. A paid call
        without confirm=true makes nothing and answers {needs_confirm, cost}: show it, ask, then call again."""
        if kind in media_gen.KINDS:
            if not isinstance(prompt,str) or not 1<=len(prompt.strip())<=16000:
                return dict(ok=False,code="invalid_prompt",error="Provide 1 through 16000 prompt characters.")
            if not core.get_project(project_id):
                return dict(ok=False,code="project_not_found",error="Choose an existing project before generating media.")
            if api.data.scope().get("readOnly"):
                return dict(ok=False,code="read_only",error="Plugin data scope is read-only.")
            yes=any(v is True or str(v).strip().lower()=="true" for v in (confirm,confirm_spend))
            if not media_actions:
                media_actions.update(media.build(api,core))
            try:
                return await media_gen.generate(kind,prompt.strip(),str(gateway_id or ""),yes,
                    dict(model=model,duration=duration,aspect_ratio=aspect_ratio,image=image),project_id,core,media_actions)
            except ImportError:
                return dict(ok=False,code="host_gateway_facade_unavailable",error="This Ducky version has no "+kind+" providers yet.")
        if kind!="image":
            return dict(ok=False,code="unsupported_kind",error="kind must be image, video or music.")
        if confirm_spend is not True and str(confirm_spend).strip().lower() != "true":
            return dict(ok=False,code="spend_confirmation_required",error="Explicit spend confirmation required; no provider call made.")
        if not isinstance(prompt,str) or not 1<=len(prompt.strip())<=16000:
            return dict(ok=False,code="invalid_prompt",error="Provide 1 through 16000 prompt characters.")
        if not core.get_project(project_id):
            return dict(ok=False,code="project_not_found",error="Choose an existing project before generating an asset.")
        if api.data.scope().get("readOnly"):
            return dict(ok=False,code="read_only",error="Plugin data scope is read-only.")
        try:
            from backend.uefn_plugins.host import resolve_gateway_credential
            from frontend.ui_web.generated_images import resolve_generated_image_path, attachment_from_path
            rows=image_rows()
            chosen=next(((r,h) for r,h in rows if gateway_id in (r["id"],r["plugin_id"],r["node"])),None)
            if not chosen:
                return dict(ok=False,code="gateway_unavailable",error="Select an actual registered image gateway.")
            row,handler=chosen
            if not callable(handler) or not resolve_gateway_credential(row["key"]):
                return dict(ok=False,code="gateway_not_ready",error="Selected gateway handler or saved credential unavailable.")
            allowed={f["id"] for f in row["config_fields"]}
            config=dict(prompt=prompt.strip(),model=model or row["model"])
            for k,v in (("size",size),("quality",quality)):
                if v and k not in allowed:
                    return dict(ok=False,code="unsupported_gateway_setting",error="Selected gateway does not declare "+k+".")
                if v:config[k]=v
            result=handler(dict(config=config,payload={}))
            if inspect.isawaitable(result):result=await result
            if not isinstance(result,dict) or result.get("ok") is not True:
                return dict(ok=False,code="gateway_generation_failed",error=gateway_failure(result,config.get("model")))
            paths=[result.get("path")]+[f.get("path") for f in result.get("files",[]) if isinstance(f,dict)]
            refs=[]
            for path in dict.fromkeys(p for p in paths if isinstance(p,str) and p):
                name=path.replace("\\","/").rsplit("/",1)[-1]
                safe=resolve_generated_image_path(name)
                # Accept only this host's trusted generated-images transport.
                if str(safe).replace("\\","/").lower()!=path.replace("\\","/").lower():
                    continue
                attachment=attachment_from_path(safe)
                if attachment:
                    raw=base64.b64decode(attachment["data_base64"],validate=True)
                    refs.append(persist_image(api,core,project_id,name,raw))
            if not refs:
                return dict(ok=False,code="gateway_output_transport_unavailable",error="Provider returned no readable trusted PNG/JPEG artifact.")
            core.emit("imk_gateway_result",dict(project_id=project_id,gateway_id=row["id"],assets=refs))
            return dict(ok=True,state="assets_persisted",gateway_id=row["id"],model=config["model"],items=refs,count=len(refs))
        except Exception:
            return dict(ok=False,code="gateway_generation_failed",error="Gateway execution or trusted artifact import failed; no ready asset claimed.")

    def imk_gateway_operation(operation=""):
        """Report absent registered edit/vision adapters honestly; local blur is not AI inpainting."""
        if operation not in ("image_edit","image_analysis","background_removal"):
            return dict(ok=False,code="unknown_operation",error="Unsupported operation.")
        return dict(ok=False,code="registered_adapter_unavailable",operation=operation,
            error="No verified registered adapter for this operation; no provider request made.")
    return dict(imk_gateway_capabilities=imk_gateway_capabilities,imk_gateway_generate=imk_gateway_generate,
        imk_gateway_operation=imk_gateway_operation)
