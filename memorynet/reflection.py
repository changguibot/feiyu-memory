"""Source-backed emotional salience, offline consolidation and private reflection."""

from __future__ import annotations

import re
from datetime import datetime, timedelta

DAY = 86400
SCHEMA = """
CREATE TABLE IF NOT EXISTS mind_emotion(
 mid INTEGER PRIMARY KEY REFERENCES memories(id) ON DELETE CASCADE,
 feeling TEXT NOT NULL, weight REAL NOT NULL);
CREATE TABLE IF NOT EXISTS mind_rest(
 owner TEXT NOT NULL REFERENCES qq_people(owner) ON DELETE CASCADE,
 mid INTEGER PRIMARY KEY REFERENCES memories(id) ON DELETE CASCADE,
 topic TEXT NOT NULL, at REAL NOT NULL);
CREATE INDEX IF NOT EXISTS mind_rest_owner ON mind_rest(owner,topic);
CREATE TABLE IF NOT EXISTS mind_state(
 owner TEXT PRIMARY KEY REFERENCES qq_people(owner) ON DELETE CASCADE,
 slept REAL NOT NULL DEFAULT 0, enabled INTEGER NOT NULL DEFAULT 1,
 pending INTEGER REFERENCES memories(id) ON DELETE SET NULL,
 picked REAL NOT NULL DEFAULT 0, surfaced REAL NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS mind_used(
 mid INTEGER PRIMARY KEY REFERENCES memories(id) ON DELETE CASCADE,
 at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS mind_feedback(
 owner TEXT NOT NULL REFERENCES qq_people(owner) ON DELETE CASCADE,
 axis TEXT NOT NULL, day TEXT NOT NULL, direction INTEGER NOT NULL, at REAL NOT NULL,
 PRIMARY KEY(owner,axis,day));
"""
# The vocabulary bounds what can come up unprompted. Sensitive topics stay out.
TOPICS = {
    "力量训练": r"健身|训练|硬拉|深蹲|卧推|撸铁|练腿|练背|举铁",
    "足球": r"足球|踢球|踢完球|球场|球赛",
    "运动": r"运动|健身|训练|跑步|游泳|打球|篮球|羽毛球|夜跑|骑行|马拉松",
    "影像创作": r"剪片|剪辑|拍摄|摄影|拍照|拍日落|拍视频|剪视频|做视频|发视频|视频作品|拍抖音",
    "绘画": r"画画|油画|绘画|画完|画了|素描|插画",
    "音乐": r"弹琴|音乐|吉他|钢琴|练琴|唱歌|写歌",
    "学习": r"读书|上学|学会|考试|复习|考研|学习|备考|答辩",
    "做项目": r"做项目|写代码|编程|程序设计|机器人|项目上线",
    "户外": r"徒步|爬山|露营|旅行|旅游|登山",
    "宠物": r"小猫|小狗|猫咪|狗狗|养猫|养狗|宠物|我家猫|我家狗|我养了.{0,4}[猫狗]",
}
POSITIVE = (
    "开心",
    "高兴",
    "兴奋",
    "感动",
    "幸福",
    "自豪",
    "惊喜",
    "满足",
    "激动",
    "成就感",
)
NEGATIVE = (
    "难过",
    "伤心",
    "失望",
    "沮丧",
    "焦虑",
    "紧张",
    "委屈",
    "失落",
    "害怕",
    "崩溃",
    "后悔",
    "疲惫",
    "难受",
)
MOODS = "|".join(POSITIVE + NEGATIVE)
FEELING = re.compile(
    rf"(?:我)?(?:今天|现在|当时|那天|这次|最近)?(?:我)?(?:心里|感觉|觉得|感到|有)?"
    rf"(?P<degree>真的太|超级|特别|非常|真的很|太|极其|真的|好|很|挺|有点|有些)?"
    rf"(?:有)?(?P<label>{MOODS})(?P<end>得不得了|得要命|极了|死了|哭了|坏了|了|啊|呀|啦|的)*"
)
AVOID = re.compile(
    r"别提|不想提|不想说|不想聊|不喜欢|不再|讨厌|不爱|失恋|分手|生病|去世|离世|住院|受伤|手术|"
    r"哭|疼|伤病|压力|住址|秘密|隐私|账号|号码|密码|抖音号|身份证|死|抑郁|自杀|自残|"
    r"不舒服|不开心|不高兴|失败|没过|落榜|放弃|取消|欠钱|生气|烦|别记|忘掉|别再|别说|别问|"
    + "|".join(NEGATIVE)
)
REFLECT = re.compile(
    r"你(?:自己|最近)?(?:怎么想|怎么看|觉得|的看法|的观点|更喜欢|有什[么麼]想法|有啥想法|学到了|学会了|的想法|有什么变化|有什么感悟)|你对.{0,16}(?:看法|想法|感觉)|说说你的想法"
)
GENERAL = re.compile(
    r"(?:肥鱼[, ]*)?(?:说说你的想法|你(?:最近|自己)?(?:有什么变化|学到了什么|学会了什么|有什么感悟|有什么想法|整理了什么|有什么看法)|最近聊过什么|你又想起什么了)[呀啊呢吗?？ ]*"
)
DETAIL = re.compile(
    r"(?:第一次|首次)?(?:硬拉|深蹲|卧推|跑步|夜跑|马拉松|游泳|徒步|爬山|露营|踢球|足球|篮球|羽毛球|骑行|拍日落|画画|油画|剪视频|拍视频|弹琴|吉他|唱歌|写代码|摄影)"
)
OPEN = re.compile(
    r"(?:肥鱼[, ]*)?(?:嗨|哈喽|你好|早安|早上好|早呀|晚上好|好久不见|在吗|在不在|"
    r"随便聊聊|聊会儿天|聊点啥|聊聊天|陪我聊聊|你在想什么|在想啥|你最近在想什么|有什么想说的|你想聊什么)[呀啊嘛呢啦~!?？ ]*"
)
# Each pair expresses two possible positions, selected only with repeated evidence.
STANCES = {
    "力量训练": (
        "我挺看重训练里一点点的进步。哪怕只多做了一次，也值得高兴。",
        "我更在意练完还有没有兴致下次再来。每次都要破纪录，容易把乐趣挤掉。",
    ),
    "足球": (
        "我喜欢足球里互相配合的那一下。一脚好传球也值得记很久。",
        "我更喜欢能放松踢球的气氛。输赢可以复盘，但不必带回家。",
    ),
    "运动": (
        "我更欣赏能一直做下去的小目标。运动里有趣的部分是慢慢看见变化。",
        "我更看重节奏。给自己留出喘气的时间，也能让运动变得长久。",
    ),
    "影像创作": (
        "我更喜欢先把想法拍出来。作品有点生涩，也能留下当时真正有趣的东西。",
        "我会先留住自己喜欢的那一幕。追着播放量跑，很容易忘了最初想拍什么。",
    ),
    "绘画": (
        "我喜欢留着旧稿。把它们摊开，比盯着一张画更容易看出进步。",
        "我喜欢允许出错的画法。有时随手画两笔，反而能找回乐趣。",
    ),
    "音乐": (
        "我喜欢把同一段旋律隔一阵录一次，再听它慢慢变样。",
        "我更愿意留一首纯粹为了开心去玩的曲子。",
    ),
    "学习": (
        "我觉得能把刚学会的东西讲清楚，是很有成就感的一步。",
        "我更在意先把最卡的那一点弄明白。一次塞太多，反而很难继续。",
    ),
    "做项目": (
        "我偏爱先做个能用的小版本。真的用起来，才看得见细节。",
        "我倾向于先把最麻烦的一步拆小，给试错留点余地。",
    ),
    "户外": (
        "我喜欢途中那些没写进计划的小发现。",
        "行程里我会留一点空白，赶路太急容易错过风景。",
    ),
    "宠物": (
        "我觉得陪伴里最值得记下来的，是那些每天都不太一样的小习惯。",
        "聊到牵挂的小动物时，我会先听对方讲完，再问想不想一起想办法。",
    ),
}
STYLE = {
    "brief": (
        r"(?:请|能不能)?(?:再)?(?:说短点|简短一点|简单点|说简单点|说重点|简洁点|别说那么多)",
        r"(?:请|能不能)?(?:再)?(?:说详细点|详细点|讲详细点|详细一点|说具体点|展开讲讲|展开说说|多讲点|多说点)",
        "先说重点，再看对方想不想展开。",
        "先讲清来龙去脉，再举一个具体的例子。",
    ),
    "listen": (
        r"先听我说完|先别给建议|听我说就好|我只想让你听我说",
        r"直接给建议|帮我想办法|给我点建议|说说你的建议",
        "遇到倾诉，我会先听完再问对方需不需要建议。",
        "对方问我怎么办时，我会先给出一个能立刻试的小步骤。",
    ),
}


