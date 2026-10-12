"""Scheduling regression tests; encoder completion is controlled deterministically."""
import copy, importlib, sys, threading, time, types, unittest
from pathlib import Path
from unittest.mock import patch
pkg=types.ModuleType("queue_checks"); pkg.__path__=[str(Path(__file__).resolve().parents[2] / "backend")]
sys.modules["queue_checks"]=pkg
bg=importlib.import_module("queue_checks.render.background")
class QueueTests(unittest.TestCase):
    def test_busy_jobs_finish_and_duplicates_do_not_claim_twice(self):
        jobs={i:dict(id=i,kind="webm",status="queued",request=dict(output=dict(container="webm"),
            sha256=i,media=[dict(id="m",source_kind="linked",ingest_status="ready",metadata_verified=True)]))
            for i in ("first","second")}
        gate=threading.Event(); done=threading.Event(); claims=[]
        class Data:
            def scope(self): return dict(kind="local")
            def get(self,key): return copy.deepcopy(jobs.get(key.removeprefix("job.")))
        class API:
            data=Data()
            def is_enabled(self): return True
        def get(i): return dict(ok=True,item=copy.deepcopy(jobs[i]))
        def claim(i,executor,sha):
            if jobs[i]["status"]!="queued": return dict(ok=False)
            claims.append(i); jobs[i].update(status="running",executor=executor,attempt_token=i)
            return get(i)
        real_thread=threading.Thread
        def thread(*args,**kwargs):
            target=kwargs["target"]
            if target.__name__=="run":
                job=kwargs["args"][0]
                def encode():
                    if job["id"]=="first": gate.wait(3)
                    jobs[job["id"]]["status"]="completed"
                    with bg._LOCK: bg._ACTIVE.discard(job["id"])
                    bg._SLOT.release()
                    if job["id"]=="second": done.set()
                kwargs.update(target=encode,args=())
            return real_thread(*args,**kwargs)
        actions=dict(imk_render_get=get,imk_render_claim=claim)
        with patch.object(bg,"compile_graph",return_value={}),patch.object(bg.threading,"Thread",side_effect=thread):
            start=bg.build(API(),None,actions)["imk_render_background_start"]
            self.assertEqual(start("first")["item"]["status"],"running")
            self.assertTrue(start("second")["queued"])
            self.assertTrue(start("second")["queued"])
            self.assertEqual(jobs["second"]["status"],"queued")
            self.assertEqual(claims,["first"])
            gate.set(); self.assertTrue(done.wait(3))
            self.assertEqual([jobs[i]["status"] for i in jobs],["completed","completed"])
            self.assertEqual(claims,["first","second"])
if __name__=="__main__": unittest.main(verbosity=2)
