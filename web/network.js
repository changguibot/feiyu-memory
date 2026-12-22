(() => {
  'use strict';
  window.createNetwork = ({state, kinds, canvas, $, selectNode}) => {
    const ctx = canvas.getContext('2d');
    const layer = document.createElement('canvas'), base = layer.getContext('2d');
    const panel = canvas.parentElement;
    const topBar = panel.querySelector('.scene-telemetry'), tools = panel.querySelector('.scene-tools');
    const tip = $('node-tooltip'), count = $('scene-edges'), fps = $('scene-fps');
    const clamp = (n, a, b) => Math.min(b, Math.max(a, n));
    const tau = Math.PI * 2;
    function random(seed) {
      return () => ((seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0) / 4294967296);
    }
    const points = new Map(), groups = new Map(), sprites = new Map(), touches = new Map();
    let links = [], visible = [], flows = [], marked = [];
    let width = 0, height = 0, dpr = 1, top = 0, bottom = 0, mid = 0;
    let panX = 0, panY = 0, origin = [0,0,0], rangeX = 240, rangeY = 150;
    let hover = null, drag = null, clock = 0, pulseAt = -10, lastTime = 0;
    let dirty = true, overlay = true, lastDays, lastPaused, fpsStart = 0, frames = 0;

    function resize() {
      width = canvas.clientWidth;
      height = canvas.clientHeight;
      top = topBar ? topBar.offsetTop + topBar.offsetHeight + 4 : 150;
      bottom = tools ? tools.offsetTop - 2 : height - 235;
      if (bottom - top < 80) { top = 0; bottom = height; }
      mid = (top + bottom) / 2;
      dpr = clamp(window.devicePixelRatio || 1, 1, 2);
      layer.width = canvas.width = Math.round(width * dpr);
      layer.height = canvas.height = Math.round(height * dpr);
      for (const c of [ctx,base]) c.setTransform(dpr,0,0,dpr,0,0);
      dirty = true;
    }
    function reset() {
      state.rotY = state.rotX = -.12;
      state.zoom = 1; origin = [0,0,0]; panX = panY = 0;
      clearHover(); dirty = true;
    }

    // One point per memory. The golden angle spreads each class through a
    // 3D lobe, and a repeatable seed keeps the same view across reloads.
    function geometry(nodes) {
      reset(); points.clear(); groups.clear(); links = []; visible = [];
      for (const n of nodes) {
        if (!groups.has(n.kind)) groups.set(n.kind, []);
        groups.get(n.kind).push(n);
      }
      rangeX = rangeY = 1;
      let pointIndex = 0;
      for (const [kind, list] of groups) {
        const spec = kinds[kind] || kinds.fact;
        const single = groups.size === 1, summary = kind === 'summary';
        const [cx,cy,cz] = single ? [0,0,0] : [spec.center[0]*1.04,spec.center[1]*1.16,spec.center[2]];
        const radii = single ? [195,135,110] : summary ? [81,54,70] : [107,72,92];
        const scale = single ? 1 : clamp(Math.pow(list.length/1200,.13),.48,1.13);
        const step = Math.max(1,Math.ceil(list.length/(single?65:16)));
        list.forEach((n,i) => {
          const rand = random(n.id*7867);
          const a = i*2.39996323 + .35*rand(), z = 2*rand()-1;
          const r = Math.cbrt(rand()) * scale * (.94 + .09*Math.sin(a*3+cx) + .06*Math.cos(a*5+cy));
          const xy = r*Math.sqrt(1-z*z);
          const x = cx + radii[0]*xy*Math.cos(a);
          const y = cy + radii[1]*xy*Math.sin(a) + 6*Math.sin(x*.03);
          n.pos = nodes.length===1 ? [0,0,0] : [x, y, cz + z*r*radii[2]];
          if (state.spread && nodes.length>1 && nodes.length<=80) {
            const phi=pointIndex++*2.39996323+.48;
            const radius=52+145*Math.sqrt(pointIndex/nodes.length);
            n.pos=[radius*Math.cos(phi),.72*radius*Math.sin(phi),90*Math.sin(phi*1.4)];
          }
          const p = {n,spec,hero:i%step===0,seed:rand(),x:0,y:0,z:0};
          points.set(n.id,p);
          rotate(p,-.12,-.12);
          rangeX = Math.max(rangeX,Math.abs(p.u));
          rangeY = Math.max(rangeY,Math.abs(p.v));
        });
      }
      rangeX = Math.max(20,rangeX*(state.timeline?1.35:1.09));
      rangeY = Math.max(15,rangeY*(state.timeline?1.48:1.06));
      dirty = true;
    }

    // Keep all inspection and query paths. Prefer short background
    // connections to reduce occlusion, without fabricating spatial links.
    function updateEdges() {
      const priority = [], short = [], long = [];
      const {selected, filter, paths} = state;
      state.neighbors = new Set();
      for (const edge of state.edges) {
        const a = points.get(edge.a), b = points.get(edge.b);
        if (!a || !b) continue;
        const near = edge.a===selected || edge.b===selected;
        if (near) { state.neighbors.add(edge.a); state.neighbors.add(edge.b); }
        if (filter && (a.n.kind !== filter || b.n.kind !== filter)) continue;
        const parent = paths.size ? paths.get(edge.a<edge.b ? edge.a+':'+edge.b : edge.b+':'+edge.a) : null;
        const path = parent != null;
        const dx = a.n.pos[0]-b.n.pos[0], dy = a.n.pos[1]-b.n.pos[1];
        const local = dx*dx+dy*dy < 72*72;
        const reverse = !state.timeline && (path ? parent===edge.b : selected===edge.b);
        const link = {edge, a:reverse?b:a, b:reverse?a:b, path, near, local,
          bend:(random(edge.a*59+edge.b*71)()-.5)*.55};
        (path||near ? priority : local ? short : long).push(link);
      }
      const budget = Math.max(0,Math.min(state.limit??3200,state.edges.length)-priority.length);
      const ns = Math.min(short.length,Math.max(budget-long.length,Math.round(budget*.8)));
      links = [];
      function sample(list,n) {
        for (let i=0;i<n;i++) links.push(list[Math.floor(i*list.length/n)]);
      }
      sample(long,Math.min(budget-ns,long.length));
      sample(short,ns);
      links.push(...priority);
      state.renderEdges = links.map(l=>l.edge);
      count.textContent = state.timeline ? '按时间连线' : '绘制 '+links.length.toLocaleString()+' / '+(priority.length+short.length+long.length).toLocaleString()+' 条关联';
      clearHover(); dirty = true;
    }

    function rotate(p,rx,ry) {
      const pos = p.n.pos;
      const x = pos[0]-origin[0], y = pos[1]-origin[1], z = pos[2]-origin[2];
      const z1 = z*Math.cos(ry)-x*Math.sin(ry);
      p.z = y*Math.sin(rx)+z1*Math.cos(rx);
      const f = 850/(850-p.z);
      p.u = (x*Math.cos(ry)+z*Math.sin(ry))*f;
      p.v = (y*Math.cos(rx)-z1*Math.sin(rx))*f;
    }
    function focus(ids) {
      const found = (Array.isArray(ids) ? ids : [ids]).map(id=>points.get(id)).filter(Boolean);
      if (!found.length) return;
      origin = [0,1,2].map(i=>found.reduce((sum,p)=>sum+p.n.pos[i],0)/found.length);
      let scale = 2.8;
      for (const p of found) {
        rotate(p,state.rotX,state.rotY);
        scale = Math.min(scale,.82*rangeX/Math.abs(p.u),.82*rangeY/Math.abs(p.v));
      }
      state.zoom = Math.max(.34,scale);
      panX = panY = 0; clearHover(); dirty = true;
    }
    function zoomBy(factor,x=width/2,y=mid) {
      const next = clamp(state.zoom*factor,.32,16);
      const change = next/state.zoom;
      panX = (panX + width/2 - x)*change + x-width/2;
      panY = (panY + mid - y)*change + y-mid;
      state.zoom = next; clearHover(); dirty = true;
    }
    function project() {
      visible = []; marked = [];
      const sx = state.zoom*width/(2*rangeX), sy = state.zoom*(bottom-top)/(2*rangeY);
      const size = clamp(Math.sqrt(width*(bottom-top)/365000),.4,1.4)
        * clamp(Math.pow(8000/Math.max(1,points.size),.25),.88,1.7)*Math.pow(state.zoom,.52);
      for (const p of points.values()) {
        const n = p.n;
        rotate(p,state.rotX,state.rotY);
        p.x = width/2+panX+sx*p.u;
        p.y = mid+panY+sy*p.v;
        p.visible = (!state.filter || state.filter===n.kind)
          && p.x>=0 && p.x<=width && p.y>=top && p.y<=bottom;
        if (!p.visible) continue;
        p.hit = state.hits.get(n.id);
        p.main = state.selected===n.id;
        p.near = state.neighbors.has(n.id);
        p.survivor = state.sparse && n.active;
        p.hot = !!p.hit || p.main || p.survivor;
        p.color = p.hit==='direct' ? '#6affff' : p.hit ? '#ba90ff' : p.spec.color;
        const depth = clamp(.55+p.z/240,0,1);
        p.power = n.active===false ? .075 : .30+.7*Math.sqrt(n.strength??1);
        p.light = (.38+.60*depth)*p.power;
        if (p.survivor && !p.hit) p.color = '#a5fce4';
        p.r = size*(.28+.65*depth+.49*(n.importance??.5)+.46*p.seed);
        p.detail = p.hero || p.hot || p.near || (state.zoom>1.5 && p.seed<.004*state.zoom*state.zoom);
        visible.push(p);
        if (p.hot) marked.push(p);
      }
    }
    function projected(id) {
      const p = points.get(id);
      if (!p) return null;
      if (!dirty) return {x:p.x,y:p.y,z:p.z};
      rotate(p,state.rotX,state.rotY);
      return {
        x:width/2+panX+state.zoom*width*p.u/(2*rangeX),
        y:mid+panY+state.zoom*(bottom-top)*p.v/(2*rangeY),
        z:p.z
      };
    }

    function glow(c,x,y,size,color,alpha) {
      let img = sprites.get(color);
      if (!img) {
        img = document.createElement('canvas');
        img.width = img.height = 96;
        const target = img.getContext('2d');
        const g = target.createRadialGradient(48,48,0,48,48,48);
        g.addColorStop(0,'#ffffff');
        g.addColorStop(.09,color+'df'); g.addColorStop(.28,color+'66');
        g.addColorStop(.66,color+'15'); g.addColorStop(1,color+'00');
        target.fillStyle = g;
        target.fillRect(0,0,96,96);
        sprites.set(color,img);
      }
      c.globalAlpha = clamp(alpha,0,1);
      c.drawImage(img,x-size,y-size,size*2,size*2);
    }
    function disc(c,x,y,r,color,alpha) {
      c.beginPath(); c.arc(x,y,r,0,tau);
      c.globalAlpha = clamp(alpha,0,1); c.fillStyle = color; c.fill();
    }

    // Relative, tapered dendrites grow from an actual soma. Their branch
    // tips are only texture; only graph edges carry travelling impulses.
    function neuron(p,dim) {
      const rand = random(p.n.id*5917), c = base;
      const power = p.hit || p.survivor ? 1 : p.hot ? (p.n.active ? 1 : .16)
        : p.near ? p.power : dim*p.power*(.55+.38*p.light);
      const r = p.hot ? (p.main?6:4.7) : p.near ? 3 : clamp(.7+p.r*2,1.8,5);
      c.strokeStyle = p.color;
      c.lineCap = 'round';
      const rays = p.hot ? 10 : 7;
      for (let j=0;j<rays;j++) {
        let a = (j+rand()*.7)*tau/rays+state.rotY*.4+p.seed*3;
        const s = r*(.84+rand()*1.36);
        let x = p.x, y = p.y;
        for (let k=0;k<5;k++) {
          a += (rand()-.5)*1.3;
          const nx = x+Math.cos(a)*s, ny = y+Math.sin(a)*s;
          c.beginPath(); c.moveTo(x,y);
          c.quadraticCurveTo(x+(nx-x)*.6+(rand()-.5)*s*.5,y+(ny-y)*.6,nx,ny);
          if (k>0 && rand()>.32) {
            const fork = a+(rand()>.5?1:-1)*(rand()*.6+.5);
            c.lineTo(nx+Math.cos(fork)*s*1.5,ny+Math.sin(fork)*s*1.5);
          }
          c.globalAlpha = power*(.85-k*.13);
          c.lineWidth = Math.max(.32,r*(.38-k*.08));
          c.stroke();
          x = nx; y = ny;
        }
      }
      glow(c,p.x,p.y,r*7,p.color,power*.76);
      disc(c,p.x,p.y,r,p.color,power*.84);
      disc(c,p.x,p.y,r*.51,'#f7ffff',power);
    }
    function paint() {
      project();
      const c = base;
      c.clearRect(0,0,width,height);
      c.save(); c.beginPath(); c.rect(0,top,width,bottom-top); c.clip();
      c.globalCompositeOperation = 'lighter';
      const dim = state.hits.size ? .34 : 1;
      flows = [];
      const density = Math.min(1,Math.pow(3200/Math.max(1,links.length),.74));
      for (const l of links) {
        const {a,b,path,near,local,bend} = l;
        if (Math.max(a.x,b.x)<0 || Math.min(a.x,b.x)>width ||
          Math.max(a.y,b.y)<top || Math.min(a.y,b.y)>bottom) continue;
        l.x = (a.x+b.x)/2 + (a.y-b.y)*bend;
        l.y = (a.y+b.y)/2 + (b.x-a.x)*bend;
        c.beginPath(); c.moveTo(a.x,a.y); c.quadraticCurveTo(l.x,l.y,b.x,b.y);
        c.strokeStyle = path ? '#c0a7ff' : near ? '#88dcfa' : a.spec.color;
        c.lineWidth = path ? 1.45 : near ? .92 : .66;
        l.power = path ? 1 : Math.min(a.power,b.power);
        c.globalAlpha = state.timeline ? (near?.78:.36) : path ? .8 : l.power*(near ? (state.hits.size?.26:.52)
          : dim*density*(local?.15:.039)*clamp(state.zoom,.65,2));
        c.stroke();
        if (state.timeline || path || near || (local && flows.length<90 && b.seed<.042)) flows.push(l);
      }
      for (const p of visible) {
        if (p.detail) continue;
        disc(c,p.x,p.y,p.r,p.color,dim*p.light*.90);
        if (p.seed>.96) glow(c,p.x,p.y,p.r*5,p.color,.57*p.light*dim);
      }
      for (const p of visible) if (p.detail && !p.hot) neuron(p,dim);
      for (const p of marked) neuron(p,dim);
      if (state.timeline) {
        c.globalCompositeOperation = 'source-over';
        c.textAlign = 'center'; c.font = '12px "Microsoft YaHei UI", sans-serif';
        c.strokeStyle = '#0b1422'; c.lineWidth = 4;
        const drawn = [];
        for (const p of [...marked,...visible.filter(v=>!v.hot)]) {
          const label = p.n.caption, w = c.measureText(label).width/2+5;
          const x = clamp(p.x,w,width-w), y = p.y+34 < bottom ? p.y+27 : p.y-24;
          if (!p.main && (drawn.some(r=>Math.abs(r.y-y)<19&&Math.abs(r.x-x)<r.w+w) ||
              visible.some(v=>Math.abs(v.y-y)<16&&Math.abs(v.x-x)<w+8))) continue;
          drawn.push({x,y,w});
          c.globalAlpha = p.main ? 1 : .84;
          c.fillStyle = p.main ? '#e9faff' : '#bfd6ef';
          c.strokeText(label,x,y); c.fillText(label,x,y);
        }
      }
      c.restore();
      dirty = false; overlay = true;
    }
    function ring(p,r,opacity,color) {
      ctx.globalAlpha = opacity; ctx.strokeStyle = color;
      ctx.lineWidth = 1; ctx.beginPath(); ctx.arc(p.x,p.y,r,0,tau); ctx.stroke();
    }
    function animate() {
      ctx.clearRect(0,0,width,height);
      ctx.drawImage(layer,0,0,width,height);
      ctx.save(); ctx.beginPath(); ctx.rect(0,top,width,bottom-top); ctx.clip();
      ctx.globalCompositeOperation = 'lighter';
      const age = clock-pulseAt;
      for (const l of flows) {
        const {a,b,path,near} = l;
        const t = path ? age*.65%1 : (clock*(.20+.28*b.seed)+a.seed+b.seed)%1;
        const u = 1-t;
        const x = a.x*u*u+2*l.x*t*u+b.x*t*t;
        const y = a.y*u*u+2*l.y*t*u+b.y*t*t;
        const strength = l.power*Math.sin(t*Math.PI)*(path||near?1:state.hits.size?.17:.62);
        glow(ctx,x,y,path?13:near?9:6,path?'#a688ff':a.spec.color,strength);
        disc(ctx,x,y,path?2:near?1.5:.86,'#efffff',strength);
      }
      for (const p of marked) {
        const t = age*.68%1;
        if (p.main && p.n.active===false && !p.hit){
          ring(p,11,.63,'#b5cad7');
          continue;
        }
        glow(ctx,p.x,p.y,p.main?34:23,p.color,.6+.24*Math.cos(t*tau));
        ring(p,p.main?12:8,.82,p.color);
        ring(p,10+t*(age<3?32:18),(1-t)*.75,p.color);
      }
      if (hover?.visible) ring(hover,7,.94,'#f0ffff');
      ctx.restore();
      overlay = false;
    }
    function frame(now) {
      requestAnimationFrame(frame);
      if (!width || !height) return;
      if (lastDays!==state.days) { dirty = true; lastDays = state.days; }
      const elapsed = Math.min(80,now-lastTime);
      lastTime = now;
      if (!state.paused) clock += elapsed*.001;
      if (dirty) paint();
      if (!state.paused || overlay || state.paused!==lastPaused) animate();
      if (state.paused!==lastPaused) {
        lastPaused = state.paused;
        frames = 0; fpsStart = now;
        fps.textContent = state.paused ? '已暂停' : '— FPS';
      }
      if (!state.paused) frames++;
      if (!state.paused && now-fpsStart>900) {
        fps.textContent = Math.round(1000*frames/(now-fpsStart))+' FPS';
        frames = 0; fpsStart = now;
      }
    }

    function cursor(e) {
      const box = canvas.getBoundingClientRect();
      return {x:e.clientX-box.left,y:e.clientY-box.top};
    }
    function nearest({x,y},touch=false) {
      if (y<top || y>bottom) return null;
      let best = null, min = touch ? 225 : 49;
      for (const p of visible) {
        const dx = p.x-x, dy = p.y-y, d = dx*dx+dy*dy;
        if (d<min) { best = p; min = d; }
      }
      return best;
    }
    function clearHover() {
      hover = null; tip.hidden = true;
      canvas.style.cursor = drag ? 'grabbing' : 'grab'; overlay = true;
    }
    function pinch() {
      const [a,b] = touches.values();
      return {x:(a.x+b.x)*.5,y:(a.y+b.y)*.5,span:Math.max(1,Math.hypot(a.x-b.x,a.y-b.y))};
    }
    canvas.addEventListener('pointerdown', e=>{
      const pos = cursor(e);
      canvas.setPointerCapture(e.pointerId);
      touches.set(e.pointerId,pos);
      drag = touches.size>1 ? {...pinch(),moved:true} :
        {...pos,start:pos,moved:false,pan:e.shiftKey || e.button===2};
      clearHover();
    });
    canvas.addEventListener('pointermove', e=>{
      const pos = cursor(e);
      if (drag && touches.has(e.pointerId)) {
        touches.set(e.pointerId,pos);
        if (touches.size>1) {
          const next = pinch();
          zoomBy(Math.max(1,next.span)/Math.max(1,drag.span),drag.x,drag.y);
          panX += next.x-drag.x; panY += next.y-drag.y;
          drag = {...next,moved:true};
          return;
        }
        if (!drag.moved && Math.hypot(pos.x-drag.start.x,pos.y-drag.start.y)<4) return;
        const dx = pos.x-drag.x, dy = pos.y-drag.y;
        if (drag.pan) { panX += dx; panY += dy; }
        else {
          state.rotY += dx*.007/Math.sqrt(state.zoom);
          state.rotX -= dy*.007/Math.sqrt(state.zoom);
        }
        drag.x = pos.x; drag.y = pos.y; drag.moved = dirty = true;
        return;
      }
      if (e.pointerType==='touch') return;
      const p = nearest(pos);
      if (p===hover) return;
      clearHover();
      if (!p) return;
      hover = p; canvas.style.cursor = 'pointer';
      tip.textContent = state.timeline ? p.n.text : p.spec.name+' · #'+p.n.id+'　'+String(p.n.text).slice(0,62);
      tip.hidden = false;
      tip.style.left = clamp(p.x+14,5,width-tip.offsetWidth-6)+'px';
      tip.style.top = clamp(p.y-tip.offsetHeight-10,top,bottom-tip.offsetHeight)+'px';
    });
    function release(e) {
      if (!touches.delete(e.pointerId)) return;
      if (e.type==='pointerup' && drag && !drag.moved && e.button===0) {
        const p = nearest(cursor(e),e.pointerType==='touch');
        if (p) selectNode(p.n.id);
      }
      drag = touches.size>1 ? {...pinch(),moved:true} :
        touches.size ? {...touches.values().next().value,moved:true,pan:true} : null;
      clearHover();
    }
    for (const name of ['pointerup','pointercancel','lostpointercapture']) canvas.addEventListener(name,release);
    canvas.addEventListener('pointerleave',clearHover);
    canvas.addEventListener('contextmenu',e=>e.preventDefault());
    canvas.addEventListener('wheel',e=>{
      e.preventDefault();
      const p = cursor(e);
      zoomBy(Math.exp(clamp(-e.deltaY*(e.deltaMode===1?.04:.0015),-.42,.42)),p.x,p.y);
    },{passive:false});
    canvas.addEventListener('dblclick',e=>{
      const p = nearest(cursor(e));
      if (p) focus(p.n.id); else reset();
    });
    const observer = new ResizeObserver(resize);
    observer.observe(canvas);
    if (topBar) observer.observe(topBar);
    if (tools) observer.observe(tools);
    resize(); requestAnimationFrame(frame);
    return {geometry,updateEdges,focus,reset,zoomBy,projected,resize,
      pulse() { pulseAt = clock; overlay = true; }};
  };
})();
