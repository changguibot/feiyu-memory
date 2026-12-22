/* Match memorynet.core.MemoryStore with this single-owner, explicit, non-pinned dataset.
   The graph is shared_entity only, no state_key conflicts or confirmation in the baseline. */
function experimentAPI(data) {
 const byId = new Map(data.nodes.map(n=>[n.id,n])), rt=data.recheck;
 const stop=new Set('什么 怎么 可以 是否 现在 一个 我的 你的 之前 最近 还是 时候 喜欢 我喜 欢的 使用 用户'.split(' '));
 const concepts={pet:['宠物','养猫','养狗','猫咪','狗狗','小猫','小狗'],coffee:['咖啡','拿铁','美式'],travel:['旅游','旅行','出游'],food:['吃饭','饮食','口味'],project:['项目','工程','任务'],editor:['代码编辑器','编程工具','编辑器','vs code','vscode'],birthday:['生日','出生年月','出生日期']};
 const strength=(n,d,checked=false)=>checked&&n.id===data.focus&&d>=rt.day?rt.initial*2**(-(d-rt.day)/rt.half):n.initial*2**(-d/n.half);
 function snapshot(d,checked=false){
    let active=0,values=[];
    for(let n of data.nodes){
       values[n.id]=strength(n,d,checked);
       active+=+(values[n.id]>=data.threshold)
    }
    return {active,values}
 }
 function terms(q){
    q=q.toLowerCase();const t=new Set();
    for(let w of q.match(/[a-z0-9_]+|[\u4e00-\u9fff]+/g)||[]){
       if(/^[a-z0-9_]+$/.test(w))t.add(w);
       else for(let i=0;i<w.length-1;i++){let u=w.slice(i,i+2);if(!stop.has(u))t.add(u)}
    }
    for(let [key,v] of Object.entries(concepts))if(v.some(a=>q.includes(a)))t.add('concept:'+key);
    return t
 }
 function search(q,d,checked=false){
    const tt=terms(q),hasConcept=[...tt].some(t=>t.startsWith('concept:'));
    const recency=(a,b)=>a.n.age-b.n.age||b.n.id-a.n.id;
    let seeds=[];
    if(!tt.size)return [];
    for(let n of data.nodes){
       let hits=0,concept=0;
       for(let text of n.terms)if(tt.has(text)){hits++;if(text.startsWith('concept:'))concept++}
       if(hits&&(!hasConcept||concept))seeds.push({n,hits,concept,match:(hits+2*concept)/Math.sqrt(tt.size)})
    }
    seeds.sort((a,b)=>b.concept-a.concept||b.hits-a.hits||recency(a,b));
    let inputs=new Map(seeds.slice(0,32).map(a=>[a.n.id,a]));
    let results=new Map(inputs);
    const links=data.edges.filter(([a,b])=>inputs.has(a)||inputs.has(b)).slice(0,12);
    for(let [i,j] of links)for(let [id,parent] of [[i,j],[j,i]]){
       if(!results.has(id)&&inputs.has(parent))results.set(id,{n:byId.get(id),parent,match:.6*inputs.get(parent).match})
    }
    return Array.from(results.values()).map(a=>{
       let s=strength(a.n,d,checked);return {...a,s,score:+(a.match*(.4+.6*s)).toFixed(6)}
    }).filter(a=>a.s>=data.threshold).sort((a,b)=>b.score-a.score||recency(a,b)).slice(0,5)
 }
 return {byId,strength,snapshot,search,terms}
}
if(typeof module!=='undefined')module.exports=experimentAPI;