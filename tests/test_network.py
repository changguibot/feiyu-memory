"""只读验收出厂网络。运行 python -B -m unittest discover -s tests -v。"""
from collections import defaultdict
import json
from pathlib import Path
import sqlite3
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from platform_data import LINE, ScenarioStore, moment, query, trial

NETWORK = ROOT / "artifacts" / "network.sqlite3"
EXPERIMENT = ROOT / "dream" / "experiment.json"
TICKET = 384


class ReadOnlyScenario(ScenarioStore):
    def __init__(self, db):
        # MemoryStore 的常规构造函数会建表并在需要时更新索引。
        self.db = db


class NetworkAcceptance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.db = sqlite3.connect(NETWORK.as_uri() + "?mode=ro", uri=True)
        cls.addClassCleanup(cls.db.close)
        cls.db.row_factory = sqlite3.Row
        cls.db.execute("PRAGMA query_only=ON")
        cls.db.execute("BEGIN")
        cls.rows = {r["id"]: r for r in cls.db.execute("SELECT * FROM memories WHERE owner='user'")}
        cls.groups = defaultdict(set)
        for mid, group in cls.db.execute("SELECT memory_id,value FROM memory_context WHERE key='dataset'"):
            cls.groups[group].add(mid)
        cls.fish = json.loads(EXPERIMENT.read_text(encoding="utf-8-sig"))

    def setUp(self):
        self.store = ReadOnlyScenario(self.db)

    def test_only_fictional_data(self):
        self.assertEqual(set(self.groups), {"fish", "extra"})
        self.assertEqual(len(self.rows), 12000)
        self.assertEqual(self.groups["fish"] | self.groups["extra"], set(self.rows))

    def test_fish_text_and_graph(self):
        self.assertEqual(len(self.fish["nodes"]), 384)
        self.assertEqual(self.groups["fish"], set(range(1, TICKET + 1)))
        original_ids = dict(self.db.execute("SELECT memory_id,value FROM memory_context WHERE key='original_id'"))
        for node in self.fish["nodes"]:
            i = node["id"]
            self.assertEqual(original_ids[i], str(node["id"]))
            self.assertEqual(self.rows[i]["text"], node["text"], f"肥鱼 #{node['id']}")
            self.assertEqual(self.rows[i]["kind"], node["kind"])
            self.assertAlmostEqual(self.store.strength(self.rows[i], moment(0)), node["initial"])
        expected = {(a, b) for a, b in self.fish["edges"]}
        self.assertEqual(len(expected), 1661)
        actual = {(min(a, b), max(a, b)) for a, b in self.db.execute("SELECT a,b FROM edges")}
        self.assertFalse(expected - actual, f"缺失的肥鱼关联 {sorted(expected - actual)[:5]}")

    def test_size_provenance_and_retrievability(self):
        self.assertGreaterEqual(len(self.rows), 12000)
        self.assertEqual(len(self.groups["extra"]), 11616)
        self.assertEqual(len({self.rows[i]["text"] for i in self.groups["extra"]}), 11616)
        self.assertIsNone(self.db.execute("PRAGMA foreign_key_check").fetchone())
        sourced = {i for i, in self.db.execute("""
            SELECT p.memory_id FROM provenance p JOIN sources s ON s.id=p.source_id
            WHERE s.owner='user' AND trim(s.text)<>''
        """)}
        indexed = {i for i, in self.db.execute("SELECT memory_id FROM terms WHERE owner='user' AND term<>''")}
        missing = set(self.rows) - (sourced & indexed)
        self.assertFalse(missing, f"缺少来源或关键词索引 {sorted(missing)[:5]}")
        now = moment(0)
        active = sum(r["status"] == "active" and r["occurred"] <= now
                     and self.store.strength(r, now) >= LINE for r in self.rows.values())
        self.assertGreater(active, 10000)
        for dataset, word in (("fish", "主人"), ("extra", "海螺")):
            hits = self.search(dataset, word, 0)
            self.assertTrue(hits, dataset)
            self.assertLessEqual(hits, self.groups[dataset])

    def test_connected_graph(self):
        graph = {i: set() for i in self.rows}
        for a, b in self.db.execute("SELECT a,b FROM edges"):
            self.assertNotEqual(a, b)
            graph[a].add(b)
            graph[b].add(a)
        self.assertEqual([i for i in graph if not graph[i]], [])
        visited = {1}
        stack = [1]
        while stack:
            neighbors = graph[stack.pop()] - visited
            visited.update(neighbors)
            stack.extend(neighbors)
        self.assertEqual(len(visited), len(graph), f"未连通节点 {sorted(graph.keys() - visited)[:5]}")

    def search(self, dataset, word, day, confirm=False):
        result = query(self.store, dict(dataset=dataset, query=word, engine="lexical", days=day, confirm=confirm))
        return {m["id"] for m in result["memories"]}

    def test_original_fish_decay(self):
        self.assertEqual(LINE, self.fish["threshold"])
        for checkpoint in self.fish["checkpoints"]:
            day = checkpoint["day"]
            count = sum(self.store.strength(self.rows[i], moment(day)) >= LINE for i in self.groups["fish"])
            self.assertEqual(count, checkpoint["active"], f"第 {day} 天")

    def test_ten_year_confirmation_is_temporary_and_scoped(self):
        def strengths(day, confirm):
            now, _ = trial(self.store, dict(days=day, confirm=confirm))
            return {i: self.store.strength(row, now) for i, row in self.rows.items()}

        self.assertEqual(strengths(1824, True), strengths(1824, False))
        recheck = self.fish["recheck"]
        self.assertEqual(recheck["day"], 1825)
        self.assertAlmostEqual(strengths(1825, True)[TICKET], recheck["initial"])
        baseline = strengths(3650, False)
        confirmed = strengths(3650, True)
        self.assertEqual({i for i in baseline if baseline[i] != confirmed[i]}, {TICKET})
        self.assertLess(baseline[TICKET], LINE)
        self.assertAlmostEqual(confirmed[TICKET], recheck["final"])
        self.assertIn(TICKET, self.search("fish", "主人", 3650, confirm=True))
        self.assertNotIn(TICKET, self.search("fish", "主人", 3650))
        self.assertEqual(strengths(3650, False), baseline)
        self.assertEqual(self.db.total_changes, 0)


if __name__ == "__main__":
    unittest.main()
