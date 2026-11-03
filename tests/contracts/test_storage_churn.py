"""Render jobs must not flood the synced team data with one document per save."""
import threading

from backend import contracts, edit, media, render
from backend.contracts.acceptance import Fixture


def _running_job(f):
    f.clip()
    created = f.call("imk_render_create", project_id=f.pid, sequence_id=f.sid, kind="webm",
                     expected_revision=f.doc()["revision"])
    assert created["ok"], created
    job = created["item"]
    claimed = f.call("imk_render_claim", job_id=job["id"], executor="qa",
                     request_sha256=job["request"]["sha256"])
    assert claimed["ok"], claimed
    return claimed["item"]


def test_heartbeats_write_no_undo_docs_or_changesets():
    f = Fixture((contracts, edit, media, render))
    job = _running_job(f)
    rows_before = len(f.records)
    for pct in range(0, 100):
        r = f.call("imk_render_progress", job_id=job["id"], executor="qa",
                   attempt_token=job["attempt_token"], progress=pct, phase="rendering")
        assert r["ok"], r
    undo_keys = f.data.keys("jobundo.")
    # create + claim are undoable; they share the job's single snapshot doc.
    assert undo_keys == ["jobundo." + job["id"]], undo_keys
    assert not [r for r in f.records[rows_before:] if r["command"] == "imk_render_progress"]
    # Progress still moves, in 5% steps.
    assert f.call("imk_render_get", job_id=job["id"])["item"]["progress"] >= 95


def test_compaction_drops_orphan_snapshots():
    f = Fixture((contracts, edit, media, render))
    job = _running_job(f)
    for i in range(50):
        f.data.put("jobundo.%032x" % i, dict(job_id=job["id"]))
        f.data.put("artworkhistory.x.%d" % i, {})
    render.build(f.api, f.core)
    for t in threading.enumerate():
        if t.name == "imk-compact":
            t.join(5)
    assert f.data.keys("jobundo.") == ["jobundo." + job["id"]]
    assert f.data.keys("artworkhistory.") == []
