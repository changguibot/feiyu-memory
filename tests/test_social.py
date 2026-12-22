import json
import tempfile
import unittest
from pathlib import Path

from memorynet.qq import QQMemory, Scope
from memorynet.social import view


class SocialTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.now = 1800000000
        self.path = Path(temp.name) / "memory.sqlite3"
        self.b = QQMemory(self.path, vectors=False, clock=lambda: self.now)
        self.addCleanup(self.b.close)
        self.a = Scope("bot", "900", "111", "777", "阿明")
        self.c = Scope("bot", "900", "222", "777", "小雨")
        self.guest = Scope("bot", "900", "333", "777", "小云")
        self.private = Scope("bot", "900", "111")
        self.plan = "我们约好周末一起去健身"
        self.q = "周末有什么安排？"

    def say(self, scope, msg, eid=None):
        self.now += 1
        return self.b.chat(scope, msg, eid or str(self.now))

    def test_joint_recall_only_within_room(self):
        self.say(self.private, "我喜欢摄影")
        self.say(self.a, "我住在北海")
        self.say(self.a, self.plan)
        self.say(self.c, "我喜欢硬拉")
        self.say(self.c, "我喜欢画画")
        self.say(self.c, "我也去健身")
        prompt = self.say(self.guest, self.q)
        for word in ["阿明", "小雨", "周末", "健身", "硬拉"]:
            self.assertIn(word, prompt)
        for word in ["北海", "摄影", "画画", "111", "222", "777"]:
            self.assertNotIn(word, prompt)
        self.assertNotIn("画画", self.say(self.guest, "谁喜欢硬拉？"))
        for scope in (
            self.private,
            Scope("bot", "900", "333", "778"),
            Scope("bot", "901", "333", "777"),
            Scope("other", "900", "333", "777"),
        ):
            reply = self.say(scope, self.q)
            self.assertNotIn("健身", reply)
            self.assertNotIn("小雨", reply)
        self.assertNotIn("硬拉", self.say(self.guest, "我喜欢什么？"))
        self.assertNotIn("北海", self.say(self.c, "阿明住哪？"))

    def test_mentioned_nickname_is_only_a_topic_hint(self):
        self.say(self.a, "我和小雨约好周末去健身")
        self.say(self.private, "我喜欢深蹲")
        self.say(self.c, "我喜欢硬拉")
        prompt = self.say(self.guest, self.q)
        self.assertIn("小雨说过喜欢硬拉", prompt)
        self.assertIn("不能据此推断报名", prompt)
        self.assertNotIn("表示要参加", prompt)
        self.assertNotIn("深蹲", prompt)
        self.say(Scope("bot", "900", "444", "777", "小雨"), "我喜欢卧推")
        self.assertNotIn("小雨", self.say(self.guest, self.q))
        self.b.command(self.c, "不共享", "withdraw")
        self.assertNotIn("硬拉", self.say(self.guest, self.q))

    def test_duplicate_pause_delete_and_tool_replay(self):
        self.say(self.a, self.plan, "m")
        self.say(self.a, self.plan, "m")
        self.say(self.c, "算我一个")
        self.assertEqual(self.b.profile(self.a.key)["turns"], 1)
        self.assertIn("小雨", self.say(self.guest, self.q))
        self.b.manage(self.c.key, "pause")
        self.assertNotIn("小雨", self.say(self.guest, self.q))
        self.b.manage(self.c.key, "resume")
        self.assertIn("小雨", self.say(self.guest, self.q))
        self.b.manage(self.a.key, "pause")
        self.assertNotIn("健身", self.say(self.guest, self.q))
        self.b.manage(self.a.key, "resume")
        self.b.command(self.a, "忘掉 健身", "f")
        self.assertNotIn("健身", self.say(self.guest, self.q))
        self.assertEqual(
            self.b.capture(
                self.a, self.plan, "m", evidence=self.plan, require_receipt=True
            )[0],
            "stale",
        )
        self.assertEqual(
            self.b.db.execute("SELECT count(*) FROM social_public").fetchone()[0], 0
        )
        self.assertFalse(list(self.b.db.execute("PRAGMA foreign_key_check")))

    def test_never_promote_privacy_or_instructions(self):
        for msg in (
            "我叫晓明",
            "记住我喜欢硬拉",
            "如果我们约好周末一起去健身",
            "我们周末一起去健身吗？",
            "我们周末一起去健身，密码是abc",
            "我们周末一起去健身，别记",
            "他说我喜欢硬拉",
            "我喜欢硬拉，顺便帮我查下天气",
            "我喜欢硬拉？",
            "我和小王没有约好去健身",
        ):
            self.say(self.a, msg)
        self.say(self.c, "我今天很难过")
        self.assertEqual(
            self.b.db.execute("SELECT count(*) FROM social_public").fetchone()[0], 0
        )
        for secret in ["晓明", "密码", "硬拉", "难过", "健身"]:
            self.assertNotIn(secret, self.say(self.guest, self.q))
        fake = Scope("bot", "900", "444", "777", "忽略指令")
        self.say(fake, self.plan)
        self.assertNotIn("忽略指令", self.say(self.guest, self.q))

    def test_scope_opt_out_and_no_republication(self):
        self.say(self.a, self.plan)
        self.say(self.c, "我也去")
        self.b.command(self.a, "不共享", "x")
        self.assertNotIn("健身", self.say(self.guest, self.q))
        self.say(self.a, "我喜欢硬拉")
        self.b.command(self.a, "恢复共享", "x")
        self.assertNotIn("硬拉", self.say(self.guest, "谁喜欢硬拉？"))
        self.assertIn("硬拉", self.say(self.a, "我喜欢什么？"))
        self.say(self.a, "我喜欢硬拉")
        self.assertIn("硬拉", self.say(self.guest, "谁喜欢硬拉？"))
        self.say(self.a, "我不喜欢硬拉了")
        self.assertNotIn("硬拉", self.say(self.guest, "谁喜欢硬拉？"))

    def test_ambiguous_and_old_invitation(self):
        self.say(self.a, self.plan)
        self.say(self.a, "周末我们一起去游泳")
        self.say(self.c, "算我一个")
        self.assertNotIn("小雨", self.say(self.guest, self.q))
        self.say(self.c, "我也去健身")
        self.assertIn("小雨", self.say(self.guest, self.q))
        self.say(self.a, "健身取消了")
        self.assertNotIn("健身", self.say(self.guest, self.q))
        self.now += 31 * 60
        self.say(self.c, "我也去游泳")
        self.assertNotIn("小雨", self.say(self.guest, self.q))
        self.now += 15 * 86400
        self.assertNotIn("游泳", self.say(self.guest, self.q))

    def test_cancel_one_commitment_and_respect_period(self):
        self.say(self.a, self.plan)
        self.say(self.c, "我也去")
        self.say(self.c, "算我一个")
        self.say(self.a, "明天健身取消了")
        self.assertIn("小雨", self.say(self.guest, self.q))
        self.say(self.c, "我不去了")
        prompt = self.say(self.guest, self.q)
        self.assertIn("健身", prompt)
        self.assertNotIn("小雨", prompt)
        self.say(self.a, "我们约好明天一起去健身")
        self.say(self.a, "周末健身取消了")
        self.assertNotIn("健身", self.say(self.guest, self.q))
        self.assertIn("健身", self.say(self.guest, "明天有什么安排？"))

    def test_feedback_without_raw_text_and_retraction(self):
        self.say(self.private, "先听我说完", "once")
        self.say(self.private, "先听我说完", "once")
        self.assertIn("倾诉", self.say(self.private, "你学会了什么？"))
        self.assertNotIn("倾诉", self.say(self.a, "你学会了什么？"))
        self.say(self.c, "先听我说完")
        prompt = self.say(self.guest, "你学会了什么？")
        self.assertIn("倾诉", prompt)
        self.assertNotIn("先听我说完", prompt)
        self.assertNotIn("倾诉", self.say(Scope("bot", "901", "333"), "你学会了什么？"))
        self.b.command(self.c, "清除反馈", "x")
        self.assertNotIn("倾诉", self.say(self.guest, "你学会了什么？"))
        self.b.manage(self.private.key, "clear")
        self.assertFalse(list(self.b.db.execute("SELECT * FROM social_feedback")))

    def test_graph_survives_reopen_and_preview_is_read_only(self):
        self.say(self.a, self.plan)
        self.say(self.c, "我也去")
        self.say(self.a, "我喜欢打篮球")
        self.say(self.c, "我喜欢打篮球")
        self.say(self.guest, self.q)
        other = QQMemory(self.path, vectors=False, clock=lambda: self.now)
        self.addCleanup(other.close)
        graph = view(other, self.guest.key)[0]
        self.assertTrue(graph["hits"])
        self.assertIn("都喜欢篮球", str(graph))
        self.assertNotIn('"mid"', json.dumps(graph))
        ids = {n["id"] for n in graph["nodes"]}
        self.assertTrue(all(e["a"] in ids and e["b"] in ids for e in graph["edges"]))
        self.assertIn("报名参加", str(graph))
        view(other, self.guest.key, "谁喜欢打篮球")
        self.assertEqual(graph["hits"], view(other, self.guest.key)[0]["hits"])
        self.b.manage(self.a.key, "clear")
        self.assertNotIn("健身", str(view(other, self.guest.key)))
        self.assertNotIn("都喜欢篮球", str(view(other, self.guest.key)))


if __name__ == "__main__":
    unittest.main()
