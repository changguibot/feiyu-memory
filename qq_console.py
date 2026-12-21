"""Local-only console for AstrBot's per-conversation memory."""

from __future__ import annotations

import argparse
from contextlib import closing
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import re
import secrets
import sqlite3
from tempfile import TemporaryDirectory
import threading
import time
import webbrowser

from memorynet.qq import QQMemory, Scope, SENSITIVE, UNSAFE, clean
from memorynet import reflection, social
from qq_history import enrich_activity
from visual_server import Handler, WEB

SAMPLES = [
    Scope("lab", "999", "10001"),
    Scope("lab", "999", "10002"),
    Scope("lab", "999", "10001", "9001", "阿明"),
    Scope("lab", "999", "10002", "9001", "小雨"),
]
STATIC = {
    "/": "qq.html",
    "/demo": "qq.html",
    "/growth": "qq.html",
    "/qq.js": "qq.js",
    "/qq.css": "qq.css",
    "/network.js": "network.js",
    "/style.css": "style.css",
}


def sandbox(path):
    with closing(QQMemory(path, vectors=False)) as b:
        # Seed only the disposable private conversation with dated observations.
        now = time.time()
        for n, text in enumerate(
            (
                "我喜欢健身",
                "我终于完成了第一次硬拉，特别开心",
                "我今天硬拉到了90公斤，太激动了",
                "先听我说完",
            )
        ):
            b.clock = lambda n=n: now - (5 - n) * 86400
            b.chat(SAMPLES[0], text, f"reflection{n}")
        b.clock = time.time
        reflection.maintain(b)
        for scope, lines in zip(
            SAMPLES,
            [
                [
                    "我叫阿明",
                    "我住在杭州",
                    "我现在搬到了广州",
                    "我养了一只猫，叫小白",
                    "小白最近生病了",
                    "小白今天终于出院了",
                    "我喜欢喝拿铁",
                    "我已经戒咖啡了",
                    "我平时喜欢拍照",
                    "我最近有点开心",
                    "我养的宠物叫什么？",
                ],
                [
                    "我叫小雨",
                    "我住在成都",
                    "我喜欢收集车票",
                    "我家猫叫橘子",
                    "橘子今天回家了",
                ],
                [
                    "我在准备期末考试",
                    "我喜欢画画",
                    "我毕业了",
                    "我们约好周末一起去健身",
                    "先听我说完",
                ],
                [
                    "我也去健身",
                    "我喜欢硬拉",
                    "我喜欢画画",
                    "先听我说完",
                    "周末有什么安排？",
                ],
            ],
        ):
            for i, line in enumerate(lines):
                b.chat(scope, line, i)


def recent_activity(
    b, profile, ids, *, history=None, launcher=None, pictures=None, log_folder=None
):
    """Show recent receipts separately from facts. Never persist chat history."""
    if profile["paused"]:
        return []
    now = b.clock()
    events = []
    for row in b.db.execute(
        """SELECT at,saved FROM qq_receipts WHERE owner=? AND at BETWEEN ? AND ?
           ORDER BY at DESC LIMIT 16""",
        (profile["owner"], now - 86400, now),
    ):
        saved = json.loads(row["saved"])
        current = [mid for mid in saved if mid in ids]
        event = dict(
            at=row["at"],
            kind="text",
            title="文字消息",
            saved=current,
            result="未提取到长期记忆",
        )
        if current:
            event.update(
                kind="saved",
                title="已记录或再次确认",
                result="、".join(f"#{i}" for i in current),
            )
        elif saved:
            event.update(kind="removed", title="文字消息", result="原记录已删除")
        if len(saved) != len(current):
            event["redacted"] = True
        events.append(event)
    if (
        not events
        or not history
        or not launcher
        or not profile["label"].startswith("私聊")
    ):
        return events

    if log_folder and b.db.execute("SELECT count(*) FROM qq_people").fetchone()[0] != 1:
        log_folder = None
    return enrich_activity(
        events,
        profile["owner"],
        now,
        history,
        launcher,
        {} if pictures is None else pictures,
        log_folder,
    )


