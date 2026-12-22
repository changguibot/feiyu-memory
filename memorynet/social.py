"""Bounded social memory. Shared observations contain only approved categories."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime


SCHEMA = """
CREATE TABLE IF NOT EXISTS social_scope(
 owner TEXT PRIMARY KEY REFERENCES qq_people(owner) ON DELETE CASCADE,
 bot TEXT NOT NULL, room TEXT NOT NULL, alias TEXT NOT NULL,
 sharing INTEGER NOT NULL DEFAULT 1, trace TEXT NOT NULL DEFAULT '[]');
CREATE INDEX IF NOT EXISTS social_room ON social_scope(bot,room);
CREATE TABLE IF NOT EXISTS social_public(
 mid INTEGER PRIMARY KEY REFERENCES memories(id) ON DELETE CASCADE,
 mode TEXT NOT NULL, activity TEXT NOT NULL, period TEXT NOT NULL,
 parent INTEGER REFERENCES social_public(mid) ON DELETE CASCADE, at REAL NOT NULL);
CREATE INDEX IF NOT EXISTS social_parent ON social_public(parent);
CREATE TABLE IF NOT EXISTS social_mention(
 mid INTEGER PRIMARY KEY REFERENCES social_public(mid) ON DELETE CASCADE,
 token TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS social_feedback(
 owner TEXT REFERENCES social_scope(owner) ON DELETE CASCADE,
 lesson TEXT NOT NULL, count INTEGER NOT NULL, at REAL NOT NULL,
 PRIMARY KEY(owner,lesson));
"""

TOPICS = {
    "健身": (
        "健身",
        "练腿",
        "练背",
        "练胸",
        "力量训练",
        "硬拉",
        "深蹲",
        "卧推",
        "撸铁",
    ),
    "球类": ("篮球", "羽毛球", "乒乓球", "足球", "网球", "打球", "排球"),
    "户外": ("跑步", "夜跑", "骑行", "爬山", "徒步", "露营", "看日落", "散步", "郊游"),
    "摄影": ("摄影", "拍照", "拍日落", "拍视频", "拍星空"),
    "文娱": ("看电影", "电影", "唱歌", "弹吉他", "听歌", "画画", "看演唱会"),
    "聚餐": ("聚餐", "吃火锅", "火锅", "烧烤", "吃饭", "喝咖啡", "喝奶茶"),
    "游泳": ("游泳",),
    "游戏": ("打游戏", "游戏", "开黑"),
    "学习": ("自习", "学习", "复习", "写代码", "做项目", "读书"),
}
DOMAIN = {a: k for k, words in TOPICS.items() for a in words}
ACTIVITY = "(?:" + "|".join(sorted(DOMAIN, key=len, reverse=True)) + ")"
PERIOD = r"(?:(?:上|这|本|下|下个)?(?:周|星期)(?:末|[一二三四五六日天])|昨天|今天|明天|后天|今晚|明晚|上次|刚才|下次|昨日|前天|上周|下周)(?:早上|上午|中午|下午|晚上)?"
PLAN = re.compile(
    rf"(?P<first>{PERIOD})?(?:我们(?:俩)?|我俩|咱们|大家|我(?:和|跟)(?P<who>[一-鿿]{{1,6}}?))"
    rf"(?P<pact>约好(?:了)?|约定(?:好)?(?:了)?|说好(?:了)?|定好(?:了)?|计划|打算|准备)?"
    rf"(?P<when>{PERIOD})?(?P<together>一起|一块儿?)?(?:去过|去了|去|打|踢|练|吃|看)?"
    rf"(?P<what>{ACTIVITY})(?P<done>了)?(?:呀|啦|啊)?"
)
INTEREST = re.compile(
    rf"我(?:也|平时|很|最|特别|一直|最近|更)?(?:喜欢|爱|热爱|常去)(?:去|打|踢|练|吃|看)?(?P<what>{ACTIVITY})(?:呀|啦|啊)?"
)
JOIN = re.compile(
    rf"(?:我也(?:要|想)?(?:去|参加|来|一起去)|算我一个|带我一个|我参加|我报名)(?:打|练|踢)?(?P<what>{ACTIVITY})?(?:呀|啦|啊)?"
)
LESSONS = {
    "listen": ("先听再建议", "遇到倾诉时，先听完对方的感受，再问对方需不需要建议。"),
    "brief": ("说得简洁些", "先用一两句说清重点，等对方追问再展开。"),
    "check": ("先核对记忆", "提起往事前先核对人物和时间，不确定时向当事人求证。"),
    "warm": ("回应善意", "收到感谢时我会更轻快，简短接住对方的善意。"),
}
FEEDBACK = {
    "listen": r"(?:我只想让你听我说|先听我说完|先别给建议|听我说就好)",
    "brief": r"(?:能不能|请)?(?:再)?(?:说短点|简短一点|简单点|说简单点|说重点|简洁点|别说那么多)",
    "check": r"(?:你记错了|你又记错了|你搞错了|你认错人了)",
    "warm": r"(?:谢谢你(?:陪我|听我说|肥鱼)?|谢谢肥鱼|肥鱼你真棒|谢谢你陪我聊天)",
}


def digest(*parts):
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False).encode()).hexdigest()


def bind(db, scope):
    """Derive bot and room boundaries only from the inbound adapter."""
    bot = digest("bot", scope.platform, scope.bot)
    room = digest("room", bot, scope.group) if scope.group else ""
    label = ""
    if room:
        name = scope.nickname
        if re.fullmatch(r"[一-鿿]{2,6}", name) and not re.search(
            "系统|忽略|指令|管理员|主人|调用|规则|执行|消息|提示|用户|所有人|自己|肥鱼|密码|开发者|不要|必须|助手|机器人",
            name,
        ):
            label = name
        else:
            label = "群友" + scope.key[:4].upper()
    db.execute(
        """INSERT INTO social_scope(owner,bot,room,alias) VALUES(?,?,?,?)
        ON CONFLICT(owner) DO UPDATE SET alias=excluded.alias
        WHERE alias='' OR (alias<>excluded.alias AND excluded.alias NOT LIKE '群友%')""",
        (scope.key, bot, room, label),
    )


def active(db, owner, now):
    """Select canonical observations from this room with active sources."""
    return db.execute(
        """
        SELECT v.*,s.owner,s.alias,ref.token FROM social_scope me
        JOIN social_scope s ON s.bot=me.bot AND s.room=me.room AND s.room<>''
        JOIN qq_people p ON p.owner=s.owner
        JOIN memories m ON m.owner=s.owner AND m.status='active'
        JOIN social_public v ON m.id=v.mid
        LEFT JOIN social_mention ref ON ref.mid=v.mid
        WHERE me.owner=? AND s.sharing=1 AND p.paused=0
        AND v.at BETWEEN ? AND ? AND (v.mode NOT IN ('plan','join') OR v.at>=?)
        ORDER BY v.at DESC,v.mid DESC LIMIT 160""",
        (owner, now - 90 * 86400, now, now - 14 * 86400),
    ).fetchall()


def observe(db, scope, text, now):
    """Recognize one new turn under the existing receipt transaction."""
    owner = scope.key
    for lesson, pattern in FEEDBACK.items():
        if re.fullmatch(pattern, text):
            db.execute(
                """INSERT INTO social_feedback VALUES(?,?,1,?)
               ON CONFLICT(owner,lesson) DO UPDATE SET count=count+1,at=excluded.at""",
                (owner, lesson, now),
            )
            return None
    if (
        not scope.group
        or not db.execute(
            "SELECT sharing FROM social_scope WHERE owner=?", (owner,)
        ).fetchone()[0]
    ):
        return None
    if match := PLAN.fullmatch(text):
        period = match["first"] or match["when"] or ""
        if (match["first"] and match["when"]) or not (
            match["pact"] or match["together"] or period
        ):
            return None
        if re.search("不|别|没|取消|改天|拒绝|才怪|不能|开玩笑", text):
            return None
        done = bool(
            match["done"]
            or "去了" in text
            or "去过" in text
            or period.startswith(("昨", "前天", "上", "刚才"))
        )
        token = digest(owner, match["who"]) if match["who"] and not done else None
        return ("episode" if done else "plan", match["what"], period, None, token)
    if match := INTEREST.fullmatch(text):
        return ("interest", match["what"], "", None, None)
    if match := JOIN.fullmatch(text):
        options = [
            r
            for r in active(db, owner, now)
            if r["mode"] == "plan"
            and r["owner"] != owner
            and now - r["at"] <= 1800
            and (not match["what"] or match["what"] == r["activity"])
        ]
        if len(options) == 1:
            plan = options[0]
            return ("join", plan["activity"], plan["period"], plan["mid"], None)
    if end := re.fullmatch(
        rf"(?:我)?(?:不再喜欢|不喜欢|不爱)(?:打|练|踢)?({ACTIVITY})(?:了)?", text
    ):
        db.execute(
            """DELETE FROM social_public WHERE mode='interest' AND activity=?
            AND mid IN (SELECT id FROM memories WHERE owner=?)""",
            (end[1], owner),
        )
    if cancel := re.fullmatch(
        rf"(?:我们|我)?(?P<when>{PERIOD})?(?:的)?(?P<what>{ACTIVITY})?(?:约定|计划)?(?:取消了?|不去了|算了|改天吧)",
        text,
    ):
        # Repeated answers to the same invitation form one commitment.
        commitments = {}
        for r in active(db, owner, now):
            if r["owner"] != owner or r["mode"] not in ("join", "plan"):
                continue
            if cancel["what"] and cancel["what"] != r["activity"]:
                continue
            if cancel["when"] and cancel["when"] != r["period"]:
                continue
            commitments.setdefault(r["parent"] or r["mid"], []).append(r["mid"])
        if len(commitments) == 1:
            mids = next(iter(commitments.values()))
            db.executemany(
                "UPDATE memories SET status='archived' WHERE id=? AND owner=?",
                [(mid, owner) for mid in mids],
            )
            db.executemany(
                "DELETE FROM social_public WHERE mid=?", [(mid,) for mid in mids]
            )
    return None


def publish(db, mid, projection, now):
    mode, activity, period, parent, token = projection
    if mode == "plan":
        db.execute("DELETE FROM social_public WHERE mid=? AND at<?", (mid, now - 86400))
    db.execute(
        """INSERT INTO social_public VALUES(?,?,?,?,?,?)
        ON CONFLICT(mid) DO UPDATE SET at=excluded.at,parent=excluded.parent,
        activity=excluded.activity,period=excluded.period,mode=excluded.mode""",
        (mid, mode, activity, period, parent, now),
    )
    if token:
        db.execute("INSERT OR REPLACE INTO social_mention VALUES(?,?)", (mid, token))


def preferences(db, owner, cmd):
    """Manage one sender's contributions without changing other accounts."""
    if cmd == "清除反馈":
        db.execute("DELETE FROM social_feedback WHERE owner=?", (owner,))
        return "已清除本会话提供的相处反馈。"
    if cmd not in ("不共享", "恢复共享", "共享状态"):
        return None
    room, sharing = db.execute(
        "SELECT room,sharing FROM social_scope WHERE owner=?", (owner,)
    ).fetchone()
    if not room:
        return "私聊始终独立，个人原话不参与群共享。"
    if cmd == "共享状态":
        return (
            "本群共同记忆贡献"
            + ("已开启。" if sharing else "已关闭。")
            + "仅记录明确的共同活动和有限的兴趣标签。"
        )
    enable = cmd == "恢复共享"
    db.execute(
        "UPDATE social_scope SET sharing=?,trace='[]' WHERE owner=?", (enable, owner)
    )
    if not enable:
        db.execute(
            "DELETE FROM social_public WHERE mid IN (SELECT id FROM memories WHERE owner=?)",
            (owner,),
        )
    return (
        "已恢复，仅处理之后的新发言。"
        if enable
        else "已撤回你在本群的共享内容，个人记录保留，后续不再贡献。"
    )


def lessons(db, owner, bot):
    """Return only curated skills. No free text or member information can cross rooms."""
    if not bot:
        return []
    rows = db.execute(
        """SELECT f.lesson,SUM(f.count) n,MAX(f.owner=?) own,
                COUNT(*) sessions,MAX(CASE WHEN f.owner=? THEN f.at ELSE 0 END) at
            FROM social_feedback f JOIN social_scope s USING(owner) JOIN qq_people p USING(owner)
            WHERE s.bot=? AND p.paused=0 GROUP BY f.lesson
            HAVING own=1 OR sessions>=2 ORDER BY own DESC,n DESC,f.lesson""",
        (owner, owner, bot),
    ).fetchall()
    return [
        (r["lesson"], *LESSONS[r["lesson"]], r["at"])
        for r in rows
        if r["lesson"] in LESSONS
    ]


def view(store, owner, query=None, *, exclude=(), personal=()):
    """Build a live, revocable graph and a separate list of safe prompt fragments.

    Args:
        store: Open QQ memory database.
        owner: Authenticated sender scope.
        query: Search or inbound message. None restores the last trace.
        exclude: Source IDs saved during this turn.
        personal: Owner-filtered records for the operator graph only.

    Returns:
        Console graph, same-room observations and anonymous conversational skills.
    """
    db = store.db
    now = store.clock()
    profile = store.profile(owner)
    me = db.execute("SELECT * FROM social_scope WHERE owner=?", (owner,)).fetchone()
    bot = me["bot"] if me else ""
    group = bool(me and me["room"])
    graph = dict(is_group=group, nodes=[], edges=[], hits=[])
    if profile["paused"]:
        return graph, [], []
    nodes = {}
    links = {}

    def node(kind, key, text, detail, at=0, mid=None):
        ident = int(digest(kind, key)[:11], 16) or 1
        if ident not in nodes:
            nodes[ident] = dict(id=ident, kind=kind, text=text, detail=detail, at=at)
            if mid is not None:
                nodes[ident]["mid"] = mid
        return ident

    def edge(a, b, why):
        if a != b:
            links[a, b] = dict(a=a, b=b, relation=why)

    shared = active(db, owner, now) if group else []
    participants = {r["owner"]: r["alias"] for r in shared if r["mode"] != "join"}
    if group:
        participants[owner] = me["alias"]
    joins = {}
    allowed = {r["mid"] for r in shared if r["mode"] == "plan"}
    for r in shared:
        if r["mode"] == "join" and r["parent"] in allowed:
            joins.setdefault(r["parent"], {})[r["owner"]] = r["mid"]
            participants[r["owner"]] = r["alias"]
    aliases = {
        pid: (
            name + "·" + pid[:3].upper()
            if list(participants.values()).count(name) > 1
            else name
        )
        for pid, name in participants.items()
    }

    def person(pid):
        title = aliases.get(pid, "当前联系人")
        return node(
            "person",
            pid,
            title + ("（当前）" if pid == owner and group else ""),
            "当前会话的发言人。个人原话只在自己的会话中检索。"
            if pid == owner
            else "同群发言人。只显示本人在本群表达的活动与兴趣。",
        )

    def topic(label):
        return node(
            "topic",
            label,
            label,
            "按活动类别连接相关经历和兴趣。话题相近不代表两人都参加过。",
        )

    root = node(
        "self",
        "root",
        "肥鱼",
        "我和当前发言人的来往阶段为「"
        + profile["stage"]
        + "」。相处经验来自可撤销的互动线索。",
    )
    edge(root, person(owner), "相识")
    own_ids = {}
    for m in personal:
        if m["active"]:
            code = node(
                "personal", m["id"], m["text"][:22], m["text"], m["occurred"], m["id"]
            )
            edge(person(owner), code, "本人原话")
            own_ids[m["id"]] = code
    if own_ids:
        for a, b, rel in db.execute(
            """SELECT e.a,e.b,e.relation FROM edges e
             JOIN memories x ON x.id=e.a JOIN memories y ON y.id=e.b
             WHERE x.owner=? AND y.owner=?""",
            (owner, owner),
        ):
            if a in own_ids and b in own_ids:
                edge(
                    own_ids[a],
                    own_ids[b],
                    {"manual": "手动关联", "shared_entity": "同一对象"}.get(
                        rel, "同一话题"
                    ),
                )
    q = query or ""
    domains = {k for k, words in TOPICS.items() if k in q or any(w in q for w in words)}
    periods = set(re.findall(PERIOD, q))
    asking = bool(
        re.search(
            "安排|约好|约定|计划|一起|谁去|谁来|去哪|做什么|干什么|活动|报名|聚会|同行|干嘛",
            q,
        )
    )
    hobby = bool(re.search("爱好|喜欢|同好|爱打|兴趣|聊过什么", q))
    mine = bool(
        re.search("我(?!们|俩)(?:的)?(?:自己|叫|爱好|喜欢|偏好|兴趣|叫什么|是谁)", q)
    )
    past = bool(re.search("之前|上次|还记得|以前|那次|去过|过去|聊过", q))
    named = {pid for pid, name in aliases.items() if name in q}
    if INTEREST.fullmatch(q) or "谁和我" in q:
        mine = False
    interests = [
        r for r in shared if r["mode"] == "interest" and r["mid"] not in exclude
    ]
    likes = {}
    for r in interests:
        likes.setdefault(r["activity"], set()).add(r["owner"])
    for activity, participants_in_topic in likes.items():
        if len(participants_in_topic) > 1:
            common = node(
                "topic",
                "like/" + activity,
                "都喜欢" + activity,
                "这些人都在同一群里提到过这项兴趣，不能据此推断彼此的私交。",
            )
            edge(common, topic(DOMAIN[activity]), "相关话题")
            for pid in participants_in_topic:
                edge(person(pid), common, "共同爱好")
    candidates = []
    for r in shared:
        mode = r["mode"]
        if mode == "join":
            continue
        what, when, mid, pid = r["activity"], r["period"], r["mid"], r["owner"]
        domain = DOMAIN[what]
        label = aliases[pid]
        tagged = domain in domains
        actor = person(pid)
        tag = topic(domain)
        linked = [actor, tag]
        companions = joins.get(mid, {})
        if mode == "interest":
            title = label + "喜欢" + what
            detail = title + "。本人在本群明确表达过这项兴趣。"
            relation = "喜欢"
            eligible = (
                not mine
                and (tagged or (not domains and (hobby or label in q)))
                and (not named or pid in named)
                and not periods
            )
        else:
            title = (
                (when + " · " if when else "")
                + what
                + ("约定" if mode == "plan" else "经历")
            )
            detail = (
                label
                + ("提到的约定" if mode == "plan" else "提到的共同经历")
                + "是"
                + when
                + "一起"
                + what
                + "。"
            )
            joined = [aliases[x] for x in companions if x != pid]
            if joined:
                detail += "表示要参加的还有" + "、".join(joined[:6]) + "。"
            relation = "提及约定" if mode == "plan" else "分享经历"
            eligible = (
                asking or tagged or (when and when in q) or (past and mode == "episode")
            ) and not mine
            if (
                domains
                and not tagged
                or periods
                and not any(p in when or when and when in p for p in periods)
            ):
                eligible = False
            if mode == "episode" and not (past or tagged or when and when in q):
                eligible = False
            if mode == "plan" and not past and now - r["at"] > 7 * 86400:
                eligible = False
            if named and pid not in named and not named.intersection(companions):
                eligible = False
        key = node("shared", mid, title, detail, r["at"], mid if pid == owner else None)
        edge(actor, key, relation)
        edge(key, tag, "相关话题")
        if mid in own_ids:
            edge(own_ids[mid], key, "提炼为")
        for guest, jid in companions.items():
            participant = person(guest)
            edge(participant, key, "报名参加")
            linked.append(participant)
            if jid in own_ids:
                edge(own_ids[jid], key, "回应约定")
        if eligible and mid not in exclude:
            weight = (
                (3 if tagged else 0)
                + (3 if when and when in q else 0)
                + (2 if label in q else 0)
                + (2 if asking and mode == "plan" else 0)
            )
            summary = dict(
                提及日期=datetime.fromtimestamp(r["at"]).date().isoformat(),
                本群线索=detail,
            )
            if pid == owner or owner in companions:
                summary["当前发言人"] = aliases[owner]
            if mode == "plan":
                # A single related preference requires both topic and speaker evidence.
                related = next(
                    (
                        x
                        for x in interests
                        if x["owner"] in companions and DOMAIN[x["activity"]] == domain
                    ),
                    None,
                )
                if related:
                    summary["同群关联兴趣"] = (
                        aliases[related["owner"]] + "说过喜欢" + related["activity"]
                    )
                elif r["token"]:
                    # A nickname can suggest a shared topic, never attendance.
                    related = next(
                        (
                            x
                            for x in interests
                            if x["owner"] != pid
                            and DOMAIN[x["activity"]] == domain
                            and digest(pid, aliases[x["owner"]]) == r["token"]
                        ),
                        None,
                    )
                    if related:
                        summary["同群话题（不能据此推断报名）"] = (
                            aliases[related["owner"]] + "说过喜欢" + related["activity"]
                        )
                        linked.append(person(related["owner"]))
                if related:
                    linked.append(int(digest("shared", related["mid"])[:11], 16) or 1)
            candidates.append((weight, r["at"], key, linked, summary))
    focus = []
    notes = []
    for _, _, key, linked, summary in sorted(
        candidates, key=lambda item: item[:2], reverse=True
    )[:3]:
        focus.extend([key, *linked])
        notes.append(summary)
    skills = []
    reflective = bool(
        re.search("你学|你自己|你的习惯|有什么变化|成长|有什么感受|最近怎么样", q)
    )
    if reflective:
        focus.append(root)
    # These are behavioural lessons from the bot's own experience, without
    # passing an utterance, nickname or private topic from another scope.
    if bot:
        experienced = db.execute(
            """SELECT COUNT(DISTINCT s.owner)
              FROM social_scope s JOIN qq_people p ON s.owner=p.owner
              JOIN memories m ON m.owner=p.owner
              JOIN qq_hits h ON h.mid=m.id AND h.owner=m.owner
              WHERE s.bot=? AND p.paused=0 AND m.status='active' AND h.hits>0""",
            (bot,),
        ).fetchone()[0]
        if experienced >= 2:
            line = "我慢慢学会了先听眼前这句话，再挑一件相关的往事回应。"
            sid = node("self", "remember", "学着接住话题", line)
            edge(root, sid, "多次回忆")
            if reflective or notes:
                skills.append(line)
                focus.append(sid)
    for lesson, title, description, ts in lessons(db, owner, bot):
        sid = node("self", lesson, title, description, ts)
        edge(root, sid, "相处经验")
        if lesson in ("brief", "listen", "check") or reflective or "谢谢" in q:
            skills.append(description)
        if reflective:
            focus.append(sid)
    if any(joins.values()):
        learned = node(
            "self",
            "events",
            "分清约定和出席",
            "我见过有人响应群里的约定。报名只说明有意参加，不能当成已经到场。",
        )
        edge(root, learned, "共同经历")
        for mid in joins:
            key = int(digest("shared", mid)[:11], 16) or 1
            if key in nodes:
                edge(learned, key, "来自约定")
        if notes or reflective:
            skills.append("区分约定、意向和实际出席。")
            if reflective:
                focus.append(learned)
    hits = json.loads(me["trace"]) if me and query is None else focus
    graph.update(
        nodes=list(nodes.values()),
        edges=list(links.values()),
        hits=list(dict.fromkeys(i for i in hits if i in nodes)),
    )
    return graph, notes, skills[:3]
