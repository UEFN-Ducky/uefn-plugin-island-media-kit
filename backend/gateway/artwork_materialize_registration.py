"""Literal adapters for verified artwork materialization."""
import json
CONTRIBUTIONS = json.loads("{\"nodes\":[{\"id\":\"island-media-kit.imk_artwork_materialize\",\"label\":\"Materialize verified artwork\",\"group\":\"Island Media Kit\",\"inputs\":[{\"id\":\"arguments\",\"label\":\"Arguments\",\"type\":\"json\"}],\"outputs\":[{\"id\":\"result\",\"label\":\"Result\",\"type\":\"json\"},{\"id\":\"text\",\"label\":\"Summary\",\"type\":\"text\"},{\"id\":\"files\",\"label\":\"Files\",\"type\":\"any\"}],\"config_fields\":[]}],\"templates\":[{\"id\":\"island-media-kit-imk_artwork_materialize\",\"label\":\"Materialize verified artwork\",\"category\":\"Island Media Kit\",\"graph\":{\"nodes\":[{\"id\":\"start\",\"type\":\"start.chat\",\"x\":0,\"y\":0,\"config\":{}},{\"id\":\"agent\",\"type\":\"pipeline.agent\",\"x\":240,\"y\":0,\"config\":{\"prompt\":\"Explain the action; explicit Arguments control it.\"}},{\"id\":\"arguments\",\"type\":\"input.json\",\"x\":240,\"y\":180,\"config\":{\"value\":\"{}\"}},{\"id\":\"action\",\"type\":\"island-media-kit.imk_artwork_materialize\",\"x\":480,\"y\":0,\"config\":{}},{\"id\":\"finish\",\"type\":\"pipeline.finish\",\"x\":720,\"y\":0,\"config\":{\"message\":\"{{text}}\"}}],\"edges\":[{\"source\":\"start\",\"target\":\"agent\",\"kind\":\"main\"},{\"source\":\"agent\",\"target\":\"action\",\"kind\":\"main\"},{\"source\":\"action\",\"target\":\"finish\",\"kind\":\"main\"},{\"source\":\"arguments\",\"target\":\"action\",\"kind\":\"data\",\"source_pin\":\"value\",\"target_pin\":\"arguments\"}]}}]}")

def install(api, actions, handler):
    @api.tool(name="imk_artwork_materialize", listener=False)
    def imk_artwork_materialize(project_id="", variant="", key="", expected_revision=None):
        """Materialize one verified managed artwork output and link it for export."""
        return actions["imk_artwork_materialize"](project_id=project_id, variant=variant,
            key=key, expected_revision=expected_revision)
    api.register_panel_rpc("imk_artwork_materialize", imk_artwork_materialize)
    @api.register_pipeline_node("island-media-kit.imk_artwork_materialize")
    def node_imk_artwork_materialize(ctx):
        return handler(actions["imk_artwork_materialize"])(ctx)
    return {"imk_artwork_materialize": imk_artwork_materialize}
