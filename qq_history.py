"""Read-only projections of the current private QQ conversation for the console."""

from collections import defaultdict
from contextlib import closing
from datetime import datetime, timedelta, timezone
import hashlib
import json
import re
import sqlite3

from memorynet.qq import SENSITIVE, UNSAFE, Scope, clean


LOCAL = timezone(timedelta(hours=8))
STAMP = re.compile(
    r"\nCurrent datetime: (\d{4}-\d{2}-\d{2} \d{2}:\d{2}) \(CST\), Weekday: \w+</system_reminder>$"
)
HIDE = re.compile(
    r"别记|不.{0,3}记|忘掉|忘记|删除|清空|别存|别保存|^/|[<>]|"
    r"\b(?:[a-z]:[\\/]|file:|data:image/|sk-)|[0-9]{5,}|"
    r"system_reminder|appsecret|验证码|登录码|安全码|口令|密[码钥]|二次验证|解封|实名",
    re.I,
)


def visible_text(text):
    if not isinstance(text, str) or not text.strip() or len(text) > 6000:
        return ""
    normalized = clean(text)
    if (
        SENSITIVE.search(normalized)
        or UNSAFE.search(normalized)
        or HIDE.search(normalized)
    ):
        return ""
    return text.strip()


def _private_history(owner, history, launcher):
    """Select the verified chat by full scope, never by masked display name."""
    match = re.search(
        r'(?im)^set "BOT_QQ=([1-9]\d+)"\s*$', launcher.read_text(encoding="utf-8-sig")
    )
    if not match:
        return None
    with closing(
        sqlite3.connect(history.as_uri() + "?mode=ro", uri=True, timeout=0.25)
    ) as chat:
        for cid, platform, user in chat.execute(
            """SELECT conversation_id,platform_id,user_id FROM conversations
               WHERE user_id LIKE '%:FriendMessage:%' ORDER BY updated_at DESC LIMIT 100"""
        ):
            prefix = str(platform) + ":FriendMessage:"
            sender = user.removeprefix(prefix)
            if (
                sender == match[1]
                or not user.startswith(prefix)
                or not re.fullmatch("[1-9][0-9]{0,21}", sender)
            ):
                continue
            scope = Scope(platform, match[1], sender)
            if scope.key != owner:
                continue
            row = chat.execute(
                """SELECT content FROM conversations WHERE conversation_id=?
                AND platform_id=? AND user_id=? AND length(content)<16000000""",
                (cid, platform, user),
            ).fetchone()
            if row:
                turns = json.loads(row[0])
                if isinstance(turns, list):
                    return scope, turns
            return None
    return None


