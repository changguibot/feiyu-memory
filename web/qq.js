(()=>{
'use strict';
const $=id=>document.getElementById(id);
const token=location.hash.slice(1)||sessionStorage.getItem("qq_console");
history.replaceState(null,"",location.pathname);
if(token)sessionStorage.setItem("qq_console",token);
const kinds={
  episode:{name:"经历",color:"#b39cff",center:[-106,-32,5]},
  fact:{name:"事实",color:"#6ee7ed",center:[100,-43,0]},
  preference:{name:"偏好",color:"#f3b987",center:[-75,75,25]},
  working:{name:"近期计划",color:"#82dfba",center:[86,80,20]},
  text:{name:"文字消息",color:"#87baff",center:[-60,10,0]},
  image:{name:"图片消息",color:"#b39cff",center:[70,-20,0]},
  question:{name:"提问",color:"#f3b987",center:[-80,25,0]},
  saved:{name:"已记住",color:"#65eada",center:[15,95,0]},
  removed:{name:"已删除",color:"#8292ae",center:[20,-80,0]},
  person:{name:"人物",color:"#7fb7ff",center:[-125,-28,0]},
  shared:{name:"共同经历",color:"#febc73",center:[0,0,0]},
  self:{name:"肥鱼的经验",color:"#be9cff",center:[118,-48,10]},
  topic:{name:"话题",color:"#79dbb1",center:[78,76,15]},
  emotion:{name:"情绪印象",color:"#ff9c86",center:[-86,-60,6]},
  sleep:{name:"睡眠整理",color:"#8bb7ff",center:[8,-50,15]},
  thought:{name:"主动回忆",color:"#ffcf82",center:[86,75,8]},
  opinion:{name:"看法",color:"#77e0b1",center:[-55,79,-13]},
  personal:{name:"个人记忆",color:"#6ee7ed",center:[-95,82,18]}
};
const state={spread:true,nodes:[],edges:[],selected:null,paused:matchMedia("(prefers-reduced-motion: reduce)").matches,hits:new Map(),paths:new Map(),days:0,rotX:0,rotY:0,zoom:1};
let lab=false,owner=null,db=null,busy=false,preview=false,layer="lasting";
const isGraph=()=>layer==="social"||layer==="growth";
const net=window.createNetwork({state,kinds,canvas:$("network"),$,selectNode(id){
  select(id);
  if(isGraph()){
    if(innerWidth<=850)openReader();
    else document.querySelector(".inspect").scrollTop=0;
  }
}});
const text=(id,v)=>$(id).textContent=v;
const date=t=>t?new Date(t*1000).toLocaleString("zh-CN",{month:"2-digit",day:"2-digit",hour:"2-digit",minute:"2-digit",year:"numeric"}):"—";
const clock=t=>new Date(t*1000).toLocaleTimeString("zh-CN",{hour:"2-digit",minute:"2-digit",hour12:false});
function el(tag,s,cls){
  const e=document.createElement(tag);e.textContent=s||"";if(cls)e.className=cls;return e;
}
function item(s,sub,fn,active=false){
  const e=el("button","","entry"+(active?" active":""));e.append(el("span",s),el("small",sub));e.title=s;e.onclick=fn;return e;
}
function rows(p,fields){
  p.replaceChildren();for(const [k,v] of fields)p.append(el("dt",k),el("dd",String(v)));
}
const currentNode=()=>state.nodes.find(v=>v.id===state.selected);
const sourceText=n=>n.saved.map(id=>db.nodes.find(m=>m.id===id)?.text).filter(Boolean).join(" · ");
function excerpt(n){
  return n.message||sourceText(n)||(n.kind==="image"?"[图片] "+(n.reply||""):n.unavailable||n.result);
}
function addBubble(parent,name,body,cls){
  const entry=el("div","","bubble "+cls);
  entry.append(el("small",name),el("p",body));
  parent.append(entry);
}
function conversation(parent,n,full){
  parent.replaceChildren();
  if(n.message)addBubble(parent,n.source?.startsWith("本机日志")?"消息摘要":"QQ 消息",n.message,"incoming");
  else if(n.kind==="image"&&!n.unavailable)addBubble(parent,"QQ 消息","[图片]","incoming");
  else if(n.saved.length)addBubble(parent,"已保存的原话",sourceText(n),"incoming");
  else if(n.kind!=="removed")parent.append(el("p",n.unavailable||"仅有处理记录，找不到可核对的原文。","hint"));
  for(const [i,key] of (n.pictures||[]).entries()){
    const button=el("button","查看图片"+(n.pictures.length>1?" "+(i+1):"")+" ↗","image-button");
    button.onclick=()=>openReader(key);
    parent.append(button);
  }
  if(n.kind==="image"&&!n.pictures?.length)parent.append(el("p","本机没有可预览的图片。","hint"));
  if(n.reply)addBubble(parent,"肥鱼回复",n.reply,"outgoing");
  else if(full&&!n.redacted)parent.append(el("p","没有可展示的回复。","hint"));
  parent.append(el("div",n.result,"result-line"));
  if(n.source)parent.append(el("small","来源 · "+n.source,"source-line"));
}
async function openReader(key){
  const n=currentNode();
  if(!n)return;
  const dialog=$("reader"), body=$("reader-content");
  const stamp=n.at||n.occurred;
  text("reader-title",({recent:"对话详情",social:"关联详情",growth:"成长记忆",lasting:"记忆原话"})[layer]+(stamp?"　"+date(stamp):""));
  body.replaceChildren();
  if(isGraph()){
    addBubble(body,kinds[n.kind].name+" · "+n.text,n.detail||n.text,"incoming");
    const links=el("div","","relation-list");
    fillLinks(links,n,true);
    if(links.childElementCount)body.append(el("h3","直接关联"),links);
  }
  else if(layer==="recent")conversation(body,n,true);
  else addBubble(body,kinds[n.kind].name+" · #"+n.id,n.text,"incoming");
  if(!dialog.open)dialog.showModal();
  dialog.scrollTop=0;
  if(!key||!n.pictures?.includes(key))return;
  const box=el("div","正在读取本机图片…","picture-box");
  body.prepend(box);
  try{
    const r=await fetch("/panel",{method:"POST",headers:{"Content-Type":"application/json","X-Session":token||""},body:JSON.stringify({op:"picture",lab:false,owner,key})});
    if(!r.ok)throw Error();
    const data=await r.json();
    if(!/^data:image\/(jpeg|png|webp);base64,/.test(data.image))throw Error();
    if(!box.isConnected||!dialog.open||currentNode()!==n)return;
    const img=el("img");img.alt="本轮 QQ 图片";
    img.onerror=()=>{box.textContent="图片无法解码。";};
    img.src=data.image;box.replaceChildren(img);
  }catch{box.textContent="这张图片已失效，刷新数据后重试。";}
}
$("expand-social").onclick=$("expand-memory").onclick=$("view-turn").onclick=$("expand-turn").onclick=()=>openReader();
$("close-reader").onclick=()=>$("reader").close();
$("reader").onclose=()=>$("reader-content").replaceChildren();
function people(){
  const list=$("people");list.replaceChildren();
  for(const p of db?.people||[]){
    if(!p.label.includes($("find").value.trim()))continue;
    list.append(item(p.label,(p.paused?"已暂停 · ":"")+p.total+" 条长期记忆 · "+p.turns+" 次文字处理",()=>call("state",{owner:p.owner},lab,true,false,isGraph()?layer:null),owner===p.owner));
  }
}
function relationButton(n,reason,reader=false){
  const row=item(n.text,reason,()=>{
    select(n.id);
    if(reader)openReader();
    else document.querySelector(".inspect").scrollTop=0;
  },state.selected===n.id);
  row.style.setProperty("--tone",kinds[n.kind].color);
  row.dataset.id=n.id;
  return row;
}
function fillLinks(panel,n,reader=false){
  panel.replaceChildren();
  const byId=new Map(state.nodes.map(node=>[node.id,node]));
  for(const e of state.edges){
    if(e.a!==n.id&&e.b!==n.id)continue;
    const other=byId.get(e.a===n.id?e.b:e.a);
    if(other)panel.append(relationButton(other,e.relation+" · "+kinds[other.kind].name,reader));
  }
}
function selectSocial(n){
  const detail=$("social-detail"), links=$("social-links");
  detail.replaceChildren();links.replaceChildren();
  $("expand-social").hidden=$("social-nearby").hidden=!n;
  $("social-nodes").value=n?.id??"";
  text("scene-edges",state.edges.length+" 条关联");
  for(const btn of $("social-legend").children)btn.classList.toggle("active",btn.dataset.kind===n?.kind);
  for(const btn of $("social-hits").children)btn.classList.toggle("active",Number(btn.dataset.id)===n?.id);
  if(!n)return;
  const type=kinds[n.kind], card=el("div","","node-card");
  card.style.setProperty("--tone",type.color);
  const meta=el("div","","line");
  meta.append(el("span",type.name),el("small",n.at?date(n.at):""));
  card.append(meta,el("h3",n.text));
  if(n.detail&&n.detail!==n.text)card.append(el("p",n.detail));
  const memory=db.nodes.find(m=>m.id===n.mid);
  if(memory){
    const button=el("button","查看个人记忆 #"+memory.id+" ↗","view-full");
    button.onclick=()=>{if(!busy){switchLayer("lasting");select(memory.id);}};
    card.append(button);
  }
  detail.append(card);
  fillLinks(links,n);
  text("social-degree",links.childElementCount+" 条");
  if(!links.childElementCount)links.append(el("p","还没有其他记忆与它相连。","hint"));
}
function select(id,focus=false){
  const n=state.nodes.find(v=>v.id===id);
  state.selected=n?.id??null;
  net.updateEdges();
  if(focus&&n)net.focus(id);
  if(isGraph()){
    selectSocial(n);
    return;
  }
  if(layer==="recent"){
    for(const row of $("interactions").children){
      row.classList.toggle("active",Number(row.dataset.id)===id);
      row.setAttribute("aria-pressed",String(Number(row.dataset.id)===id));
    }
    const outcome=$("outcome");outcome.replaceChildren();
    if(!n)return;
    text("when",date(n.at));text("turn-time",clock(n.at)+"　"+n.title);
    text("turn-brief",excerpt(n));
    conversation(outcome,n,false);
    for(const mid of n.saved){
      const m=db.nodes.find(v=>v.id===mid);
      if(m)outcome.append(item(m.text,"打开长期记忆 #"+mid+" ↗",()=>{if(!busy){switchLayer("lasting");select(mid);}}));
    }
    return;
  }
  const detail=$("detail");detail.replaceChildren();$("links").replaceChildren();
  $("expand-memory").hidden=!n;
  $("operate").hidden=!n;$("nodes").value=n?.id||"";
  text("num",n?"#"+id:"");
  if(!n)return;
  const tag=el("div");
  for(const t of [kinds[n.kind].name,...new Set(n.tags)]) tag.append(el("span",t,"tag"));
  const stats=el("dl");
  rows(stats,[["状态",n.status!=="active"?"历史版本":n.pinned?"已固定":n.active?"可检索":"已休眠"],["记忆强度",(n.strength*100).toFixed(1)+"%"],["首次记录",date(n.occurred)],["再次确认",n.confirmations+" 次"],["检索命中",n.hits+" 次"],["最近命中",date(n.last_hit)]]);
  detail.append(el("p",n.text,"memory-text"),tag,stats);
  const turn=db.recent?.find(v=>v.saved.includes(id));
  if(turn){
    const button=el("button","查看这次对话 ↗","image-button");
    button.onclick=()=>{if(busy)return;switchLayer("recent");const row=state.nodes.find(v=>v.at===turn.at&&v.saved.includes(id));if(row)select(row.id);};
    detail.insertBefore(button,tag);
  }
  $("pin").hidden=$("connect").hidden=n.status!=="active";
  text("pin",n.pinned?"取消固定":"固定记忆");
  for(const e of state.edges){
    if(![e.a,e.b].includes(id))continue;
    const other=state.nodes.find(v=>v.id===(e.a===id?e.b:e.a));
    const relation=({shared_topic:"共同主题",shared_entity:"共同对象",revision:"更新记录",manual:"手动关联"})[e.relation];
    if(other)$("links").append(item(other.text,relation+" · #"+other.id,()=>select(other.id,true)));
  }
}
function switchLayer(next){
  if(busy||!db||layer===next)return;
  render(db,preview?"search":"state",false,false,next);
}
function renderSocial(social,keep){
  const growth=layer==="growth";
  text("network-title",growth?"成长记忆":"关系网络");
  text("network-en",growth?"REFLECTION":"CONNECTIONS");
  const group=social?.is_group, paused=!!db.profile?.paused;
  const nodes=state.nodes, sel=$("social-nodes");
  const hits=(social?.hits||[]).map(id=>nodes.find(n=>n.id===id)).filter(Boolean);
  text("social-scope",group?"同群可见":"私聊范围");
  text("social-note",group?"共同经历和群内话题只在原群联想。个人记忆只取自所选发言人。":"私聊保留个人记忆。选择群聊，可以看到不同成员共同参与的经历。");
  $("social-demo").hidden=!!group;
  text("social-demo",lab?"查看群 9001 的健身约定 ↗":"用沙盒体验群聊约定 ↗");
  text("stats",nodes.length+" 个节点");
  text("legend","点选图例切换节点　·　拖动旋转　·　滚轮缩放");
  text("welcome-title",paused?"本会话已暂停":!social&&db.profile?"当前服务不支持关系网络":"还没有可展示的关联");
  text("welcome-text",paused?"开启此会话记忆后再查看。":!social&&db.profile?"重新打开「启动QQ记忆管理台.cmd」以使用新版服务。":group?"记录一次大家的约定，看看它会连到谁。":"在群聊沙盒里看看肥鱼如何记住大家的约定。");
  $("try").hidden=!!group||paused;
  text("try","体验群聊沙盒 ↗");
  text("dock-title","✦　联想检索");
  $("query").placeholder=group?"例：我们周末有什么安排？":"例：你记得我喜欢什么吗？";
  if(preview)text("status","本次检索命中 "+hits.length+" 个关系节点。点击「刷新数据」返回实时视图。");
  else if(!db.result)text("status",group?"群内联想只使用本群的共同记录。":"当前只展示本会话可见的关联。");
  if(growth){
    text("social-scope",group?"本群个人记录":"仅本会话");
    text("social-note","看法来自反复出现的经历或明确反馈。点击关联节点可追溯原话。");
    $("social-demo").hidden=lab;
    text("social-demo","体验成长沙盒 ↗");
    $("try").hidden=lab||paused;
    text("try","体验成长沙盒 ↗");
    text("last-rest",social?.slept?"上次整理  "+date(social.slept):"每天凌晨 3 点后整理");
    $("thought-toggle").hidden=!!group||!social;
    $("thought-toggle").disabled=$("rest").disabled=paused||!social;
    text("thought-toggle",social?.enabled?"关闭主动回忆":"开启主动回忆");
    if(!db.result)text("status",paused?"本会话已暂停。":group?"整理仅作用于当前发言人。群内不主动翻起往事。":"主动回忆只在合适的私聊中提供话题，不会自行发消息。");
    text("welcome-title",paused?"本会话已暂停":!db.profile?"还没有会话":"请重新打开新版管理台");
    text("welcome-text",paused?"恢复会话记忆后可查看成长记录。":"可以先用模拟数据看看肥鱼的变化。");
  }
  const legend=$("social-legend");
  for(const kind of growth?["emotion","sleep","thought","opinion","personal"]:["person","shared","topic","self","personal"]){
    const entries=nodes.filter(n=>n.kind===kind);
    if(!entries.length)continue;
    const btn=el("button",kinds[kind].name);
    btn.style.setProperty("--tone",kinds[kind].color);
    btn.dataset.kind=kind;
    btn.title=kinds[kind].name+" · "+entries.length+" 个节点，点击依次查看";
    btn.onclick=()=>{
      const index=(entries.findIndex(n=>n.id===state.selected)+1)%entries.length;
      select(entries[index].id);
    };
    legend.append(btn);
  }
  legend.hidden=!nodes.length;
  $("social-recall").hidden=!hits.length&&!preview;
  text("social-hit-title",preview?"检索命中":"上次唤起");
  text("social-total",hits.length+" 个节点");
  for(const n of hits){
    state.hits.set(n.id,"direct");
    $("social-hits").append(relationButton(n,kinds[n.kind].name));
  }
  if(preview&&!hits.length)$("social-hits").append(el("p","未命中关联，请换个问法。","hint"));
  sel.hidden=!nodes.length;
  for(const n of nodes)sel.add(new Option(kinds[n.kind].name+" · "+n.text,n.id));
  const chosen=hits[0]||keep||(growth&&nodes.find(n=>n.kind==="opinion"||n.kind==="sleep"&&n.id!==-2))||nodes.find(n=>n.kind==="shared")||nodes.find(n=>n.kind==="self")||nodes[0];
  select(chosen?.id);
  if(hits.length)net.pulse();
}
function render(d,op,reset,silent,requested=null){
  if($("reader").open)$("reader").close();
  const previous=layer==="recent"?currentNode():null, oldLayer=layer;
  const p=d.profile;
  const recent=d.recent||[];
  const first=reset||!db?.profile||p?.owner!==owner;
  const newFact=!first&&d.nodes.length>db.nodes.length;
  if(requested)layer=requested;
  else if(reset||!isGraph()){
    if(newFact||!recent.length||lab||op==="search"||p?.paused)layer="lasting";
    else if(first||!db?.recent?.length)layer=!d.nodes.length||recent.some(r=>r.message||r.reply||r.pictures?.length)?"recent":"lasting";
  }
  const timeline=layer==="recent", graph=isGraph(), growth=layer==="growth",social=growth?d.growth:d.social;
  // The renderer's labelled mode draws captions for both activity and relationship nodes.
  state.timeline=timeline||graph;
  const nodes=graph?(social?.nodes||[]).map(n=>({
    ...n,active:true,strength:1,importance:n.kind==="shared"?1:.8,
    caption:n.text.length>12?n.text.slice(0,11)+"…":n.text
  })):timeline?[...recent].reverse().map((r,i)=>({
    ...r,id:-(i+1),caption:clock(r.at)+"  "+r.title,text:clock(r.at)+" · "+r.title+"　"+(r.message||r.reply||r.result).slice(0,45),active:true,strength:1,importance:.9
  })):d.nodes.map(n=>({...n}));
  const redraw=first||layer!==oldLayer||timeline||nodes.map(n=>n.id).join()!==state.nodes.map(n=>n.id).join()||
    (graph&&nodes.some((n,i)=>n.text!==state.nodes[i].text||n.kind!==state.nodes[i].kind));
  if(first||layer!==oldLayer){
    state.selected=null;
    document.querySelector(".inspect").scrollTop=0;
    $("target").value="";
  }
  owner=p?.owner||null;
  db=d;state.nodes=nodes;
  state.edges=graph?social?.edges||[]:timeline?nodes.slice(1).map((n,i)=>({a:nodes[i].id,b:n.id,relation:"next"})):d.edges;
  if(redraw)net.geometry(nodes);
  people();
  $("live").setAttribute("aria-pressed",String(!lab));$("sandbox").setAttribute("aria-pressed",String(lab));
  document.body.classList.toggle("lab",lab);
  text("mode",lab?"SANDBOX · 模拟数据":"QQ · 本机记录");
  text("count",d.people.length);text("heading",p?p.label:"肥鱼的记忆网络");
  $("layers").hidden=false;
  $("recent").hidden=lab||!p||!recent.length;
  $("recent").setAttribute("aria-pressed",String(timeline));
  $("lasting").setAttribute("aria-pressed",String(layer==="lasting"));
  $("social").setAttribute("aria-pressed",String(layer==="social"));
  $("growth").setAttribute("aria-pressed",String(growth));
  text("recent","最近互动 "+recent.length);
  text("lasting","长期记忆 "+d.nodes.length);
  $("social-panel").hidden=!graph;
  $("memory-panel").hidden=timeline||graph;
  $("memory-search").hidden=timeline||growth;
  $("rest-tools").hidden=!growth;
  $("activity-panel").hidden=$("activity-note").hidden=!timeline;
  for(const id of ["social-legend","social-nodes","social-detail","social-links","social-hits"])$(id).replaceChildren();
  $("social-legend").hidden=true;
  text("legend","拖动旋转　·　滚轮缩放　·　点击查看详情");
  $("query").placeholder="例：我养的宠物叫什么？";
  text("try","试一段模拟对话 ↗");
  text("stats",timeline?recent.length+" 次互动 · "+d.nodes.length+" 条长期记忆":d.nodes.length+" 个节点 · "+d.nodes.filter(n=>n.active).length+" 条可检索");
  $("empty").hidden=!!nodes.length;
  text("welcome-title",p?.paused?"已暂停长期记忆":p?"还没有长期记忆":"等待第一段 QQ 记忆");
  text("welcome-text",lab?"在下方输入一句话，点击「模拟发言」试试。":p?.paused?"点「开启此会话记忆」后恢复读写。":p&&!d.recent?"本窗口运行的是旧版服务，请重新打开「启动QQ记忆管理台.cmd」。":"提问、闲聊和图片通常不会保存。可以在 QQ 发送「我喜欢拍日落」，或用 /记忆 记住 指定一件事。");
  $("try").hidden=lab;$("simulate").hidden=!lab;
  $("query").disabled=$("search").disabled=!p;
  text("dock-title",lab?"✦　模拟对话":"✦　检索预览");
  text("hint",lab?"临时数据 · 关闭服务后清空":"预览不会写入记忆");
  $("portrait").hidden=!p;
  if(p){
    text("pause",p.paused?"开启此会话记忆":"暂停此会话记忆");
    rows($("profile"),[["来往阶段",p.stage],["文字互动天数",p.days+" 天"],["近期自述情绪",p.mood||"未提及"],["上次处理文字",date(p.last)]]);
  }
  if(!silent||newFact||first)text("status",d.result||(lab?"仅在沙盒内处理，不向 QQ 发消息。":newFact?"检测到新增长期记忆，已切换视图。":timeline?"最近互动只供查看，不参与长期检索。":"自动刷新 · 不向 QQ 发送消息。"));
  preview=op==="search"&&!growth;
  state.hits.clear();state.paths.clear();
  $("interactions").replaceChildren();$("outcome").replaceChildren();
  text("turn-brief","");
  if(p&&!lab&&!d.detail_version)text("status","当前服务为旧版，请重新打开「启动QQ记忆管理台.cmd」查看对话详情。");
  if(graph||timeline){
    for(const id of ["trace","detail","links","nodes"])$(id).replaceChildren();
    $("operate").hidden=true;
  }
  if(graph){
    renderSocial(social,currentNode());
    return;
  }
  if(timeline){
    const images=recent.filter(r=>r.kind==="image").length;
    text("activity-totals",(recent.length-images)+" 次文字处理　·　"+images+" 条图片消息");
    for(const n of [...nodes].reverse()){
      const row=item(excerpt(n),clock(n.at)+"　"+n.title+" · "+n.result,()=>{
        select(n.id);
        if(innerWidth<=850)openReader();
        else document.querySelector(".inspect").scrollTop=0;
      });
      row.style.setProperty("--tone",kinds[n.kind].color);
      row.dataset.id=n.id;
      $("interactions").append(row);
    }
    const keep=!first&&previous&&nodes.find(n=>n.at===previous.at&&n.kind===previous.kind&&n.message===previous.message&&n.reply===previous.reply);
    select(keep?.id||nodes.at(-1)?.id);
    net.pulse();
    return;
  }
  text("trace-title",preview?"检索预览":"上次唤起");text("engine",preview?"":p?.engine||"");
  const trace=$("trace");trace.replaceChildren();
  for(const h of p?.recalled||[]){
    const n=d.nodes.find(v=>v.id===h.id);if(!n)continue;
    const from=h.reason.match(/#(\d+)/);
    state.hits.set(n.id,from?"related":"direct");
    if(from)state.paths.set([+from[1],n.id].sort((a,b)=>a-b).join(":"),+from[1]);
    trace.append(item(n.text,h.reason+" · #"+n.id,()=>select(n.id,true)));
  }
  if(!trace.childElementCount)trace.append(el("p",preview?"没有匹配的记录。":"有记忆被检索时，这里会列出命中原因。","hint"));
  const sel=$("nodes");sel.replaceChildren();sel.disabled=!d.nodes.length;
  for(const n of [...d.nodes].reverse())sel.add(new Option("#"+n.id+" · "+n.text.slice(0,35),n.id));
  const keep=!reset&&op!=="search"&&op!=="simulate"&&d.nodes.some(n=>n.id===state.selected);
  select(newFact?d.nodes.at(-1)?.id:keep?state.selected:p?.recalled[0]?.id||d.nodes.at(-1)?.id);
  if(preview)net.pulse();
}
async function fetchPanel(body){
  const response=await fetch("/panel",{method:"POST",headers:{"Content-Type":"application/json","X-Session":token||""},body:JSON.stringify(body)});
  const d=await response.json();if(!response.ok)throw Error(d.error);
  return d;
}
async function call(op="state",extra={},nextLab=lab,reset=false,silent=false,requested=null,demo=false){
  if(busy)return;
  if(["pin","unpin","forget","link"].includes(op)&&
    (layer!=="lasting"||!db?.nodes.some(n=>n.id===extra.id)))return;
  busy=true;
  if(!silent)text("status","正在读取本机记忆…");
  try{
    let d=await fetchPanel({op,lab:nextLab,owner:nextLab===lab?owner:null,...extra});
    if(demo){
      const group=d.people.find(p=>p.label.startsWith("群"));
      if(!group||!d.social)throw Error("请重新打开「启动QQ记忆管理台.cmd」加载群聊沙盒。");
      if(group.owner!==d.profile?.owner)d=await fetchPanel({op:"state",lab:true,owner:group.owner});
    }
    if(reset){$("find").value="";$("target").value="";$("query").value="";}
    lab=nextLab;
    if(silent&&JSON.stringify(db)===JSON.stringify(d))return;
    render(d,op,reset,silent,requested);
    if(op==="simulate")$("query").value="";
    if(op==="link")$("target").value="";
  }catch(e){
    text("status",e.message);
    if(!db){text("welcome-title","无法连接管理台");text("welcome-text","请从「启动QQ记忆管理台.cmd」打开。");}
  }finally{busy=false;}
}
$("find").oninput=people;
$("recent").onclick=()=>switchLayer("recent");
$("lasting").onclick=()=>switchLayer("lasting");
$("social").onclick=()=>switchLayer("social");
$("growth").onclick=()=>switchLayer("growth");
$("rest").onclick=()=>call("rest");
$("thought-toggle").onclick=()=>call(db.growth.enabled?"mute":"unmute");
$("social-nodes").onchange=e=>select(+e.target.value);
$("social-demo").onclick=()=>layer==="growth"?call("state",{owner:null},true,true,false,"growth"):call("state",{},true,true,false,"social",true);
$("sandbox").onclick=()=>call("state",{},true,true);
$("try").onclick=()=>isGraph()?$("social-demo").click():$("sandbox").click();
$("live").onclick=()=>call("state",{},false,true);
$("refresh").onclick=()=>call();
$("nodes").onchange=e=>{if(layer==="lasting")select(+e.target.value,true);};
$("form").onsubmit=e=>{
  e.preventDefault();
  const s=$("query").value.trim();
  if(s)call(e.submitter?.id==="simulate"?"simulate":"search",{text:s});
};
$("pin").onclick=()=>call(currentNode()?.pinned?"unpin":"pin",{id:state.selected});
$("pause").onclick=()=>call(db.profile.paused?"resume":"pause");
$("forget").onclick=()=>{
  if(layer!=="lasting"||!currentNode())return;
  if(confirm("永久删除当前会话的长期记忆 #"+state.selected+"？此操作无法撤销，QQ 聊天记录不受影响。"))call("forget",{id:state.selected});
};
$("connect").onsubmit=e=>{e.preventDefault();call("link",{id:state.selected,target:+$("target").value});};
$("plus").onclick=()=>net.zoomBy(1.3);$("minus").onclick=()=>net.zoomBy(.77);$("reset").onclick=()=>net.reset();
if(location.pathname==="/growth"){
  call("state",{},true,true,false,"growth");
}else if(location.pathname==="/demo"){
  $("query").value="周末有什么安排？";
  call("state",{},true,false,false,"social",true);
}else if($("live").disabled){call("state",{},true,true);}else call();
setInterval(()=>{if(!lab&&!preview&&!document.hidden&&!busy&&!$("reader").open)call("state",{},false,false,true);},7000);
})();
