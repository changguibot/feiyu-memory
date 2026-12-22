/* A blue whale drawn in light. Coordinates on the back and belly share a
   longitudinal parameter, so the star streams follow the taper of the body. */
(() => {
  'use strict';
  const pi = Math.PI, TAU = pi*2, sin = Math.sin, cos = Math.cos;
  const ice = '#baffff', cyan = '#55e9ff', milk = '#fff6da', blue = '#559cff',
        pearl = '#d0deff', dusk = '#a095ff', deep = '#030d28';
  let seed, atlas;
  const rand = () => ((seed = (Math.imul(1664525,seed)+1013904223)>>>0)/4294967296);
  const mix = (a,b,t) => a+(b-a)*t;
  const clamp = t => Math.min(1,Math.max(t,0));
  function sheet(w,h) {
    const c=document.createElement('canvas'); c.width=w;c.height=h;
    return c;
  }
  function pass(box,scale) {
    const [x,y,w,h]=box, c=sheet(Math.ceil(w*scale),Math.ceil(h*scale)), g=c.getContext('2d');
    g.scale(scale,scale);g.translate(-x,-y);g.lineCap=g.lineJoin='round';
    return {c,g,box};
  }
  function path(f,n=90) {
    const p=new Path2D();
    for (let i=0;i<=n;i++) {
      const [x,y]=f(i/n);
      if(i) p.lineTo(x,y);else p.moveTo(x,y);
    }
    return p;
  }
  function curve(a,b,c,d) {
    return t=>{
      const s=1-t,u=s*s*s,v=3*t*s*s,w=3*t*t*s,z=t*t*t;
      return [a[0]*u+b[0]*v+c[0]*w+d[0]*z,a[1]*u+b[1]*v+c[1]*w+d[1]*z];
    };
  }
  function loft(points) {
    const n=points.length-1;
    return t=>{
      const u=clamp(t)*n,i=Math.min(Math.floor(u),n-1),f=u-i;
      const a=points[Math.max(0,i-1)], b=points[i], c=points[i+1], d=points[Math.min(n,i+2)];
      const j=-0.5*f*(1-f)*(1-f), k=0.5*f*f*(f-1), m=f*f*(3-2*f);
      return [b[0]+(c[0]-b[0])*m+j*(a[0]-c[0])+k*(d[0]-b[0]),
              b[1]+(c[1]-b[1])*m+j*(a[1]-c[1])+k*(d[1]-b[1])];
    };
  }
  function join(top,bottom) {
    const p=path(top,180);
    for(let i=180;i>=0;i--) p.lineTo(...bottom(i/180));
    p.closePath();return p;
  }
  function grad(g,stops,...xy) {
    const v=g.createLinearGradient(...xy);
    for(const [t,c] of stops) v.addColorStop(t,c);
    return v;
  }
  function fill(g,p,col,a=1) {
    g.globalAlpha=a;g.fillStyle=col;g.fill(p);
  }
  function stroke(g,p,col,w,a) {
    g.globalAlpha=a;g.strokeStyle=col;g.lineWidth=w;g.stroke(p);
  }
  function glow(g,x,y,rx,ry,c,a,r=0) {
    g.save();g.translate(x,y);g.rotate(r);g.scale(rx,ry);
    const v=g.createRadialGradient(0,0,0,0,0,1);
    v.addColorStop(0,c);v.addColorStop(.46,c+'60');v.addColorStop(1,c+'00');
    g.globalAlpha=a;g.fillStyle=v;g.fillRect(-1,-1,2,2);g.restore();
  }
  function mote(g,x,y,w,c,a) {
    g.globalAlpha=clamp(a);g.fillStyle=c;
    if (w<1.55) g.fillRect(x-w/2,y-w/2,w,w);
    else {g.beginPath();g.arc(x,y,w/2,0,TAU);g.fill()}
  }
  function stars(g,x,y,r,c,a) {
    glow(g,x,y,5*r,5*r,c,a*.35);
    glow(g,x,y,2*r,2*r,c,a*.84);
    glow(g,x,y,7*r,.24*r,c,a*.62);
    glow(g,x,y,.24*r,4*r,c,a*.44);
    mote(g,x,y,r,milk,a);
  }
  function halo(g,p,c,a=1) {
    for(const [w,k] of [[18,.025],[9,.055],[4,.12],[1.65,.24],[.58,.7]])
      stroke(g,p,c,w,k*a);
  }
  function beads(g,f,count,c,waver=2,a=.85,size=1) {
    for(let i=0;i<count;i++) {
      const [x,y]=f(rand()), v=rand()**3*waver;
      const k=.44+2*rand()**5;
      mote(g,x+v*(rand()-.5),y+v*(rand()-.5),size*k,c,(.19+rand()*.78)*a);
    }
  }
  // Return both the contour and a parametrization of the entire fin.
  function foil(g,left,right,colors,n) {
    const p=join(left,right), A=left(.08), B=right(.84);
    const surface=(u,v)=>{
      const a=left(u),b=right(u);
      return [mix(a[0],b[0],v),mix(a[1],b[1],v)];
    };
    fill(g,p,grad(g,colors,...A,...B),.96);
    g.save();g.clip(p);g.globalCompositeOperation='lighter';
    for(let i=0;i<38;i++) {
      const v=rand(),q=rand(),r=rand()*.08;
      const f=t=>surface(t,v+sin(t*5+q*6)*r);
      stroke(g,path(f,46),i%4?blue:cyan,rand()*2,.03+rand()*.18);
    }
    g.restore();g.save();g.globalCompositeOperation='lighter';
    for(let i=0;i<n;i++) {
      const u=rand(), v=rand(), [x,y]=surface(u,v);
      const k=.55+rand()**7*1.95;
      mote(g,x,y,k,rand()>.7?pearl:(v<.55?cyan:dusk),
           (.3+.65*rand())*(.58+.38*cos(v*5)+u*.32));
      if(i%173===0)glow(g,x,y,7,7,blue,.22);
    }
    g.restore();
    const hi=path(left),lo=path(right);
    halo(g,hi,cyan,.86);halo(g,lo,dusk,.79);
    beads(g,left,n*.14,ice,10,.95);beads(g,right,n*.1,pearl,8,.87);
    return surface;
  }
  const top=loft([[30,138],[38,122],[63,109],[111,94],[181,78],[247,69],[309,71],
    [371,84],[432,105],[487,132],[545,158],[596,178],[652,192],[701,195],
    [747,187],[785,167],[812,144],[832,116],[845,79]]);
  const bottom=loft([[30,138],[38,162],[58,184],[94,211],[144,243],[202,271],[265,295],
    [332,311],[398,320],[462,322],[525,318],[590,310],[650,298],[712,282],
    [766,259],[809,229],[843,187],[864,144],[877,94]]);
  function mapping(u,v) {
    const [x,y]=top(u),[a,b]=bottom(u), swell=sin(v*pi)*sin(u*pi);
    return [mix(x,a,v)-22*swell,mix(y,b,v)+4*swell];
  }
  const mouth=curve([30,138],[91,133],[192,194],[272,179]);
  function build(scale) {
    seed=842671;
    const back=pass([113,207,252,211],scale), flukes=pass([657,-6,350,190],scale),
      body=pass([0,40,906,317],scale), wing=pass([293,165,360,284],scale), sparks=[];
    const cold=[[0,'#06132d'],[.44,'#103966'],[.78,'#266ab5'],[1,'#7debf8']];
    // The opposite pectoral recedes behind the ventral folds.
    foil(back.g,curve([251,239],[254,285],[199,368],[135,383]),
      curve([346,262],[305,364],[203,396],[135,383]),cold,1770);
    // Two flukes with a shallow V notch at the trailing edge.
    const fl=flukes.g;
    // The joint extends under both lobes. Its bottom is hidden by the
    // caudal peduncle so the tail keeps a continuous skin as it flexes.
    const joint=new Path2D('M813 63 Q843 88 823 135 L848 154 Q863 101 892 113 L902 72 L872 56 L856 44 Z');
    fill(fl,joint,grad(fl,[[0,'#132b61'],[.53,'#18457b'],[1,'#142349']],850,60,850,138));
    const end1=foil(fl,curve([871,55],[845,5],[750,10],[689,40]),
      curve([858,109],[818,58],[779,33],[689,40]),cold,2400);
    const end2=foil(fl,curve([871,56],[908,38],[969,69],[983,157]),
      curve([845,94],[881,125],[944,100],[983,157]),cold,2600);
    glow(fl,859,88,54,41,'#1b4481',.81,-1.12);
    fl.globalCompositeOperation='lighter';
    glow(fl,852,103,42,17,cyan,.52,-1.16);
    for(let i=0;i<920;i++) {
      const v=rand(),x=830+rand()*35+sin(v*pi)*5;
      mote(fl,x+v*10,137-65*v,.5+rand()**5*1.67,i%3?cyan:pearl,.22+rand()*.57);
    }
    glow(fl,836,48,60,25,blue,.37,.53);glow(fl,943,83,48,28,dusk,.27,.83);
    for(const f of [end1,end2])
      for(let j=0;j<7;j++) stars(fl,...f(rand(),rand()),.9+rand()*1.7,cyan,.66+rand()*.34);
    let g=body.g;
    // Small falcate dorsal fin.
    foil(g,curve([556,171],[606,181],[620,152],[670,159]),
        curve([678,201],[627,191],[660,163],[670,159]),cold,550);
    const p=join(top,bottom);
    const lit=grad(g,[[0,'#3bcee1'],[.16,'#135ba9'],[.37,'#071e4b'],[.56,'#081636'],
      [.73,'#12346e'],[.92,'#11698d'],[1,'#35c8db']],365,71,316,305);
    fill(g,p,lit,.84);
    g.save();g.clip(p);
    glow(g,409,130,470,123,deep,.85,.32);
    glow(g,812,170,141,76,deep,.95,-.86);
    glow(g,853,108,116,77,deep,.85,-1.15);
    glow(g,310,207,133,65,'#01071f',.93,.15);
    g.globalCompositeOperation='lighter';
    glow(g,148,109,178,46,cyan,.57,-.19);
    glow(g,332,97,170,48,blue,.43,.16);
    glow(g,466,173,187,64,'#4379ff',.36,.47);
    glow(g,212,256,201,41,ice,.41,.44);
    glow(g,556,271,128,52,dusk,.25);
    glow(g,667,212,120,29,'#458dff',.27);
    glow(g,830,160,76,22,blue,.47,-1.12);
    const curls=[];
    for(let i=0;i<124;i++) {
      const v=i/123, amp=.003+rand()*.014, q=rand()*6;
      const f=u=>mapping(u,v+amp*sin(14*u+q)+amp*.33*cos(26*u+q));
      stroke(g,path(f),v>.5?ice:cyan,.35+rand()*.55,.027+rand()*.139);
      if(i%8===0) curls.push(f);
    }
    // Mottled light follows the longitudinal muscles.
    for(let i=0;i<220;i++) {
      const u=rand(),v=rand(),[x,y]=mapping(u,v),r=4+rand()**2*24;
      glow(g,x,y,r*1.35,r*.67,i%3?blue:cyan,.036+rand()*.18,cos(u*7.1)*-.52);
    }
    // Each grain already has surface coordinates. Avoiding the curved clip
    // here keeps the tens of thousands of subpixel particles cheap to raster.
    g.restore();g.save();g.globalCompositeOperation='lighter';
    for(let i=0;i<31700;i++) {
      const u=.013+.984*rand(), v=rand(), [x,y]=mapping(u,v);
      const field=.52+.17*sin(v*21-u*11+sin(x*.032)*2)+.18*cos(x*.023+v*15+sin(y*.07))+.1*sin(y*.18-x*.21);
      const density=(field+.42*Math.abs(v*2-1)**3)*(1-.55*clamp((u-.855)*7));
      const c=rand()>.88?milk:rand()>.58?ice:v>.45&&u>.42?dusk:cyan;
      const k=.46+rand()**8*2;
      mote(g,x,y,k,c,density*(.14+.82*rand()));
      if(i%51===0) glow(g,x,y,6,4,c,.13*density);
    }
    for(let i=0;i<150;i++) {
      const u=rand(),v=rand(),[x,y]=mapping(u,v);
      const r=.8+rand()**3*2.6;
      const c=i%6===0?milk:v>.4?ice:cyan;
      stars(g,x,y,r,c,.4+rand()*.53);
      if(i%3===0)sparks.push([x,y,r,c,rand()*6]);
    }
    // Throat pleats, opening from the rounded lower jaw.
    g.clip(p);
    const jaw=new Path2D('M30 138 C91 133 192 194 272 179 C308 224 395 293 554 316 L530 367 L42 300 Z');
    fill(g,jaw,'#27b6db',.11);
    g.globalCompositeOperation='source-over';
    for(let i=0;i<=20;i++) {
      const v=i/20,a=mouth(v*.972);
      const f=curve(a,[a[0]+25+37*v,230+5*v],[211+140*v,339-53*v],[500+38*v,326-9*v]);
      const q=path(f);
      stroke(g,q,'#04102c',4.1,.48);
      stroke(g,q,'#06203c',2,.77);
      g.save();g.translate(0,2.1);g.globalCompositeOperation='lighter';
      stroke(g,q,ice,1.36,.39);stroke(g,q,ice,3.5,.10);
      beads(g,f,146,ice,6,.93);g.restore();
    }
    glow(g,344,163,144,36,deep,.71,.41);
    const m=path(mouth);
    g.save();g.translate(0,3.75);halo(g,m,ice,.95);beads(g,mouth,275,milk,6,.82);g.restore();
    stroke(g,m,deep,6,.46); stroke(g,m,'#031028',3.6,.97);
    stroke(g,path(curve([34,134],[85,128],[169,179],[235,175])),cyan,.92,.79);
    // Eye and trailing folds.
    const fold=curve([251,174],[276,164],[289,165],[324,178]);
    stroke(g,path(fold),blue,1.8,.58);beads(g,fold,45,cyan,5);
    glow(g,286,179,32,15,'#020c23',1);
    const eye=new Path2D('M274 178 Q282 168 295 176 Q282 186 274 178');
    stroke(g,eye,cyan,1.6,.67);fill(g,eye,deep);
    mote(g,283,177,7.8,'#3ca4da',1);mote(g,283,177,5.7,deep,1);mote(g,281,175,3.6,milk,1);
    glow(g,281,175,8,6,ice,.54);
    stroke(g,path(curve([277,184],[297,189],[312,170],[327,185])),ice,.86,.52);
    g.restore();g.globalCompositeOperation='lighter';
    halo(g,path(top,220),cyan,.88);halo(g,path(bottom,220),ice,.94);
    beads(g,top,1950,ice,14,.86);beads(g,bottom,2200,ice,12,.91);
    for (const u of [.06,.18,.24,.36,.48,.72,.89]) {
      const [x,y]=top(u);stars(g,x,y,2.55,ice,.84);sparks.push([x,y,2.5,ice,rand()*6]);
    }
    for (const u of [.10,.22,.42,.66,.8,.96]) {
      const [x,y]=bottom(u);stars(g,x,y,2.4,milk,.72);sparks.push([x,y,2,milk,rand()*6]);
    }
    g.globalCompositeOperation='destination-out';
    g.globalAlpha=1;
    g.fillStyle=grad(g,[[0,'#000000'],[.32,'#000000b8'],[1,'#00000000']],824,100,824,138);
    g.fillRect(787,41,119,98);
    // The highlighted edge of the near flipper tapers to a curved point.
    g=wing.g;
    const leading=curve([351,228],[376,327],[506,421],[620,420]);
    const trailing=curve([356,213],[483,188],[450,342],[620,420]);
    const fin=foil(g,leading,trailing,[[0,'#0a2346'],[.2,'#103f83'],[.42,'#141950'],[.8,'#29458b'],[1,'#55b8db']],4900);
    g.globalCompositeOperation='lighter';
    for(let i=0;i<9;i++) {
      const y=.16+rand()*.7,f=t=>fin(t,y+.09*sin(5*t+y));
      beads(g,f,85,i%3?cyan:dusk,5,.89);
      stroke(g,path(f),i%2?cyan:blue,.9,.24);
    }
    glow(g,436,331,93,12,'#338cfe',.54,.72);
    for(let j=0;j<19;j++) stars(g,...fin(rand(),rand()),1+rand()*1.68,cyan,.78);
    g.globalCompositeOperation='destination-out';
    glow(g,348,214,100,75,'#000000',1);
    glow(g,347,214,81,53,'#000000',1);
    // Tiny shimmering particles use one cached halo texture.
    const dot=sheet(64,64),d=dot.getContext('2d');
    stars(d,32,32,4.46,ice,1);
    return {back,body,flukes,wing,scale,sparks,dot,curls};
  }
  function layer(g,s,x,y,theta) {
    g.save();g.translate(x,y);g.rotate(theta);g.translate(-x,-y);
    g.drawImage(s.c,...s.box);
    g.restore();
  }
  window.paintWhale=function(g,x,y,w,h,t=0,alpha=1) {
    if (!(alpha>.001 && w>0 && h>0)) return;
    if(!atlas) atlas=build(1.75);
    const {body,flukes,wing,back,sparks,dot,curls}=atlas;
    g.save();g.translate(x,y);g.scale(w/1000,h/450);
    const a=g.globalAlpha*clamp(alpha);
    const tick=t*.86;
    g.translate(502+2.3*cos(tick*.7),225+4.9*sin(tick));
    g.rotate(.009*sin(tick-.94));g.translate(-500,-225);
    g.globalAlpha=a*.71;
    layer(g,back,293,275,.045*cos(tick+.68));
    g.globalAlpha=a;
    layer(g,flukes,859,84,.055*sin(tick-1.83));
    g.drawImage(body.c,...body.box);
    g.globalCompositeOperation='lighter';
    for(const [px,py,r,c,q] of sparks) {
      const m=.5+.5*cos(q+(1.18+r*.4)*t),d=(10+10*m)*r;
      g.globalAlpha=a*(.08+.77*m**4);g.drawImage(dot,px-d*.5,py-d*.5,d,d);
    }
    for(let i=0;i<curls.length;i++) {
      const u=(i*.38197+t*(.053+.021*cos(i*431)))%1;
      const [px,py]=curls[i](u),d=17+11*sin(i*2931);
      g.globalAlpha=a*sin(pi*u)*.91;g.drawImage(dot,px-d*.5,py-d*.5,d,d);
    }
    g.globalCompositeOperation='source-over';
    g.globalAlpha=a;
    layer(g,wing,374,235,.055*sin(tick+.28)-.006);
    g.restore();
  };
})();
