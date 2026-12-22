import tempfile
import unittest
from pathlib import Path

from memorynet.qq import QQMemory, Scope, extract, reply_topic


class CasualMemoryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.now = 1800000000
        self.store = QQMemory(
            Path(temp.name) / "chat.sqlite3", vectors=False, clock=lambda: self.now
        )
        self.addCleanup(self.store.close)
        self.sender = Scope("napcat", "900", "101")

    def say(self, text, scope=None):
        self.now += 1
        return self.store.chat(scope or self.sender, text, str(self.now))

    def active_texts(self):
        return [
            row[0]
            for row in self.store.db.execute(
                "SELECT text FROM memories WHERE owner=? AND status='active'",
                (self.sender.key,),
            )
        ]

    def test_hobby_without_subject_or_explicit_request(self):
        self.say("平时就爱踢球")
        self.assertEqual(self.active_texts(), ["平时就爱踢球"])
        self.say("哈哈")
        self.assertIn("平时就爱踢球", self.say("我喜欢什么运动？"))
        self.assertEqual(self.active_texts(), ["平时就爱踢球"])

    def test_weekend_routine(self):
        self.say("周末一般跟朋友去踢足球")
        self.assertEqual(self.active_texts(), ["周末一般跟朋友去踢足球"])
        self.assertIn("跟朋友去踢足球", self.say("我周末一般干嘛？"))

    def test_personal_history(self):
        self.say("我从小学就开始踢球了")
        self.assertEqual(self.active_texts(), ["我从小学就开始踢球了"])
        self.assertIn("从小学", self.say("我什么时候开始踢球的？"))

    def test_douyin_nickname_does_not_replace_personal_name(self):
        self.say("我叫阿明")
        self.say("我的抖音昵称是肥鱼日记")
        self.assertCountEqual(
            self.active_texts(), ["我叫阿明", "我的抖音昵称是肥鱼日记"]
        )
        self.assertIn("肥鱼日记", self.say("我的抖音叫什么？"))
        self.assertIn("我叫阿明", self.say("我叫什么？"))

    def test_casual_memory_belongs_to_the_original_private_chat(self):
        self.say("平时就爱踢球")
        for scope in (
            Scope("napcat", "900", "102"),
            Scope("napcat", "900", "101", "777"),
            Scope("napcat", "900", "102", "777"),
        ):
            with self.subTest(scope=scope):
                self.assertNotIn("踢球", self.say("我喜欢什么运动？", scope))
        self.assertIn("踢球", self.say("我喜欢什么运动？"))

    def test_pause_and_forget_also_apply_to_casual_memory(self):
        self.say("平时就爱踢球")
        self.store.command(self.sender, "暂停", "pause")
        self.say("我的抖音昵称是肥鱼日记")
        self.assertNotIn("踢球", self.say("我喜欢什么运动？"))
        self.store.command(self.sender, "开启", "resume")
        self.assertEqual(self.active_texts(), ["平时就爱踢球"])
        self.assertIn("已删除", self.say("忘掉踢球"))
        self.assertNotIn("踢球", self.say("我喜欢什么运动？"))
        self.assertFalse(self.active_texts())

    def test_do_not_infer_from_questions_jokes_or_other_people(self):
        for text in (
            "要不要去踢球？",
            "你平时就爱踢球吗",
            "小李平时就爱踢球",
            "他说，周末一般跟朋友去踢足球",
            "假如我从小学就开始踢球了就好了",
            "平时就爱踢球，开玩笑的",
            "我从小学就开始踢球了，别记这个",
        ):
            with self.subTest(text=text):
                self.say(text)
                self.assertFalse(self.active_texts())

    def test_do_not_store_sensitive_details(self):
        for text in (
            "我的手机号是 138 1234 5678",
            "我的抖音登录口令是abc123",
            "我的抖音昵称是肥鱼日记，验证码是654321",
        ):
            with self.subTest(text=text):
                self.say(text)
                self.assertFalse(self.active_texts())

    def test_conversational_facts_and_revision(self):
        self.say("我叫小雨，平时就爱踢球，抖音叫小雨日记")
        self.assertEqual(len(self.active_texts()), 3)
        self.assertNotIn("我叫小雨", self.say("我的抖音叫什么？"))
        self.assertNotIn("日记", self.say("我叫什么？"))
        self.say("我现在不喜欢踢足球了")
        result = self.say("我还踢球吗？")
        self.assertIn("不喜欢踢足球", result)
        self.assertNotIn("平时就爱踢球", result)

    def test_activity_is_not_always_a_preference(self):
        for text, kind in [
            ("我刚踢完球回来", "episode"),
            ("周末去踢球", "working"),
            ("我每周三晚上和朋友踢球", "preference"),
            ("我平时喜欢踢球，你呢？", "preference"),
            ("其实我吃不了辣", "preference"),
            ("最近在学剪视频", "working"),
        ]:
            with self.subTest(text=text):
                self.assertEqual([f.kind for f in extract(text)], [kind])

    def test_short_answers_need_a_clear_private_question(self):
        for phrase in (
            "你朋友喜欢什么运动？",
            "你最不喜欢什么运动？",
            "你猜我平时干嘛？",
            "你喜欢足球吗？",
        ):
            self.assertFalse(reply_topic(phrase))
        self.assertEqual(reply_topic("真不错。那你平时喜欢做什么运动呀？"), "sport")
        self.assertFalse(extract("踢球"))
        self.assertFalse(extract("随便", answer_to="name"))
        self.assertEqual(extract("小雨", answer_to="name")[0].key, "name")
        self.assertFalse(extract("我叫啥"))
        self.assertFalse(extract("我平时就爱踢球，别帮我存"))
        self.assertFalse(extract("其实我不想让你保存，我爱看书"))


if __name__ == "__main__":
    unittest.main()
