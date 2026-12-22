/* 景物均为程序绘制。恒星和光点为背景，关联网络只读实验数据。 */
(()=>{
'use strict';
const {sin,cos,PI,pow,abs,max,min}=Math;
const tau=2*PI;
function seeded(s){return ()=>((s=(Math.imul(s,1664525)+1013904223)>>>0)/4294967296)}
function canvas(w,h){let c=document.createElement('canvas');c.width=w;c.height=h;return c}
function grad(g,x,y,z,w,cols){let a=g.createLinearGradient(x,y,z,w);cols.forEach(([f,c])=>a.addColorStop(f,c));return a}
function halo(g,x,y,rx,ry,col,a=1){
 g.save();g.translate(x,y);g.scale(rx,ry);g.globalAlpha*=a;
 let fill=g.createRadialGradient(0,0,0,0,0,1);fill.addColorStop(0,col);fill.addColorStop(.4,col+'68');fill.addColorStop(1,col+'00');g.fillStyle=fill;g.fillRect(-1,-1,2,2);g.restore()
}
function circle(g,x,y,r,col){g.beginPath();g.arc(x,y,r,0,tau);g.fillStyle=col;g.fill()}
function ground(g,w,h){
 const rand=seeded(480),s=w/1200;
 g.fillStyle=grad(g,0,0,0,h,[[0,'#02081a'],[.24,'#041530'],[.53,'#082553'],[.7,'#195a8a'],[.816,'#61a4be'],[.88,'#0a244b'],[1,'#040e21']]);g.fillRect(0,0,w,h);
 halo(g,.29*w,h*.5,w*.63,h*.51,'#183a7c',.46);
 halo(g,.69*w,h*.776,w*.28,h*.16,'#fdce9a',.4);
 halo(g,.24*w,h*.645,w*.48,h*.20,'#2268a5',.48);
 for(let j=0;j<95;j++){
   const x=rand(),y=.71-.46*x+sin(x*6)*.064+.085*(rand()+rand()-1);
   halo(g,x*w,y*h,w*(.06+.1*rand()),h*(.03+.08*rand()),j%2?'#4179cc':'#7366d1',.04*rand());
 }
 for(let j=0;j<3500;j++){
   let x=rand()*w,y=rand()*h*.825,r=(.18+.83*pow(rand(),4))*s;
   g.globalAlpha=(.13+.69*rand())*min(1,(h*.83-y)/(.15*h));
   circle(g,x,y,r,['#94a5e3','#f7effa','#9ce7ff','#f6d3ae'][j%4]);
   if(j%113===0){halo(g,x,y,9*s,9*s,'#6aafff',.5);circle(g,x,y,1.18*s,'#fffaf1')}
 }
 g.globalAlpha=1;
 for(let j=0;j<75;j++){
   const x=rand()*w,y=h*(.68+rand()*.125);
   halo(g,x,y,w*(.018+.28*rand()),h*rand()*.006+.1,'#8ed5ff',rand()*.17);
 }
 const N=1200,base=h*.835;
 function mountain(layer,lo,amp,color,haze){
   let arr=[],x=0;let off=rand()*50;
   for(let i=0;i<=N;i++){
     const f=i/N;
     let height=.26*sin(19*f+off)+.19*cos(30*f-off)+.11*sin(74*f+off);
     for(let u=78;u<=1900;u*=1.8)height+=cos(u*f+u*off)*pow(78/u,.79)*.09;
     arr.push(h*(lo-amp*(height+abs(2*f-1)*.75+rand()*.024)));
   }
   g.beginPath();g.moveTo(0,base);
   for(let i=0;i<=N;i++)g.lineTo(i*s,arr[i]);g.lineTo(w,base);g.closePath();
   g.fillStyle=grad(g,0,min(...arr),0,base,[[0,color],[1,haze]]);g.fill();
   if(layer!==2){
     for(let i=2;i<N-3;i++){
       let r=arr[i+2]-arr[i-2];if(r<.05)continue;
       let y=arr[i],l=(r*4+rand()*7*s)*(.3+rand());
       g.beginPath();g.moveTo(i*s,y);g.lineTo((i+3)*s,arr[i+3]);g.lineTo(i*s+l*.68,y+l);g.lineTo(i*s+l*.13,y+l*.39);
       g.fillStyle=layer?'#90ceec29':'#c5eaff70';g.fill()
     }
   }
 }
 mountain(0,.782,.105,'#387bb6','#6e9fb5');mountain(1,.826,.115,'#113967','#245784');mountain(2,.862,.09,'#0a224a','#0d345a');
 g.fillStyle=grad(g,0,base,0,h,[[0,'#13537a'],[1,'#020b21']]);g.fillRect(0,base,w,h-base+1);
 for(let i=0;i<2400;i++){
   let y=rand(),x=rand()*w;
   g.fillStyle=i%3?'#589ed236':'#17366565';g.fillRect(x,base+(h-base)*y,rand()*w*(y+.3)*.034,.3+s*rand())
 }
 // Viaduct and its repeating arches
 const track=.812*h,span=55*s;
 g.fillStyle='#06162d';g.fillRect(0,track,w,s*4);
 for(let i=-1;i<=23;i++){
   let x=i*span;g.beginPath();g.moveTo(x,track+4*s);g.lineTo(x,base+9*s);g.lineTo(x+3*s,base+9*s);
   g.lineTo(x+3*s,track+21*s);g.bezierCurveTo(x+3*s,track,x+span-3*s,track,x+span-3*s,track+21*s);
   g.lineTo(x+span-3*s,base+9*s);g.lineTo(x+span,base+9*s);g.lineTo(x+span,track+3*s);g.closePath();g.fill();
   if(i%2===0){g.fillRect(x,track-22*s,1.4*s,22*s);g.fillRect(x-4*s,track-19*s,8*s,s)}
 }
 g.strokeStyle='#18324a';g.lineWidth=s*.62;g.beginPath();g.moveTo(0,track-18*s);
 for(let i=0;i<12;i++)g.quadraticCurveTo(i*span*2+span,track-12*s,(i+1)*span*2,track-18*s);g.stroke();
 for(let i=0;i<500;i++){
   let x=rand()*w,y=rand();if(x/w<.13||x/w>.91){
     g.fillStyle='#06203c';g.fillRect(x,track-4*s,2*s,25*s*y);
   }
 }
 g.fillStyle=grad(g,0,base,0,h,[[0,'#020a1c00'],[.85,'#01081994'],[1,'#020a19d3']]);g.fillRect(0,base,w,h-base);
}
function train(g,w,h,t){
 const s=w/1200, l=62;g.save();
 const x=w*(.52+.58*Math.sin(.045*t-.26)),y=.812*h;
 g.translate(x,y);g.scale(s,s);
 const rand=seeded(234);halo(g,-4,-7,17,8,'#ffe0a8',.51);
 for(let k=0;k<4;k++){
   let off=k*l;
   g.fillStyle='#09243a';g.beginPath();g.roundRect(off,-12,l-1,12,[k?2:9,3,1,1]);g.fill();
   g.fillStyle='#a4cccd';g.fillRect(off+7,-12,52,.9);
   for(let i=0;i<9;i++){
     let px=off+6+i*5.9;
     if(rand()<.17)continue;
     g.fillStyle=rand()>.68?'#ffca82':'#ffebbd';g.fillRect(px,-9,3.85,4.6);
   }
   g.fillStyle='#de8c4b';g.fillRect(off+2,-3,l-4,.9);
   halo(g,off+31,-7,51,12,'#ffcb69',.43);
   for(let j=0;j<50;j++) {
      let wv=rand(),a=off+rand()*l;
      g.globalAlpha=.28*(1-wv);g.fillStyle='#ffcf80';g.fillRect(a+4*sin(18*wv+t),h*.029/s+4+wv*51,1+8*rand(),.9);
   }
   g.globalAlpha=1;
 }
 circle(g,2,-4,1.8,'#fff0b9');g.restore()
}
function buildScene(data) {
 const R=seeded(5512),meta=new Map(),flare=[];
 data.nodes.forEach((n,i)=>{
    let a=(i*.61803399%1)*tau, r=pow(.03+.97*R(),.63);
    meta.set(n.id,{a,rx:r*cos(a),ry:r*sin(a),p:R()*tau,ra:.7+R()*1.3})
 });
 for(let i=0;i<83;i++)flare.push([R(),R()*.79,R()*tau]);
 let bg=null,last='';
 return function paint(g,w,h,t,{focus=[],intensity=1,values=null,ageMode=false,labels=true,ox=.5,oy=.435,ww=0,wh=0,dpr=1,alpha=1}={}){
    g.save();g.globalAlpha*=alpha;
    const key=[w,h,dpr].join('_');
    if(last!==key){
      bg=canvas(Math.round(w*dpr),Math.round(h*dpr));
      const a=bg.getContext('2d');a.scale(dpr,dpr);ground(a,w,h);last=key
    }
    g.drawImage(bg,0,0,w,h);train(g,w,h,t);
    for(let [x,y,p] of flare){
      let v=.5+.5*cos(t*1.24+p);if(v<.32)continue;
      g.fillStyle='rgba(222,247,255,'+v*.9+')';let r=v**4*w/275;
      g.fillRect(x*w-.5,y*h-r,1,2*r);g.fillRect(x*w-r,y*h-.5,2*r,1)
    }
    g.save();g.globalAlpha*=.23+.77*intensity;
    const X=ox*w,Y=oy*h,W=ww||min(w*.695,h*1.045),H=wh||W*.45;
    let pts=[],fset=new Set(focus);
    const anchors=[[-.325,-.44],[.32,.255],[-.185,.532]];
    for(const [id,n] of meta){
      let xx=n.rx,yy=n.ry;
      const j=focus.indexOf(id);
      let x=X+xx*W*.645+sin(t*.265+n.p)*.015*W,y=Y+yy*H*.835+cos(t*.37+n.p)*.016*W;
      if(j>=0&&j<3){x=X+anchors[j][0]*W;y=Y+anchors[j][1]*H+sin(t*.86+j)*3}
      const br=values?values[id]:1;
      pts[id]={x,y,br:br>=data.threshold?.32+br*.68:0}
    }
    // Nodes that no longer meet the threshold retain a ghost, never an active edge.
    g.save();g.lineWidth=.62;
    for(let [a,b] of data.edges){
      const u=pts[a],v=pts[b];
      if(!u.br||!v.br)continue;
      const hi=fset.has(a)||fset.has(b);
      const len=Math.hypot(u.x-v.x,u.y-v.y);
      if(!hi&&len>W*.205)continue;
      g.strokeStyle=hi?'#83eafa':'#72c4fb';g.globalAlpha=hi?.24:.21*min(u.br,v.br);
      g.beginPath();g.moveTo(u.x,u.y);g.lineTo(v.x,v.y);g.stroke()
    }
    g.restore();
    for(let [id,n] of meta){
       let {x,y,br}=pts[id];
       g.save();g.globalAlpha*=br?br*(.67+.29*cos(n.p+t)):.04;
       if(br>.35&&n.ra>1.4)halo(g,x,y,7,7,'#4edfff',.58);
       circle(g,x,y,br?n.ra:.9,id%6===0?'#feb984':'#98e9ff');g.restore()
    }
    window.paintWhale(g,X-W*.5,Y-H*.5,W,H,t,ageMode?.42+.58*intensity:.99);
    g.restore();
    const anchorsOut=[];
    focus.slice(0,3).forEach((id,k)=>{
      let {x,y}=pts[id];
      let dark=values&&values[id]<data.threshold;
      const col=dark?'#94abc8':k===1?'#ffcb8e':'#a5f6ff';
      let v=sin(k+t*2)*.5+.5;
      halo(g,x,y,23,23,col,dark?.17:.62);
      circle(g,x,y,3.2,col);
      g.beginPath();g.arc(x,y,6+v*3,0,tau);g.strokeStyle=col+'a6';g.lineWidth=1;g.stroke();
      if(labels)anchorsOut.push({x,y,id});
    });
    g.restore();return anchorsOut
 }
}
window.buildScene=buildScene;
})();
