"""The drawing of the ``story_film`` template. Everything is a pure function of the time: same second, same picture.

``P.scenes`` comes from ``story.timeline``: every scene with its start, end and rows, every row with its second.
Sizes come from the shorter side (``U``: one 1080p pixel), so the film also works upright (``V``). The lowest part
of the picture stays free for captions: below 86 % of the height wide, below 70 % upright.
"""

BODY = r"""
const STORY=P;
var render=(function(){
// ---------- time, colour ----------
const TAU=Math.PI*2, PI=Math.PI, FONT='"Inter","Segoe UI Variable Display","Segoe UI",system-ui,sans-serif', MONO='"JetBrains Mono","Cascadia Code",Consolas,monospace';
let X=null,W=1920,H=1080,U=1,V=false,DARK=1;
const clamp=(x,a=0,b=1)=>x<a?a:x>b?b:x, lerp=(a,b,k)=>a+(b-a)*k, seg=(t,a,b)=>clamp((t-a)/(b-a));
const outCubic=k=>1-Math.pow(1-k,3), inCubic=k=>k*k*k, outQuint=k=>1-Math.pow(1-k,5), inOut=k=>k<.5?4*k*k*k:1-Math.pow(-2*k+2,3)/2;
const outBack=(k,s=1.5)=>1+(s+1)*Math.pow(k-1,3)+s*Math.pow(k-1,2), inBack=(k,s=1.5)=>(s+1)*k*k*k-s*k*k;
// 0 before a, pops to 1, holds, shrinks away from b: leaving is shorter than coming.
function life(t,a,b,d=.5,d2=.28){if(t<a)return 0;let s=outBack(seg(t,a,a+d));if(b!=null&&t>b)s*=1-inBack(seg(t,b,b+d2));return Math.max(0,s)}
const hit=(t,t0,d=.5)=>t<t0||t>t0+d?0:Math.pow(1-(t-t0)/d,2);
function rnd(seed){let a=(seed*2654435761)>>>0;return()=>{a=(a+0x6D2B79F5)>>>0;let q=a;q=Math.imul(q^(q>>>15),q|1);q^=q+Math.imul(q^(q>>>7),q|61);return((q^(q>>>14))>>>0)/4294967296}}
const hash=n=>rnd(n+11)();
const hex=c=>[1,3,5].map(i=>parseInt(c.slice(i,i+2),16)), rgba=(c,a=1)=>'rgba('+hex(c).join(',')+','+a+')';
function mix(a,b,k){const p=hex(a),q=hex(b);return'#'+[0,1,2].map(i=>Math.round(lerp(p[i],q[i],clamp(k))).toString(16).padStart(2,'0')).join('')}
const accent=STORY.accent, day=STORY.bg2, night=STORY.bg;
const P={ink:'#12161f',card:'#181818',fg:'#ededed',dim:'#a1a1a1',red:'#ff6058',green:'#3ddc84',blue:mix(day,'#ffffff',.25),purple:'#c084fc',white:'#ffffff',
  accent,accentSh:mix(accent,P0(),.18),amber:mix(accent,'#f07800',.25),day,kraft:'#dfa769',body:'#eef2f8',bodySh:'#c3cddd'};
function P0(){return'#12161f'}
const L5=['#7cc7ff','#c9a6fb','#7be3b0',accent,'#ffffff'];
const PAL={
  danger:{a:'#0b0608',b:'#3a0f16',f:'#1a090d',dot:P.red,pool:P.red,pa:.30,dark:1},
  night:{a:mix(night,'#000000',.4),b:mix(night,day,.2),f:night,dot:P.blue,pool:P.blue,pa:.26,dark:1},
  day:{a:mix(day,'#000000',.24),b:mix(day,'#ffffff',.2),f:day,dot:'#ffffff',pool:mix(day,'#ffffff',.88),pa:.5,dark:0},
  bright:{a:mix(accent,'#e08000',.3),b:mix(accent,'#ffffff',.1),f:mix(accent,'#e08000',.14),dot:mix(accent,'#000000',.55),pool:mix(accent,'#ffffff',.8),pa:.62,dark:0}};
function track(keys,t){
  const n=keys.length;if(t<=keys[0][0])return keys[0].slice(1);if(t>=keys[n-1][0])return keys[n-1].slice(1);
  let i=0;while(keys[i+1][0]<t)i++;
  const a=keys[i],b=keys[i+1],h=b[0]-a[0],s=(t-a[0])/h,s2=s*s,s3=s2*s,out=[];
  for(let c=1;c<a.length;c++){
    const d=(b[c]-a[c])/h,d0=i>0?(a[c]-keys[i-1][c])/(a[0]-keys[i-1][0]):0,d1=i+2<n?(keys[i+2][c]-b[c])/(keys[i+2][0]-b[0]):0,soft=(p,q)=>p*q<=0?0:Math.sign(q)*Math.min(3*Math.abs(p),3*Math.abs(q),Math.abs(p+q)/2);
    out.push((2*s3-3*s2+1)*a[c]+(s3-2*s2+s)*h*soft(d0,d)+(-2*s3+3*s2)*b[c]+(s3-s2)*h*soft(d1,d))}
  return out}

// ---------- camera, draw list ----------
const C={};
function setCam(yaw,pitch,dist,ty,sx,sy,shx,shy){
  const cy=Math.cos(yaw),sn=Math.sin(yaw),cp=Math.cos(pitch),sp=Math.sin(pitch);
  C.p=[dist*cp*sn,ty+dist*sp,dist*cp*cy];C.f=[-cp*sn,-sp,-cp*cy];C.r=[cy,0,-sn];
  C.u=[C.r[1]*C.f[2]-C.r[2]*C.f[1],C.r[2]*C.f[0]-C.r[0]*C.f[2],C.r[0]*C.f[1]-C.r[1]*C.f[0]];
  C.F=V?1.36*W:1.62*H;C.x=W*sx+shx*U;C.y=H*sy+shy*U;C.yaw=yaw;C.pitch=pitch;C.hy=C.y-C.F*Math.tan(pitch)}
function pr(p){const a=p[0]-C.p[0],b=p[1]-C.p[1],c=p[2]-C.p[2],z=Math.max(.2,a*C.f[0]+b*C.f[1]+c*C.f[2]),k=C.F/z;
  return[C.x+(a*C.r[0]+b*C.r[1]+c*C.r[2])*k,C.y-(a*C.u[0]+b*C.u[1]+c*C.u[2])*k,z,k]}
const add=(a,b,k=1)=>[a[0]+b[0]*k,a[1]+b[1]*k,a[2]+b[2]*k];
// Places seen from a scene's own camera: a to the right, b towards us.
const place=yaw=>(a,b,y=0)=>[Math.cos(yaw)*a+Math.sin(yaw)*b,y,-Math.sin(yaw)*a+Math.cos(yaw)*b];
let D=[];const put=(z,fn)=>D.push([z,fn]);
function flush(){D.sort((a,b)=>b[0]-a[0]);for(const d of D){X.save();d[1]();X.restore()}D=[]}

// ---------- 2D ----------
function path(pts,close){X.beginPath();pts.forEach((p,i)=>i?X.lineTo(p[0],p[1]):X.moveTo(p[0],p[1]));if(close)X.closePath()}
function fs(fill,stroke,lw){if(fill){X.fillStyle=fill;X.fill()}if(stroke&&lw>0){X.strokeStyle=stroke;X.lineWidth=lw;X.stroke()}}
function rr(x,y,w,h,r){X.beginPath();X.roundRect(x,y,Math.max(0,w),Math.max(0,h),Math.max(0,Math.min(r,w/2,h/2)))}
function circ(x,y,r){X.beginPath();X.arc(x,y,Math.max(0,r),0,TAU)}
const slab=(x,y,w,h,r,fill,edge,lw=2)=>{rr(x,y,w,h,r);fs(fill,edge,lw)};
function at(x,y,s,fn,rot=0,a=1,sy){if(s===0)return;X.save();X.translate(x,y);if(rot)X.rotate(rot);X.scale(s,sy==null?s:sy);X.globalAlpha*=a;fn();X.restore()}
function txt(s,x,y,size,color=P.fg,weight=700,align='left',font=FONT){X.font=weight+' '+size+'px '+font;X.fillStyle=color;X.textAlign=align;X.textBaseline='middle';X.fillText(s,x,y)}
function tw(s,size,weight=700,font=FONT){X.font=weight+' '+size+'px '+font;return X.measureText(s).width}
const fitted=(s,size,max,weight=700,font=FONT)=>{const w=tw(s,size,weight,font);return w>max?size*max/w:size};
const fit=(s,x,y,size,max,color,weight,align,font)=>txt(s,x,y,fitted(s,size,max,weight,font),color,weight,align,font);
function glow(pts,color,w,a=1,core='#ffffff'){if(pts.length<2||a<=0)return;X.save();X.lineJoin=X.lineCap='round';const g=X.globalAlpha*a;
  path(pts);X.strokeStyle=color;X.globalAlpha=g*.14;X.lineWidth=w*5;X.stroke();X.globalAlpha=g*.3;X.lineWidth=w*2.4;X.stroke();X.globalAlpha=g;X.lineWidth=w;X.stroke();
  X.strokeStyle=core;X.globalAlpha=g*.8;X.lineWidth=w*.34;X.stroke();X.restore()}
function halo(x,y,r,color,a){if(a<=0||r<=0)return;const g=X.createRadialGradient(x,y,0,x,y,r);g.addColorStop(0,rgba(color,a));g.addColorStop(.4,rgba(color,a*.4));g.addColorStop(1,rgba(color,0));X.fillStyle=g;X.fillRect(x-r,y-r,r*2,r*2)}
const TICK=[[-9,0],[-2.5,7],[10,-7.5]];
function badge(x,y,r,ok,s=1){at(x,y,s*r/18,()=>{circ(0,0,18);fs(ok?P.green:P.red,P.ink,4.5);X.lineCap=X.lineJoin='round';if(ok)path(TICK);else{path([[-7,-7],[7,7]]);fs(null,P.ink,6);path([[7,-7],[-7,7]])}fs(null,P.ink,6)})}
function toggle(x,y,k,s=1){at(x,y,s,()=>{rr(-33,-18,66,36,18);fs(mix('#3a3f4a',accent,k),P.ink,4);circ(lerp(-15,15,k),0,12.5);fs('#ffffff',P.ink,3.5)})}
function sparkle(x,y,r,rot,fill){if(r<.5)return;at(x,y,1,()=>{X.beginPath();for(let i=0;i<8;i++){const a=i*PI/4-PI/2,q=i%2?r*.3:r;X.lineTo(Math.cos(a)*q,Math.sin(a)*q)}X.closePath();X.lineJoin='round';fs(fill,P.ink,Math.max(2,r*.16))},rot)}
function burst(t,t0,x,y,n=12,dist=180,size=12,seed=7){const k=seg(t,t0,t0+.9);if(k<=0||k>=1)return;const r=rnd(seed),cols=[accent,P.white,P.blue,P.purple];
  for(let i=0;i<n;i++){const a=i/n*TAU+r()*.5,d=dist*U*(.5+r()*.7)*outCubic(k),s=size*U*(.6+r()*.8)*(1-inCubic(k)),px=x+Math.cos(a)*d,py=y+Math.sin(a)*d+90*U*k*k;if(i%3===0)sparkle(px,py,s*1.9,k*3,cols[i%4]);else{circ(px,py,s);fs(cols[i%4],P.ink,s>4?3*U:0)}}}
// Big words: every letter rises out of a line.
function rise(str,x,y,size,color,t,t0,t1,align){
  X.save();X.font='900 '+size+'px '+FONT;X.textBaseline='alphabetic';X.textAlign='left';const w=X.measureText(str).width,x0=align==='center'?x-w/2:x,st=Math.min(.035,.7/str.length);
  for(let i=0;i<str.length;i++){
    const a=t0+i*st,k=outQuint(seg(t,a,a+.6)),out=t1==null?0:inCubic(seg(t,t1+i*st*.3,t1+i*st*.3+.24));if(k<=0||out>=1)continue;
    const cx=x0+X.measureText(str.slice(0,i)).width;X.save();X.beginPath();X.rect(cx-size*.3,y-size*1.05,size*1.6,size*1.36);X.clip();
    X.translate(cx,y+(1-k)*size*1.15-out*size*1.15);X.globalAlpha*=clamp(k*3);X.strokeStyle=P.ink;X.lineWidth=size*.1;X.lineJoin='round';X.strokeText(str[i],0,0);X.fillStyle=color;X.fillText(str[i],0,0);X.restore()}
  X.restore()}
function halves(s){const w=s.split(' ');if(w.length<2)return[s];let best=1,least=1e9;for(let i=1;i<w.length;i++){const d=Math.max(w.slice(0,i).join(' ').length,w.slice(i).join(' ').length);if(d<least){least=d;best=i}}return[w.slice(0,best).join(' '),w.slice(best).join(' ')]}
// One or two lines that always fit; gives back where the last line stands and its size.
function big(s,x,y,size,max,color,t,t0,t1,align='center'){const rows=tw(s,size,900)>max*(V?1:1.2)?halves(s):[s],z=Math.min(...rows.map(r=>fitted(r,size,max,900)));
  rows.forEach((r,i)=>rise(r,x,y+i*z*1.12,z,color,t,t0+i*.16,t1,align));return[y+(rows.length-1)*z*1.12,z]}

// ---------- 3D ----------
const plane=(o,u,v)=>({o,u,v}), pt=(q,a,b)=>[0,1,2].map(i=>q.o[i]+q.u[i]*a+q.v[i]*b);
function onPlane(pl,a,b,s,fn){const e=.05,p=pr(pt(pl,a,b)),q=pr(pt(pl,a+e,b)),r=pr(pt(pl,a,b+e)),m=s/e;X.save();X.transform((q[0]-p[0])*m,(q[1]-p[1])*m,(r[0]-p[0])*m,(r[1]-p[1])*m,p[0],p[1]);fn();X.restore()}
const yawPlane=(o,yaw)=>plane(o,[Math.cos(yaw),0,-Math.sin(yaw)],[0,-1,0]);
function roundPts(w,h,r){const out=[],c=[[w/2-r,h/2-r],[-w/2+r,h/2-r],[-w/2+r,-h/2+r],[w/2-r,-h/2+r]];c.forEach((q,j)=>{for(let i=0;i<=5;i++){const a=(j+i/5)*PI/2;out.push([q[0]+Math.cos(a)*r,q[1]+Math.sin(a)*r])}});return out}
// A standing card with real thickness; face() draws on it, 100 units wide.
function card3(c,yaw,w,h,s,fill,side,face){if(s<=0)return;const pl=yawPlane(c,yaw),n=[Math.sin(yaw),0,Math.cos(yaw)],th=.15,z=pr(c);
  put(z[2],()=>{const pts=roundPts(w*s,h*s,.18*s),f=pts.map(p=>pr(add(pt(pl,p[0],p[1]),n,th/2))),b=pts.map(p=>pr(add(pt(pl,p[0],p[1]),n,-th/2))),lw=.05*z[3]*s;X.lineJoin='round';path(b,true);fs(side,P.ink,lw);
    for(let i=0;i<pts.length;i++){const j=(i+1)%pts.length;path([f[i],f[j],b[j],b[i]],true);fs(side,side,1)}path(f,true);fs(fill,P.ink,lw);onPlane(plane(add(c,n,th/2),pl.u,pl.v),0,0,w*s/100,face)})}
const LIGHT=[-.45,.78,.44];
function block(c,s,yaw,color,faces,a=1){
  const cy=Math.cos(yaw),sn=Math.sin(yaw),R=[cy,0,-sn],N=[sn,0,cy],Y=[0,1,0],hx=s[0]/2,hy=s[1]/2,hz=s[2]/2,z=pr(c);
  put(z[2],()=>{X.globalAlpha*=a;X.lineJoin='round';const lw=.04*z[3];
    [[N,1,R,[0,-1,0],hz,s[0],s[1]],[N,-1,R,[0,-1,0],hz,s[0],s[1]],[R,1,N,[0,-1,0],hx,s[2],s[1]],[R,-1,N,[0,-1,0],hx,s[2],s[1]],[Y,1,R,N,hy,s[0],s[2]]].forEach((q,i)=>{
      const n=q[0].map(v=>v*q[1]),m=add(c,n,q[4]);if((C.p[0]-m[0])*n[0]+(C.p[1]-m[1])*n[1]+(C.p[2]-m[2])*n[2]<=0)return;
      const u=i===1||i===2?q[2].map(v=>-v):q[2],pl=plane(m,u,q[3]),A=q[5]/2,B=q[6]/2,l=clamp(.62+.42*(n[0]*LIGHT[0]+n[1]*LIGHT[1]+n[2]*LIGHT[2]),.35,1);
      path([[-A,-B],[A,-B],[A,B],[-A,B]].map(p=>pr(pt(pl,p[0],p[1]))),true);fs(l>.82?color:mix(P.ink,color,.42+l*.6),P.ink,lw);if(faces)faces(i,pl,q[5],q[6])})})}
function ringOn(r,color,lw,a){if(a<=0)return;X.save();X.globalAlpha*=a;const pts=[];for(let i=0;i<=64;i++)pts.push(pr([Math.cos(i/64*TAU)*r,.01,Math.sin(i/64*TAU)*r]));path(pts,true);fs(null,color,lw*U);X.restore()}
function shade(p,r){X.save();X.globalAlpha*=.22;const pts=[];for(let i=0;i<20;i++)pts.push(pr([p[0]+Math.cos(i/20*TAU)*r*1.25,.01,p[2]+Math.sin(i/20*TAU)*r*1.25]));path(pts,true);fs('#000000');X.restore()}
function board(p,fn,s=1,dz=0){const q=pr(p);put(q[2]+dz,()=>at(q[0],q[1],q[3]/100*s,fn))}

// ---------- the ground of the moment ----------
function ground(p){
  const hy=clamp(C.hy,-H*2,H*1.2),top=Math.min(0,hy-H*.5),g=X.createLinearGradient(0,top,0,H),y=v=>clamp((v-top)/(H-top));
  g.addColorStop(0,p.a);g.addColorStop(y(hy),p.b);g.addColorStop(y(hy+H*.16),mix(p.b,p.f,.55));g.addColorStop(1,p.f);X.fillStyle=g;X.fillRect(0,0,W,H);
  const o=pr([0,0,0]),sq=Math.max(.12,Math.sin(C.pitch));X.save();X.translate(o[0],o[1]);X.scale(1,sq);halo(0,0,5.6*o[3],p.pool,p.pa);X.restore();X.fillStyle=p.dot;
  for(let i=-11;i<=11;i++)for(let j=-11;j<=11;j++){const al=clamp(1-Math.hypot(i,j)*.85/9.5)*(p.dark?.5:.42);if(al<.03)continue;const q=pr([i*.85,0,j*.85]);if(q[2]<1.2)continue;const s=.035*q[3];X.globalAlpha=al;X.beginPath();X.ellipse(q[0],q[1],s,s*sq,0,0,TAU);X.fill()}
  X.globalAlpha=1}
// A new colour runs out from the box as a ring.
function backdrop(t,i){
  const now=PAL[B[i].world],old=i?PAL[B[i-1].world]:now,k=seg(t,B[i].at,B[i].at+.75);if(now===old||k>=1){ground(now);return now}
  ground(old);const o=pr([0,.8,0]),R=Math.hypot(W,H)*.95*outCubic(k)+2;X.save();circ(o[0],o[1],R);X.clip();ground(now);X.restore();X.save();X.globalAlpha=(1-k)*.9;circ(o[0],o[1],R);fs(null,'#ffffff',26*U*(1-k)+3*U);X.restore();return k<.5?old:now}
function motes(t){X.save();X.fillStyle=DARK?mix(day,'#ffffff',.7):'#ffffff';for(let i=0;i<46;i++){const y=.3+((hash(i+60)*5+t*(.08+hash(i+90)*.12))%5),q=pr([(hash(i)-.5)*13+Math.sin(t*.5+i)*.2,y,(hash(i+30)-.5)*13]);if(q[2]<2.5)continue;X.globalAlpha=(DARK?.34:.5)*Math.sin(y/5.3*PI)*(.5+.5*Math.sin(t*1.7+i*2));circ(q[0],q[1],(.014+hash(i+7)*.022)*q[3]);X.fill()}X.restore()}
function vignette(a){const g=X.createRadialGradient(W/2,H*.47,Math.min(W,H)*.42,W/2,H*.5,Math.hypot(W,H)*.58);g.addColorStop(0,'rgba(0,0,0,0)');g.addColorStop(1,'rgba(0,0,0,'+a+')');X.fillStyle=g;X.fillRect(0,0,W,H)}

// ---------- the glass box ----------
const BOX={w:3,h:2.25}, SIDES=[[[0,0,1],[1,0,0]],[[0,0,-1],[-1,0,0]],[[1,0,0],[0,0,-1]],[[-1,0,0],[0,0,1]]];
function glassBox(c,s,k){
  const w=BOX.w*s,h=BOX.h*s;if(s<=.02)return;
  for(let i=0;i<5;i++){
    if(k[i]<=0)continue;const lift=(1-k[i])*7,lid=i===4,n=lid?[0,1,0]:SIDES[i][0],pl=lid?plane([c[0],h+lift,c[2]],[1,0,0],[0,0,1]):plane([c[0]+n[0]*w/2,h/2+lift,c[2]+n[2]*w/2],SIDES[i][1],[0,-1,0]),a=w/2,b=lid?w/2:h/2;
    const o=pr(pl.o),v=[0,1,2].map(j=>C.p[j]-pl.o[j]),face=(n[0]*v[0]+n[1]*v[1]+n[2]*v[2])/Math.hypot(...v),graze=1-Math.abs(face);
    put(o[2]+(lid?-.4:face<0?.3:-.3),()=>{
      const on=(x,y)=>pr(pt(pl,x,y)),quad=[[-a,-b],[a,-b],[a,b],[-a,b]].map(p=>on(p[0],p[1]));X.save();path(quad,true);X.fillStyle=DARK?mix(day,'#ffffff',.5):'#ffffff';X.globalAlpha*=(DARK?.07:.06)+graze*(DARK?.17:.13);X.fill();X.restore();
      X.save();path(quad,true);X.clip();const sh=((C.yaw*.9+i*.8)%2.6+2.6)%2.6-1.3;for(const g of [[0,.5,.13],[.72,.16,.10]]){const x=(sh+g[0])*a*1.3;path([[x,-b],[x+g[1]*a,-b],[x+g[1]*a-b*.8,b],[x-b*.8,b]].map(p=>on(p[0],p[1])),true);X.fillStyle='#ffffff';X.globalAlpha=g[2]*(DARK?.8:1.1);X.fill()}X.restore();
      const lw=.05*o[3]*s;X.lineJoin='round';path(quad,true);fs(null,P.ink,lw*1.9);path(quad,true);fs(null,DARK?mix(day,'#ffffff',.7):'#ffffff',lw*.8);if(DARK){X.globalAlpha*=.22;path(quad,true);fs(null,P.blue,lw*5)}})}}

// ---------- the helper ----------
function robot(p,t,o){
  const bob=Math.sin(t*3.1)*3.5,look=o.look||0,sq=o.squash||0;board(p,()=>{
    X.lineJoin=X.lineCap='round';X.save();X.globalAlpha*=.3;X.fillStyle='#000';X.beginPath();X.ellipse(0,0,46,11,0,0,TAU);X.fill();X.restore();X.scale(1+sq*.12,1-sq*.12);
    for(const q of [-19,19]){rr(q-10,-20,20,19,8);fs(P.bodySh,P.ink,5)}
    const y=-58+bob*.5,ty=(o.type||0)*Math.sin(t*34)*6;for(const q of [-1,1]){X.save();X.translate(q*34,y-12);X.rotate(q*(-.35-(o.arms||0)*2.1)+q*ty*.03);rr(-8,0,16,36+q*ty*.4,8);fs(P.bodySh,P.ink,5);X.restore()}
    rr(-34,y-24,68,52,20);fs(P.body,P.ink,5);circ(0,y+3,8.5);fs(P.amber,P.ink,4);const hy=-118+bob,hx=look*5,c=o.mood==='scared'?P.red:o.mood==='happy'?P.green:P.amber;
    path([[hx,hy-38],[hx,hy-56]]);fs(null,P.ink,6);halo(hx,hy-62,34,c,.5);circ(hx,hy-62,8.5);fs(c,P.ink,4.5);rr(hx-54,hy-40,108,80,30);fs(P.body,P.ink,5);rr(hx-42+look*5,hy-27,84,54,21);fs('#10151f',P.ink,4);
    const ex=hx+look*13,blink=(t*.37%1)>.965?.1:1,eye=o.mood==='scared'?'#ffd7d4':mix(accent,'#ffffff',.15);
    for(const q of [-1,1]){if(o.mood==='happy'){X.beginPath();X.arc(ex+q*17,hy+5,9,PI*1.1,PI*1.9);fs(null,eye,6)}else{const e=o.mood==='scared'?11:8.5;X.beginPath();X.ellipse(ex+q*17,hy,e,e*1.12*blink,0,0,TAU);fs(eye);if(o.mood==='scared'){circ(ex+q*17,hy,4);fs('#10151f')}}}
    if(o.mood==='scared'){X.beginPath();X.ellipse(ex,hy+17,5,4.5,0,0,TAU);fs(eye)}},o.s,-.2)}
function parcel(p,s,yaw,bad,sy=1){if(s<=.02)return;
  block([p[0],p[1]+s/2,p[2]],[s,s*sy,s],yaw,mix(P.kraft,'#8c3a2c',bad*.55),(i,pl,w,h)=>{
    const strip=(y0,y1)=>{path([[-w*.11,y0],[w*.11,y0],[w*.11,y1],[-w*.11,y1]].map(q=>pr(pt(pl,q[0],q[1]))),true);fs(mix(P.accentSh,'#5a1512',bad))};if(i===4){strip(-h/2,h/2);return}strip(-h/2,-h*.22);
    onPlane(pl,0,h*.1,w/100,()=>{X.lineCap=X.lineJoin='round';
      if(bad>.5){for(const q of [-1,1]){path([[q*30,-14],[q*11,-4]]);fs(null,P.ink,7);circ(q*19,6,6);fs(P.red)}path([[-18,28],[-9,22],[0,28],[9,22],[18,28]]);fs(null,P.ink,5)}
      else{for(const q of [-1,1]){circ(q*19,2,6.5);fs(P.ink);circ(q*19-2,0,2.2);fs('#fff')}X.beginPath();X.arc(0,12,12,.25,PI-.25);fs(null,P.ink,5)}
      if(bad>0){const g=[[8,-50],[-4,-34],[9,-22],[-6,-6],[4,8]].slice(0,2+Math.round(bad*3));path(g);fs(null,P.ink,10);path(g);fs(null,'#ff8a80',5)}})});
  if(bad>0){const q=pr([p[0],p[1]+s*.6,p[2]]);put(q[2]-s,()=>halo(q[0],q[1],s*2.2*q[3],P.red,.5*bad))}}
function thread(from,to,k,seed,t,w=.034){if(k<=.01)return;
  const pts=[],L=Math.hypot(to[0]-from[0],to[2]-from[2])||1,nx=-(to[2]-from[2])/L,nz=(to[0]-from[0])/L,a=hash(seed)*6,b=.5+hash(seed+5)*.8;
  for(let i=0;i<=34;i++){const q=k*i/34,env=Math.sin(clamp(q)*PI),d=env*(Math.sin(q*9*b+a+t*2.2)*.28+Math.sin(q*21+a*2-t*5)*.08);pts.push(pr([lerp(from[0],to[0],q)+nx*d,lerp(from[1],to[1],q*q*(3-2*q))+env*.5*(hash(seed+9)-.1),lerp(from[2],to[2],q)+nz*d]))}
  const e=pts[34],lw=w*pts[17][3];put(Math.min(pts[17][2],e[2])-.05,()=>{glow(pts,P.red,lw,1,'#ffd2ce');halo(e[0],e[1],lw*9,P.red,.8);circ(e[0],e[1],lw*1.35);fs('#fff')})}

// ---------- pictures ----------
const pic=id=>{const e=document.getElementById(id);return e&&e.naturalWidth?e:null};
let INK=null;
function logo(h){const im=pic('image');if(!im||h<=0)return;const w=h*im.naturalWidth/im.naturalHeight,o=Math.max(1.2,h*.017);
  if(!INK){INK=document.createElement('canvas');INK.width=im.naturalWidth;INK.height=im.naturalHeight;const g=INK.getContext('2d');g.drawImage(im,0,0);g.globalCompositeOperation='source-in';g.fillStyle=P.ink;g.fillRect(0,0,INK.width,INK.height)}
  for(let i=0;i<14;i++)X.drawImage(INK,-w/2+Math.cos(i/14*TAU)*o,-h/2+Math.sin(i/14*TAU)*o,w,h);X.drawImage(im,-w/2,-h/2,w,h)}
const LW=4, bar=(x,y,w,h,r,c)=>{rr(x,y,w,h,r);fs(c,P.ink,LW)}, line=(p,c,w)=>{X.lineCap=X.lineJoin='round';path(p);fs(null,P.ink,w+6);path(p);fs(null,c,w)};
const ICON={
  files(){bar(-32,-28,64,56,8,'#8fd0ff');circ(15,-12,7);fs(accent,P.ink,3);X.save();rr(-32,-28,64,56,8);X.clip();path([[-38,32],[-11,-6],[8,17],[19,5],[40,32]],true);fs('#1fa463',P.ink,3.5);X.restore();rr(-32,-28,64,56,8);fs(null,P.ink,LW)},
  logins(){const g=()=>{X.beginPath();X.arc(0,-12,15,PI,0);X.lineTo(15,0);X.moveTo(-15,-12);X.lineTo(-15,0)};g();fs(null,P.ink,12);g();fs(null,'#dfe6f0',5);bar(-26,-5,52,37,9,accent);circ(0,10,5.5);fs(P.ink);path([[0,12],[0,21]]);fs(null,P.ink,5)},
  projects(){X.lineJoin='round';path([[-34,-22],[-9,-22],[-2,-13],[34,-13],[34,27],[-34,27]],true);fs('#a86ae8',P.ink,LW);bar(-34,-5,68,32,6,P.purple);txt('</>',0,12,20,P.ink,900,'center',MONO)},
  home(){path([[-27,-4],[0,-28],[27,-4],[27,29],[-27,29]],true);fs('#f3f6fb',P.ink,LW);line([[-37,0],[0,-33],[37,0]],'#ff8a00',6);bar(-8,8,16,21,3,P.blue)},
  web(){bar(-34,-27,68,54,8,'#ffffff');X.save();rr(-34,-27,68,54,8);X.clip();X.fillStyle='#cfd8e6';X.fillRect(-34,-27,68,13);X.restore();[P.red,accent,P.green].forEach((c,i)=>{circ(-26+i*8,-20.5,2.6);fs(c)});bar(-25,-6,24,24,4,day);slab(6,-6,20,5,2.5,'#aab6c8');slab(6,4,16,5,2.5,'#aab6c8');slab(6,13,20,6,3,accent);rr(-34,-27,68,54,8);fs(null,P.ink,LW)},
  server(){[-27,-8,11].forEach((y,i)=>{bar(-32,y,64,17,5,'#4b576b');circ(-22,y+8.5,3.4);fs(i===1?accent:P.green);slab(-2,y+6,24,5,2.5,'#1b212c')})},
  data(){[14,-2,-18].forEach((y,i)=>{X.beginPath();X.ellipse(0,y+8,28,10,0,0,PI);X.lineTo(-28,y-4);X.ellipse(0,y-4,28,10,0,PI,0,true);X.closePath();fs(i===1?P.amber:accent,P.ink,LW);X.beginPath();X.ellipse(0,y-4,28,10,0,0,TAU);fs(mix(accent,'#ffffff',.4),P.ink,LW)})},
  chat(){X.lineJoin='round';path([[-14,16],[-20,31],[2,16]],true);fs(P.green,P.ink,LW);bar(-34,-26,68,44,14,P.green);X.save();path([[-12,14],[-18,27],[0,14]],true);fs(P.green);X.restore();for(const q of [-15,0,15]){circ(q,-4,4.6);fs(P.ink)}},
  video(){bar(-34,-24,68,48,8,'#2b3446');X.lineJoin='round';path([[-9,-13],[14,0],[-9,13]],true);fs(accent,P.ink,LW)},
  sound(){[14,30,46,26,38,18].forEach((h,i)=>bar(-34+i*11.7,-h/2,8,h,4,i%2?P.purple:P.blue))},
  key(){const g=()=>{X.beginPath();X.arc(-15,0,16,0,TAU);X.moveTo(1,0);X.lineTo(33,0);X.moveTo(23,0);X.lineTo(23,12);X.moveTo(31,0);X.lineTo(31,10)};X.lineCap='round';g();fs(null,P.ink,16);g();fs(null,accent,8)},
  shield(){X.lineJoin='round';path([[0,-32],[28,-21],[26,6],[0,32],[-26,6],[-28,-21]],true);fs(P.blue,P.ink,LW);X.save();X.scale(1.35,1.35);X.lineCap='round';path(TICK);fs(null,'#ffffff',5.5);X.restore()},
  chip(){X.lineCap='round';for(let i=0;i<4;i++){const o=-13+i*8.7;for(const q of [[[o,-31],[o,31]],[[-31,o],[31,o]]]){path(q);fs(null,accent,4)}}bar(-22,-22,44,44,7,'#1d2738');txt('AI',0,1,22,'#ffffff',900,'center')},
  phone(){bar(-19,-32,38,64,9,'#2b3446');slab(-14,-24,28,43,3,day);circ(0,25,3);fs('#aab6c8');circ(5,-8,6);fs(accent)},
  gear(){X.save();for(let i=0;i<8;i++){X.rotate(PI/4);bar(-7,-32,14,16,4,'#aab6c8')}X.restore();circ(0,0,23);fs('#aab6c8',P.ink,LW);circ(0,0,9);fs('#2b3446',P.ink,LW)},
  star(){X.beginPath();for(let i=0;i<10;i++){const a=i*PI/5-PI/2,q=i%2?14:33;X.lineTo(Math.cos(a)*q,Math.sin(a)*q+2)}X.closePath();X.lineJoin='round';fs(accent,P.ink,LW+1)}};

// ---------- the scenes ----------
const B=STORY.scenes, first=B.findIndex(b=>b.show==='name'), born=first<0?null:B[first].at, SIDE={terminal:1,list:1,numbers:1,switches:1,picture:1};
// pitch, distance, height we look at, where the middle sits across (wide), down (upright)
const POSE={hook:[.15,8.3,1.55,.57,.58],name:[.22,10.6,1.45,.27,.55],side:[.18,10.8,1.35,.215,.6],cards:[.24,11.6,1.55,.5,.6],layers:[.17,13.2,2.3,.5,.5],say:[.17,11.6,2.3,.5,.54],end:[.14,10.5,1.6,.5,.5]};
const yawOf=i=>5.6-i*.72, poseOf=b=>POSE[SIDE[b.show]?'side':b.show];
function camera(t){
  const keys=[];B.forEach((b,i)=>{const q=poseOf(b),far=V?{layers:1.2,hook:1.14,name:1.08,say:.96}[b.show]||1.02:1,key=(when,y,z)=>keys.push([when,y,q[0]+(V?.05:0),q[1]*far*z,q[2],V?.5:q[3],V?q[4]:.5]);key(i?b.at+Math.min(.85,(b.end-b.at)*.5):0,yawOf(i),1);key(b.end,yawOf(i)-.14,.955)});
  let x=0,y=0;for(const h of HITS){const e=t-h[0];if(e>=0&&e<.5){const a=h[1]*Math.pow(1-e/.5,2);x+=Math.sin(e*71+h[0])*a*.6;y+=Math.cos(e*83+h[0])*a}}
  const c=track(keys,t);setCam(c[0],c[1],c[2],c[3],c[4],c[5],x,y)}
const HITS=[];B.forEach(b=>{if(b.show==='hook'){const q=b.rows.find(r=>r.mark==='!');HITS.push([b.at+.75,7]);if(q)HITS.push([q.at,12])}if(b.show==='name')HITS.push([b.at+.35,9],[b.at+.55,9],[b.at+.75,10],[b.at+1.1,24]);if(b.show==='layers')b.rows.forEach(r=>HITS.push([r.at,9]));if(b.show==='end')HITS.push([b.at+.15,18])});
// Where the box stands and how big it is: it steps aside for the layers and gives way to the end card.
function stage(t){let c=[0,0,0],s=1;B.forEach((b,i)=>{const k=inOut(seg(t,b.at,b.at+.8))*(1-inOut(seg(t,b.end,b.end+.7)));if(k<=0)return;
    if(b.show==='layers'){c=add(c,place(yawOf(i)-.5)(V?3.3:4.2,0),k);s*=1-.3*k}if(b.show==='cards'&&!V){c=add(c,place(yawOf(i))(0,-1.5),k);s*=1-.06*k}});
  const e=B[B.length-1];if(e.show==='end')s*=1-inBack(seg(t,e.at-.05,e.at+.2));return{c,s}}
const goes=(b,t)=>1-inBack(seg(t,b.end-.08,b.end+.2));
function hook(b,i,t){
  const A=place(yawOf(i)),p=A(.85,.35),land=b.at+.75,e=seg(t,land-.5,land),q=b.rows.find(r=>r.mark==='!'),bad=q?seg(t,q.at-.05,q.at+.25):0,g=goes(b,t),jit=bad>0?Math.sin(t*61)*.02:0;
  if(e>0&&g>0){shade(p,.5*e*g);parcel([p[0]+jit,5.4*(1-e*e),p[2]-jit],.9*g,yawOf(i)+.45+(1-e)*1.4,bad,1-.22*hit(t,land,.3)+(q?.16*hit(t,q.at,.25):0))}
  if(q)for(let j=0;j<9;j++){const a=j/9*TAU+.35,to=[Math.cos(a)*4.8,.12+hash(j)*.7,Math.sin(a)*4.8],k=(.42*outCubic(seg(t,q.at,q.at+1.1+j*.04))+.55*Math.pow(seg(t,q.at+.9,b.end),1.7))*g;thread(add(p,[0,.45,0]),to,k,j,t)}}
function name(b,i,t){const s=i===first?goes(b,t):1;if(s<=0)return;for(const h of [.35,.55,.75,1.1]){const k=seg(t,b.at+h,b.at+h+.7);if(k>0&&k<1)ringOn(1.6+outCubic(k)*(h===1.1?7:2.6),'#ffffff',10*(1-k)+1,(1-k)*.8)}}
const cardFace=r=>{at(0,-11,.92,()=>r.icon?ICON[r.icon]():txt(r.text.slice(0,1).toUpperCase(),0,0,52,accent,900,'center'));fit(r.text,0,36,15,86,'#ffffff',800,'center')}, cardFill=()=>DARK?'#2a374f':'#1b2230';
function cards(b,i,t){if(V)return;const A=place(yawOf(i)-.06),n=b.rows.length,w=[1.85,1.6,1.36][Math.max(0,n-4)];
  b.rows.forEach((r,j)=>{const x=(j-(n-1)/2)*(w*1.16);card3(A(x,2.0-Math.abs(x)*.12,.98+Math.sin(t*1.7+j*1.4)*.05),C.yaw,w,w*1.02,life(t,r.at,b.end-.12,.5,.25),cardFill(),'#0d121b',()=>cardFace(r))})}
// Upright there is no room beside the box: the cards stand above it.
function cardsAbove(b,t){const n=b.rows.length,per=n===4?2:Math.min(n,3),lines=Math.ceil(n/per),z=lines>1?(b.title?262:296):per===3?296:360,top=b.title?.185:.13;
  b.rows.forEach((r,j)=>{const line=Math.floor(j/per),inLine=Math.min(per,n-line*per),x=W/2+(j%per-(inLine-1)/2)*(z+28)*U,y=H*top+(z/2+line*(z+26)+Math.sin(t*1.7+j*1.4)*5)*U;at(x,y,life(t,r.at,b.end-.12,.5,.25)*z/100*U,()=>{slab(-48,-46,100,100,16,'rgba(0,0,0,.3)');slab(-50,-50,100,100,16,cardFill(),P.ink,2.4);cardFace(r)})})}
function layers(b,i,t){
  const A=place(yawOf(i)-.5),g=goes(b,t),n=b.rows.length,step=n>3?(V?.8:.95):1.25,x0=-1.7,h=2.45,a=1.25,last=b.rows[n-1].at,T=last+1.2,test=b.end-last>2.2;if(g<=0)return;
  b.rows.forEach((r,j)=>{const f=seg(t,r.at-.28,r.at);if(f<=0)return;const x=x0+j*step,lift=(1-inCubic(f))*6,o=A(x,0,h/2*g+lift),B0=A(0,1),pl=plane(o,[B0[0],0,B0[2]],[0,-1,0]),z=pr(o),pu=Math.max(hit(t,r.at,.5),test&&j===0?hit(t,T,.6):0),col=L5[j%5];
    put(z[2],()=>{const q=[[-a*g,-h/2*g],[a*g,-h/2*g],[a*g,h/2*g],[-a*g,h/2*g]].map(p=>pr(pt(pl,p[0],p[1])));X.lineJoin='round';path(q,true);fs(rgba(col,.16+.4*pu));path(q,true);fs(null,P.ink,.1*z[3]);path(q,true);fs(null,col,.05*z[3]);X.globalAlpha*=.2+.5*pu;path(q,true);fs(null,col,.2*z[3])});
    const L=V?1.45:1,top=h+.36*L+(n-1-j)*(n>3?.5:.57)*L,s=life(t,r.at+.02,b.end-.2,.4,.25);if(s<=0)return;const p0=pr(A(x,0,h)),p1=pr(A(x,0,top));put(z[2]-2,()=>{X.globalAlpha*=clamp(s);path([p0,p1]);fs(null,col,4*U)});
    const wd=tw(r.text,31,800)+96,sign=A(x+(wd/200-.3)*L,0,top),q=pr(sign),px=q[3]/100*L,over=Math.max(0,q[0]+wd/2*px-(W-36*U));board(sign,()=>{X.translate(-over/px,0);slab(-wd/2,-27,wd,54,27,col,P.ink,5);circ(-wd/2+28,0,18);fs(P.ink);txt(String(j+1),-wd/2+28,1.5,25,col,900,'center');txt(r.text,-wd/2+58,1,31,P.ink,800)},s*L,-4)});
  if(test){const p=A(-3.5,0),go=inCubic(seg(t,T-.35,T)),back=outCubic(seg(t,T+.05,T+.5)),s=.8*life(t,T-.9,b.end-.3,.35,.3);if(s>0){shade(p,.45*s);parcel(p,s,C.yaw+.4,1);for(let j=0;j<3;j++)thread(add(p,[0,.5,0]),A(x0-.05,(j-1)*.35,1.1+(j-1)*.35),go*(1-back),60+j,t)}}}
const SHOW={hook,name,cards,layers};

// ---------- panels: drawn in 1080p pixels beside the box, above it in upright films ----------
function typed(r,t,x,y,size,max,gap){const mark=r.mark,cmd=mark==='>',s=(cmd?'> ':'')+r.text,n=cmd?Math.floor(seg(t,r.at,r.at+Math.min(.75,gap*.8))*s.length+.01):s.length,z=fitted(s,size,max,700,MONO),col=mark==='!'||mark==='-'?P.red:mark==='+'?P.green:cmd?P.fg:P.dim;if(t<r.at)return;
  txt(s.slice(0,n),x,y,z,col,cmd?700:800,'left',MONO);if(cmd&&n<s.length)slab(x+tw(s.slice(0,n),z,700,MONO)+4,y-z*.5,z*.5,z,2,accent)}
function win(w,h,title){X.save();rr(-w/2+8,-h/2+16,w,h,26);fs('rgba(0,0,0,.35)');X.restore();slab(-w/2,-h/2,w,h,26,'#141414',DARK?mix(day,'#5a6474',.6):P.ink,DARK?3:6);[P.red,accent,P.green].forEach((c,i)=>{circ(-w/2+36+i*26,-h/2+38,8.5);fs(c)});if(title)fit(title,-w/2+124,-h/2+40,38,w-160,P.fg,800)}
const HEAD=88;
function panel(b,i,t){
  const s=life(t,b.at+(i?.3:-.5),b.end-.2,.55,.25);if(s<=0)return;const n=b.rows.length,gap=n>1?b.rows[1].at-b.rows[0].at:.9,w=V?960:1060,most=V?620:690,rh=Math.min(b.show==='terminal'?84:108,(most-HEAD-30)/Math.max(1,n));let h=HEAD+rh*n+34,im=null;
  if(b.show==='picture'){const nth=B.slice(0,i).filter(q=>q.show==='picture').length+1,own=b.rows.map(r=>parseInt(r.text,10)).find(q=>q>0);im=pic('image'+((own||nth)+1));const ar=im?clamp(im.naturalWidth/im.naturalHeight,V?1.15:1.35,2.4):16/9;h=Math.min(most,HEAD-12+(w-28)/ar+14)}
  const cx=V?W/2:W*.68,cy=V?H*.12+h*U/2:H*.45,o=pr([0,1.2,0]),k=outCubic(clamp(s));
  at(lerp(o[0],cx,k),lerp(o[1],cy,k)+Math.sin(t*1.1)*4*U,U*s,()=>{
    win(w,h,b.title||(b.show==='picture'?'':b.show));const x=-w/2+40,top=-h/2+HEAD;
    if(b.show==='picture'){const pw=w-28,ph=h-HEAD+12-14,px=-w/2+14,py=top-12;X.save();rr(px,py,pw,ph,14);X.clip();if(im){const m=(1.02+.05*seg(t,b.at,b.end)),f=Math.max(pw/im.naturalWidth,ph/im.naturalHeight)*m,iw=im.naturalWidth*f,ih=im.naturalHeight*f;X.imageSmoothingQuality='high';X.drawImage(im,px+(pw-iw)/2,py+(ph-ih)/2,iw,ih)}else{slab(px,py,pw,ph,14,mix(night,day,.35));at(px+pw/2,py+ph/2,3,()=>ICON.files())}X.restore();return}
    b.rows.forEach((r,j)=>{const y=top+rh*(j+.5),a=life(t,r.at,null,.4);
      if(b.show==='terminal'){typed(r,t,x,y,38,w-80,gap);return}if(a<=0)return;X.save();X.globalAlpha*=clamp(a);X.translate((1-a)*60,0);
      if(b.show==='list'){slab(x-16,y-rh/2+6,w-48,rh-12,14,'#1f1f1f','#333333');if(r.mark==='+'||r.mark==='-'||r.mark==='!')badge(x+26,y,24,r.mark==='+',life(t,r.at+.08,null,.35));else{circ(x+26,y,10);fs(accent)}fit(r.text,x+72,y+1,40,w-180,P.fg,700)}
      if(b.show==='numbers'){const num=v=>{const q=parseFloat(String(v).replace(/[^0-9.\-]/g,''));return Number.isFinite(q)?Math.abs(q):0},most=Math.max(...b.rows.map(q=>num(q.value)),1e-9),g=outCubic(seg(t,r.at,r.at+.8)),full=w-80,vw=tw(r.value,38,800);fit(r.text,x,y-14,36,full-vw-40,P.fg,700);txt(r.value,x+full,y-14,38,g<1?accent:P.fg,800,'right');slab(x,y+18,full,14,7,'#333333');slab(x,y+18,Math.max(14,full*num(r.value)/most*g),14,7,j%2?P.blue:accent)}
      if(b.show==='switches'){const on=r.value==='on',f=on?inOut(seg(t,r.at+.25,r.at+.42)):0;slab(x-16,y-rh/2+6,w-48,rh-12,14,on?'#2a2a2a':'#1f1f1f','#333333');fit(r.text,x+12,y+1,38,w-330,P.fg,700);txt(f>.5?'On':'Off',x+w-215,y+1,32,f>.5?accent:P.dim,800,'right');toggle(x+w-140,y,f,1.45*(1+.15*hit(t,r.at+.36,.3)))}
      X.restore()})})}
function hookPanel(b,i,t){if(!b.rows.length)return;const s=life(t,b.at+(i?.25:-.6),b.end-.25,.5,.25),n=b.rows.length,w=V?860:700,h=74+n*62+18;
  at(V?W/2:W*.235,V?H*.34:H*.58,U*s,()=>{win(w,h,'');b.rows.forEach((r,j)=>typed(r,t,-w/2+36,-h/2+74+j*62+26,34,w-72,.8))})}
function words(b,i,t){
  const t1=b.end-.32,edge=W*.88;
  if(b.show==='hook')big(b.title,W/2,V?H*.16:H*.2,(V?120:130)*U,edge,'#ffffff',t,b.at+(i?.15:-.75),t1);
  if(b.show==='name'){const x=V?W/2:W*.475,al=V?'center':'left',q=big(b.title,x,V?H*.2:H*.46,(V?160:165)*U,V?edge:W*.47,'#ffffff',t,b.at+1.2,t1,al),k=life(t,b.at+1.05,t1-.05,.4),rows=tw(b.title,(V?160:165)*U,900)>(V?edge:W*.47)*(V?1:1.2)?2:1,y=q[0]-(rows-1)*q[1]*1.12-q[1]*1.02;
    at(V?W/2:x+66*U,y,U*k,()=>{slab(-66,-31,132,62,31,accent,P.ink,6);txt('NEW',0,2,33,P.ink,900,'center')},-.05);if(b.rows[0]&&t>=b.rows[0].at){const r=b.rows[0],f=clamp(life(t,r.at,t1,.4)),z=fitted(r.text,58*U,V?edge:W*.47,800);X.save();X.globalAlpha=f;txt(r.text,x,q[0]+q[1]*.3+z*.75,z,DARK?'#ffffff':P.ink,800,al);X.restore()}}
  if(b.show==='cards'&&b.title)big(b.title,W/2,V?H*.13:H*.155,86*U,edge,'#ffffff',t,b.at+.2,t1);
  if(b.show==='layers'&&b.title)big(b.title,W/2,V?H*.13:H*.12,78*U,edge,'#ffffff',t,b.at+.2,t1);
  if(b.show==='say'){const q=big(b.title,W/2,V?H*.15:H*.17,(V?110:112)*U,edge,'#ffffff',t,b.at+.15,t1),r=b.rows[0];if(r)big(r.text,W/2,q[0]+Math.min(q[1],112*U)*1.2,(V?110:112)*U,edge,accent,t,r.at,t1)}
  if(b.show==='end'){
    const im=pic('image'),y=V?H*.33:H*.31,h=(V?520:410)*U,s=life(t,b.at+.05,null,.6),ty=im?y+h*.5+150*U:H*.42;X.save();X.translate(W/2,im?y:H*.36);for(let j=0;j<18;j++){X.save();X.rotate(j/18*TAU+t*.12);path([[0,0],[-90*U,-1700*U],[90*U,-1700*U]],true);X.fillStyle='rgba(255,255,255,.13)';X.globalAlpha=clamp(s);X.fill();X.restore()}halo(0,0,h*.95,'#ffffff',.75*clamp(s));X.restore();
    if(im)at(W/2,y+Math.sin(t*2.6)*8*U-hit(t,b.at+1,.5)*Math.sin(seg(t,b.at+1,b.at+1.5)*PI)*60*U,s,()=>logo(h),Math.sin(t*1.7)*.035,1,s*(1-.06*hit(t,b.at+.3,.3)));burst(t,b.at+.15,W/2,im?y:H*.36,22,620,20,3);
    const q=big(b.title,W/2,ty,(V?150:160)*U,edge,'#ffffff',t,b.at+.45,null),r=b.rows[0],r2=b.rows[1];if(r){const z=fitted(r.text,46,(V?760:1000),800),w=tw(r.text,z,800)+96;at(W/2,q[0]+92*U,U*life(t,r.at,null,.5)*(1+.03*Math.sin(t*4)),()=>{slab(-w/2,-42,w,84,42,P.ink);txt(r.text,0,3,z,accent,800,'center')})}
    if(r2){X.save();X.globalAlpha=seg(t,r2.at,r2.at+.4);fit(r2.text,W/2,q[0]+182*U,40*U,edge,P.ink,700,'center');X.restore()}}}

// ---------- one picture ----------
function helper(t,i,st){
  const b=B[i],A=place(yawOf(i)),spot=j=>{const q=B[j],P1=place(yawOf(j));return q.show==='hook'&&(born==null||q.at<born)?P1(-.75,.1):add(st.c,P1(-.45*st.s,.25*st.s))},k=i?inOut(seg(t,b.at,b.at+.7)):1,p0=i?spot(i-1):spot(0),p1=spot(i),bad=b.show==='hook'&&b.rows.find(r=>r.mark==='!'),scared=bad&&t>bad.at+.05;
  let mood='happy',type=0,arms=hit(t,b.at+1.1,1),look=Math.sin(t*1.1)*.6;if(b.show==='hook'){mood=scared?'scared':'work';type=scared?0:1;arms=scared?.75+.1*Math.sin(t*13):0;look=scared?.8*Math.sin(t*2.1):.7}
  if(SIDE[b.show]){look=V?0:.85;const done=b.rows.length?b.rows[b.rows.length-1].at+.5:b.at+1;if(b.show==='terminal'){mood=t>done?'happy':'work';type=t>b.at+.5&&t<done?.9:0;arms=hit(t,done,1)}else arms=Math.max(...b.rows.map(r=>r.mark==='+'?.6*hit(t,r.at,.7):0),0)}
  if(b.show==='layers'){look=-.8;arms=0}
  const s=(b.show==='end'?1-inBack(seg(t,b.at-.05,b.at+.2)):1)*lerp(1,st.s,b.show==='layers'?1:0);if(s>.02)robot([lerp(p0[0],p1[0],k),Math.sin(k*PI)*.45*(i?1:0),lerp(p0[2],p1[2],k)],t,{mood,look,type,arms,s,squash:bad?hit(t,bad.at,.3):0})}
return function(t,ctx,w,h){
  X=ctx;W=w;H=h;V=h>w;U=Math.min(w,h)/1080;D=[];X.setTransform(1,0,0,1,0,0);X.globalAlpha=1;X.lineJoin=X.lineCap='round';
  let i=0;while(i+1<B.length&&B[i+1].at<=t)i++;camera(t);const pal=backdrop(t,i),st=stage(t);DARK=pal.dark;motes(t);
  B.forEach((b,j)=>{if(SHOW[b.show]&&t>=b.at-.6&&t<b.end+.3)SHOW[b.show](b,j,t)});helper(t,i,st);
  if(born==null||t>born){const k=born==null?[1,1,1,1,1]:[1.1,.55,.75,.35,1.1].map(q=>inCubic(seg(t,born+q-.26,born+q)));glassBox(st.c,st.s,k);
    const f=born==null?1:seg(t,born+1.25,born+1.6);if(f>0&&st.s>.02&&pic('image')){const y=(BOX.h*st.s+.04)+5*(1-f*f),q=pr([st.c[0],y,st.c[2]]),sq=born==null?0:.2*hit(t,born+1.6,.35)*Math.cos((t-born-1.6)*20);put(q[2]-1.6,()=>at(q[0],q[1],q[3]/100*st.s*(1+sq*.6),()=>{X.translate(0,-65);logo(138)},Math.sin(t*1.6)*.03,1,q[3]/100*st.s*(1-sq+Math.sin(t*2.4)*.012)))}}
  flush();vignette(DARK?.5:.16);
  const lit=B.reduce((a,b)=>a+(b.show==='name'?.8*hit(t,b.at+1.1,.16):b.show==='end'?.7*hit(t,b.at+.1,.2):0),0);if(lit>.01){X.globalAlpha=Math.min(1,lit);X.fillStyle='#fff';X.fillRect(0,0,W,H);X.globalAlpha=1}
  B.forEach((b,j)=>{if(t<b.at-.01&&j||t>=b.end+.1)return;if(b.show==='hook')hookPanel(b,j,t);if(SIDE[b.show])panel(b,j,t);if(V&&b.show==='cards')cardsAbove(b,t);words(b,j,t)})};
})();
"""
