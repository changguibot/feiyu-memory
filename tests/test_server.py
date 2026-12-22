"""在随机本机端口测试网页服务。模型使用替身，不启动浏览器。"""
import http.client
import json
import threading
import unittest
from unittest.mock import Mock

from dream import serve


class LabServerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.page = "肥鱼的梦".encode()
        cls.data = {"nodes": [1, 2, 3]}
        cls.generate = Mock()
        cls.server = serve.LabServer(cls.page, cls.data, cls.generate)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(2)

    def setUp(self):
        self.generate.reset_mock(side_effect=True)
        self.generate.return_value = {"ids": [1, 2, 3], "text": "列车掠过鲸落海域。",
                                      "model": "mock", "seed": 1, "prompt": "模拟"}

    def query(self, path="/api/dream", method="POST", body=b"{}", **headers):
        client = http.client.HTTPConnection(*self.server.server_address, timeout=3)
        try:
            if method == "POST":
                headers.setdefault("Origin", self.server.origin)
                headers.setdefault("Content-Type", "application/json; charset=utf-8")
            client.request(method, path, body=body, headers=headers)
            res = client.getresponse()
            self.assertIsNone(res.getheader("Access-Control-Allow-Origin"))
            raw = res.read()
            return res.status, raw if res.getheader("Content-Type").startswith("text/html") else json.loads(raw)
        finally:
            client.close()

    def test_page_only(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")
        self.assertEqual(self.query("/", "GET", None), (200, self.page))
        for path in ("/api/dream", "/experiment.json", "/../serve.py", "/dream_model.py"):
            self.assertEqual(self.query(path, "GET", None)[0], 404)
        self.assertEqual(self.query("/", "POST")[0], 404)
        self.generate.assert_not_called()

    def test_dream(self):
        status, result = self.query()
        self.assertEqual(status, 200)
        self.assertEqual(result, self.generate.return_value)
        self.generate.assert_called_once()
        data, seed = self.generate.call_args.args
        self.assertIs(data, self.data)
        self.assertIsInstance(seed, int)
        self.assertTrue(0 < seed < 2**31)

    def test_same_origin_only(self):
        for origin in ("https://example.test", "null", "", "http://localhost:8765"):
            self.assertEqual(self.query(Origin=origin)[0], 403)
        self.assertEqual(self.query(Host="localhost")[0], 403)
        self.assertEqual(self.query("/", "GET", None, Host="example.test")[0], 403)
        self.generate.assert_not_called()

    def test_payload_checks(self):
        self.assertEqual(self.query(**{"Content-Type": "text/plain"})[0], 415)
        for payload in (b"", b"[]", b'{"prompt":"test"}', b"-1", b"{} "*25, b"\xfe\xfe"):
            self.assertEqual(self.query(body=payload)[0], 400)
        self.generate.assert_not_called()

    def test_busy_and_errors(self):
        with self.server.model_lock:
            self.assertEqual(self.query()[0], 503)
            self.generate.assert_not_called()
        self.generate.side_effect = [RuntimeError("private"), ValueError("private")]
        for _ in range(2):
            status, result = self.query()
            self.assertEqual(status, 503)
            self.assertNotIn("private", result["error"])
        self.generate.side_effect = None
        self.assertEqual(self.query()[0], 200)


if __name__ == "__main__":
    unittest.main()
