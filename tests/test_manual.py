"""手动写入与关联只在内存副本中测试。"""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from platform_data import AssociativeMemory, OllamaError, ScenarioStore, dream, mutate, query


class ManualRecords(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.template = sqlite3.connect(":memory:")
        cls.addClassCleanup(cls.template.close)
        path = ROOT / "artifacts" / "network.sqlite3"
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as source:
            source.backup(cls.template)
        # No local model calls. Also exercise a fully offline write.
        cls.enterClassContext(patch.object(AssociativeMemory, "index", side_effect=OllamaError("offline")))

    def setUp(self):
        self.store = ScenarioStore()
        self.addCleanup(self.store.close)
        self.db = self.store.db
        self.template.backup(self.db)

    def remember(self, text, **options):
        data = {"kind": "episode", "text": text, **options}
        result = mutate(self.store, data, "remember")
        self.assertFalse(result["indexed"])
        return result["id"]

    def relations(self, a, b):
        return [r[0] for r in self.db.execute(
            "SELECT relation FROM edges WHERE (a=? AND b=?) OR (a=? AND b=?)", (a, b, b, a)
        )]

    def sizes(self):
        return {table: self.db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                for table in ("sources", "memories", "provenance", "terms", "memory_context", "edges")}

    def test_manual_limits_and_time_travel(self):
        text = "小满和云朵、阿树、阿莲、冬青去山顶观测站。"
        future = self.remember(text, days=3200)
        today = self.remember(text, days=0, link=384)
        self.assertNotEqual(future, today)
        self.assertEqual(self.relations(future, today), [])
        self.assertEqual(self.relations(today, 384), ["manual"])
        degree = self.db.execute("SELECT count(*) FROM edges WHERE a=? OR b=?", (today, today)).fetchone()[0]
        self.assertGreater(degree, 1)
        self.assertLessEqual(degree, 5 * 4 + 1)
        with self.assertRaises(ValueError):
            self.remember("更早的一天", link=future)

    def test_explicit_link_has_priority_without_parallel_edges(self):
        first = self.remember("紫檀柜里放着一串铃铛。", tags=["铃铛"])
        second = self.remember("我摇响了铃铛。", tags=["铃铛"], link=first)
        third = self.remember("我又听见铃铛声。", tags=["铃铛"])
        self.assertEqual(self.relations(first, second), ["manual"])
        self.assertEqual(self.relations(first, third), ["shared_topic"])
        # Some source relationships were recorded in reverse ID order.
        self.store.link(third, 21, "related")
        before = self.sizes()
        for a, b in [(first, second), (first, third), (21, third)]:
            for i, j in [(a, b), (b, a)]:
                mutate(self.store, {"id": i, "target": j}, "link")
        self.assertEqual(self.sizes(), before)
        self.assertEqual(self.relations(21, third), ["related"])

    def test_retry_preserves_original_and_manual_provenance(self):
        original = self.store.get(384)
        args = dict(text=original["text"], kind=original["kind"], tags=json.loads(original["tags"]))
        before = self.sizes()
        manual = self.remember(**args)
        self.assertNotEqual(manual, 384)
        self.assertEqual(self.remember(**args), manual)
        self.assertEqual(self.remember(**args, link=21), manual)
        self.assertEqual(self.remember(**args, link=manual), manual)
        self.assertEqual(self.relations(manual, 21), ["manual"])
        self.assertEqual(self.relations(manual, manual), [])
        self.assertEqual(self.store.get(384), original)
        after = self.sizes()
        for table in ("memories", "sources", "provenance"):
            self.assertEqual(after[table], before[table] + 1)
        self.assertNotEqual(self.remember(**args, days=1), manual)

    def test_failed_link_does_not_leave_partial_writes(self):
        before = self.sizes()
        self.db.execute("""CREATE TEMP TRIGGER fail_link BEFORE INSERT ON edges WHEN NEW.relation='manual'
            BEGIN SELECT RAISE(ABORT, 'test rollback'); END""")
        with self.assertRaisesRegex(sqlite3.IntegrityError, "test rollback"):
            self.remember("今天又看见蓝色车票", link=384)
        self.assertEqual(self.sizes(), before)

    def test_manual_records_can_be_recalled_and_combined_offline(self):
        first = self.remember("新买了一盒水彩颜料。", tags=["水彩颜料"])
        second = self.remember("两只红鹳落在窗外。", tags=["红鹳"], link=first)
        third = self.remember("柜子边挂了一串铃铛。", tags=["铃铛"], link=second)
        hits = query(self.store, dict(dataset="manual", query="红鹳", engine="lexical"))
        self.assertEqual(hits["memories"][0]["id"], second)
        result = dream(self.store, dict(dataset="manual", id=first, mode="rule"))
        self.assertEqual({m["id"] for m in result["memories"]}, {first, second, third})
        self.assertTrue(result["linked"])

    def test_default_store_still_associates_entities(self):
        def add(text):
            source = self.store.add_source(text)
            return self.store.add_memory(text, source_ids=[source], entities=["紫檀柜"])
        a, b = add("打开紫檀柜"), add("收好紫檀柜的钥匙")
        self.assertEqual(self.relations(a, b), ["shared_entity"])


if __name__ == "__main__":
    unittest.main()