def topics(text):
    return [k for k, v in TOPICS.items() if re.search(v, text)]


def emotion(raw, clause):
    """Attach an explicit first-person emotion only to its nearest supported clause.

    Args:
        raw: Screened sender text.
        clause: Exact original clause identified as a memory.

    Returns:
        Feeling and signed intensity, or None for ambiguous attribution.
    """
    parts = [v.strip() for v in re.split(r"[,。!；;]", raw) if v.strip()]
    if clause not in parts or parts.count(clause) != 1:
        return None
    i = parts.index(clause)
    if re.search(
        r"他|她|朋友说|别人|同学说|不开心|不高兴|我朋友|我同学|并不|假装|难道|一点也不",
        clause,
    ):
        return None
    signals = []
    if i + 1 < len(parts):
        signals.append(parts[i + 1])
    if i == 1 and len(parts) == 2:
        signals.append(parts[0])
    if clause.startswith("我"):
        tail = re.search(
            r"(?:让我|我感到|我感觉|我真的|我特别|我太|我非常|我很|我好|我超级).{1,12}$",
            clause[1:],
        )
        if tail:
            signals.append(tail[0].removeprefix("让"))
        suffix = re.search(
            rf"(?<![不没])(?:真的太|特别|非常|超级|太|真是很)(?:{MOODS})(?:了|啊|呀)?$",
            clause,
        )
        if suffix:
            signals.append(suffix[0])
    for signal in signals:
        if found := FEELING.fullmatch(signal):
            level = (
                0.35
                if found["degree"] in ("有点", "有些")
                else 1.0
                if found["degree"] in ("特别", "真的太", "非常", "超级", "太", "极其")
                or found["end"] in ("极了", "哭了", "死了", "得不得了")
                else 0.65
            )
            return found["label"], level if found["label"] in POSITIVE else -level
    return None


