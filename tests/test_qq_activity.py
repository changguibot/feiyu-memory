import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path

from qq_console import QQMemory, Scope, recent_activity


class ActivityTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.launcher = root / "launch.bat"
        self.launcher.write_text('set "BOT_QQ=900"\n', encoding="utf8")
        self.history = root / "history.db"
        self.time = 1800000000
        self.scope = Scope("bot", "900", "12345")
        self.b = QQMemory(root / "memory.db", vectors=False, clock=lambda: self.time)
        self.addCleanup(self.b.close)
        self.b.chat(self.scope, "我给你接了哪些插件", "1")
        stamp = datetime.fromtimestamp(
            self.time, timezone(timedelta(hours=8))
        ).strftime("%Y-%m-%d %H:%M")
        meta = {
            "type": "text",
            "text": f"<system_reminder>User ID: 12345, Nickname: test\nCurrent datetime: {stamp} (CST), Weekday: Friday</system_reminder>",
        }
        self.question = {
            "role": "user",
            "content": [{"type": "text", "text": "我给你接了哪些插件"}, meta],
        }
        image = {
            "role": "user",
            "content": [
                {"type": "text", "text": "[图片]"},
                meta,
                {"type": "image_url", "image_url": "private_data"},
            ],
        }
        with closing(sqlite3.connect(self.history)) as db, db:
            db.execute(
                "CREATE TABLE conversations(conversation_id,platform_id,user_id,content,updated_at)"
            )
            db.executemany(
                "INSERT INTO conversations VALUES(?,?,?,?,?)",
                [
                    (
                        "A",
                        "bot",
                        "bot:FriendMessage:12345",
                        json.dumps([self.question, image]),
                        1,
                    ),
                    ("B", "bot", "bot:FriendMessage:22345", json.dumps([image] * 4), 2),
                ],
            )

    def read(self):
        return recent_activity(
            self.b,
            self.b.profile(self.scope.key),
            set(),
            history=self.history,
            launcher=self.launcher,
        )

    def test_read_only_dialogue_and_owner(self):
        rows = self.read()
        self.assertCountEqual([r["kind"] for r in rows], ["question", "image"])
        self.assertEqual(rows[1]["message"], "我给你接了哪些插件")
        self.assertNotIn("private_data", str(rows))
        self.assertNotIn("12345", str(rows))
        self.assertEqual(
            self.b.db.execute("SELECT COUNT(*) FROM memories").fetchone()[0], 0
        )
        self.launcher.write_text('set "BOT_QQ=901"\n', encoding="utf8")
        self.assertEqual([r["kind"] for r in self.read()], ["text"])
        self.assertNotIn("插件", str(self.read()))

    def replace_dialogue(self, turns):
        with closing(sqlite3.connect(self.history)) as db, db:
            db.execute(
                "UPDATE conversations SET content=? WHERE conversation_id='A'",
                (json.dumps(turns),),
            )

    def test_same_minute_and_replies(self):
        self.time += 4
        self.b.chat(self.scope, "你好呀", "2")
        second = json.loads(json.dumps(self.question))
        second["content"][0]["text"] = "你好呀"
        self.replace_dialogue(
            [
                self.question,
                {"role": "tool", "content": "internal trace"},
                {
                    "role": "assistant",
                    "content": "hidden tool call",
                    "tool_calls": [{}],
                },
                {
                    "role": "assistant",
                    "content": [{"type": "text", "text": "这是第一个回答"}],
                },
                second,
                {"role": "assistant", "content": "你好！"},
            ]
        )
        rows = self.read()
        self.assertEqual(
            [(r["message"], r["reply"]) for r in rows],
            [("你好呀", "你好！"), ("我给你接了哪些插件", "这是第一个回答")],
        )
        self.assertNotIn("internal trace", str(rows))
        self.assertNotIn("hidden tool call", str(rows))

    def test_hidden_text_and_removal(self):
        msg = self.question
        msg["content"][0]["text"] = "验证码是3829"
        self.replace_dialogue([msg, {"role": "assistant", "content": "这也不要显示"}])
        rows = self.read()
        self.assertNotIn("3829", str(rows))
        self.assertNotIn("reply", rows[0])
        self.b.db.execute("UPDATE qq_receipts SET saved='[9]'")
        self.b.db.commit()
        msg["content"][0]["text"] = "我喜欢喝咖啡"
        self.replace_dialogue([msg, {"role": "assistant", "content": "好的"}])
        self.assertNotIn("咖啡", str(self.read()))
        self.assertEqual(self.read()[0]["kind"], "removed")

    def test_local_outline_has_tight_matching(self):
        self.replace_dialogue([])
        folder = self.history.parent
        log = folder / "astrbot.out.log"
        when = datetime.fromtimestamp(
            self.time - 0.1, timezone(timedelta(hours=8))
        ).strftime("%H:%M:%S.%f")[:12]
        line = f"[{when}] [Core] [INFO] [core.event_bus:117]: [default] [bot(aiocqhttp)] demo/12345: 一句问候\n"

        def read_logs(lines):
            log.write_text(lines, encoding="utf8")
            os.utime(log, (self.time, self.time))
            return recent_activity(
                self.b,
                self.b.profile(self.scope.key),
                set(),
                history=self.history,
                launcher=self.launcher,
                log_folder=folder,
            )

        self.assertEqual(read_logs(line)[0]["message"], "一句问候")
        self.assertNotIn("message", read_logs(line + line)[0])
        self.assertNotIn("message", read_logs(line.replace("12345", "22345"))[0])
        self.assertNotIn("message", read_logs(line.replace("一句问候", "密码123"))[0])
        self.b.db.execute("UPDATE qq_receipts SET at=at-2")
        self.b.db.commit()
        self.assertNotIn("message", read_logs(line)[0])

    def test_pause_expiry_and_ambiguous_time(self):
        self.b.chat(self.scope, "测试", "2")
        self.assertNotIn("question", [r["kind"] for r in self.read()])
        self.b.manage(self.scope.key, "pause")
        self.assertEqual(self.read(), [])
        self.b.manage(self.scope.key, "resume")
        self.time += 86401
        self.assertEqual(self.read(), [])

    def test_history_unavailable_and_clear(self):
        self.history = self.history.with_name("absent.db")
        self.assertEqual([r["kind"] for r in self.read()], ["text"])
        self.assertFalse(self.history.exists())
        self.b.manage(self.scope.key, "clear")
        self.assertEqual(self.read(), [])
