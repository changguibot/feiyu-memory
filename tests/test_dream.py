import json
import math
import unittest
from pathlib import Path

from dream import experiment as ex
from memorynet import MemoryStore
from memorynet.core import tokenize


class DreamDataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.store = MemoryStore()
        cls.addClassCleanup(cls.store.close)
        cls.notes = ex.seed(cls.store)
        cls.data = ex.export(cls.store, cls.notes)
        cls.by_id = {n["id"]: n for n in cls.data["nodes"]}

    def test_export_is_reproducible(self):
        document = Path(ex.__file__).with_name("experiment.json")
        self.assertEqual(json.loads(document.read_text(encoding="utf-8")), self.data)
        self.assertEqual(len(self.by_id), 384)
        self.assertEqual(len({n["text"] for n in self.by_id.values()}), 384)
        self.assertEqual({n["age"] for n in self.by_id.values()}, set(range(365)))
        self.assertEqual(self.by_id[self.data["focus"]]["obj"], "蓝色车票")

    def test_traceable_fragments(self):
        rows = self.store.db.execute("""SELECT p.memory_id, s.text, s.owner, s.occurred
                                       FROM provenance p JOIN sources s ON s.id=p.source_id""").fetchall()
        self.assertEqual(len(rows), len(self.by_id))
        for mid, text, owner, when in rows:
            n = self.by_id[mid]
            self.assertEqual(owner, ex.OWNER)
            self.assertEqual(n["text"], text)
            self.assertEqual(when, ex.instant(-n["age"]))
            for part in ("obj", "verb", "place"):
                self.assertIn(n[part], text)
            record = self.store.get(mid)
            entities = json.loads(record["entities"])
            self.assertEqual(n["terms"], sorted(tokenize(" ".join([text] + entities))))

    def test_graph_contains_only_real_links(self):
        edges = self.data["edges"]
        entities = {i: set(json.loads(self.store.get(i)["entities"])) for i in self.by_id}
        expected = [[a, b] for a in entities for b in entities if a < b and entities[a] & entities[b]]
        self.assertEqual(expected, edges)
        reached = {self.data["focus"]}
        while True:
            extra = {i for e in edges if reached.intersection(e) for i in e} - reached
            if not extra:
                break
            reached.update(extra)
        self.assertEqual(reached, set(self.by_id))

    def test_strength_matches_frontend_at_boundaries(self):
        # 逐个检查每条记忆的首次休眠日及相邻两天，避免边界被显示精度影响。
        for mid, n in self.by_id.items():
            record = self.store.get(mid)
            self.assertEqual(record["confirmations"], 0)
            self.assertFalse(record["pinned"])
            sleep = math.floor(math.log2(n["initial"] / ex.THRESHOLD) * n["half"]) + 1
            days = set(ex.DAYS) | {max(0, sleep + i) for i in (-1, 0, 1)}
            for day in days:
                measured = self.store.strength(record, ex.instant(day))
                calculated = n["initial"] * 2 ** (-day / n["half"])
                self.assertAlmostEqual(measured, calculated, places=14)
                self.assertEqual(measured >= ex.THRESHOLD, calculated >= ex.THRESHOLD)

    def test_all_checkpoint_queries(self):
        self.assertEqual([c["day"] for c in self.data["checkpoints"]], list(ex.DAYS))
        for point in self.data["checkpoints"]:
            day = point["day"]
            awake = {i for i, n in self.by_id.items()
                     if n["initial"] * 2 ** (-day / n["half"]) >= self.data["threshold"]}
            self.assertEqual(len(awake), point["active"])
            for q in ex.QUERIES:
                results = self.store.retrieve(q, owner=ex.OWNER, now=ex.instant(day))
                mids = [n["id"] for n in results["memories"]]
                self.assertEqual(mids, point["queries"][q])
                self.assertTrue(set(mids).issubset(awake))
        self.assertEqual([c["active"] for c in self.data["checkpoints"]], [340, 329, 221, 65, 26, 8, 0])

    def test_below_threshold_does_not_delete(self):
        args = dict(owner=ex.OWNER, now=ex.instant(3650))
        self.assertFalse(self.store.retrieve("主人", **args)["memories"])
        old = self.store.retrieve("主人", **args, min_strength=0)["memories"]
        self.assertIn(self.data["focus"], [n["id"] for n in old])
        count = self.store.db.execute("SELECT count(*) FROM sources").fetchone()[0]
        self.assertEqual(count, len(self.by_id))

    def test_one_confirmation_does_not_leak_into_baseline(self):
        focus = self.data["focus"]
        before = self.store.get(focus)
        control = self.data["recheck"]
        other = MemoryStore()
        self.addCleanup(other.close)
        self.store.db.backup(other.db)
        t = ex.instant(control["day"])
        new_id = other.add_source(control["text"], at=t, owner=ex.OWNER)
        self.assertTrue(other.confirm(focus, new_id, at=t))
        self.assertFalse(other.confirm(focus, new_id, at=t))
        self.assertEqual(other.get(focus)["confirmations"], 1)
        for day in range(control["day"], ex.DAYS[-1] + 1, 73):
            actual = other.strength(other.get(focus), ex.instant(day))
            predicted = control["initial"] * 2 ** (-(day-control["day"]) / control["half"])
            self.assertAlmostEqual(actual, predicted, places=14)
        hits = other.retrieve("主人", owner=ex.OWNER, now=ex.instant(3650))["memories"]
        self.assertEqual([n["id"] for n in hits], [focus])
        self.assertAlmostEqual(control["final"], hits[0]["strength"], places=6)
        self.assertEqual(self.store.get(focus), before)
        self.assertEqual(before["confirmations"], 0)


if __name__ == "__main__":
    unittest.main()