def learn(db, owner, text, now):
    day = datetime.fromtimestamp(now).date().isoformat()
    for axis, (a, b, _, _) in STYLE.items():
        direction = 1 if re.fullmatch(a, text) else -1 if re.fullmatch(b, text) else 0
        if direction:
            db.execute(
                """INSERT INTO mind_feedback VALUES(?,?,?,?,?)
            ON CONFLICT(owner,axis,day) DO UPDATE SET direction=excluded.direction,at=excluded.at""",
                (owner, axis, day, direction, now),
            )
            db.execute(
                "DELETE FROM mind_feedback WHERE owner=? AND at<?",
                (owner, now - 90 * DAY),
            )
            break


def styles(db, owner, now):
    result = {}
    for axis, (_, _, positive, negative) in STYLE.items():
        rows = db.execute(
            """SELECT direction, at FROM mind_feedback WHERE owner=? AND axis=? AND at BETWEEN ? AND ? ORDER BY at DESC""",
            (owner, axis, now - 90 * DAY, now),
        ).fetchall()
        if not rows:
            continue
        # A current request overrides history. Old feedback has a 14-day half-life.
        score = sum(x["direction"] * 2 ** ((x["at"] - now) / (14 * DAY)) for x in rows)
        if now - rows[0]["at"] < DAY:
            score = rows[0]["direction"]
        if abs(score) < 0.12:
            continue
        result[axis] = (positive if score > 0 else negative, len(rows), rows[0]["at"])
    return result


