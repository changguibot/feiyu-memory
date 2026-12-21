"""Live, local memory queries. The simulator never updates source timestamps."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import random
import re
import secrets
import sqlite3

from memorynet.core import MemoryStore, HALF_LIVES
from memorynet.associative import AssociativeMemory
from memorynet.hybrid import OllamaError
import dream_model

BASE_DATE = "2026-10-29"
BASE = datetime.fromisoformat(BASE_DATE).replace(tzinfo=timezone(timedelta(hours=8))).timestamp()
SCOPES = {'all', 'fish', 'extra', 'manual', 'feiyu'}
DAYS = 3650
LINE = .04


def moment(day):
    if type(day) is not int or not 0 <= day <= DAYS:
        raise ValueError("模拟天数应在 0 到 3650 之间")
    return BASE + day*86400


def flag(data, name, default):
    v = data.get(name, default)
    if type(v) is not bool:
        raise ValueError('开关需要布尔值')
    return v


def capture(store):
    db = store.db
    memory = AssociativeMemory(store)
    contexts, sources = {}, {}
    for mid, k, v in db.execute('SELECT memory_id,key,value FROM memory_context'):
        contexts.setdefault(mid, {})[k] = v
    for mid, sid in db.execute('SELECT memory_id,source_id FROM provenance ORDER BY source_id'):
        sources.setdefault(mid, []).append(sid)
    cues = {m:(n,d) for m,n,d in db.execute("""SELECT memory_id, COUNT(*), SUM(kind='detail')
                           FROM retrieval_cues WHERE model=? GROUP BY memory_id""",(memory.model_key,))}
    nodes = []
    ticket = None
    for row in db.execute("SELECT * FROM memories WHERE owner='user' ORDER BY id"):
        m = dict(row)
        i = m['id']
        ctx = contexts.get(i, {})
        group = ctx.get('dataset','manual')
        if group == 'fish' and ctx.get('original_id')=='384':
            ticket=i
        n = {k:m[k] for k in ('id','text','kind','status','importance','origin','confidence','occurred',
                              'reinforced','confirmations','state_key')}
        n.update(tags=json.loads(m["tags"]),entities=json.loads(m["entities"]),pinned=bool(m["pinned"]),
                 source_ids=sources.get(i,[]),dataset=group,context=ctx,
                 cue_count=cues.get(i,(0,0))[0],detail_count=cues.get(i,(0,0))[1])
        nodes.append(n)
    ids={n['id'] for n in nodes}
    edges = [dict(row) for row in db.execute('SELECT a,b,relation FROM edges ORDER BY a,b,relation')
             if row['a'] in ids and row['b'] in ids]
    return dict(nodes=nodes,edges=edges,ticket=ticket,base=BASE,base_date=BASE_DATE,threshold=LINE,
                half=HALF_LIVES,model=memory.model_key,days=DAYS,confirm_day=1825)


def trial(store, data):
    d=data.get('days',0)
    now=moment(d)
    scope=data.get('dataset','all')
    if scope not in SCOPES: raise ValueError('记忆范围无效')
    store.trial_id=None
    if flag(data,'confirm',False) and d>=1825:
        row=store.db.execute("""SELECT memory_id FROM memory_context WHERE key='original_id' AND value='384'
                AND memory_id IN (SELECT memory_id FROM memory_context WHERE key='dataset' AND value='fish')""").fetchone()
        if row: store.trial_id=row[0]
    return now,scope


class ScenarioStore(MemoryStore):
    """Apply the same age reset and confirmation as MemoryStore.confirm in a transient view."""
    trial_id=None
    def strength(self, memory, now=None):
        if self.trial_id==memory['id'] and now is not None and now>=moment(1825):
            memory=dict(memory,reinforced=max(memory['reinforced'],moment(1825)),confirmations=memory['confirmations']+1)
        return super().strength(memory,now)


def query(store, data):
    now,scope=trial(store,data)
    q=data.get('query')
    if not isinstance(q,str) or not 1<=len(q.strip())<=300:raise ValueError('请输入 1 到 300 字的线索')
    q=q.strip()
    graph=flag(data,'graph',True)
    context={'subject':'肥鱼'} if scope=='feiyu' else ({} if scope=='all' else {'dataset':scope})
    engine=data.get('engine','associative')
    if engine not in ('lexical','associative'):raise ValueError('未知检索方式')
    warning=''
    if engine=='associative':
        assoc=AssociativeMemory(store)
        try:
            pending=store.db.execute("""SELECT count(*) FROM memories m LEFT JOIN cue_index c
                     ON m.id=c.memory_id AND c.model=? WHERE m.owner='user' AND c.memory_id IS NULL""",
                     (assoc.model_key,)).fetchone()[0]
            if pending: assoc.index(max_memories=16)
            result=assoc.retrieve(q,now=now,context=context,expand=graph,
                        detail_half_life_days=30 if flag(data,'detail_decay',True) else None)
        except OllamaError:
            warning='索引分批补全中，本次使用关键词' if pending>16 else '向量模型暂不可用，本次使用关键词'
            engine='lexical'
    if engine=='lexical':
        result=store.retrieve(q,now=now,context=context,graph_budget=64 if graph else 0,candidate_limit=128)
    result.update(engine=engine,dataset=scope,warning=warning,query=q)
    return result


def validated(store, mid, now):
    if type(mid) is not int:raise ValueError('节点编号无效')
    row=store.get(mid)
    if row is None or row['owner']!='user' or row['occurred']>now:
        raise ValueError('当前时间没有这条记忆')
    return row


def remember(store, data):
    text,kind,tags=data.get('text'),data.get('kind'),data.get('tags',[])
    now=moment(data.get('days',0))
    if not isinstance(text,str) or not 1<=len(text.strip())<=600:raise ValueError('内容长度需在 1 至 600 字之间')
    if kind not in ('episode','fact','preference','working'):raise ValueError('请选择记忆类别')
    if not isinstance(tags,list) or len(tags)>8 or any(not isinstance(t,str) or not 1<=len(t.strip())<=24 for t in tags):
        raise ValueError('标签最多 8 个，每个不超过 24 字')
    tags=list(dict.fromkeys(t.strip() for t in tags))
    text=text.strip()
    linked=data.get('link')
    if linked is not None:validated(store,linked,now)
    assoc=AssociativeMemory(store)
    # A retry may add a requested link, but must never rewrite a supplied memory
    # or collapse entries from different simulated dates.
    with store.db:
        store.db.execute('BEGIN IMMEDIATE')
        previous=store.db.execute("""SELECT m.id FROM memory_context c JOIN memories m ON m.id=c.memory_id
            WHERE c.key='dataset' AND c.value='manual' AND m.owner='user' AND m.status='active'
              AND m.occurred=? AND m.kind=? AND m.text=? AND m.tags=? ORDER BY m.id LIMIT 1""",
            (now,kind,text,json.dumps(tags,ensure_ascii=False))).fetchone()
        mid=previous[0] if previous else _insert_manual(store,text,kind,tags,now,linked)
        if linked is not None and linked!=mid:
            store.link(linked,mid,'manual')
    try:
        assoc.index(max_memories=8)
        indexed=bool(store.db.execute('SELECT 1 FROM cue_index WHERE memory_id=? AND model=?',(mid,assoc.model_key)).fetchone())
    except OllamaError:
        indexed=False
    return {'id':mid,'indexed':indexed}


def _insert_manual(store,text,kind,tags,now,linked):
    known=set()
    for ent, in store.db.execute("SELECT DISTINCT entities FROM memories WHERE owner='user' AND occurred<=?",(now,)):
        known.update(v for v in json.loads(ent) if 2<=len(v)<=12 and v in text and ':' not in v)
    entities=sorted(known,key=lambda v:(-len(v),v))[:5]
    # At most four matches per cue, plus the explicitly chosen memory.
    neighbors=set()
    for word in list(dict.fromkeys(tags+entities))[:8]:
        if len(word)<2: continue
        hits=store.db.execute("""SELECT id FROM memories WHERE owner='user' AND occurred<=? AND status='active'
            AND (instr(text,?)>0 OR instr(tags,?)>0) ORDER BY occurred DESC,id DESC LIMIT 4""",(now,word,word))
        neighbors.update(i for i, in hits)
    source=store.add_source(text,at=now)
    mid=store.add_memory(text,source_ids=[source],kind=kind,tags=tags,entities=entities,
                         importance=.70,at=now,auto_link=False)
    ctx={'dataset':'manual','document':'manual'}
    for v in tags+entities:
        if re.fullmatch('[一-龥]{2,7}',v) and v in text:
            ctx['object']=v
            break
    store.db.executemany('INSERT INTO memory_context(memory_id,key,value) VALUES(?,?,?)',
                         ((mid,k,v) for k,v in ctx.items()))
    store.db.executemany("INSERT INTO edges VALUES(?,?,'shared_topic')",
                         ((other,mid) for other in neighbors-{linked}))
    return mid


def mutate(store,data,action):
    if action=='remember':return remember(store,data)
    now=moment(data.get('days',0))
    a=validated(store,data.get('id'),now)['id']
    if action=='pin':
        value=flag(data,'pinned',False)
        with store.db:store.db.execute('UPDATE memories SET pinned=? WHERE id=?',(int(value),a))
    elif action=='link':
        b=validated(store,data.get('target'),now)['id']
        if a==b:raise ValueError('请选择另一个节点')
        store.link(min(a,b),max(a,b),'manual')
    else:raise ValueError('未知操作')
    return {'ok':True}


def imagery(text, fields, entities):
    for v in [fields.get('object',''), *entities,fields.get('topic',''),fields.get('location','')]:
        if re.fullmatch('[一-龥]{2,7}',v) and v in text:return v
    for item in ('小白','星图','相册','城市','照片','晨雾','桥边','办公室','电脑','蛋糕','面包','咖啡','金毛','地图','阅读','晚餐','面粉','图书馆','书架','书桌','睡眠','散步','光影','茶水间','钢琴','相机','姐姐','妈妈','江边','山谷','江水'):
        if item in text:return item
    return None


def dream(store,data):
    now,scope=trial(store,data)
    seed=secrets.randbelow(2**30)
    rng=random.Random(seed)
    selected=data.get('id')
    if selected is not None:validated(store,selected,now)
    ctx={}
    for i,k,v in store.db.execute("SELECT memory_id,key,value FROM memory_context WHERE key IN ('object','dataset','topic','location')"):
        ctx.setdefault(i,{})[k]=v
    items={}
    for row in store.db.execute("""SELECT * FROM memories WHERE owner='user' AND occurred<=? AND status='active'""",(now,)):
        i=row['id']
        group=ctx.get(i,{}).get('dataset','demo')
        if scope=='feiyu' and group not in ('fish','extra'): continue
        if scope not in ('all','feiyu') and group!=scope: continue
        if store.strength(row,now)<LINE: continue
        obj=imagery(row['text'],ctx.get(i,{}),json.loads(row['entities']))
        if obj:items[i]=obj
    if selected and selected not in items:
        raise ValueError('所选记忆已休眠或缺少可用意象，请换一个节点，或用随机组合。')
    if len(set(items.values()))<3:
        raise ValueError('可提取的意象不足三个，请回到更早的时间或扩大探索范围。')
    pairs=[(a,b) for a,b in store.db.execute("SELECT a,b FROM edges")
           if a in items and b in items and items[a]!=items[b]]
    around=[p for p in pairs if selected in p] if selected else []
    if around or (pairs and not selected):
        a,b=rng.choice(around or pairs)
    else:
        a=selected or rng.choice(list(items))
        b=rng.choice([i for i in items if items[i]!=items[a]])
    c=rng.choice([i for i in items if items[i] not in (items[a],items[b])])
    ids=[a,b,c]
    if selected==b:ids[0],ids[1]=b,a
    objects=[items[i] for i in ids]
    steps=[{'id':i,'obj':items[i]} for i in ids]
    prompt=''
    out=None
    if data.get('mode','model')=='model':
        for n in range(4):
            try:
                prompt=dream_model.build_prompt(steps,seed+n)
                candidate=dream_model.infer(prompt,seed+n,steps)
                if dream_model.qualifies(candidate,steps):
                    out=candidate
                    break
            except ValueError: continue
            except RuntimeError:break
    if out:
        model='DeepSeek-R1 1.5B'
    else:
        x,y,z=objects
        out=rng.choice([f'我梦见{x}把{y}藏在云里，落下的雨滴变成了{z}。',f'我梦见{x}在海上漂着，{y}推开一扇门，门后是发光的{z}。',f'我梦见{x}和{y}坐上夜班车，下一站的名字叫{z}。'])
        model='本地规则重组'
        prompt=''
    return dict(memories=steps,text=out,model=model,prompt=prompt,linked=bool(around or pairs and not selected))
