"""imk_storage_cleanup frees the bytes nothing uses and never a file a project still needs."""
from backend import contracts, edit, media
from backend.contracts.acceptance import Fixture


class Files(dict):
    """The fixture's file dict, also callable as the host's ``data.files(prefix)``."""
    def __call__(self, prefix=""):
        return [dict(path=p, size=len(raw)) for p, raw in self.items() if p.startswith(prefix)]


def _fixture():
    f = Fixture((contracts, edit, media))
    f.data.files = Files(f.data.files)
    f.clip()
    return f


def test_cleanup_deletes_only_what_nothing_uses():
    f = _fixture()
    used = {p for p in f.data.files}
    # A removed project's asset, a thumbnail no row points at, and art a project names under its own field.
    f.data.put("asset.dead", dict(id="dead", status="ready", chunks=[dict(path="media/dead/0-a.bin", size=5)]))
    f.data.put_file("media/dead/0-a.bin", b"12345")
    f.data.put_file("media/ghost/0-b.bin", b"123")
    f.data.put_file("original/dead/0-c.bin", b"1")
    f.data.put("asset.art", dict(id="art", status="ready"))
    f.data.put_file("media/art/0-d.bin", b"art")
    project = f.data.get("project." + f.pid)
    f.data.put("project." + f.pid, dict(project, artwork=dict(landArt="art")))
    f.data.put("asset.busy", dict(id="busy", status="processing"))
    f.data.put_file("media/busy/0-e.bin", b"busy")

    counted = f.call("imk_storage_cleanup")
    assert counted["ok"] and not counted["confirm"], counted
    assert (counted["assets"], counted["files"], counted["bytes"]) == (1, 3, 9), counted
    assert "media/dead/0-a.bin" in f.data.files, "a count deletes nothing"
    assert counted["stored_by_folder"]["original"] == 1 and counted["kept_by_project"], counted

    done = f.call("imk_storage_cleanup", confirm=True)
    assert done["ok"], done
    assert f.data.get("asset.dead") is None
    assert set(f.data.files) == used | {"media/art/0-d.bin", "media/busy/0-e.bin"}
    # The clip still plays from its stored file.
    assert f.call("imk_asset_list")["count"] >= 1


def test_cleanup_frees_a_deleted_projects_media_and_records():
    f = _fixture()
    # A deleted project's video: its import job, proxy, link and a render job still name it.
    f.data.put("asset.old", dict(id="old", status="ready"))
    f.data.put_file("media/old/0-a.bin", b"1234")
    f.data.put("ingest.j9", dict(id="j9", project_id="gone", asset_id="old", status="running"))
    f.data.put("proxy.m9", dict(asset_ref="old", media_id="m9"))
    f.data.put("link.old", dict(path="x"))
    f.data.put("job.r9", dict(id="r9", project_id="gone", status="completed", media=["old"]))
    f.data.put("jobundo.u9", dict(job_id="r9", snapshot=dict(project_id="gone", output="render9")))
    # Its render output, and an import that never finished.
    f.data.put("asset.render9", dict(id="render9", status="ready", project_id="gone"))
    f.data.put_file("assets/render9/0.bin", b"12")
    f.data.put("asset.stuck", dict(id="stuck", status="uploading", project_id="gone"))
    # The deleted project's own media row, left behind by the project delete.
    f.data.put("media.gone.m9", dict(id="m9", asset_ref="old"))
    # A live clip's import job is bookkeeping too, but the project itself keeps the clip.
    live = next(iter(f.data.items("asset.").values()))["id"]
    f.data.put("ingest.j1", dict(id="j1", project_id=f.pid, asset_id=live, status="completed"))

    done = f.call("imk_storage_cleanup", confirm=True)
    assert done["ok"] and (done["assets"], done["files"], done["bytes"]) == (3, 2, 6), done
    assert "assets/render9/0.bin" not in f.data.files
    for k in ("asset.old", "ingest.j9", "proxy.m9", "link.old", "media.gone.m9"):
        assert f.data.get(k) is None, k
    assert f.data.get("ingest.j1") and f.data.get("asset." + live)


def test_cleanup_waits_for_a_running_import():
    f = _fixture()
    f.data.put("ingest.j1", dict(id="j1", status="running"))
    got = f.call("imk_storage_cleanup", confirm=True)
    assert got["ok"] is False and "imported" in got["error"], got