def _dialogues(scope, turns, start, end):
    """Keep just user text, embedded image references and the final visible answer."""
    by_minute = defaultdict(list)
    current = None
    for turn in turns:
        if not isinstance(turn, dict):
            current = None
            continue
        body = turn.get("content")
        if turn.get("role") != "user":
            if (
                current is not None
                and turn.get("role") == "assistant"
                and not turn.get("tool_calls")
            ):
                if isinstance(body, list):
                    body = "\n".join(
                        p["text"]
                        for p in body
                        if isinstance(p, dict)
                        and p.get("type") == "text"
                        and isinstance(p.get("text"), str)
                    )
                if body:
                    current["reply"] = visible_text(body)
            continue
        current = None
        if (
            not isinstance(body, list)
            or len(body) < 2
            or not all(isinstance(p, dict) for p in body)
        ):
            continue
        meta = body[1].get("text")
        if not isinstance(meta, str) or not meta.startswith(
            f"<system_reminder>User ID: {scope.sender}, Nickname: "
        ):
            continue
        stamp = STAMP.search(meta)
        if not stamp:
            continue
        try:
            at = int(datetime.fromisoformat(stamp[1]).replace(tzinfo=LOCAL).timestamp())
        except ValueError:
            continue
        if at // 60 < start or at > end:
            continue
        images = [p.get("image_url") for p in body[2:] if p.get("type") == "image_url"]
        raw = (
            body[0].get("text")
            if body[0].get("type") == "text" and (len(body) == 2 or images)
            else None
        )
        current = dict(message=visible_text(raw), reply="", images=images)
        by_minute[at // 60].append(current)
    return by_minute


def _attach(event, dialogue, pictures):
    if event.get("redacted"):
        return
    message = dialogue["message"]
    if not message:
        event["unavailable"] = "原文包含隐私信息或无法安全展示。"
        return
    event["source"] = "对话上下文"
    if message != "[图片]":
        event["message"] = message
    if dialogue["reply"]:
        event["reply"] = dialogue["reply"]
    if event["kind"] == "image":
        for obj in dialogue["images"][:4]:
            url = obj.get("url") if isinstance(obj, dict) else obj
            if not isinstance(url, str) or len(url) > 4_000_000:
                continue
            if not re.fullmatch(
                r"data:image/(?:jpeg|png|webp);base64,[a-zA-Z0-9+/]+=*", url
            ):
                continue
            key = hashlib.sha256(url.encode()).hexdigest()
            pictures[key] = url
            event.setdefault("pictures", []).append(key)
    elif event["kind"] == "text":
        if re.fullmatch(r"\d{1,4}", message):
            event.update(title="数字消息", result="没有可保存的自述")
        elif re.search(r"[?？]|哪些|什么|怎么|为啥|为什么|多少|是谁|[吗呢]$", message):
            event.update(kind="question", title="提问", result="提问未存为个人事实")


def _earlier_summaries(folder, scope, events):
    """Match an older receipt to a unique, nearby sender outline, never a reply."""
    missing = [
        e
        for e in events
        if e["kind"] == "text"
        and not e.get("source")
        and not e.get("unavailable")
        and not e.get("redacted")
    ]
    if not missing:
        return
    pattern = re.compile(
        r"^\[(\d\d:\d\d:\d\d\.\d{3})\] \[Core\] \[INFO\] \[core\.event_bus:\d+\]: "
        r"\[default\] \["
        + re.escape(scope.platform)
        + r"\(aiocqhttp\)\] [^/\r\n]*/"
        + re.escape(scope.sender)
        + r": (.+)$"
    )
    candidates = []
    days = {datetime.fromtimestamp(e["at"], LOCAL).date() for e in missing}
    for file in [
        folder / "astrbot.out.log",
        *sorted(folder.glob("recover-*.out.log"))[-3:],
    ]:
        try:
            info = file.stat()
            day = datetime.fromtimestamp(info.st_mtime, LOCAL).date()
            if day not in days or file.is_symlink():
                continue
            with file.open("rb") as f:
                f.seek(max(0, info.st_size - 1_000_000))
                lines = re.sub(
                    r"\x1b\[[\d;]*m", "", f.read(1_000_000).decode("utf-8", "replace")
                ).splitlines()
        except OSError:
            continue
        # Only the current boot and last calendar day in this file are dated.
        previous = "24:00:00"
        for line in reversed(lines):
            if not re.match(r"^\[\d\d:\d\d:\d\d\.\d{3}\] \[Core\]", line):
                continue
            if line[1:9] > previous or "[core.core_lifecycle:163]" in line:
                break
            previous = line[1:9]
            match = pattern.fullmatch(line)
            if match and match[2].strip():
                try:
                    when = datetime.strptime(match[1], "%H:%M:%S.%f").time()
                except ValueError:
                    continue
                candidates.append(
                    (datetime.combine(day, when, LOCAL).timestamp(), match[2].strip())
                )
    for event in missing:
        nearby = [
            (event["at"] - ts, s) for ts, s in candidates if abs(event["at"] - ts) < 1
        ]
        if len(nearby) != 1 or not 0 <= nearby[0][0] <= 0.35:
            continue
        raw = visible_text(nearby[0][1])
        if raw and len(raw) <= 600 and not re.search(r"[\[\]\x00-\x1f]", raw):
            event.update(message=raw, source="本机日志摘要（按时间匹配）")


def enrich_activity(events, owner, now, history, launcher, pictures, log_folder=None):
    try:
        found = _private_history(owner, history, launcher)
    except (OSError, ValueError, sqlite3.Error):
        return events
    if not found:
        return events
    scope, turns = found
    minutes = defaultdict(list)
    for event in reversed(events):
        minutes[int(event["at"] // 60)].append(event)
    chats = _dialogues(scope, turns, min(minutes), now)
    # Preserve the real sequence even for mixed image and text turns within a minute.
    timeline = []
    for minute in sorted(set(minutes) | set(chats)):
        group = minutes[minute]
        dialogues = chats[minute]
        texts = [d for d in dialogues if not d["images"]]
        matches = len(group) == len(texts) and all(d["message"] for d in texts)
        if not matches:
            timeline.extend(group)
            if texts:
                for event in group:
                    event["unavailable"] = "这一分钟的记录无法逐条核对，已隐藏原文。"
        index = 0
        for dialogue in dialogues:
            if dialogue["images"]:
                event = dict(
                    at=minute * 60,
                    kind="image",
                    title="图片消息",
                    saved=[],
                    result="图片仅参与对话，未写入长期记忆",
                )
            elif matches:
                event = group[index]
                index += 1
            else:
                continue
            _attach(event, dialogue, pictures)
            timeline.append(event)
    result = timeline[::-1][:16]
    if log_folder:
        _earlier_summaries(log_folder, scope, result)
    return result