def request(path, data, lab, *, history=None, launcher=None, log_folder=None):
    with closing(QQMemory(path, vectors=not lab)) as b:
        owner = data.get("owner")
        op = data.get("op", "state")
        result = ""
        preview = None
        if op != "state":
            if not isinstance(owner, str):
                raise ValueError
            b.profile(owner)
            if op in ("search", "simulate"):
                msg = data.get("text")
                if not isinstance(msg, str) or not 1 <= len(msg.strip()) <= 600:
                    raise ValueError
                if op == "simulate":
                    if not lab:
                        raise ValueError
                    scope = next((s for s in SAMPLES if s.key == owner), None)
                    if not scope:
                        raise ValueError
                    before = b.db.execute(
                        "SELECT count(*) FROM memories WHERE owner=?", (owner,)
                    ).fetchone()[0]
                    if msg.startswith("/记忆"):
                        result = b.command(scope, msg[3:], secrets.token_hex(10))
                    else:
                        block = b.chat(scope, msg, secrets.token_hex(10))
                        after = b.db.execute(
                            "SELECT count(*) FROM memories WHERE owner=?", (owner,)
                        ).fetchone()[0]
                        result = (
                            block
                            if block.startswith("用户主动")
                            else f"新增 {after - before} 条记忆"
                            if after > before
                            else "本次没有新增节点"
                        )
                else:
                    hits, engine = b.recall(owner, msg, record=False)
                    preview = [dict(id=h["id"], reason=h["reason"]) for h in hits]
                    result = f"{engine} · 命中 {len(hits)} 条"
            elif op in ("rest", "mute", "unmute"):
                with b.db:
                    b.db.execute("BEGIN IMMEDIATE")
                    result = reflection.settings(
                        b,
                        owner,
                        {
                            "rest": "整理",
                            "mute": "关闭主动回忆",
                            "unmute": "开启主动回忆",
                        }[op],
                    )
            elif op == "picture" and not lab:
                if not isinstance(data.get("key"), str) or not re.fullmatch(
                    "[0-9a-f]{64}", data["key"]
                ):
                    raise ValueError
            elif op in ("pin", "unpin", "link", "pause", "resume", "forget"):
                result = b.manage(
                    owner, op, mid=data.get("id"), target=data.get("target")
                )
            else:
                raise ValueError
        b.db.execute("BEGIN")
        people = [
            dict(row)
            for row in b.db.execute("""SELECT p.owner,p.label,p.last,p.paused,p.turns,
          (SELECT count(*) FROM memories m WHERE m.owner=p.owner) AS total
          FROM qq_people p ORDER BY p.last DESC""")
        ]
        if not people:
            return {
                "people": [],
                "nodes": [],
                "edges": [],
                "recent": [],
                "profile": None,
                "result": result,
            }
        if owner is None:
            owner = SAMPLES[0].key if lab else people[0]["owner"]
        if not isinstance(owner, str):
            raise ValueError
        p = b.profile(owner)
        if preview is not None:
            p["recalled"] = preview
        nodes = []
        for r in b.db.execute(
            """SELECT m.id,m.text,m.kind,m.tags,m.entities,m.status,m.pinned,m.occurred,
           m.reinforced,m.confirmations,m.importance,coalesce(h.hits,0) AS hits, h.last AS last_hit
           FROM memories m LEFT JOIN qq_hits h ON h.mid=m.id WHERE m.owner=? ORDER BY m.id""",
            (owner,),
        ):
            n = dict(r)
            n["tags"] = json.loads(n["tags"]) + json.loads(n["entities"])
            n["strength"] = b.strength(n)
            n["active"] = n["status"] == "active" and n["strength"] >= 0.04
            nodes.append(n)
        edges = [
            dict(r)
            for r in b.db.execute(
                """SELECT e.a,e.b,e.relation FROM edges e JOIN memories a ON e.a=a.id
              JOIN memories b ON e.b=b.id WHERE a.owner=? AND b.owner=?""",
                (owner, owner),
            )
        ]
        pictures = {}
        recent = (
            []
            if lab
            else recent_activity(
                b,
                p,
                {node["id"] for node in nodes},
                history=history,
                launcher=launcher,
                pictures=pictures,
                log_folder=log_folder,
            )
        )
        if op == "picture":
            key = data["key"]
            if not any(key in item.get("pictures", ()) for item in recent):
                raise ValueError
            return {"image": pictures[key]}
        query = clean(msg) if op == "search" else None
        if query and (SENSITIVE.search(query) or UNSAFE.search(query)):
            query = ""
        graph, notes, _ = social.view(b, owner, query, personal=nodes)
        matched = {item["id"] for item in p["recalled"]}
        graph["hits"].extend(
            n["id"]
            for n in graph["nodes"]
            if n["kind"] == "personal" and n.get("mid") in matched
        )
        if op == "search" and notes:
            result += f" · 同群线索 {len(notes)} 条"
        return dict(
            detail_version=1,
            social=graph,
            growth=reflection.graph(b, owner),
            people=people,
            profile=p,
            nodes=nodes,
            edges=edges,
            result=result,
            recent=recent,
        )


