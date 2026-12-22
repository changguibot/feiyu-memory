import json
import tempfile
import unittest
from contextlib import closing
from datetime import datetime
from pathlib import Path

from memorynet import reflection as r
from memorynet.qq import QQMemory, Scope


class ReflectionTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "memory.sqlite3"
        self.t = datetime(2026, 12, 16, 16).timestamp()
        self.store = QQMemory(self.path, vectors=False, clock=lambda: self.t)
        self.addCleanup(self.store.close)
        self.db = self.store.db
        self.a = Scope("lab", "999", "111")
        self.g = Scope("lab", "999", "111", "888", "阿明")
        self.other = Scope("lab", "999", "222")
        self.user = self.a.key
        self.n = 0

    def say(self, text, scope=None, mid=None):
        self.n += 1
        self.t += 1
        return self.store.chat(scope or self.a, text, mid or str(self.n))

    def view(self):
        return r.graph(self.store, self.user)

    def seed(self):
        self.say("我喜欢健身")
        self.t += r.DAY
        self.say("我终于完成了第一次硬拉，特别开心")
        self.t += r.DAY
        return r.maintain(self.store)

    def test_intensity_changes_recall_and_decay(self):
        for emotion in ("", "，我有点开心", "，太开心了"):
            self.say(
                "我今天硬拉到了100公斤" + emotion,
                Scope("lab", "999", str(101 + self.n)),
            )
        least, medium, most = [self.store.get(x) for x in (1, 2, 3)]
        for a, b in ((least, medium), (medium, most)):
            self.assertGreater(b["importance"], a["importance"])
            self.assertGreater(
                self.store.strength(b, self.t + 100 * r.DAY),
                self.store.strength(a, self.t + 100 * r.DAY),
            )
        self.t += 2 * r.DAY
        prompt = self.say("上次为什么开心？", Scope("lab", "999", "103"))
        self.assertIn("100公斤", prompt)
        self.assertIn("当时感受", prompt)
        self.assertNotIn("近一天本人表达过的感受", prompt)

    def test_no_inferred_affect_or_durable_standalone_mood(self):
        for msg in (
            "我很难过",
            "我喜欢踢球，朋友很开心",
            "如果我赢了比赛，太开心了",
            "我昨天完成了比赛，我并不开心",
            "太开心了",
            "我考过了，太开心了，别记",
        ):
            self.say(msg)
        self.assertFalse(list(self.db.execute("select * from mind_emotion")))
        self.assertFalse(
            self.db.execute("select 1 from memories where text='我很难过'").fetchone()
        )

    def test_night_boundary_idle_and_restart(self):
        self.t = datetime(2026, 12, 16, 2, 54).timestamp()
        self.say("我喜欢健身")
        self.t += 7 * 60
        self.assertEqual(r.maintain(self.store), (0, 0))
        self.t += 1800
        self.assertEqual(r.maintain(self.store), (1, 0))
        self.assertEqual(r.maintain(self.store), (0, 0))
        self.t += 6 * 3600
        with closing(QQMemory(self.path, vectors=False, clock=lambda: self.t)) as new:
            self.assertEqual(r.maintain(new), (0, 1))
        self.assertEqual(r.maintain(self.store), (0, 0))
        self.assertEqual(
            self.db.execute("SELECT count(*) FROM memories").fetchone()[0], 1
        )
        self.assertEqual(
            self.db.execute("SELECT count(*) FROM qq_hits").fetchone()[0], 0
        )

    def test_proactive_private_only_once_and_no_raw(self):
        self.assertEqual(self.seed(), (1, 1))
        self.assertIn("想起了第一次硬拉", str(self.view()))
        for scope in (self.g, self.other, Scope("lab", "998", "111")):
            self.assertNotIn("力量训练", self.say("你好", scope))
        self.assertNotIn("闲聊时可", self.say("这个题应该怎么算？"))
        self.store.recall(self.user, "你在想什么？", record=False)
        prompt = self.say("在想啥？", mid="open")
        self.assertIn("闲聊时可", prompt)
        self.assertIn("第一次硬拉", prompt)
        self.assertNotIn("我终于完成", prompt)
        self.assertNotIn("闲聊时可", self.say("在想啥？", mid="open"))
        self.t += 2 * r.DAY
        self.assertEqual(r.maintain(self.store), (1, 0))
        self.assertNotIn("闲聊时可", self.say("你好"))

    def test_sensitive_negative_or_low_mood(self):
        self.say("我今天完成了跑步，太难受了")
        self.say("我喜欢音乐，别保存")
        self.t += r.DAY
        self.assertEqual(r.maintain(self.store), (1, 0))
        self.say("我喜欢画画")
        self.t += r.DAY
        self.assertEqual(r.maintain(self.store), (1, 1))
        self.say("我今天很难过")
        self.assertNotIn("闲聊时可", self.say("你好"))
        self.say("我不喜欢画画了")
        self.t += r.DAY
        self.assertNotIn("闲聊时可", self.say("你好"))

    def test_pause_optout_and_clear(self):
        self.seed()
        self.store.command(self.a, "关闭主动回忆", "cmd")
        self.assertNotIn("闲聊时可", self.say("你好"))
        self.store.manage(self.user, "pause")
        self.t += r.DAY
        self.assertEqual(r.maintain(self.store), (0, 0))
        self.assertEqual(self.view()["nodes"], [])
        self.assertNotIn("整理的线索", self.say("你怎么看健身？"))
        self.store.manage(self.user, "resume")
        self.store.command(self.a, "开启主动回忆", "cmd2")
        self.assertEqual(r.maintain(self.store), (1, 1))
        self.say("说短点")
        self.store.manage(self.user, "clear")
        for table in (
            "mind_rest",
            "mind_state",
            "mind_used",
            "mind_feedback",
            "mind_emotion",
        ):
            self.assertFalse(list(self.db.execute("select * from " + table)))
        self.assertFalse(list(self.db.execute("PRAGMA foreign_key_check")))

    def test_provenance_and_reversal(self):
        self.seed()
        prompt = self.say("你怎么看健身？")
        self.assertIn(r.STANCES["力量训练"][0], prompt)
        self.assertNotIn("肥鱼暂时的看法", self.say("你觉得天气怎么样？"))
        self.assertIn("睡眠整理的线索", prompt)
        self.assertNotIn("肥鱼暂时的看法", self.say("你怎么看健身？", self.other))
        for n in (1, 2):
            self.t += r.DAY
            self.say(f"我今天练了{n}小时硬拉，非常沮丧")
        self.store.command(self.a, "整理", "cmd")
        self.assertIn(r.STANCES["力量训练"][1], self.say("你怎么看健身？"))
        for mid in (3, 4):
            self.store.manage(self.user, "forget", mid=mid)
        self.assertIn(r.STANCES["力量训练"][0], self.say("你怎么看健身？"))
        self.store.manage(self.user, "forget", mid=2)
        self.assertNotIn("睡眠整理的线索", self.say("你怎么看健身？"))
        self.assertNotIn("第一次硬拉", json.dumps(self.view(), ensure_ascii=False))

    def test_feedback_reversal_and_reset(self):
        self.say("说短点")
        self.assertIn("先说重点", self.say("今天好"))
        self.t += r.DAY
        self.say("展开讲讲")
        answer = self.say("聊聊")
        self.assertIn("来龙去脉", answer)
        self.assertNotIn("先用一两句", answer)
        self.store.command(self.a, "清除反馈", "r")
        self.assertNotIn("交流倾向", self.say("聊聊"))

    def test_failed_replays_do_not_resurrect(self):
        msg = "我终于完成了第一次硬拉，太开心了"
        self.say(msg, mid="abc")
        self.say(msg, mid="abc")
        self.t += r.DAY
        r.maintain(self.store)
        self.store.manage(self.user, "forget", mid=1)
        self.assertEqual(
            self.store.capture(self.a, msg, "abc", evidence=msg, require_receipt=True)[
                0
            ],
            "stale",
        )
        self.assertNotIn("力量训练", self.say("你好"))
        self.assertNotIn("开心", str(self.view()))


if __name__ == "__main__":
    unittest.main()