def _active(store, owner, now):
    rows = store.db.execute(
        """SELECT m.id,m.text,m.kind,m.state_key,m.reinforced,m.occurred,m.importance,m.confirmations,m.pinned,
        a.feeling,coalesce(a.weight,0) weight,r.topic,r.at rested,h.last last_hit,u.at last_use
        FROM memories m LEFT JOIN mind_emotion a ON a.mid=m.id
        LEFT JOIN mind_rest r ON r.mid=m.id AND r.owner=m.owner
        LEFT JOIN qq_hits h ON h.mid=m.id AND h.owner=m.owner
        LEFT JOIN mind_used u ON u.mid=m.id
        WHERE m.owner=? AND m.status='active' AND m.reinforced BETWEEN ? AND ?
        ORDER BY m.reinforced DESC,m.id DESC LIMIT 320""",
        (owner, now - 90 * DAY, now),
    ).fetchall()
    active = {}
    blocked = set()
    for row in rows:
        if store.strength(row, now) < 0.04:
            continue
        r = dict(row)
        labels = topics(r["text"])
        r["cue"] = labels[0] if labels else None
        if (r["last_use"] or 0) > now - 7 * DAY or (
            (r["weight"] < 0 or AVOID.search(r["text"]))
            and (r["kind"] == "preference" or now - r["reinforced"] < 7 * DAY)
        ):
            blocked.update(labels)
        active[r["id"]] = r
    for r in active.values():
        r["blocked"] = r["cue"] in blocked
    return active


def _eligible(r, now):
    # Only ordinary leisure activities can be offered without a direct question.
    return (
        r["kind"] in ("episode", "preference")
        and r["state_key"] not in ("name", "city", "douyin", "job", "birthday")
        and r["weight"] >= 0
        and not AVOID.search(r["text"])
        and not re.search(
            r"不|没|别|伤|病|痛|丢|输|被|讨厌|害怕|事故|难过|但是|不过|隐私|(?:\d[\s-]*){7,}",
            r["text"],
        )
        and not r["blocked"]
        and r["cue"] not in (None, "学习", "宠物")
        and 6 * 3600 <= now - r["reinforced"] <= 45 * DAY
        and now - (r["last_use"] or 0) >= 7 * DAY
    )


def _night(now):
    here = datetime.fromtimestamp(now)
    cut = here.replace(hour=3, minute=0, second=0, microsecond=0)
    if here < cut:
        cut -= timedelta(days=1)
    return cut.timestamp()


def process(store, owner, *, manual=False):
    """Rebuild the consolidation index and prepare at most one private thought.

    Args:
        store: Open local QQ store. The caller holds a write transaction.
        owner: Exact hashed conversation.
        manual: Include today's new turns without changing idle-time limits.

    Returns:
        Whether a cycle ran and whether a candidate was picked.
    """
    db = store.db
    now = store.clock()
    p = store.profile(owner)
    if p["paused"]:
        return False, False
    db.execute("INSERT OR IGNORE INTO mind_state(owner) VALUES(?)", (owner,))
    state = db.execute("SELECT * FROM mind_state WHERE owner=?", (owner,)).fetchone()
    cut = _night(now)
    rest = manual or (state["slept"] < cut and now - p["last"] >= 1800)
    rows = _active(store, owner, now)
    if rest:
        db.execute("DELETE FROM mind_rest WHERE owner=?", (owner,))
        links = []
        for mid, r in rows.items():
            if (
                r["state_key"] in ("city", "name", "douyin", "birthday", "job")
                or r["kind"] == "working"
            ):
                continue
            if not manual and r["reinforced"] > cut:
                continue
            found = topics(r["text"])
            if found:
                links.append((owner, mid, found[0], now))
        db.executemany("INSERT INTO mind_rest VALUES(?,?,?,?)", links)
        db.execute("UPDATE mind_state SET slept=? WHERE owner=?", (now, owner))
        rows = _active(store, owner, now)
    pending = rows.get(state["pending"])
    if pending and now - state["picked"] <= 2 * DAY and _eligible(pending, now):
        return rest, False
    if state["pending"]:
        db.execute("UPDATE mind_state SET pending=NULL WHERE owner=?", (owner,))
    if (
        not state["enabled"]
        or now - state["surfaced"] < DAY
        or now - p["last"] < 6 * 3600
        or not db.execute(
            "SELECT 1 FROM social_scope WHERE owner=? AND room=''", (owner,)
        ).fetchone()
    ):
        return rest, False
    choices = [
        r
        for r in rows.values()
        if _eligible(r, now) and now - (r["last_hit"] or 0) >= 6 * 3600
    ]
    if not choices:
        return rest, False
    chosen = max(
        choices,
        key=lambda r: (
            not r["last_use"],
            r["weight"] + 0.25 * min(3, r["confirmations"]) + store.strength(r, now),
            r["reinforced"],
        ),
    )
    db.execute(
        "UPDATE mind_state SET pending=?,picked=? WHERE owner=?",
        (chosen["id"], now, owner),
    )
    return rest, True