class Console(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, live, lab, *, history=None, launcher=None, log_folder=None):
        super().__init__(("127.0.0.1", 0), Page)
        self.live = live
        self.lab = lab
        self.sources = dict(history=history, launcher=launcher, log_folder=log_folder)
        self.token = secrets.token_urlsafe(32)
        self.url = f"http://127.0.0.1:{self.server_port}/#{self.token}"
        self.demo_url = f"http://127.0.0.1:{self.server_port}/demo#{self.token}"
        self.growth_url = f"http://127.0.0.1:{self.server_port}/growth#{self.token}"
        self.lock = threading.Lock()


class Page(Handler):
    def do_GET(self):
        if not self.local():
            return self.reply({}, 403)
        if self.path == "/favicon.ico":
            return self.reply(b"", 204)
        item = STATIC.get(self.path)
        if not item:
            return self.reply({}, 404)
        mime = {"css": "text/css", "js": "text/javascript", "html": "text/html"}[
            item.split(".")[-1]
        ]
        payload = (WEB / item).read_bytes()
        if item == "qq.html" and self.server.live is None:
            payload = payload.replace(b'id="live"', b'id="live" disabled title="--db"')
        self.reply(payload, mime=mime)

    def do_POST(self):
        if (
            not self.local(True)
            or self.path != "/panel"
            or self.headers.get_content_type() != "application/json"
            or self.headers.get("Transfer-Encoding")
            or not secrets.compare_digest(
                self.headers.get("X-Session", "").encode(), self.server.token.encode()
            )
        ):
            return self.reply({"error": "请从启动器重新打开管理台。"}, 403)
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 8192:
                raise ValueError
            d = json.loads(self.rfile.read(length))
            if not isinstance(d, dict) or type(d.get("lab")) is not bool:
                raise ValueError
            lab = d["lab"]
            if not lab and self.server.live is None:
                return self.reply({"error": "当前仅打开了模拟会话。"}, 403)
            with self.server.lock:
                out = request(self.server.lab if lab else self.server.live, d, lab,
                              **({} if lab else self.server.sources))
            self.reply(out)
        except (ValueError, TypeError, KeyError, OverflowError):
            self.reply({"error": "请检查当前会话和节点编号。"}, 400)
        except (OSError, sqlite3.Error):
            self.reply({"error": "记忆库暂时不可用，请稍后重试。"}, 503)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--open", action="store_true")
    parser.add_argument("--growth", action="store_true", help="Open the growth sandbox")
    parser.add_argument(
        "--demo", action="store_true", help="Open the simulated group graph first"
    )
    parser.add_argument("--db", type=Path, help="显式选择本机插件的 qq.sqlite3，默认仅沙盒")
    parser.add_argument("--history", type=Path, help="可选，配合 --launcher 读取本机 AstrBot 历史")
    parser.add_argument("--launcher", type=Path, help="可选，含 BOT_QQ 配置的启动文件")
    parser.add_argument("--log-folder", type=Path, help="可选，配合历史功能使用的本机日志目录")
    args = parser.parse_args()
    if args.db and not args.db.is_file():
        parser.error("--db 需要指向已有的插件库")
    if bool(args.history) != bool(args.launcher) or (args.history and not args.db):
        parser.error("读取历史需要同时指定 --db、--history 和 --launcher")
    if args.log_folder and (not args.history or not args.log_folder.is_dir()):
        parser.error("需要先指定历史数据和有效的日志目录")
    if args.history and not (args.history.is_file() and args.launcher.is_file()):
        parser.error("无法打开指定的历史数据或启动文件")
    if args.history:
        args.history = args.history.resolve()
        args.launcher = args.launcher.resolve()
    with TemporaryDirectory() as temp:
        lab = Path(temp) / "sandbox.sqlite3"
        sandbox(lab)
        with Console(args.db, lab, history=args.history, launcher=args.launcher, log_folder=args.log_folder) as server:
            print(
                "QQ 记忆管理台 · 关系网络已启动。请保留本窗口，关闭窗口即可停止管理台。"
            )
            url = (
                server.growth_url
                if args.growth
                else server.demo_url
                if args.demo or args.db is None
                else server.url
            )
            if args.open:
                webbrowser.open(url)
            else:
                print(url)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
