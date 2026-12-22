"""Distribution checks use temporary files, a simulated user and loopback HTTP."""
from contextlib import closing
from http.client import HTTPConnection
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import patch

from build_plugin import build
from qq_console import Console, request, SAMPLES, sandbox


class DistributionTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_plugin_is_source_only(self):
        p = self.root / "memory"
        with patch("builtins.print"):
            build(p)
        self.assertTrue((p / "metadata.yaml").is_file())
        self.assertTrue((p / "memorynet/core.py").is_file())
        for f in p.rglob("*"):
            if f.is_file() and f.name not in {"metadata.yaml", "LICENSE"}:
                self.assertEqual(f.suffix, ".py")
                compile(f.read_bytes(), f.name, "exec")
        with self.assertRaises(FileExistsError):
            build(p)

    def test_demo_cannot_select_live_storage(self):
        with Console(None, self.root / "demo.sqlite3") as server:
            worker = threading.Thread(target=server.serve_forever, daemon=True)
            worker.start()
            try:
                with closing(HTTPConnection(*server.server_address, timeout=4)) as conn:
                    conn.request("POST", "/panel", json.dumps({"op": "state", "lab": False}),
                                 headers={"Origin": f"http://127.0.0.1:{server.server_port}",
                                          "Content-Type": "application/json",
                                          "X-Session": server.token})
                    self.assertEqual(conn.getresponse().status, 403)
                self.assertFalse(server.lab.exists())
            finally:
                server.shutdown()
                worker.join(3)

    def test_demo_learns_a_private_preference_without_leaking_to_peer(self):
        p = self.root / "sandbox.sqlite3"
        sandbox(p)
        own = request(p, {"op": "simulate", "owner": SAMPLES[0].key,
                          "text": "我最近开始学游泳了"}, True)
        peer = request(p, {"op": "state", "owner": SAMPLES[1].key}, True)
        self.assertTrue(any("游泳" in n["text"] for n in own["nodes"]))
        self.assertFalse(any("游泳" in n["text"] for n in peer["nodes"]))
