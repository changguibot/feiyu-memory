from __future__ import annotations

import json
import math
import re
import sqlite3
from contextlib import nullcontext
from datetime import datetime, timezone


# Deliberately small vocabulary, not an embedding model or general Chinese NLP.
CONCEPTS = {
    "pet": ("宠物", "养猫", "养狗", "猫咪", "狗狗", "小猫", "小狗"),
    "coffee": ("咖啡", "拿铁", "美式"),
    "travel": ("旅游", "旅行", "出游"),
    "food": ("吃饭", "饮食", "口味"),
    "project": ("项目", "工程", "任务"),
    "editor": ("代码编辑器", "编程工具", "编辑器", "vs code", "vscode"),
    "birthday": ("生日", "出生日期", "出生年月"),
}
STOP = {"什么", "怎么", "可以", "是否", "现在", "一个", "我的", "你的", "之前", "最近", "还是", "时候", "喜欢", "我喜", "欢的", "使用", "用户"}
HALF_LIVES = {"episode": 90, "fact": 365, "preference": 180, "working": 7, "summary": 180}


def timestamp(value=None):
    if value is None:
        return datetime.now(timezone.utc).timestamp()
    if isinstance(value, (float, int)):
        return float(value)
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.timestamp()


def tokenize(text):
    text = text.lower()
    terms = set()
    for word in re.findall(r"[a-zA-Z0-9_]+|[\u4e00-\u9fff]+", text.lower()):
        if re.fullmatch(r"[a-z0-9_]+", word):
            terms.add(word)
        else:
            terms.update(word[i:i + 2] for i in range(len(word) - 1) if word[i:i + 2] not in STOP)
    for concept, words in CONCEPTS.items():
        if any(word in text for word in words):
            terms.add("concept:" + concept)
    return terms


