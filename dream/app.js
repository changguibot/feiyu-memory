(()=>{
'use strict';
const icons={moon:'M20.7 14.8A9 9 0 0 1 9.2 3.3a9 9 0 1 0 11.5 11.5Z M16 3v6m-3-3h6m2 3v3m-1.5-1.5h3',time:'M3 11a9 9 0 1 1 2 7M3 5v6h6M12 7v5l4 3',search:'M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0ZM15 15l6 6',help:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM9 9a3 3 0 1 1 4 2.9Q12 12 12 14M12 17h.1',expand:'M4 9V4h5m6 0h5v5m0 6v5h-5m-6 0H4v-5',pause:'M8 5v14M16 5v14',play:'M6 4l13 8-13 8Z',left:'M15 5l-7 7 7 7',right:'M9 5l7 7-7 7',copy:'M9 8h11v13H9ZM15 5V3H4v13h2',reset:'M3 11a9 9 0 1 1 2 7M3 5v6h6',x:'M5 5l14 14m0-14L5 19',ticket:'M3 5h18v4a3 3 0 0 0 0 6v4H3v-4a3 3 0 0 0 0-6ZM15 6v2m0 3v2m0 3v2'};
const $=id=>document.getElementById(id), put=(id,v)=>$(id).textContent=v;
const ico=k=>'<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="'+icons[k]+'"/></svg>';
document.querySelectorAll('[data-icon]').forEach(el=>el.innerHTML=ico(el.dataset.icon));
const api=experimentAPI(DB), f=api.byId.get(DB.focus), c=$('sky'), g=c.getContext('2d'), draw=buildScene(DB);
const esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const pad=n=>String(n).padStart(2,'0'), pct=x=>(100*x).toFixed(2)+'%', model='DeepSeek-R1 · 1.5B';
let which=0,age=false,checked=false,day=0,t=0,prev=0,play=false,paused=matchMedia('(prefers-reduced-motion: reduce)').matches,requesting=false;
let snap=api.snapshot(0),focus=[],dirty=true,time0,day0,toastTimer,back=null;
const live=location.protocol==='http:'&&location.hostname==='127.0.0.1'&&document.documentElement.hasAttribute('data-feiyu-live');
function toast(text){clearTimeout(toastTimer);put('toast',text);$('toast').hidden=false;toastTimer=setTimeout(()=>$('toast').hidden=true,2200)}
function source(n,caption){
 return '<button class="source" data-id="'+n.id+'"><span class="code">#'+String(n.id).padStart(3,'0')+'</span><div><b>'+esc(caption||n.obj)+'</b><span class="excerpt">'+esc(n.text)+'</span></div><i>'+ico('right')+'</i></button>'
}
function show(title,html){
 playState(false);put('title',title);$('contents').innerHTML=html;
 if(!$('modal').open)$('modal').showModal();$('modal').scrollTop=0
}
$('close').onclick=()=>$('modal').close();$('modal').onclick=e=>{if(e.target===$('modal')&&(e.clientX<$('modal').getBoundingClientRect().left||e.clientX>$('modal').getBoundingClientRect().right||e.clientY<$('modal').getBoundingClientRect().top||e.clientY>$('modal').getBoundingClientRect().bottom))$('modal').close()};
$('modal').onclose=()=>back=null;
function detail(id){
 const n=api.byId.get(id),s=snap.values[id],nm={working:'待办',episode:'经历',fact:'事实',preference:'偏好'}[n.kind];
 const observed=age&&checked&&n.id===f.id&&day>=DB.recheck.day;
 show('记忆 #'+id+'　'+n.obj,'<p class="quote">'+esc(n.text)+'</p><p>'+nm+' · '+esc(n.place)+' · '+(n.age?'实验开始前 '+n.age+' 天':'实验起点当天')+'</p>'+
 '<h3>第 '+(age?day:0)+' 天 · '+(s>=DB.threshold?'可检索':'已休眠')+'</h3><p>记忆强度 '+pct(s)+'，检索线 '+pct(DB.threshold)+'。重要度 '+n.importance.toFixed(2)+'，有效半衰期 '+(observed?DB.recheck.half:n.half).toFixed(1)+' 天。</p>'+
 (observed?'<h3>第 1,825 天的新证据</h3><p>'+esc(DB.recheck.text)+'</p>':'')+
 '<div class="small">虚构日记 · 原文始终保留，查看记录不改变强度。</div>'+(back?'<button class="minor" id="back">返回检索结果</button>':''));
 if(back)$('back').onclick=()=>library(back)
}
document.addEventListener('click',e=>{let el=e.target.closest('[data-id]');if(el)detail(+el.dataset.id)});
function library(start='主人'){
 const d=age?day:0;
 show('查记忆 · 第 '+d+' 天','<input id="query" type="search" maxlength="90" aria-label="查记忆" placeholder="输入两字以上的线索，比如雪山"><div class="choice">'+['主人','雪山','香蕉','车票'].map(q=>'<button>'+q+'</button>').join('')+'</div><div id="res"></div>');
 function lookup(){
   let q=$('query').value.trim(),results=api.search(q,d,age&&checked);back=q;
   $('res').innerHTML=!api.terms(q).size?'请输入两个或更多连续汉字。':!results.length?'<p>没有召回符合条件的记忆。换一个线索，或回到更早的一天试试。</p>':'<div class="small">按关键词和关联排序，最多展示 5 条</div>'+results.map(a=>source(a.n,a.n.obj+' · '+(a.parent?'由 #'+a.parent+' 关联':'直接匹配')+' · '+pct(a.s))).join('');
 }
 $('query').value=start;$('query').oninput=lookup;document.querySelectorAll('.choice button').forEach(b=>b.onclick=()=>{$('query').value=b.textContent;lookup()});lookup();$('query').focus();$('query').select()
}
$('library').onclick=$('searchAge').onclick=()=>library();$('examine').onclick=()=>detail(f.id);
$('help').onclick=()=>show('实验说明','<h3>01　肥鱼做了一个梦</h3><p>从可检索的虚构日记里选三条，提取三个物件名，其中两条记忆有关联。把三个词交给本机 DeepSeek-R1 1.5B，要求它用「我梦见」开头写一句童话诗。回放选用了筛选过的模型输出，点击模型名可核对提示词。梦只在当前页面展示，绝不写回日记。</p><h3>02　十年后，还记得我吗？</h3><p>这轮模拟把 365 天的日记和 19 条故事记忆一起推进 3,650 天。不新增日记，也不靠查询增强记忆。选择对照组后，主人会在第五年再次确认蓝色车票的约定。开关随时可切换，两组独立计算。</p><h3>怎么算？</h3><p>沿用 MemoryStore 的分类与重要度衰减。每过一个有效半衰期，当前强度减半。低于 4% 的记忆转为休眠，原文保留。一次新确认会重置衰减起点，将该条半衰期延长 25%。页面用原始词表做关键词与一跳关联检索，未连接私人聊天或向量库。</p><h3>星图和数据</h3><p>'+DB.nodes.length+' 条虚构记忆、'+DB.edges.length.toLocaleString()+' 条实体关联。相近的亮点选择性连线，点击标注可以查看来源。蓝鲸与背景星尘是插画。强度是一项软件指标，不能反映人类记忆或 AI 的主观意识。</p>');
$('expand').onclick=async()=>{try{if(document.fullscreenElement)await document.exitFullscreen();else await document.documentElement.requestFullscreen()}catch{toast('当前窗口不支持全屏')}};
function pauseLabel(){$('pause').innerHTML=ico(paused?'play':'pause');$('pause').title=paused?'播放星图':'暂停星图';$('pause').setAttribute('aria-label',$('pause').title)}
$('pause').onclick=()=>{paused=!paused;pauseLabel()};pauseLabel();
function setFocus(ids){
 focus=ids;$('pins').innerHTML=ids.map(id=>'<button data-id="'+id+'">'+esc(api.byId.get(id).obj)+'</button>').join('');dirty=true;
}
function stats(){put('total',DB.nodes.length);put('count',snap.active);put('sleep',DB.nodes.length-snap.active);dirty=true}
function showDream(k){
 which=(k+DREAMS.length)%DREAMS.length;
 let v=DREAMS[which];put('dreamNo','梦境  '+pad(which+1)+' / '+pad(DREAMS.length));
 put('dreamText',v.text);$('sources').innerHTML=v.ids.map(id=>source(api.byId.get(id))).join('');
 put('modelInfo',model+(v.live?' · 本次生成':' · 原文回放'));
 put('live',live?'本机 DeepSeek 生成新梦':'如何让本机现场做梦？');
 $('live').disabled=requesting;
 if(!age){setFocus(v.ids);snap=api.snapshot(0);stats()}
}
$('next').onclick=$('again').onclick=()=>showDream(which+1);$('prev').onclick=()=>showDream(which-1);
$('modelInfo').onclick=()=>{
 const v=DREAMS[which];
 show('梦境生成记录','<p class="quote">'+esc(v.text)+'</p><p>'+esc(v.model)+'<br>随机种子 '+v.seed+' · 记忆 '+v.ids.map(id=>'#'+id).join('、')+'</p><h3>发送给本机模型的提示词</h3><p style="white-space:pre-wrap">'+esc(v.prompt)+'</p><p class="small">角色与日记均为虚构。本页展示经筛选的模型原文，梦没有作为事实写回记忆。</p>')
};
$('copy').onclick=async()=>{let str=DREAMS[which].text;try{await navigator.clipboard.writeText(str);toast('梦境已复制')}catch{show('选择文字复制','<p class="quote">'+esc(str)+'</p>')}};
$('live').onclick=async()=>{
 if(!live){show('用本机 DeepSeek 现场做梦','<p>下载完整项目，在项目根目录运行 <code>python -m dream.serve</code>，浏览器会打开实时版，再点「本机 DeepSeek 生成新梦」。</p><p>需要本机 Python 3.11 或更高版本和运行中的 Ollama，使用已安装的 deepseek-r1:1.5b。模型只会收到三条虚构素材和创作提示。</p><p>生成的新梦只存在当前页面，刷新前可以复制原文。关掉运行窗口即可停用本机服务。</p>');return}
 requesting=true;$('live').disabled=true;put('status','正在从三条日记里编织新梦…');
 try{
  const r=await fetch('/api/dream',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}',signal:AbortSignal.timeout(120000)});
  const v=await r.json();if(!r.ok)throw new Error(v.error||'本机服务没有返回梦境');
  if(!v.ids?.every(i=>api.byId.has(i))||v.ids.length!==3||!v.text)throw new Error('没有收到完整的梦，点一下重试');
  DREAMS.push({...v,live:true});showDream(DREAMS.length-1);put('status','');toast('新梦已加入本次回放')
 }catch(err){put('status',err.message.includes('fetch')?'请检查本机服务是否仍在运行。':err.message)}
 finally{requesting=false;$('live').disabled=false}
};
function playState(on){
 play=on;time0=performance.now();day0=day;
 $('go').innerHTML=ico(on?'pause':day>=3650?'reset':'play')+(on?'暂停推演':day>=3650?'重新推演':'播放至第十年')
}
function chart(){
 const a=x=>x/3650*332+4,b=v=>86-v*80;
 function path(check){
  const ps=[];for(let i=0;i<=200;i++){
    const d=i*3650/200;if(i===100&&check)ps.push(a(d)+','+b(api.strength(f,d)));
    ps.push(a(d)+','+b(api.strength(f,d,check)));
  }return ps.join(' ')
 }
 $('chart').innerHTML='<path d="M4 '+b(DB.threshold)+'H336" stroke="#abbbd1" stroke-width=".8" stroke-dasharray="3 4"/><polyline fill="none" stroke="#8eeaff" stroke-width="2" points="'+path(false)+'"/><polyline fill="none" stroke="#ffd194" stroke-width="2" points="'+path(true).split(' ').slice(100).join(' ')+'"/><line y1="3" y2="88" id="mark" stroke="#ffffff66"/><circle id="current" r="4.5" stroke="#fff" stroke-width="1.5"/>';
}
function setDay(d){
 day=Math.round(Math.min(3650,Math.max(0,d)));snap=api.snapshot(day,checked);stats();
 $('slider').value=day;$('slider').style.setProperty('--k',(day/36.5)+'%');
 const s=snap.values[f.id],yes=checked&&day>=DB.recheck.day;
 put('days',day.toLocaleString());put('years',day===0?'实验开始':day%365===0?'满 '+day/365+' 年':day<365?'第一年':'已过 '+Math.floor(day/365)+' 年 '+(day%365)+' 天');
 put('percent',pct(s));put('ticketText',yes?DB.recheck.text:f.text);
 put('tag',s<DB.threshold?'已休眠':yes?'已确认 · 可检索':'可检索');
 $('tag').style.color=s<DB.threshold?'#a2b1c7':yes?'#ffd194':'#9defe8';
 let x=4+day/3650*332;for(let a of ['x1','x2'])$('mark').setAttribute(a,x);
 $('current').setAttribute('cx',x);$('current').setAttribute('cy',86-s*80);$('current').setAttribute('fill',yes?'#ffd194':'#66cefa');
 put('eyebrow','实验 02　 /　'+(checked?'第五年确认一次':'不再联系'));
 put('headlineText',day===3650?(snap.active?'那张车票还在。':'所有记忆都已休眠。'):'十年后，还记得我吗？');
 if(!play||day===3650)playState(false)
}
$('go').onclick=()=>{if(day>=3650)setDay(0);playState(!play)};
$('slider').oninput=()=>{playState(false);setDay(+$('slider').value)};
document.querySelectorAll('[data-jump]').forEach(b=>b.onclick=()=>{playState(false);setDay(+b.dataset.jump)});
$('check').onchange=()=>{checked=$('check').checked;setDay(day)};
$('reset').onclick=()=>{checked=$('check').checked=false;playState(false);setDay(0)};
function mode(aging){
 age=aging;playState(false);$('dream').hidden=age;$('age').hidden=!age;
 for(let [name,on] of [['tabDream',!age],['tabAge',age]]){
   $(name).classList.toggle('chosen',on);$(name).setAttribute('aria-pressed',on)
 }
 if(age){setFocus([f.id]);setDay(day)}
 else{put('eyebrow','实验 01　 /　梦境重组');put('headlineText','昨晚，肥鱼做了一个梦。');showDream(which)}
}
$('tabDream').onclick=()=>mode(false);$('tabAge').onclick=()=>mode(true);
function frame(now){
 const delta=Math.min(.1,(now-prev)*.001);
 if(delta<.031&&!dirty){requestAnimationFrame(frame);return}
 prev=now;
 if(play)setDay(day0+Math.min(1,(now-time0)/16000)*(3650-day0));
 if(!paused)t+=delta;
 if(!paused||dirty){
   dirty=false;
   const w=c.clientWidth,h=c.clientHeight,ratio=Math.min(2,window.devicePixelRatio||1);
   if(c.width!==Math.round(w*ratio)||c.height!==Math.round(h*ratio)){c.width=Math.round(w*ratio);c.height=Math.round(h*ratio);g.setTransform(ratio,0,0,ratio,0,0)}
   const intensity=age?Math.pow(snap.active/DB.nodes.length,.31):1;
   const coords=draw(g,w,h,t,{focus,values:snap.values,ageMode:age,intensity,oy:.456,ww:w<550?w*.8:0,dpr:ratio});
   coords.forEach(({x,y},i)=>{let btn=$('pins').children[i];btn.style.left=x+'px';btn.style.top=y+'px'})
 }
 requestAnimationFrame(frame)
}
new ResizeObserver(()=>dirty=true).observe(c);
chart();mode(location.hash==='#ten');requestAnimationFrame(frame)
})();
