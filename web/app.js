(() => {
  'use strict';
  const $ = id => document.getElementById(id);
  const kinds = {
    episode: {name:'经历记忆', color:'#b39cff', rgb:[179,156,255], center:[-106,-32,5]},
    fact: {name:'事实知识', color:'#6ee7ed', rgb:[110,231,237], center:[100,-43,0]},
    preference: {name:'偏好态度', color:'#f3b987', rgb:[243,185,135], center:[-75,75,25]},
    working: {name:'工作记忆', color:'#82dfba', rgb:[130,223,186], center:[86,80,20]},
    summary: {name:'概括记忆', color:'#f49dba', rgb:[244,157,186], center:[5,-105,-20]}
  };
  const state = {nodes:[],edges:[],nodeMap:new Map(),renderEdges:[],neighbors:new Set(),days:0,dataset:'all',selected:null,filter:null,hits:new Map(),paths:new Map(),query:'',paused:matchMedia('(prefers-reduced-motion: reduce)').matches,rotX:-.12,rotY:-.12,zoom:1,loaded:false};

  const canvas=$('network');
  const net=window.createNetwork({state,kinds,canvas,$,selectNode});
  const right=document.querySelector('.right-panel');
  const scopes={feiyu:'肥鱼全部',fish:'肥鱼主线',extra:'肥鱼扩展',manual:'手动写入',all:'全部记忆'};
  const relations={manual:'手动关联',shared_entity:'共同线索',shared_topic:'相同主题',next_passage:'相邻片段',reason:'原因关联',summarizes:'归纳来源'};
  const fmt=n=>n.toLocaleString('zh-CN');
  const date=t=>new Date((t+28800)*1000).toISOString().slice(0,10);
  const label=(id,s)=>$(id).textContent=s;
  const el=(tag,cls,content)=>{
    const e=document.createElement(tag);
    if(cls)e.className=cls;
    if(content!=null)e.textContent=content;
    return e;
  };
  const button=(cls,text,fn)=>{const b=el('button',cls,text);b.type='button';b.onclick=fn;return b;};
  const btnAll=(sel,f)=>document.querySelectorAll(sel).forEach(f);
  let db,toastTimer,mode='query',ticker=null,epoch=0,traceKind='',scoped=[],ticket,adj=new Map(),future=false;
  let confirmTrial=false,writing=false,searchMatches=[],typeCounts={},pending=false;
  const selected=()=>state.nodeMap.get(state.selected);
  const now=()=>db.base+state.days*86400;
  const percent=v=>v<.0001?'<0.01%':(v*100).toFixed(2)+'%';
  function toast(msg){
    clearTimeout(toastTimer); label('toast',msg); $('toast').hidden=false;
    toastTimer=setTimeout(()=>$('toast').hidden=true,3800);
  }
  async function api(name,payload){
    const res=await fetch('/api/'+name,payload?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)}:{});
    const v=await res.json();
    if(!res.ok)throw new Error(v.error||'读取失败');
    return v;
  }
  function options(){return {days:state.days,dataset:state.dataset,confirm:confirmTrial};}
  function active(n){return n.status==='active'&&n.strength>=db.threshold;}
  function strength(n,t,confirm){
    if(n.pinned)return 1;
    const repeat=confirm&&n.id===db.ticket&&t>=db.base+db.confirm_day*86400;
    const start=repeat?Math.max(n.reinforced,db.base+db.confirm_day*86400):n.reinforced;
    const half=db.half[n.kind]*(.5+1.5*n.importance)*(1+.25*Math.min(4,n.confirmations+(repeat?1:0)));
    return (.25+.75*n.importance)*Math.pow(2,-Math.max(0,t-start)/86400/half);
  }
  function bindRegions(){
    for(const [kind,k] of Object.entries(kinds)){
      const b=button('region','',()=>{
        if(!state.loaded)return;
        state.filter=state.filter===kind?null:kind;
        if(selected()&&state.filter&&selected().kind!==state.filter)state.selected=null;
        net.reset();drawSelection();
      });
      b.dataset.kind=kind;
      b.style.setProperty('--region',k.color);
      b.append(el('span','region-icon'),el('span','',k.name),el('span','region-number','—'));
      $('regions').append(b);
    }
  }
  function showRegions(){
    btnAll('.region',b=>{
      const k=b.dataset.kind;
      b.classList.toggle('disabled',!!state.filter&&state.filter!==k);
      b.classList.toggle('chosen',state.filter===k);
      b.setAttribute('aria-pressed',String(state.filter===k));
      b.lastChild.textContent=fmt(typeCounts[k]||0);
    });
    const count=state.filter?(typeCounts[state.filter]||0):state.nodes.length;
    label('scene-nodes',fmt(count));
    label('map-info',state.filter?'再点同一类别恢复全部':'拖动旋转 · 双击聚焦');
  }
  function inScope(n,scope){
    return scope==='all'||(scope==='feiyu'?n.dataset==='fish'||n.dataset==='extra':n.dataset===scope);
  }
  function changeScope(scope,id=null){
    state.dataset=scope;
    $('dataset-select').value=scope;
    scoped=scope==='all'?db.nodes:db.nodes.filter(n=>inScope(n,scope));
    future=scoped.some(n=>n.occurred>db.base);
    state.selected=id;
    state.filter=null;
    $('node-search').value='';
    cycle(state.days,true);
    right.scrollTop=0;
  }
  function rebuild(nodes){
    state.nodes=nodes;
    state.nodeMap=new Map(nodes.map(n=>[n.id,n]));
    if(!selected())state.selected=null;
    typeCounts={};adj=new Map();
    let indexed=0,cues=0;
    for(const n of nodes){
      typeCounts[n.kind]=(typeCounts[n.kind]||0)+1;
      if(n.cue_count)indexed++;
      cues+=n.cue_count;
    }
    state.edges=db.edges.filter(e=>state.nodeMap.has(e.a)&&state.nodeMap.has(e.b));
    for(const {a,b,relation} of state.edges){
      if(!adj.has(a))adj.set(a,[]);
      if(!adj.has(b))adj.set(b,[]);
      adj.get(a).push([b,relation]);adj.get(b).push([a,relation]);
    }
    label('node-count',fmt(nodes.length));label('edge-count',fmt(state.edges.length));
    label('index-state',fmt(indexed)+' 条已索引 · '+fmt(cues)+' 条线索');
    $('show-ticket').disabled=!ticket;
    net.geometry(nodes);showRegions();search();
  }
  function refreshTime(){
    const t=now();
    let count=0,asleep=0;const remaining=[];
    for(const n of state.nodes){
      n.strength=strength(n,t,confirmTrial);
      n.active=active(n);
      if(n.active){
        count++;
        if(count<=24)remaining.push(n);
      }
      if(!n.pinned&&t-n.reinforced>60*86400)asleep+=n.detail_count;
    }
    state.sparse=count<=24&&state.nodes.length>=48&&state.days>0;
    const panel=$('survivors');
    panel.hidden=!(mode==='time'&&state.sparse);
    if(!panel.hidden){
      const key=remaining.map(n=>n.id).join('|');
      if(panel.dataset.key!==key){
        panel.dataset.key=key;
        const list=$('survivor-list');list.replaceChildren();
        label('survivor-count',fmt(count)+' 条');
        if(!count)list.append(el('p','muted','所有记忆都已休眠。可以回拨时间，或重温一次车票。'));
        for(const n of remaining){
          const b=button('near','',()=>selectNode(n.id,true));
          b.append(el('b','','#'+n.id),el('small','',n.pinned?'已固定':kinds[n.kind].name),el('span','',n.text));
          list.append(b);
        }
        right.scrollTop=0;
      }
    }
    const day=state.days;
    for(const id of ['time-range','fast-range']){
      $(id).value=day;
      $(id).style.setProperty('--fill',day/db.days*100+'%');
    }
    btnAll('[data-day]',b=>b.classList.toggle('chosen',+b.dataset.day===day));
    label('cue-count',fmt(count));label('dormant-count',fmt(state.nodes.length-count));
    label('dormant-cues',($('detail-decay').checked?fmt(asleep):0)+' 条细节线索休眠');
    label('day-value',day);label('day-badge','第 '+fmt(day)+' 天');
    label('time-now','+'+fmt(day)+' 天');
    label('simulation-base','模拟日期 · '+date(t));
    label('time-stat',fmt(count)+' 条可检索');
    label('time-status',ticket&&state.nodeMap.has(db.ticket)?
      '车票强度　自然衰减 '+percent(strength(ticket,t,false))+'　重温后 '+percent(strength(ticket,t,true))+'　·　检索线 4%':
      '模拟不改写原始记忆。定位车票可以查看重温对比。');
    $('confirm').disabled=!state.nodeMap.has(db.ticket)&&!confirmTrial;
    if(selected()){
      const n=selected();
      label('strength-value',percent(n.strength)+' · '+status(n));
      $('strength-bar').style.width=(100*n.strength)+'%';
    }
  }
  function cycle(day,force=false){
    state.days=Math.max(0,Math.min(db.days,day));
    const oldTrace=!!traceKind;
    if(force||pending||oldTrace)clearTrace(false);
    const nodes=future?scoped.filter(n=>n.occurred<=now()):scoped;
    const changed=force||nodes.length!==state.nodes.length;
    if(changed){rebuild(nodes);delete $('survivors').dataset.key;}
    if(changed||oldTrace)drawSelection();
    refreshTime();
  }
  function stop(){
    if(ticker!==null)clearInterval(ticker);
    ticker=null;label('time-play','开始推演');
  }
  function play(){
    if(!state.loaded)return;
    if(ticker!==null){stop();return;}
    if(state.days===db.days)cycle(0);
    const start=state.days,t0=performance.now();
    label('time-play','暂停推演');
    ticker=setInterval(()=>{
      cycle(start+Math.floor((performance.now()-t0)*db.days/20000));
      if(state.days===db.days)stop();
    },90);
  }
  function status(n){
    if(n.status!=='active')return n.status==='superseded'?'已被更新':'已归档';
    return n.pinned?'已固定':active(n)?'可检索':'休眠中';
  }
  function search(){
    const term=$('node-search').value.trim().toLowerCase(), exact=term.match(/^#?(\d+)$/);
    searchMatches=!term?state.nodes:exact?[state.nodeMap.get(+exact[1])].filter(Boolean):
      state.nodes.filter(n=>n.search.includes(term));
    const list=searchMatches.slice(0,80);
    if(selected()&&!term&&!list.includes(selected()))list.unshift(selected());
    const sel=$('memory-select');
    sel.replaceChildren(new Option(searchMatches.length?'选择记忆节点…':'没有匹配的节点',''));
    for(const n of list)sel.add(new Option('#'+n.id+' · '+n.text.slice(0,46),n.id));
    sel.value=state.selected||'';
    if(sel.selectedIndex===-1)sel.selectedIndex=0;
    label('search-count',!term?'输入正文或 #编号，按回车定位':fmt(searchMatches.length)+' 条匹配'+(searchMatches.length>80?' · 列出前 80 条':''));
  }
  function drawSelection(){
    showRegions();net.updateEdges();search();detail();
    const n=selected();
    label('wide-detail',n?'#'+n.id+'　'+n.text:'点击一个神经元查看记忆');
    label('scene-caption',n?'#'+n.id+' · '+fmt(state.neighbors.size-Number(state.neighbors.has(n.id)))+' 个关联节点':
      state.nodes.length?'自由探索 · 拖动旋转 / 滚轮缩放':'当前范围暂无记忆');
    label('dream-anchor',n?'从 #'+n.id+' 入梦':'请先点选神经元');
    $('dream-anchor').disabled=!n||pending;
    btnAll('.result-item',b=>b.classList.toggle('highlight',+b.dataset.id===state.selected));
  }
  function selectNode(id,focus=false){
    const n=state.nodeMap.get(id); if(!n)return;
    if(state.filter&&state.filter!==n.kind)state.filter=null;
    if(!searchMatches.includes(n))$('node-search').value='';
    state.selected=id;
    drawSelection();
    if(focus)net.focus(id);
    right.scrollTop=$('trace').hidden?0:$('trace').offsetHeight;
    if(matchMedia('(max-width:850px)').matches&&!document.body.classList.contains('wide')){
      $('detail').scrollIntoView({block:'nearest'});
    }
  }

  function detail(){
    const n=selected(),box=$('detail');
    box.replaceChildren();
    if(!n){
      const orbit=el('div','empty-orbit');orbit.append(el('span'),el('span'),el('b','','✦'));
      box.append(orbit,el('p','empty-text',state.nodes.length?'轻触一个神经元，查看它的记忆':'这里还没有记忆，可以先写入一条。'));
      return;
    }
    const badge=el('div','detail-badge');
    badge.style.setProperty('--region',kinds[n.kind].color);
    badge.append(el('i'),el('span','',kinds[n.kind].name),el('small','','#'+n.id));
    const meta=el('div','detail-meta');
    const row=(k,v,id)=>{
      const r=el('div'),val=el('span','',v);
      if(id)val.id=id;r.append(el('span','',k),val);meta.append(r);
    };
    row('来源',scopes[n.dataset]+(n.context.original_id?' · #'+n.context.original_id:''));
    row('发生日期',date(n.occurred));
    if(n.context.location)row('地点',n.context.location);
    row('记忆强度',percent(n.strength||0)+' · '+status(n),'strength-value');
    const track=el('div','strength-track'),bar=el('div');
    bar.id='strength-bar';bar.style.width=((n.strength||0)*100)+'%';track.append(bar);
    const tags=el('div','detail-tags');
    const words=[...new Set([n.context.object,n.context.person,...n.tags,...n.entities].filter(t=>t&&!t.includes(':')))];
    for(const w of words.slice(0,7))tags.append(el('span','',w));
    const actions=el('div','detail-actions');
    const pin=button('pin-button'+(n.pinned?' on':''),n.pinned?'取消固定':'固定记忆',()=>write('pin',{id:n.id,pinned:!n.pinned},pin));
    pin.id='pin';pin.title='固定状态会保存在本地，固定后不随时间衰减';
    actions.append(pin,button('pin-button','聚焦节点',()=>net.focus(n.id)));
    box.append(badge,el('div','detail-text',n.text),meta,track,tags,actions);
    const near=(adj.get(n.id)||[]).slice().sort((a,b)=>(b[1]==='manual')-(a[1]==='manual')||b[0]-a[0]);
    const title=el('div','section-label near-title','直接关联');
    title.append(el('span','',fmt(near.length)+' 条'));
    box.append(title);
    const neighbors=el('div','near-list');
    let i=0;
    const more=button('more','',()=>{
      const end=Math.min(i+8,near.length);
      while(i<end){
        const [id,r]=near[i++],other=state.nodeMap.get(id);
        const b=button('near','',()=>selectNode(id,true));
        b.dataset.id=id;b.title=other.text;
        b.append(el('b','','#'+id),el('small','',relations[r]||r),el('span','',other.text));
        neighbors.append(b);
      }
      more.hidden=i>=near.length;
      more.textContent='继续查看 · 还有 '+fmt(near.length-i)+' 条';
    });
    more.click();
    const form=el('form','new-link'),input=el('input');
    input.id='target';input.inputMode='numeric';input.placeholder='另一个节点编号';input.required=true;
    input.setAttribute('aria-label','要关联的节点编号');
    const add=el('button','secondary','＋ 关联');
    add.id='create-link';form.append(input,add);
    form.onsubmit=e=>{
      e.preventDefault();
      const target=Number(input.value.trim().replace(/^#/,''));
      if(near.some(row=>row[0]===target)){toast('这两个节点已经关联');return;}
      if(!Number.isSafeInteger(target)||target<=0){toast('请输入有效编号');return;}
      write('link',{id:n.id,target},add);
    };
    box.append(form,neighbors,more);
  }

  function clearTrace(redraw=true){
    epoch++;traceKind='';state.hits.clear();state.paths.clear();
    $('trace').hidden=true;
    label('query-status','可输入自然语言或关键词，在当前范围内检索。');
    label('dream-text','从网络里取出三个意象，试着让它们出现在同一个梦里。');
    label('dream-status','只读取当前可检索的记忆，生成的梦不会自动写回。');
    if(redraw)drawSelection();
  }
  function trace(data,isDream){
    traceKind=isDream?'dream':'query';state.filter=null;
    const list=data.memories.filter(m=>state.nodeMap.has(m.id));
    const ids=list.map(m=>m.id);
    state.selected=ids[0]||null;
    const results=$('results');
    results.replaceChildren();
    label('hit-count',String(ids.length).padStart(2,'0'));
    label('trace-heading',isDream?'DREAM SOURCES':'ACTIVATION TRACE');
    label('trace-title',isDream?'梦里的三段记忆':'被唤起的记忆');
    for(const [i,m] of list.entries()){
      const reason=isDream?m.obj:(m.reason||'直接命中').replace(/[a-z_]+/g,v=>relations[v]||v);
      const related=isDream?i>0:reason.startsWith('关联');
      state.hits.set(m.id,related?'related':'direct');
      const parent=isDream?(data.linked&&i===1?ids[0]:null):Number(reason.match(/来自 #(\d+)/)?.[1]);
      if(parent)state.paths.set([parent,m.id].sort((a,b)=>a-b).join(':'),parent);
      const b=button('result-item'+(related?' related':''),'',()=>selectNode(m.id,true));
      b.dataset.id=m.id;
      const h=el('header');h.append(el('span','',reason),el('b','','#'+m.id));
      b.append(h,el('p','',state.nodeMap.get(m.id).text));results.append(b);
    }
    if(!ids.length)results.append(el('p','muted','当前范围与时间下没有命中，试试更早的时间或其他关键词。'));
    $('trace').hidden=false;$('node-search').value='';
    drawSelection();
    if(ids.length)net.focus(ids);else net.reset();
    net.pulse();right.scrollTop=0;
    if(isDream){
      label('dream-text',data.text);
      label('dream-status',data.model+' · '+list.map(m=>m.obj+' #'+m.id).join(' / '));
    }else{
      const name=data.engine==='lexical'?'关键词检索':'多线索检索';
      label('query-status',(data.warning||name)+' · '+scopes[state.dataset]+' · 命中 '+ids.length+' 条');
      if(matchMedia('(max-width:850px)').matches)$('trace').scrollIntoView({block:'nearest'});
    }
  }
  function busy(){
    for(const id of ['dream-random','query-submit'])$(id).disabled=pending;
    $('dream-anchor').disabled=pending||!selected();
  }
  async function request(isDream,anchor=false){
    if(pending||!state.loaded)return;
    const q=$('query-input').value.trim();
    if(!q&&!isDream){$('query-input').focus();return;}
    stop();clearTrace();const current=epoch;
    pending=true;busy();
    const s=isDream?'dream-status':'query-status';
    label(s,isDream?'正在从记忆中提取意象，组合梦境…':'正在检索当前范围的记忆…');
    const payload=isDream?{...options(),mode:$('dream-mode').value,id:anchor?state.selected:null}:
      {...options(),query:q,graph:$('graph-toggle').checked,engine:$('engine-select').value,detail_decay:$('detail-decay').checked};
    try{
      const data=await api(isDream?'dream':'query',payload);
      if(current===epoch)trace(data,isDream);
    }catch(e){if(current===epoch){label(s,e.message);toast(e.message);}}
    finally{pending=false;busy();}
  }
  function setMode(name){
    if(mode!==name){stop();if(state.loaded)clearTrace();}
    mode=name;
    if(state.loaded)refreshTime();
    btnAll('[data-mode]',b=>{
      b.classList.toggle('current',b.dataset.mode===mode);
      b.setAttribute('aria-pressed',String(b.dataset.mode===mode));
    });
    for(const m of ['time','query','dream'])$(m+'-dock').hidden=mode!==m;
    label('subtitle',mode==='query'?'从一点线索，重返一段经历。':mode==='dream'?'把白天的记忆，拼成一个梦。':'把时间推远，看看哪些记忆还亮着。');
  }

  async function load(scope='all',id){
    const data=await api('state');
    db=data;
    for(const n of db.nodes)n.search=[n.text,...n.tags,...n.entities,...Object.values(n.context)].join(' ').toLowerCase();
    ticket=db.nodes.find(n=>n.id===db.ticket);
    for(const option of $('dataset-select').options){
      option.dataset.title??=option.textContent;
      const count=db.nodes.filter(n=>inScope(n,option.value)).length;
      option.textContent=option.dataset.title+'  '+fmt(count);
    }
    changeScope(scope,id===undefined?db.ticket:id);
    state.loaded=true;label('connection','本地记忆库已连接');
    document.querySelector('main').inert=false;
  }
  async function write(name,body,b){
    if(writing)return;
    stop();writing=true;b.disabled=true;
    const scope=state.dataset;
    const before=b.textContent;
    b.textContent='保存中…';$('add-error').textContent='';
    let saved;
    try{
      saved=await api(name,{days:state.days,...body});
      const id=saved.id||body.id;
      if(name==='remember'){$('add-dialog').close();$('add-form').reset();}
      const next=(name==='remember'&&scope!=='manual')||(name==='link'&&!state.nodeMap.has(body.target))?'all':scope;
      await load(next,id);
      if(name!=='pin')net.focus(id);
      toast(name==='remember'?'已写入 #'+id+(saved.indexed?'':'，语义索引待补全'):name==='link'?'已关联 #'+body.target:body.pinned?'已固定记忆':'已取消固定');
    }catch(e){
      const msg=saved?'已经保存，请刷新页面读取更新':e.message;
      if($('add-dialog').open)label('add-error',msg);else toast(msg);
    }finally{writing=false;b.disabled=false;b.textContent=before;}
  }

  function bind(){
    bindRegions();
    $('dataset-select').onchange=e=>{stop();changeScope(e.target.value);};
    for(const id of ['time-range','fast-range'])$(id).oninput=e=>{stop();cycle(+e.target.value);};
    $('time-play').onclick=play;
    $('detail-decay').onchange=()=>{refreshTime();if(traceKind==='query'||pending)clearTrace();};
    $('confirm').onchange=e=>{
      confirmTrial=e.target.checked;cycle(state.days);net.updateEdges();
      toast(confirmTrial?'模拟在第 5 年重温车票，原始记录保持不变':'已回到自然衰减');
    };
    $('show-ticket').onclick=()=>{
      if(!state.nodeMap.has(db.ticket))changeScope('fish');
      selectNode(db.ticket,true);
    };
    btnAll('[data-day]',b=>b.onclick=()=>{stop();cycle(+b.dataset.day);});
    btnAll('[data-mode]',b=>b.onclick=()=>setMode(b.dataset.mode));
    $('node-search').oninput=search;
    $('node-search').onkeydown=e=>{
      if(e.key==='Enter'&&!e.isComposing&&searchMatches.length)selectNode(searchMatches[0].id,true);
    };
    $('memory-select').onchange=e=>{if(e.target.value)selectNode(+e.target.value,true);};
    $('query-form').onsubmit=e=>{e.preventDefault();request(false);};
    btnAll('[data-query]',b=>b.onclick=()=>{
      if(pending)return;
      $('query-input').value=b.dataset.query;request(false);
    });
    $('clear-trace').onclick=()=>{clearTrace();net.reset();};
    $('dream-anchor').onclick=()=>request(true,true);
    $('dream-random').onclick=()=>request(true);
    $('edge-density').onchange=e=>{
      state.limit=e.target.value==='all'?Infinity:+e.target.value;
      net.updateEdges();
    };
    $('zoom-in').onclick=()=>net.zoomBy(1.32);
    $('zoom-out').onclick=()=>net.zoomBy(.75);
    $('reset-view').onclick=()=>{state.filter=null;drawSelection();net.reset();};
    $('reset-view').title='恢复全部类别和视角';
    $('pause').onclick=()=>{state.paused=!state.paused;paused();};
    function paused(){
      label('pause',state.paused?'▷':'Ⅱ');
      $('pause').setAttribute('aria-pressed',String(state.paused));
      $('pause').title=state.paused?'继续流动':'暂停流动';
      $('pause').setAttribute('aria-label',$('pause').title);
    }
    paused();
    $('expand').onclick=()=>{
      const wide=document.body.classList.toggle('wide');
      $('expand').setAttribute('aria-pressed',String(wide));
      $('expand').title=wide?'退出展开 · Esc':'展开网络';
      label('expand',wide?'×':'⛶');
    };
    document.addEventListener('keydown',e=>{
      if(e.key==='Escape'&&document.body.classList.contains('wide'))$('expand').click();
    });
    $('open-add').onclick=()=>{
      stop();
      $('add-link-label').hidden=!selected();
      $('add-link').checked=!!selected();
      label('add-target','#'+state.selected);
      label('add-when','将写入模拟日期 '+date(now())+'。给新意象加上正文中出现的 2 至 7 字标签，方便它入梦。');
      label('add-error','');$('add-dialog').showModal();
    };
    $('close-add').onclick=()=>$('add-dialog').close();
    $('add-form').onsubmit=e=>{
      e.preventDefault();
      const tags=$('memory-tags').value.split(/[\s,，、;；]+/).filter(Boolean);
      write('remember',{text:$('memory-text').value.trim(),kind:$('memory-kind').value,tags,
        link:$('add-link').checked?state.selected:null},$('save-memory'));
    };
  }
  // Keep graph controls above the active dock at every viewport size.
  const panel=canvas.parentElement;
  function measureDock(){
    const dock=$(mode+'-dock');
    if(dock.offsetHeight){
      panel.style.setProperty('--dock-top',Math.ceil(panel.offsetHeight-dock.offsetTop+12)+'px');
    }
    net.resize();
  }
  const layoutObserver=new ResizeObserver(measureDock);
  document.querySelectorAll('.query-dock').forEach(el=>layoutObserver.observe(el));
  document.querySelector('main').inert=true;
  bind();
  load().catch(e=>{label('connection','加载失败，请刷新重试');toast(e.message);console.error(e);});
})();