"""Verified managed artwork to local original transport; no original checks bypassed."""
from __future__ import annotations
import hashlib
import os
from pathlib import Path
import uuid
from ..artwork.assets import read_asset
from .export_variants import collect_variant_outputs


def build(api, core, link):
    def imk_artwork_materialize(project_id="", variant="", key="", expected_revision=None):
        """Copy one completed variant output into a rebuildable local file and link it."""
        try:
            scope = api.data.scope()
            token = (scope.get("kind"), (scope.get("spaceId") or scope.get("teamId")), scope.get("label"))
            if scope.get("kind") not in ("local", "personal") or scope.get("readOnly"):
                raise ValueError("Materialization requires writable Local scope.")
            if variant not in ("A", "B") or not isinstance(key, str):
                raise ValueError("Select one A/B artwork output.")
            if type(expected_revision) is not int or expected_revision < 0:
                raise ValueError("Supply the expected project revision.")
            pid = core.safe_id(project_id)
            with core._lock(pid):
                project = core.get_project(pid)
                if not project or project.get("revision") != expected_revision:
                    raise ValueError("Project revision changed; reload before materializing.")
                selected = collect_variant_outputs(project, api.data, core,
                    variants=(variant,), keys=(key,))
                if not selected["ready"] or selected["count"] != 1:
                    raise ValueError("Selected artwork output is missing or stale.")
                row = selected["items"][0]
                asset, raw = read_asset(api.data, core, row["asset_ref"])
                if asset.get("project_id") != pid:
                    raise ValueError("Artwork asset belongs to a different project.")
                if len(raw) != row["size"] or hashlib.sha256(raw).hexdigest() != row["sha256"]:
                    raise ValueError("Artwork bytes changed after selection.")
                directory = Path(api.local_dir("artwork-originals")).resolve(strict=True)
                # A new immutable filename avoids invalidating previously linked originals.
                suffix = ".png" if row["mime"] == "image/png" else ".jpg"
                path = directory / (uuid.uuid4().hex + suffix)
                if path.parent.resolve(strict=True) != directory:
                    raise ValueError("Materialization path escaped local storage.")
                with path.open("xb") as output:
                    output.write(raw)
                    output.flush()
                    os.fsync(output.fileno())
                if path.read_bytes() != raw:
                    raise ValueError("Materialized artwork verification failed.")
                current_scope = api.data.scope()
                if token != (current_scope.get("kind"), (current_scope.get("spaceId") or current_scope.get("teamId")), current_scope.get("label")):
                    raise ValueError("Data scope changed before linking.")
                if core.get_project(pid) != project:
                    raise ValueError("Project changed before linking.")
                result = link(project_id=pid, path=str(path))
                if not isinstance(result, dict) or result.get("ok") is not True:
                    return result if isinstance(result, dict) else dict(ok=False, code="link_failed")
                return dict(result, artwork=row, materialized=True,
                    bytes_verified=True, original_checks_preserved=True)
        except (ValueError, KeyError, TypeError):
            return dict(ok=False, code="artwork_unavailable",
                error="Verified artwork, current revision and writable Local scope are required.")
        except Exception:
            return dict(ok=False, code="materialization_failed",
                error="Artwork could not be materialized into local media storage.")
    return {"imk_artwork_materialize": imk_artwork_materialize}
