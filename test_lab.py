import json
import pathlib
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib.request import urlopen
from urllib.error import HTTPError
from unittest.mock import patch
import drill
from service import make_handler

def fake_pod(name, ready, uid=None, cid=None, count=0):
    return {"metadata": {"name": name, "uid": uid or name},
            "status": {"conditions": [{"type":"Ready","status":"True" if ready else "False"}],
                       "containerStatuses": [{"name":"app","containerID":cid or name,
                                              "restartCount":count}]}}

def capture(*pods): return drill.pod_states({"items":list(pods)})

class HostTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.marker = pathlib.Path(self.temp.name) / "ready"
        self.marker.touch()
        self.server = ThreadingHTTPServer(("127.0.0.1",0), make_handler(self.marker))
        self.thread = threading.Thread(target=self.server.serve_forever,daemon=True)
        self.thread.start()
    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.temp.cleanup()
    def get(self,p):
        try:
            with urlopen(f"http://127.0.0.1:{self.server.server_port}"+p,timeout=3) as r:
                return r.status, json.load(r)
        except HTTPError as e:
            return e.code, json.load(e)
    def test_distinct_pipelines(self):
        self.assertEqual(self.get("/healthz"),(200,{"alive":True}))
        self.assertEqual(self.get("/readyz"),(200,{"ready":True}))
        self.marker.unlink()
        self.assertEqual(self.get("/healthz"),(200,{"alive":True}))
        self.assertEqual(self.get("/readyz"),(503,{"ready":False}))
        self.assertEqual(self.get("/"),(503,{"serving":False}))
        self.marker.touch()
        self.assertEqual(self.get("/readyz"),(200,{"ready":True}))
    def test_unknown_path(self):
        self.assertEqual(self.get("/not-an-endpoint"),(404,{"error":"not found"}))
    def test_parallel_pods_are_independent(self):
        other = pathlib.Path(self.temp.name)/"other"
        other.touch()
        self.marker.unlink()
        server=ThreadingHTTPServer(("127.0.0.1",0),make_handler(other))
        th=threading.Thread(target=server.serve_forever,daemon=True)
        th.start()
        try:
            self.assertEqual(self.get("/readyz")[0],503)
            with urlopen(f"http://127.0.0.1:{server.server_port}/readyz") as r:
                self.assertEqual(r.status,200)
        finally:
            server.shutdown();server.server_close();th.join()

class SnapshotTests(unittest.TestCase):
    def test_baseline(self):
        states=capture(fake_pod("a",True),fake_pod("b",True))
        self.assertTrue(drill.matches(states,{"a","b"},{"a","b"}))
    def test_drop_and_recovery(self):
        base=capture(fake_pod("a",True),fake_pod("b",True))
        original=drill.identity(base)
        dropped=capture(fake_pod("a",False),fake_pod("b",True))
        self.assertTrue(drill.matches(dropped,{"b"},{"b"},original))
        self.assertTrue(drill.matches(base,{"a","b"},{"a","b"},original))
    def test_stale_slice(self):
        states=capture(fake_pod("a",False),fake_pod("b",True))
        self.assertFalse(drill.matches(states,{"a","b"},{"b"}))
    def test_identity_change(self):
        original=drill.identity(capture(fake_pod("a",True),fake_pod("b",True)))
        states=capture(fake_pod("a",True,uid="recreated"),fake_pod("b",True))
        with self.assertRaises(RuntimeError):
            drill.matches(states,{"a","b"},{"a","b"},original)
    def test_restart_detected(self):
        states=capture(fake_pod("a",True,count=1),fake_pod("b",True))
        self.assertFalse(drill.matches(states,{"a","b"},{"a","b"}))
    def test_extra_pod_rejected(self):
        states=capture(fake_pod("a",True),fake_pod("b",True),fake_pod("c",True))
        self.assertFalse(drill.matches(states,set(states),set(states)))
    def test_endpoint_conditions(self):
        def ep(name,ready,term=False,ns="readiness-lab"):
            return {"targetRef":{"kind":"Pod","name":name,"namespace":ns},
                    "conditions":{"ready":ready,"terminating":term}}
        doc={"items":[{"endpoints":[ep("a",True),ep("b",False),ep("c",True,True),
                                  ep("d",True,False,"another")]}]}
        self.assertEqual(drill.endpoint_names(doc),{"a"})
    def test_initial_empty_slice(self):
        self.assertEqual(drill.endpoint_names({"items":[{"endpoints":None}]}),set())
    def test_unlabeled_namespace_refused(self):
        with patch("drill.kubectl", return_value='{"metadata":{"labels":{}}}') as mock:
            with self.assertRaises(RuntimeError):
                drill.verify()
            mock.assert_called_once()

if __name__ == "__main__": unittest.main()