def maintain(store):
    """Run one local, restart-safe pass without sending messages or calling an LLM."""
    now = store.clock()
    candidates = store.db.execute(
        """SELECT p.owner FROM qq_people p LEFT JOIN mind_state s USING(owner)
         WHERE p.paused=0 AND p.last>0 AND p.last<=? AND (
         coalesce(s.slept,0)<? OR (s.enabled=1 AND p.last<=? AND coalesce(s.surfaced,0)<? AND s.picked<?
           AND EXISTS (SELECT 1 FROM social_scope c WHERE c.owner=p.owner AND c.room='')))
         AND EXISTS(SELECT 1 FROM memories m WHERE m.owner=p.owner AND m.status='active' AND m.reinforced>=?)
         ORDER BY coalesce(s.slept,0)""",
        (
            now - 1800,
            _night(now),
            now - 21600,
            now - DAY,
            now - 2 * DAY,
            now - 90 * DAY,
        ),
    ).fetchall()
    counts = [0, 0]
    for row in candidates:
        with store.db:
            store.db.execute("BEGIN IMMEDIATE")
            done, picked = process(store, row[0])
            counts[0] += done
            counts[1] += picked
    return tuple(counts)


def bundles(rows, now):
    """Derive summaries and revisable stances from surviving source IDs only."""
    groups = {}
    for row in rows.values():
        if row["topic"] in STANCES:
            groups.setdefault(row["topic"], []).append(row)
    result = []
    for topic, items in groups.items():
        if len(items) < 2:
            continue
        days = {}
        for r in items:
            day = datetime.fromtimestamp(r["reinforced"]).date()
            # Only the strongest signal per date counts, with a slight recency bias.
            x = r["weight"]
            if not x and r["kind"] == "preference":
                x = -0.35 if AVOID.search(r["text"]) else 0.25
            if day not in days or abs(days[day]) < abs(x):
                days[day] = x
        score = sum(
            x * 2 ** (-(datetime.fromtimestamp(now).date() - day).days / 21)
            for day, x in days.items()
        )
        stance = ""
        if len(days) >= 2 and any(days.values()):
            if abs(score) < 0.15:
                stance = (
                    f"说到{topic}，我还在权衡。既有值得坚持的地方，也要给自己留点余地。"
                )
            else:
                stance = STANCES[topic][int(score < 0)]
        summary = f"在 {len(days)} 天里，{len(items)} 条记录提到了{topic}。"
        for fragment in (
            "周末",
            "晚上",
            "早上",
            "下班",
            "朋友",
            "第一次",
            "比赛",
            "终于",
        ):
            if sum(fragment in r["text"] for r in items) >= 2:
                summary += f"其中反复出现了「{fragment}」。"
                break
        details = list(
            dict.fromkeys(
                d.group() for r in reversed(items) if (d := DETAIL.search(r["text"]))
            )
        )
        if details:
            summary += "提到过" + "、".join(details[:3]) + "。"
        feelings = [r["feeling"] for r in reversed(items) if r["feeling"]]
        if feelings:
            if len(feelings) > 1 and feelings[0] != feelings[-1]:
                summary += f"较早提到{feelings[0]}，后来提到{feelings[-1]}。"
            else:
                summary += f"其中有过{feelings[-1]}的感受。"
        result.append(
            dict(
                topic=topic,
                summary=summary,
                opinion=stance,
                at=items[0]["rested"],
                ids=[r["id"] for r in items],
            )
        )
    return result