class MemoryStore:
    def __init__(self, path=":memory:"):
        self.db = sqlite3.connect(str(path))
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS sources(
            id INTEGER PRIMARY KEY, owner TEXT NOT NULL, text TEXT NOT NULL, occurred REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS memories(
            id INTEGER PRIMARY KEY AUTOINCREMENT, owner TEXT NOT NULL, text TEXT NOT NULL, kind TEXT NOT NULL,
            tags TEXT NOT NULL, entities TEXT NOT NULL, state_key TEXT, occurred REAL NOT NULL,
            reinforced REAL NOT NULL, importance REAL NOT NULL, confidence REAL NOT NULL,
            origin TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'active', pinned INTEGER NOT NULL DEFAULT 0,
            confirmations INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS provenance(
            memory_id INTEGER REFERENCES memories(id) ON DELETE CASCADE,
            source_id INTEGER REFERENCES sources(id) ON DELETE CASCADE,
            PRIMARY KEY(memory_id, source_id));
        CREATE INDEX IF NOT EXISTS provenance_source ON provenance(source_id);
        CREATE TABLE IF NOT EXISTS terms(
            owner TEXT NOT NULL, term TEXT NOT NULL,
            memory_id INTEGER REFERENCES memories(id) ON DELETE CASCADE,
            PRIMARY KEY(owner, term, memory_id));
        CREATE TABLE IF NOT EXISTS edges(
            a INTEGER REFERENCES memories(id) ON DELETE CASCADE,
            b INTEGER REFERENCES memories(id) ON DELETE CASCADE,
            relation TEXT NOT NULL, PRIMARY KEY(a,b,relation));
        CREATE INDEX IF NOT EXISTS edges_b ON edges(b);
        CREATE INDEX IF NOT EXISTS memory_state ON memories(owner,state_key,occurred);
        CREATE TABLE IF NOT EXISTS index_metadata(key TEXT PRIMARY KEY, value TEXT NOT NULL);
        """)
        version = self.db.execute("SELECT value FROM index_metadata WHERE key='tokenizer'").fetchone()
        if not version or version[0] != '3':
            with self.db:
                self.db.execute("DELETE FROM terms")
                for row in self.db.execute("SELECT id,owner,text,tags,entities FROM memories").fetchall():
                    words = tokenize(' '.join([row['text'], *json.loads(row['tags']), *json.loads(row['entities'])]))
                    self.db.executemany("INSERT INTO terms VALUES(?,?,?)", [(row['owner'], word, row['id']) for word in words])
                self.db.execute("INSERT OR REPLACE INTO index_metadata VALUES('tokenizer','3')")
        self.db.commit()

    def close(self):
        self.db.close()

    def _write(self):
        # Respect an outer transaction that groups a source, memory and its links.
        return nullcontext() if self.db.in_transaction else self.db

    def add_source(self, text, *, owner="user", at=None):
        with self._write():
            return self.db.execute("INSERT INTO sources(owner,text,occurred) VALUES(?,?,?)", (owner, text, timestamp(at))).lastrowid

    def add_memory(self, text, *, source_ids, owner="user", kind="fact", tags=(), entities=(),
                   state_key=None, at=None, importance=0.5, confidence=1.0, origin="explicit", pinned=False,
                   auto_link=True):
        if kind not in HALF_LIVES or origin not in ("explicit", "inferred", "summary"):
            raise ValueError("Invalid kind or origin")
        if not 0 <= importance <= 1 or not 0 <= confidence <= 1:
            raise ValueError("Importance/confidence must be in [0,1]")
        if not source_ids:
            raise ValueError("Every memory needs provenance")
        for sid in source_ids:
            source = self.db.execute("SELECT owner FROM sources WHERE id=?", (sid,)).fetchone()
            if not source or source["owner"] != owner:
                raise ValueError("Source must exist and belong to the same owner")
        t = timestamp(at)
        with self._write():
            mid = self.db.execute("""INSERT INTO memories(owner,text,kind,tags,entities,state_key,occurred,
                reinforced,importance,confidence,origin,pinned) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                (owner, text, kind, json.dumps(list(tags), ensure_ascii=False), json.dumps(list(entities), ensure_ascii=False),
                 state_key, t, t, importance, confidence, origin, int(pinned))).lastrowid
            self.db.executemany("INSERT INTO provenance VALUES(?,?)", [(mid, sid) for sid in set(source_ids)])
            terms = tokenize(" ".join([text, *tags, *entities]))
            self.db.executemany("INSERT INTO terms VALUES(?,?,?)", [(owner, term, mid) for term in terms])
            if state_key and origin == "explicit":
                self._refresh_state(owner, state_key)
            if auto_link and entities:
                known = set(entities)
                existing = self.db.execute("SELECT id,entities FROM memories WHERE owner=? AND id<>?", (owner, mid))
                for row in existing:
                    if known.intersection(json.loads(row["entities"])):
                        self.db.execute("INSERT OR IGNORE INTO edges VALUES(?,?,?)", (row["id"], mid, "shared_entity"))
        return mid

    def _refresh_state(self, owner, key):
        rows = self.db.execute("""SELECT id FROM memories WHERE owner=? AND state_key=? AND origin='explicit'
            ORDER BY occurred DESC,id DESC""", (owner, key)).fetchall()
        for i, row in enumerate(rows):
            self.db.execute("UPDATE memories SET status=? WHERE id=?", ("active" if i == 0 else "superseded", row["id"]))

    def link(self, a, b, relation="related"):
        aa, bb = self.get(a), self.get(b)
        if aa is None or bb is None or aa["owner"] != bb["owner"]:
            raise ValueError("Links require two memories belonging to the same owner")
        with self._write():
            if relation == "manual":
                if a == b:
                    raise ValueError("请选择另一个节点")
                self.db.execute("""INSERT INTO edges(a,b,relation) SELECT ?,?,'manual'
                    WHERE NOT EXISTS (SELECT 1 FROM edges WHERE (a=? AND b=?) OR (a=? AND b=?))""",
                    (min(a, b), max(a, b), a, b, b, a))
            else:
                self.db.execute("INSERT OR IGNORE INTO edges VALUES(?,?,?)", (a, b, relation))

    def get(self, mid):
        row = self.db.execute("SELECT * FROM memories WHERE id=?", (mid,)).fetchone()
        return dict(row) if row else None

    def strength(self, memory, now=None):
        if memory["pinned"]:
            return 1.0
        days = max(0, (timestamp(now) - memory["reinforced"]) / 86400)
        half_life = HALF_LIVES[memory["kind"]] * (0.5 + 1.5 * memory["importance"])
        half_life *= 1 + 0.25 * min(memory["confirmations"], 4)
        return (0.25 + 0.75 * memory["importance"]) * 2 ** (-days / half_life)

    def confirm(self, mid, source_id, *, at=None):
        memory = self.get(mid)
        source = self.db.execute("SELECT owner FROM sources WHERE id=?", (source_id,)).fetchone()
        if not memory or not source or source["owner"] != memory["owner"] or memory["origin"] != "explicit":
            raise ValueError("Confirmation requires an explicit memory and a new user source")
        if self.db.execute("SELECT 1 FROM provenance WHERE memory_id=? AND source_id=?", (mid, source_id)).fetchone():
            return False
        with self._write():
            self.db.execute("INSERT INTO provenance VALUES(?,?)", (mid, source_id))
            self.db.execute("UPDATE memories SET reinforced=MAX(reinforced,?),confirmations=confirmations+1 WHERE id=?", (timestamp(at), mid))
        return True

    def retrieve(self, query, *, owner="user", now=None, top_k=5, char_budget=900,
                 candidate_limit=32, graph_budget=12, historical=False, min_strength=0.04, context=None):
        if min(top_k, char_budget, candidate_limit, graph_budget) < 0:
            raise ValueError("Budgets must be non-negative")
        terms = sorted(tokenize(query))
        concepts = [term for term in terms if term.startswith('concept:')]
        total = self.db.execute("SELECT COUNT(*) FROM memories WHERE owner=?", (owner,)).fetchone()[0]
        stats = {"total_memories": total, "seed_candidates": 0, "graph_candidates": 0, "bodies_loaded": 0,
                 "returned": 0, "returned_chars": 0, "candidate_limit": candidate_limit, "graph_budget": graph_budget}
        if not terms or not top_k or not candidate_limit:
            return {"memories": [], "stats": stats}
        marks = ",".join("?" for _ in terms)
        t = timestamp(now)
        def eligible(alias):
            context_sql = ''
            context_params = []
            for key, value in (context or {}).items():
                context_sql += f' AND EXISTS(SELECT 1 FROM memory_context cx WHERE cx.memory_id={alias}.id AND cx.key=? AND cx.value=?)'
                context_params.extend((key, value))
            if historical:
                # Return original evidence rather than both summaries and their inputs.
                return f"{alias}.occurred<=? AND {alias}.kind<>'summary'" + context_sql, [t, *context_params]
            return f"""{alias}.occurred<=? AND {alias}.status IN ('active','superseded') AND (
                {alias}.state_key IS NULL OR {alias}.origin<>'explicit' OR NOT EXISTS (
                    SELECT 1 FROM memories newer WHERE newer.owner={alias}.owner
                    AND newer.state_key={alias}.state_key AND newer.origin='explicit'
                    AND newer.occurred<=? AND (newer.occurred>{alias}.occurred OR
                    (newer.occurred={alias}.occurred AND newer.id>{alias}.id))))""" + context_sql, [t, t, *context_params]
        allowed, allowed_params = eligible("m")
        # Candidate selection uses postings; no full memory bodies enter the answer context.
        seeds = self.db.execute(f"""SELECT t.memory_id,COUNT(*) AS hits, SUM(CASE WHEN t.term LIKE 'concept:%' THEN 1 ELSE 0 END) AS concept_hits FROM terms t JOIN memories m ON m.id=t.memory_id
            WHERE t.owner=? AND t.term IN ({marks}) AND {allowed}
            GROUP BY t.memory_id HAVING (? = 0 OR concept_hits > 0)
            ORDER BY concept_hits DESC,hits DESC,m.occurred DESC,t.memory_id DESC LIMIT ?""",
            (owner, *terms, *allowed_params, len(concepts), candidate_limit)).fetchall()
        rows, scores, reasons = {}, {}, {}
        for seed in seeds:
            mid = seed["memory_id"]
            rows[mid] = self.get(mid)
            scores[mid] = (seed["hits"] + 2 * seed["concept_hits"]) / math.sqrt(len(terms))
            reasons[mid] = "直接匹配"
        stats["seed_candidates"] = len(rows)
        if rows and graph_budget:
            seed_ids = list(rows)
            seed_marks = ",".join("?" for _ in seed_ids)
            allowed_a, params_a = eligible("ma")
            allowed_b, params_b = eligible("mb")
            neighbors = self.db.execute(f"""SELECT e.a,e.b,e.relation FROM edges e
                JOIN memories ma ON ma.id=e.a JOIN memories mb ON mb.id=e.b
                WHERE (e.a IN ({seed_marks}) OR e.b IN ({seed_marks})) AND ma.owner=? AND mb.owner=?
                AND {allowed_a} AND {allowed_b}
                ORDER BY CASE WHEN e.relation='reason' THEN 0 ELSE 1 END,e.a,e.b LIMIT ?""",
                (*seed_ids, *seed_ids, owner, owner, *params_a, *params_b, graph_budget)).fetchall()
            for edge in neighbors:
                for mid, parent in ((edge["a"], edge["b"]), (edge["b"], edge["a"])):
                    if mid not in rows and parent in seed_ids:
                        rows[mid] = self.get(mid)
                        scores[mid] = scores[parent] * (0.85 if edge["relation"] == "reason" else 0.6)
                        reasons[mid] = f"关联：{edge['relation']}，来自 #{parent}"
        stats["graph_candidates"] = len(rows) - stats["seed_candidates"]
        stats["bodies_loaded"] = len(rows)
        ranked = []
        for mid, memory in rows.items():
            strength = self.strength(memory, now)
            if strength < min_strength or memory["confidence"] <= 0:
                continue
            certainty = memory["confidence"] * (0.6 if memory["origin"] == "inferred" else 1)
            score = scores[mid] * (0.4 + 0.6 * strength) * certainty
            ranked.append({**memory, "score": round(score, 6), "strength": round(strength, 6), "reason": reasons[mid]})
        ranked.sort(key=lambda m: (-m["score"], -m["occurred"], m["id"]))
        results, used = [], 0
        for memory in ranked:
            if len(results) >= top_k:
                break
            if used + len(memory["text"]) <= char_budget:
                results.append(memory)
                used += len(memory["text"])
        stats.update(returned=len(results), returned_chars=used)
        return {"memories": results, "stats": stats}

    def compact_exact_repeats(self, *, owner="user", before=None, minimum=3):
        """Conservative lossless-text compaction; not an LLM summarizer."""
        if minimum < 2:
            raise ValueError("minimum must be at least 2")
        rows = self.db.execute("""SELECT * FROM memories WHERE owner=? AND occurred<? AND kind='episode'
            AND status='active' AND state_key IS NULL AND pinned=0 AND origin='explicit'""", (owner, timestamp(before))).fetchall()
        groups = {}
        for row in rows:
            key = (row["text"], row["tags"], row["entities"])
            groups.setdefault(key, []).append(dict(row))
        summaries = []
        for group in groups.values():
            if len(group) < minimum:
                continue
            ids = [r["id"] for r in group]
            marks = ",".join("?" for _ in ids)
            sources = [r[0] for r in self.db.execute(f"SELECT DISTINCT source_id FROM provenance WHERE memory_id IN ({marks})", ids)]
            first, last = min(r["occurred"] for r in group), max(r["occurred"] for r in group)
            dates = [datetime.fromtimestamp(t, timezone.utc).date().isoformat() for t in (first, last)]
            summary = self.add_memory(f"{dates[0]} 至 {dates[1]}，共 {len(group)} 次记录：{group[0]['text']}",
                source_ids=sources, owner=owner, kind="summary", tags=json.loads(group[0]["tags"]),
                entities=json.loads(group[0]["entities"]), at=last, origin="summary",
                importance=max(r["importance"] for r in group), confidence=min(r["confidence"] for r in group))
            with self.db:
                self.db.execute(f"UPDATE memories SET status='archived' WHERE id IN ({marks})", ids)
                for mid in ids:
                    self.db.execute("INSERT OR IGNORE INTO edges VALUES(?,?,?)", (summary, mid, "summarizes"))
            summaries.append(summary)
        return summaries

    def forget_source(self, source_id, *, owner="user"):
        source = self.db.execute("SELECT owner FROM sources WHERE id=?", (source_id,)).fetchone()
        if not source or source["owner"] != owner:
            return {"deleted_sources": 0, "deleted_memories": 0}
        # Conservative invalidation: a summary depending on this source is removed in full.
        affected = self.db.execute("SELECT m.id,m.state_key FROM memories m JOIN provenance p ON m.id=p.memory_id WHERE p.source_id=?", (source_id,)).fetchall()
        with self.db:
            self.db.executemany("DELETE FROM memories WHERE id=?", [(r["id"],) for r in affected])
            self.db.execute("DELETE FROM sources WHERE id=?", (source_id,))
            for key in {r["state_key"] for r in affected if r["state_key"]}:
                self._refresh_state(owner, key)
            # Surviving records from an invalidated summary become searchable again.
            self.db.execute("""UPDATE memories SET status='active' WHERE owner=? AND status='archived'
                AND NOT EXISTS(SELECT 1 FROM edges e JOIN memories m ON m.id=e.a
                WHERE e.b=memories.id AND e.relation='summarizes' AND m.kind='summary')""", (owner,))
        return {"deleted_sources": 1, "deleted_memories": len(affected)}
