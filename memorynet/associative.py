"""Experimental cue-to-detail memory. Neuroscience-inspired, not a neural simulation.

Index construction may read all source bodies; retrieval scans vectors but loads
only bounded source bodies. Original memories remain the sole source of truth.
"""
import hashlib
import math
import re

from .core import timestamp, tokenize
from .hybrid import OllamaClient, OllamaError, cosine, pack, unpack

VERSION = 'cue-detail-v1'


def make_cues(text, size=320):
    """Exact overlapping excerpts; no generated facts, no sentence reconstruction."""
    if size < 160:
        raise ValueError('Cue size must be at least 160')
    if not text.strip():
        return []
    cues = [('whole', 0, len(text), text)]
    if len(text) > size:
        start = 0
        while start < len(text):
            end = min(start + size, len(text))
            if end < len(text):
                cuts = list(re.finditer(r'[.!?。！？\n]\s*', text[start+size//2:end]))
                if cuts:
                    end = start + size//2 + cuts[-1].end()
            cues.append(('detail', start, end, text[start:end]))
            if end == len(text): break
            start = max(start+1, end-80)
    return list(dict.fromkeys(cues))


class AssociativeMemory:
    def __init__(self, store, client=None):
        self.store = store
        self.client = client or OllamaClient()
        self.model_key = self.client.model + ':' + VERSION
        store.db.executescript('''
        CREATE TABLE IF NOT EXISTS memory_context (
          memory_id INTEGER REFERENCES memories(id) ON DELETE CASCADE,
          key TEXT, value TEXT, PRIMARY KEY(memory_id,key));
        CREATE INDEX IF NOT EXISTS context_lookup ON memory_context(key,value,memory_id);
        CREATE TABLE IF NOT EXISTS cue_index (
          memory_id INTEGER REFERENCES memories(id) ON DELETE CASCADE,
          model TEXT, content_hash TEXT, PRIMARY KEY(memory_id,model));
        CREATE TABLE IF NOT EXISTS retrieval_cues (
          id INTEGER PRIMARY KEY, memory_id INTEGER REFERENCES memories(id) ON DELETE CASCADE,
          model TEXT, kind TEXT, start INTEGER, end INTEGER, vector BLOB);
        CREATE INDEX IF NOT EXISTS cue_owner_lookup ON retrieval_cues(memory_id,model);
        CREATE TABLE IF NOT EXISTS cue_terms (
          cue_id INTEGER REFERENCES retrieval_cues(id) ON DELETE CASCADE,
          term TEXT, PRIMARY KEY(term,cue_id));
        CREATE TRIGGER IF NOT EXISTS invalidate_cues AFTER UPDATE OF text ON memories
        BEGIN
          DELETE FROM cue_index WHERE memory_id=NEW.id;
          DELETE FROM retrieval_cues WHERE memory_id=NEW.id;
        END;
        ''')
        store.db.commit()

    def set_context(self, memory_id, *, owner='user', **fields):
        row=self.store.get(memory_id)
        if not row or row['owner'] != owner:
            raise ValueError('Memory owner does not match')
        if any(not isinstance(k,str) or not isinstance(v,str) or not v.strip() for k,v in fields.items()):
            raise ValueError('Context fields must be nonempty strings')
        with self.store.db:
            self.store.db.executemany('INSERT OR REPLACE INTO memory_context VALUES(?,?,?)',
                                     [(memory_id,k,v) for k,v in fields.items()])

    def index(self, *, owner='user', batch_size=16, max_memories=None):
        """Process each pending source once per pass; visits never reinforce evidence."""
        if batch_size < 1 or max_memories is not None and max_memories < 0:
            raise ValueError('Invalid indexing budget')
        pending=self.store.db.execute('''SELECT m.id,m.text FROM memories m LEFT JOIN cue_index i
          ON i.memory_id=m.id AND i.model=? WHERE m.owner=? AND i.memory_id IS NULL ORDER BY m.id LIMIT ?''',
          (self.model_key,owner,-1 if max_memories is None else max_memories)).fetchall()
        # Batch across source memories for efficient model calls; no atomic source
        # is marked indexed until every one of its cues has been computed.
        specs=[(row['id'],cue) for row in pending for cue in make_cues(row['text'])]
        vectors=[]
        for start in range(0,len(specs),batch_size):
            vectors.extend(self.client.embed([cue[3] for _,cue in specs[start:start+batch_size]]))
        if len(vectors)!=len(specs): raise OllamaError('Missing cue vectors')
        if vectors and (len({len(v) for v in vectors})!=1 or any(not v or not all(math.isfinite(x) for x in v) or not any(v) for v in vectors)):
            raise OllamaError('Invalid cue vectors')
        with self.store.db:
            # Model inference can take seconds. A source edited/deleted during
            # that time must never acquire an index for its previous contents.
            if not self.store.db.in_transaction:
                self.store.db.execute('BEGIN IMMEDIATE')
            for row in pending:
                current=self.store.db.execute('SELECT text FROM memories WHERE id=? AND owner=?',
                                              (row['id'],owner)).fetchone()
                if current is None or current['text'] != row['text']:
                    raise OllamaError('Memory changed during indexing; retry index()')
            for row in pending:
                self.store.db.execute('DELETE FROM retrieval_cues WHERE memory_id=? AND model=?',(row['id'],self.model_key))
            for (mid,(kind,start,end,text)),vector in zip(specs,vectors):
                cid=self.store.db.execute('INSERT INTO retrieval_cues(memory_id,model,kind,start,end,vector) VALUES(?,?,?,?,?,?)',
                    (mid,self.model_key,kind,start,end,pack(vector))).lastrowid
                self.store.db.executemany('INSERT INTO cue_terms VALUES(?,?)',[(cid,t) for t in tokenize(text)])
            for row in pending:
                self.store.db.execute('INSERT OR REPLACE INTO cue_index VALUES(?,?,?)',
                    (row['id'],self.model_key,hashlib.sha256(row['text'].encode()).hexdigest()))
        return {'memories_indexed':len(pending),'cues_indexed':len(specs)}

    def retrieve(self, query, *, owner='user', now=None, context=None, top_k=5,
                 candidate_limit=24, expansion_limit=2, char_budget=10000,
                 threshold=.58, detail_cues=True, expand=False, detail_half_life_days=30):
        """Experimental access decay, not erasure: detail cues fade before wholes.

        The 30-day half-life and 0.25 access floor are engineering parameters,
        not values measured by the cited neuroscience studies. Set None to disable.
        """
        if not isinstance(query,str) or not query.strip() or min(top_k,candidate_limit)<1 or min(expansion_limit,char_budget)<0:
            raise ValueError('Invalid query or budgets')
        if not -1 <= threshold <= 1: raise ValueError('Invalid similarity threshold')
        if detail_half_life_days is not None and (not math.isfinite(detail_half_life_days) or detail_half_life_days<=0):
            raise ValueError('Detail half-life must be positive or None')
        context=context or {}
        missing=self.store.db.execute('''SELECT COUNT(*) FROM memories m LEFT JOIN cue_index i
          ON i.memory_id=m.id AND i.model=? WHERE m.owner=? AND i.memory_id IS NULL''',(self.model_key,owner)).fetchone()[0]
        if missing: raise OllamaError(f'{missing} memories need cue indexing')
        now_ts=timestamp(now)
        # No original text is selected in the scan. Context and valid-time state
        # are applied before any cue is allowed to activate a source memory.
        meta=self.store.db.execute('''SELECT m.id,m.kind,m.reinforced,m.importance,m.confirmations,m.pinned,
           m.confidence,m.origin,m.status FROM memories m WHERE m.owner=? AND m.occurred<=?
           AND m.status IN ('active','superseded') AND (m.state_key IS NULL OR m.origin<>'explicit' OR NOT EXISTS (
             SELECT 1 FROM memories newer WHERE newer.owner=m.owner AND newer.state_key=m.state_key
             AND newer.origin='explicit' AND newer.occurred<=? AND (newer.occurred>m.occurred OR
             (newer.occurred=m.occurred AND newer.id>m.id))))''',(owner,now_ts,now_ts)).fetchall()
        allowed={}
        for row in meta:
            m=dict(row)
            if m['confidence']<=0 or self.store.strength(m,now_ts)<.04:continue
            if context:
                fields=dict(self.store.db.execute('SELECT key,value FROM memory_context WHERE memory_id=?',(m['id'],)).fetchall())
                if any(fields.get(k)!=v for k,v in context.items()):continue
            allowed[m['id']]=m
        q=self.client.embed([query])[0]
        terms=sorted(tokenize(query))
        hits={}
        if terms:
            marks=','.join('?' for _ in terms)
            hits=dict(self.store.db.execute(f'''SELECT c.cue_id,COUNT(*) FROM cue_terms c
              JOIN retrieval_cues r ON c.cue_id=r.id JOIN memories m ON m.id=r.memory_id
              WHERE m.owner=? AND r.model=? AND c.term IN ({marks}) GROUP BY c.cue_id''',(owner,self.model_key,*terms)).fetchall())
        cues=self.store.db.execute('''SELECT c.id,c.memory_id,c.kind,c.start,c.end,c.vector FROM retrieval_cues c
           JOIN memories m ON c.memory_id=m.id WHERE m.owner=? AND c.model=?''',(owner,self.model_key)).fetchall()
        best={};scanned=0;dormant=0
        for cue in cues:
            mid=cue['memory_id']
            if mid not in allowed or not detail_cues and cue['kind']!='whole':continue
            if cue['kind']=='detail' and detail_half_life_days is not None and not allowed[mid]['pinned']:
                days=max(0,(now_ts-allowed[mid]['reinforced'])/86400)
                if 2**(-days/detail_half_life_days)<.25:
                    dormant+=1
                    continue
            scanned+=1
            sim=cosine(q,unpack(cue['vector']))
            if sim < threshold:continue
            lexical=hits.get(cue['id'],0)/max(1,len(terms))
            score=.95*sim+.05*lexical
            if mid not in best or score>best[mid]['score']:
                best[mid]={'id':mid,'score':score,'similarity':sim,'cue_kind':cue['kind'],
                           'cue_span':[cue['start'],cue['end']], 'reason':'短线索唤起' if cue['kind']=='detail' else '整体线索唤起'}
        seeds=sorted(best.values(),key=lambda r:(-r['score'],r['id']))[:candidate_limit]
        selected=seeds[:top_k]
        # Optional explicit one-hop completion: edges are navigation hints, not
        # additional facts or evidence-strength updates. Never cross context.
        if expand and seeds and expansion_limit:
            picked={r['id'] for r in selected};extras=[]
            for seed in selected:
                edges=self.store.db.execute('''SELECT a,b,relation FROM edges WHERE (a=? OR b=?)
                    ORDER BY CASE relation WHEN 'manual' THEN 0 WHEN 'reason' THEN 1 WHEN 'next_passage' THEN 2 ELSE 3 END,a,b''',(seed['id'],seed['id'])).fetchall()
                for e in edges:
                    mid=e['b'] if e['a']==seed['id'] else e['a']
                    if mid in allowed and mid not in picked:
                        extras.append({'id':mid,'score':seed['score']*.7,'similarity':None,'cue_kind':'linked',
                                       'cue_span':None,'reason':f"关联补全：{e['relation']}，来自 #{seed['id']}"})
                        picked.add(mid)
                    if len(extras)>=expansion_limit:break
                if len(extras)>=expansion_limit:break
            selected+=extras
        results=[];loaded=0;chars=0
        for cue in selected:
            memory=self.store.get(cue['id']);loaded+=1
            if chars+len(memory['text'])>char_budget:continue
            chars+=len(memory['text'])
            source_ids=[r[0] for r in self.store.db.execute('SELECT source_id FROM provenance WHERE memory_id=?',(memory['id'],))]
            results.append({**memory,**cue,'source_ids':source_ids})
        return {'memories':results,'status':'candidates_need_review' if results else 'insufficient_evidence',
                'stats':{'eligible_memories':len(allowed),'cue_vectors_scanned':scanned,
                         'cue_vectors_loaded':len(cues),'dormant_detail_cues':dormant,
                         'direct_candidates':len(seeds),'source_bodies_loaded':loaded,'returned_chars':chars,
                         'max_source_bodies':top_k+(expansion_limit if expand else 0)}}