def settings(store, owner, action):
    """Apply a private control under the caller's transaction."""
    db = store.db
    if store.profile(owner)["paused"]:
        return "当前会话已暂停。"
    if action == "整理":
        process(store, owner, manual=True)
        return "已整理本会话。没有修改原话，也不会发送 QQ 消息。"
    if action in ("关闭主动回忆", "开启主动回忆"):
        value = int(action == "开启主动回忆")
        db.execute(
            """INSERT INTO mind_state(owner,enabled) VALUES(?,?)
            ON CONFLICT(owner) DO UPDATE SET enabled=excluded.enabled, pending=NULL""",
            (owner, value),
        )
        return "已" + action + "。"
    raise ValueError("Unsupported reflection action")


def context(store, scope, query, exclude, *, fresh):
    """Supply local inferences separately from quoted facts, never as new evidence."""
    db = store.db
    now = store.clock()
    owner = scope.key
    data = {}
    feedback = styles(db, owner, now)
    if feedback:
        data["交流倾向"] = [x[0] for x in feedback.values()]
    wanted = topics(query)
    asking = REFLECT.search(query)
    opened = OPEN.fullmatch(query)
    general = GENERAL.fullmatch(query)
    if not (wanted or general or opened):
        return data, feedback
    rows = _active(store, owner, now)
    related = [
        b
        for b in bundles(rows, now)
        if not set(exclude).intersection(b["ids"])
        and (b["topic"] in wanted or (not wanted and general))
    ]
    if related and (asking or not AVOID.search(query)):
        picked = next((b for b in related if b["opinion"]), related[0])
        if not scope.group:
            data["睡眠整理的线索"] = picked["summary"]
        if picked["opinion"] and (asking or not AVOID.search(query)):
            data["肥鱼暂时的看法"] = picked["opinion"]
    if (
        not opened
        or not fresh
        or scope.group
        or store.profile(owner)["mood"] in NEGATIVE + ("累", "烦躁", "沮丧")
    ):
        return data, feedback
    s = db.execute(
        "SELECT * FROM mind_state WHERE owner=? AND enabled=1", (owner,)
    ).fetchone()
    if (
        not s
        or not s["pending"]
        or now - s["surfaced"] < DAY
        or now - s["picked"] > 2 * DAY
    ):
        return data, feedback
    row = rows.get(s["pending"])
    if not row or not _eligible(row, now) or row["id"] in exclude:
        return data, feedback
    # Never replay the source text on a greeting. Prompt with a general topic only.
    detail = DETAIL.search(row["text"])
    data["闲聊时可自然带起的话题"] = dict(
        话题=detail.group() if detail else row["cue"],
        上次提及=str(datetime.fromtimestamp(row["reinforced"]).date()),
    )
    db.execute(
        "UPDATE mind_state SET pending=NULL,surfaced=? WHERE owner=?", (now, owner)
    )
    db.execute("INSERT OR REPLACE INTO mind_used VALUES(?,?)", (row["id"], now))
    return data, feedback


