"""无需模型或网络即可核对梦境来源与本机推理边界。"""
import io
import json
import unittest
from unittest.mock import patch

from dream import dream_model as dm


class DreamTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((dm.ROOT / "experiment.json").read_text(encoding="utf8"))
        cls.dreams = json.loads((dm.ROOT / "dreams.json").read_text(encoding="utf8"))

    def test_archived_inputs(self):
        self.assertGreaterEqual(len(self.dreams), 4)
        self.assertIn(self.data["focus"], self.dreams[0]["ids"])
        self.assertEqual(len({d["text"] for d in self.dreams}), len(self.dreams))
        for dream in self.dreams:
            items = dm.sample(self.data, dream["seed"])
            self.assertEqual(dream["ids"], [n["id"] for n in items])
            self.assertEqual(dream["prompt"], dm.build_prompt(items, dream["seed"]))
            self.assertTrue(dm.qualifies(dream["text"], items))
            self.assertEqual(dream["model"], dm.MODEL)

    def test_random_draws(self):
        for seed in range(128):
            items = dm.sample(self.data, seed)
            self.assertEqual(len({n["obj"] for n in items}), 3)
            self.assertTrue(all(n["initial"] >= self.data["threshold"] for n in items))
            chosen = {n["id"] for n in items}
            self.assertTrue(any(a in chosen and b in chosen for a,b in self.data["edges"]))

    def test_no_eligible_memories(self):
        with self.assertRaises(ValueError):
            dm.sample({**self.data, "threshold":1.1}, 1)

    def test_no_invented_result(self):
        with patch.object(dm, "infer", return_value="我梦见夜空。") as mock:
            with self.assertRaises(ValueError):
                dm.make_dream(self.data, 181)
            self.assertEqual(mock.call_count, 8)
        with patch.object(dm, "infer", side_effect=RuntimeError("模型不可用")) as mock:
            with self.assertRaises(RuntimeError):
                dm.make_dream(self.data, 181)
            self.assertEqual(mock.call_count, 1)

    def test_round_trip_without_rewriting(self):
        old = json.dumps(self.data, ensure_ascii=False)
        for d in self.dreams:
            with patch.object(dm.urllib.request, "build_opener") as builder:
                payload = json.dumps({"response":json.dumps({"梦境":d["text"]}, ensure_ascii=False)})
                builder.return_value.open.return_value = io.BytesIO(payload.encode())
                self.assertEqual(dm.make_dream(self.data, d["seed"]), d)
                req = builder.return_value.open.call_args.args[0]
                self.assertEqual(req.full_url, "http://127.0.0.1:11434/api/generate")
                body = json.loads(req.data)
                for line in d["prompt"].splitlines():
                    self.assertIn(line, body["prompt"])
                self.assertNotIn(d["text"], body["prompt"])
                for n in dm.sample(self.data, d["seed"]):
                    self.assertIn(n["obj"], body["prompt"])
                    self.assertNotIn(n["text"], body["prompt"])
        self.assertEqual(old, json.dumps(self.data, ensure_ascii=False))


if __name__ == "__main__":
    unittest.main()