def graph(store, owner):
    """Build a privacy-scoped graph for the authenticated local console."""
    db = store.db
    now = store.clock()
    meta = db.execute(
        """SELECT p.paused,p.label,s.* FROM qq_people p LEFT JOIN mind_state s ON s.owner=p.owner
        WHERE p.owner=?""",
        (owner,),
    ).fetchone()
    group = meta["label"].startswith("群")
    out = dict(
        is_group=group,
        nodes=[],
        edges=[],
        hits=[],
        slept=meta["slept"] or 0,
        enabled=meta["enabled"] != 0,
    )
    if meta["paused"]:
        return out
    rows = _active(store, owner, now)
    records = bundles(rows, now)
    nodes = {}
    edges = {}

    def put(key, kind, text, detail, at=0, mid=None):
        # Negative IDs never collide with actual source IDs.
        if key not in nodes:
            nodes[key] = dict(
                id=key, kind=kind, text=text, detail=detail, at=at, mid=mid
            )
        return key

    def link(a, b, why):
        edges[a, b] = dict(a=a, b=b, relation=why)

    def source(mid):
        r = rows[mid]
        detail = r["text"]
        return put(mid, "personal", detail[:14], detail, r["reinforced"], mid)

    root = put(
        -1,
        "self",
        "肥鱼的成长",
        "点一个节点看它从哪件事来。看法会随新经历改变，不能当作对方说过的事实。",
    )
    for i, r in enumerate([r for r in rows.values() if r["feeling"]][:12]):
        k = put(
            -100 - i,
            "emotion",
            r["feeling"]
            + " · "
            + (
                "强"
                if abs(r["weight"]) > 0.8
                else "中"
                if abs(r["weight"]) > 0.5
                else "轻"
            ),
            f"当时表达过{r['feeling']}。这条记忆的重要度为 {r['importance']:.0%}，衰减更慢。不能据此判断现在的心情。",
            r["reinforced"],
        )
        link(k, source(r["id"]), "当时的感受")
        link(root, k, "情绪印象")
    for b in records:
        offset = list(TOPICS).index(b["topic"])
        k = put(-200 - offset, "sleep", b["topic"] + " · 整理", b["summary"], b["at"])
        link(root, k, "睡眠整理")
        for mid in b["ids"][:10]:
            link(k, source(mid), "整理来源")
        if b["opinion"]:
            stance = put(
                -300 - offset, "opinion", b["topic"] + " · 看法", b["opinion"], b["at"]
            )
            link(stance, k, "依据")
            link(root, stance, "当前倾向")
    if not records:
        k = put(
            -2,
            "sleep",
            "睡眠整理",
            "还没有同一话题的两条有效记录。每日凌晨 3 点后，空闲时会整理近 90 天的经历。",
            out["slept"],
        )
        link(root, k, "等待积累")
    for i, (axis, (text, count, at)) in enumerate(styles(db, owner, now).items()):
        k = put(
            -400 - i,
            "opinion",
            "表达方式" if axis == "brief" else "倾听方式",
            text + f" 依据当前会话 {count} 天的明确反馈。",
            at,
        )
        link(root, k, "相处方式")
    pending = rows.get(meta["pending"])
    if (
        not group
        and pending
        and _eligible(pending, now)
        and now - meta["picked"] <= 2 * DAY
    ):
        k = put(
            -3,
            "thought",
            "想起了"
            + (
                detail.group()
                if (detail := DETAIL.search(pending["text"]))
                else pending["cue"]
            ),
            "下次私聊轻松开场时，可以顺口聊起这个话题。只提供话题和日期，不会自动发消息。",
            meta["picked"],
        )
        link(k, source(pending["id"]), "想起的事")
        link(root, k, "待闲聊")
    elif not group:
        k = put(
            -3,
            "thought",
            "主动回忆",
            "私聊空闲 6 小时后，从过去的轻松话题中挑选一件。每天最多提供一次。"
            if out["enabled"]
            else "主动回忆已关闭。",
            0,
        )
        link(root, k, "空闲时")
    used = sorted(
        (r for r in rows.values() if r["last_use"]), key=lambda r: -r["last_use"]
    )[:2]
    for i, r in enumerate(used):
        k = put(
            -500 - i,
            "thought",
            "曾想起" + (r["cue"] or "一件往事"),
            "这个话题曾供聊天模型参考。是否在回复里提起，由当时的对话决定。",
            r["last_use"],
        )
        link(k, source(r["id"]), "来源")
        link(root, k, "曾联想")
    out.update(nodes=list(nodes.values()), edges=list(edges.values()))
    return out
