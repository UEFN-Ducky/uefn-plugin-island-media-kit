/* Transitions between two clips (Transitions). Plugs in through ui/ext.js.
   transAlign start, center or end lays both clips over their cut with footage they had cut off; the sums are those of
   backend/transitions/plan.py, and the curves and directions those of look.py. Without it a transition is as before. */
(()=>{
'use strict';
const EXT=window.IMKExt;if(!EXT)return;
const ALIGNS=['start','center','end'],DIPS=['dipBlack','dipWhite'],TOUCH=.05,ROOM=.06,FREE=3600;
// The families: the rows of backend/transitions/library.py, letter for letter (a test compares them). What each word means stands there.
const ROWS=[
 ["dipColor","Dip to colour","◍","clean",{"fade":"cut","veil":"(1-abs(2*k-1))","color":"#000000"}],
 ["filmDissolve","Film dissolve","▒","clean",{"pos":"1-l","soft":1,"curve":"linear"}],
 ["lightFade","Light fade","☀","clean",{"fade":"cross","curve":"linear","veil":"0.6*(1-abs(2*k-1))","color":"#ffffff"}],
 ["flash","Flash","✸","clean",{"fade":"cut","veil":"pow((1-abs(2*k-1)),2)","color":"#ffffff"}],
 ["defocus","Defocus","◌","clean",{"fade":"cross","curve":"linear","out":{"blur":"0.02*k"},"in":{"blur":"0.02*(1-k)"}}],
 ["lumaReveal","Brightness reveal","◑","clean",{"pos":"l","soft":0.15}],
 ["uncover","Uncover","⇤","directional",{"pos":"x","way":"left","ways":["left","right","up","down"],"out":{"x":"dx*e","y":"dy*e"}}],
 ["blinds","Blinds","▥","directional",{"pos":"mod(x*8,1)","way":"right","ways":["left","right","up","down"]}],
 ["blindsDiagonal","Diagonal blinds","▨","directional",{"pos":"mod((x*a+y)*4,1)","way":"right","ways":["left","right"]}],
 ["checker","Checker","▚","directional",{"pos":"(mod(floor(x*8)+floor(y*8/a),2)+mod(x*8,1))/2","way":"right","ways":["left","right","up","down"]}],
 ["doorsIn","Close in","⇥","directional",{"pos":"1-abs(x-0.5)*2","way":"right","ways":["right","down"]}],
 ["bands","Band slide","☰","directional",{"pos":"if(lt(mod(floor(y*6),2),1),x,1-x)","way":"right","ways":["right","down"]}],
 ["gradientWipe","Gradient wipe","◧","directional",{"pos":"x","soft":0.6,"way":"right","ways":["left","right","up","down"]}],
 ["wave","Wave","∿","directional",{"pos":"x*0.8+0.1+0.1*sin(y*4*PI)","way":"right","ways":["left","right","up","down"]}],
 ["zigzag","Zigzag","⩘","directional",{"pos":"x*0.85+0.15*abs(mod(y*5,1)*2-1)","way":"right","ways":["left","right","up","down"]}],
 ["windmill","Windmill","✣","directional",{"pos":"mod((mod(atan2(x-0.5,0.5-y)+2*PI,2*PI)/(2*PI))*4,1)","way":"right","ways":["left","right"]}],
 ["irisIn","Iris in","◉","directional",{"pos":"1-(hypot((x-0.5)*a,y-0.5)/(hypot(a,1)/2))"}],
 ["stairs","Stairs","▟","directional",{"pos":"(x+floor(y*6)/5)/2","way":"right","ways":["left","right"]}],
 ["whipTilt","Whip tilt","⇡","camera",{"way":"up","ways":["left","right","up","down"],"curve":"out","power":5,"out":{"x":"dx*e","y":"dy*e","blur":"0.012*lt(k,0.7)"},"in":{"x":"0-dx*(1-e)","y":"0-dy*(1-e)","blur":"0.012*lt(k,0.7)"}}],
 ["snapZoom","Snap zoom","⤢","camera",{"fade":"cut","out":{"zoom":"1+1.5*pow(min(1,2*k),3)","blur":"0.015*min(1,2*k)"},"in":{"zoom":"1+1.5*pow(min(1,max(0,2-2*k)),3)","blur":"0.015*min(1,max(0,2-2*k))"}}],
 ["zoomThrough","Zoom through","⊙","camera",{"fade":"cross","curve":"in","out":{"zoom":"1+1.4*e"},"in":{"zoom":"0.6+0.4*e"}}],
 ["shakeCut","Shake cut","≋","camera",{"fade":"cut","in":{"zoom":"1+0.12*(1-abs(2*k-1))","x":"0.03*sin(k*40)*(1-abs(2*k-1))","y":"0.04*cos(k*53)*(1-abs(2*k-1))"},"out":{"zoom":"1+0.12*(1-abs(2*k-1))","x":"0.03*sin(k*40)*(1-abs(2*k-1))","y":"0.04*cos(k*53)*(1-abs(2*k-1))"}}],
 ["roll","Roll","↻","camera",{"fade":"cut","out":{"turn":"90*pow(min(1,2*k),3)","zoom":"1+0.8*pow(min(1,2*k),3)"},"in":{"turn":"0-90*pow(min(1,max(0,2-2*k)),3)","zoom":"1+0.8*pow(min(1,max(0,2-2*k)),3)"}}],
 ["flip","Flip","⇋","camera",{"fade":"cut","out":{"wide":"1-min(1,2*k)"},"in":{"wide":"1-min(1,max(0,2-2*k))"}}],
 ["cube","Cube","⬓","camera",{"way":"left","ways":["left","right"],"out":{"wide":"1-e","x":"dx*e/2"},"in":{"wide":"e","x":"0-dx*(1-e)/2"}}],
 ["pageTurn","Page turn","◨","camera",{"pos":"x","way":"left","ways":["left","right"],"out":{"wide":"1-e","x":"dx*e/2"}}],
 ["pushZoom","Push and zoom","⇉","camera",{"way":"left","ways":["left","right","up","down"],"out":{"x":"dx*e","y":"dy*e","zoom":"1-0.2*e"},"in":{"x":"0-dx*(1-e)","y":"0-dy*(1-e)","zoom":"0.8+0.2*e"}}],
 ["diamond","Diamond","◆","graphic",{"pos":"(abs(x-0.5)*a+abs(y-0.5))/(a/2+0.5)"}],
 ["square","Square","■","graphic",{"pos":"max(abs(x-0.5)*a,abs(y-0.5))/(max(a,1)/2)"}],
 ["star","Star","★","graphic",{"pos":"0.4*(hypot((x-0.5)*a,y-0.5)/(hypot(a,1)/2))*(cos(PI/5*(1-abs(mod((mod(atan2(x-0.5,0.5-y)+2*PI,2*PI)/(2*PI))*5,1)*2-1)))+2.876*sin(PI/5*(1-abs(mod((mod(atan2(x-0.5,0.5-y)+2*PI,2*PI)/(2*PI))*5,1)*2-1))))"}],
 ["hexagon","Hexagon","⬢","graphic",{"pos":"max(abs(x-0.5)*a*0.866+abs(y-0.5)*0.5,abs(y-0.5))/max(a*0.433+0.25,0.5)"}],
 ["plus","Plus","✚","graphic",{"pos":"min(abs(x-0.5)*a,abs(y-0.5))/(min(a,1)/2)"}],
 ["ink","Ink spread","✺","graphic",{"pos":"(hypot((x-0.5)*a,y-0.5)/(hypot(a,1)/2))*(0.72+0.07*(2+sin((mod(atan2(x-0.5,0.5-y)+2*PI,2*PI)/(2*PI))*10*PI)+sin((mod(atan2(x-0.5,0.5-y)+2*PI,2*PI)/(2*PI))*22*PI+2)))","soft":0.08}],
 ["inkDrops","Ink drops","∴","graphic",{"pos":"min(1,min(min(hypot((x-0.2)*a,y-0.3),hypot((x-0.7)*a,y-0.25)),min(hypot((x-0.35)*a,y-0.8),hypot((x-0.85)*a,y-0.7)))/(0.36*max(a,1)))*(0.85+0.15*sin(x*20)*sin(y*17))","soft":0.06}],
 ["brush","Brush stroke","≡","graphic",{"pos":"(floor(y*5)+0.9*if(lt(mod(floor(y*5),2),1),x,1-x)+0.1*mod(abs(sin((floor(y*60))*127.1+(3)*311.7)*43758.5453),1))/5","soft":0.03}],
 ["paper","Ripped paper","⌇","graphic",{"pos":"x*0.9+0.1*(0.5+0.2*sin(y*19)+0.2*sin(y*47+1)+0.1*sin(y*131))","edge":0.03,"way":"right","ways":["left","right","up","down"]}],
 ["tiles","Tiles","▦","graphic",{"pos":"mod(abs(sin((floor(x*10))*127.1+(floor(y*10/a))*311.7)*43758.5453),1)","soft":0.25}],
 ["tilesWave","Tile wave","▩","graphic",{"pos":"0.35*(floor(x*10)/10+floor(y*10/a)*a/10)+0.3*mod(x*10,1)","way":"right","ways":["left","right","up","down"]}],
 ["mosaic","Mosaic","⣿","graphic",{"pos":"mod(abs(sin((floor(x*32))*127.1+(floor(y*32/a))*311.7)*43758.5453),1)"}],
 ["spiral","Spiral","◎","graphic",{"pos":"mod((mod(atan2(x-0.5,0.5-y)+2*PI,2*PI)/(2*PI))+(hypot((x-0.5)*a,y-0.5)/(hypot(a,1)/2))*2,1)*0.5+(hypot((x-0.5)*a,y-0.5)/(hypot(a,1)/2))*0.5","way":"right","ways":["left","right"]}],
 ["rings","Rings","⊚","graphic",{"pos":"mod((hypot((x-0.5)*a,y-0.5)/(hypot(a,1)/2))*5,1)"}],
 ["clouds","Clouds","☁","graphic",{"pos":"0.5+0.17*sin(x*9+2*sin(y*5))+0.17*sin(y*11+2*sin(x*7+1))+0.16*sin((x+y)*13)","soft":0.3}],
 ["rgbSplit","Colour split","⋮","signal",{"fade":"cut","out":{"shift":"0.03*(1-abs(2*k-1))"},"in":{"shift":"0.03*(1-abs(2*k-1))"}}],
 ["scan","Scan wipe","☷","signal",{"pos":"x*0.9+0.1*mod(floor(x*40),2)","edge":0.03,"way":"down","ways":["left","right","up","down"]}],
 ["glitchCut","Glitch cut","ϟ","signal",{"fade":"cut","in":{"shift":"0.04*(1-abs(2*k-1))*mod(abs(sin((floor(k*8))*127.1+(1)*311.7)*43758.5453),1)","x":"0.1*(1-abs(2*k-1))*(mod(abs(sin((floor(k*8))*127.1+(5)*311.7)*43758.5453),1)-0.5)"},"out":{"shift":"0.04*(1-abs(2*k-1))*mod(abs(sin((floor(k*8))*127.1+(1)*311.7)*43758.5453),1)","x":"0.1*(1-abs(2*k-1))*(mod(abs(sin((floor(k*8))*127.1+(5)*311.7)*43758.5453),1)-0.5)"}}],
 ["tvOff","TV off","▬","signal",{"fade":"cut","out":{"tall":"1-min(1,2*k)"},"in":{"tall":"1-min(1,max(0,2-2*k))"}}],
 ["pixelBurst","Pixel burst","⁘","signal",{"pos":"(hypot((x-0.5)*a,y-0.5)/(hypot(a,1)/2))*0.6+0.4*mod(abs(sin((floor(x*40))*127.1+(floor(y*40/a))*311.7)*43758.5453),1)"}],
 ["shatter","Shatter","◭","signal",{"pos":"0.3*x+0.7*mod(abs(sin((floor(x*7+y*3))*127.1+(floor(y*6-x*4))*311.7)*43758.5453),1)","way":"right","ways":["left","right"]}],
 ["dropout","Signal dropout","▤","signal",{"pos":"0.15*x+0.85*mod(abs(sin((floor(y*40))*127.1+(1)*311.7)*43758.5453),1)"}],
];
const LOOKS=Object.fromEntries(ROWS.map(([name,label,glyph,family,look])=>[name,{...look,label,glyph,family}]));
const FAMILIES=[['basic','Basic'],['clean','Clean'],['directional','Direction'],['camera','Camera'],['graphic','Graphic'],['signal','Signal']];
const OUT=['push','whip','pixelate',...Object.keys(LOOKS).filter(n=>LOOKS[n].out)];
const VEC={left:[-1,0],right:[1,0],up:[0,-1],down:[0,1]};
const NATURAL={slide:'left',push:'left',whip:'left',slideRight:'right',slideUp:'up',slideDown:'down',wipe:'right',wipeDown:'down',wipeLeft:'left',wipeUp:'up',split:'right',diagonal:'right',clock:'right'};
const MOVES=['slide','push','whip','slideRight','slideUp','slideDown'],ZOOMS=['zoom','zoomOut','spin'],LINEAR=['wipe','wipeDown','wipeLeft','wipeUp'],SOFT=[...LINEAR,'split','diagonal','clock','iris'],FADES=['cross','zoom','pixelate','zoomOut','spin','blurDissolve'];
const FIELDS=['transAlign','transDir','transEase','transSoft','transAudio','transColor'];
const len=c=>EXT.length(c),end=c=>c.start+len(c),speed=c=>c.speed||1,frames=(s,fps)=>Math.max(0,Math.floor(s*fps+1e-3)),floor=v=>Math.floor(v*1e9+1e-3)/1e9,lim=(v,a,b)=>Math.max(a,Math.min(b,v));
const aligned=c=>ALIGNS.includes(c.transAlign)&&(c.trans||'none')!=='none';
const still=(c,md)=>c.kind==='text'||md(c.mediaId)?.kind==='image';
function handles(c,md){if(EXT.lists.clocks.some(q=>q.match(c)))return[0,0];if(still(c,md))return c.kind==='text'&&(c.effect==='slow'||c.effect==='crash'||c.tanim)?[0,0]:[FREE,FREE];
  const m=md(c.mediaId);return m&&(m.kind==='video'||m.kind==='audio')&&m.duration?[Math.max(0,c.in)/speed(c),Math.max(0,m.duration-c.out)/speed(c)]:[0,0]}
const before=(align,n)=>align==='start'?0:align==='end'?n:Math.floor(n/2);
function fits(align,n,dip,head,tail,roomA,roomB){const pre=before(align,n),post=n-pre;if(pre>roomA||post>roomB)return false;if(dip){const half=Math.floor(n/2);return Math.max(0,half-pre)<=tail&&Math.max(0,pre-half)<=head}return pre<=head&&post<=tail}
function longest(align,...q){let low=0,high=q[3]+q[4];while(low<high){const n=Math.floor((low+high+1)/2);if(fits(align,n,...q))low=n;else high=n-1}return low}
function cuts(clips,md,fps){const rows=[],tracks=new Map();for(const c of clips){if(!tracks.has(c.track))tracks.set(c.track,[]);tracks.get(c.track).push(c)}
  for(const list of tracks.values()){const on=list.slice().sort((a,b)=>a.start-b.start);let used=0;on.forEach((c,i)=>{const prev=on[i-1],busy=used,name=c.trans||'none';used=0;
    if(!aligned(c)){used=name==='none'?0:frames(c.transDur||.5,fps);return}
    if(!prev||Math.abs(end(prev)-c.start)>=TOUCH)return;
    const head=frames(handles(c,md)[0],fps),tail=frames(handles(prev,md)[1]-(c.start-end(prev)),fps),q=[DIPS.includes(name),head,tail,Math.max(0,frames(len(prev)-ROOM,fps)-busy),frames(len(c)-ROOM,fps)];
    const want=Math.max(1,Math.floor((c.transDur||.5)*fps+.5)),most=Object.fromEntries(ALIGNS.map(a=>[a,longest(a,...q)])),n=Math.min(want,most[c.transAlign]),pre=before(c.transAlign,n);
    used=n-pre;rows.push({clip:c,previous:prev,name,align:c.transAlign,want,frames:n,before:pre,after:n-pre,head,tail,longest:most,fps})})}
  return rows}
const shift=(o,s)=>{if(Array.isArray(o.anim))o.anim=o.anim.map(k=>({...k,t:k.t+s}))};
function startAt(c,start,md){const d=start-c.start;if(still(c,md))c.out-=d*speed(c);else c.in=Math.max(0,floor(c.in+d*speed(c)));c.start=Math.max(0,floor(start));shift(c,-d);
  if(c.fx)c.fx=c.fx.map(f=>{const o={...f};for(const k of ['start','end'])if(o[k]>0)o[k]=Math.max(0,o[k]-d);shift(o,-d);return o})}
const endAt=(c,t)=>{c.out=floor(c.in+(t-c.start)*speed(c))};
function widen(clips,md,fps){if(!clips.some(aligned))return clips;const rows=cuts(clips,md,fps),made=new Map();
  for(const r of rows){if(!made.has(r.previous))made.set(r.previous,{...r.previous});if(!made.has(r.clip))made.set(r.clip,{...r.clip})}
  for(const c of clips)if(aligned(c)){const o=made.get(c)||{...c};made.set(c,o);delete o.transAlign;o._real=true;if(rows.some(r=>r.clip===c))o.trans='none'}
  for(const r of rows){const n=r.frames;if(!n)continue;const a=made.get(r.previous),b=made.get(r.clip),cut=r.clip.start,step=1/r.fps,begin=cut-r.before*step,sound=b.transAudio||'power';
    Object.assign(b,{trans:r.name,fadeIn:0});Object.assign(a,{fadeOut:0,transOut:'none'});
    if(DIPS.includes(r.name)){const half=Math.floor(n/2),mid=begin+half*step;endAt(a,mid);startAt(b,mid,md);b.transDur=(n-half)*step;
      if(half){Object.assign(a,{transOut:r.name,transOutDur:half*step});if(sound!=='cut')a._xout={at:begin-a.start,d:half*step,curve:sound}}
      if(sound!=='cut')b._xin={at:0,d:(n-half)*step,curve:sound};continue}
    endAt(a,begin+n*step);startAt(b,begin,md);b.transDur=n*step;
    if(OUT.includes(r.name))a._exit={name:r.name,at:begin-a.start,d:n*step,transDir:b.transDir,transEase:b.transEase};
    if(sound==='cut'){a._xout={at:Math.max(0,cut-a.start-.005),d:.01,curve:'linear'};b._xin={at:Math.max(0,cut-begin-.005),d:.01,curve:'linear'}}
    else{a._xout={at:begin-a.start,d:n*step,curve:sound};b._xin={at:0,d:n*step,curve:sound}}}
  return clips.map(c=>made.get(c)||c)}
// The share of a clip in the sound at p seconds into it.
function gain(c,p){let v=1;for(const[key,going]of[['_xin',false],['_xout',true]]){const x=c[key];if(!x)continue;const k=lim((p-x.at)/x.d,0,1);v*=x.curve==='linear'?(going?1-k:k):going?Math.cos(k*Math.PI/2):Math.sin(k*Math.PI/2)}return v}
const curve=(k,mode,power=3)=>mode==='linear'?k:mode==='in'?Math.pow(k,power):mode==='inOut'?k*k*(3-2*k):1-Math.pow(1-k,power);
const way=(name,dir)=>VEC[dir]?dir:NATURAL[name]||'';
const styled=c=>!!(c.transDir||c.transEase||c.transSoft>0);
// A reveal as a gradient over the clip's own layer: opaque where the edge has passed.
function reveal(x,name,dir,soft,e,W,H){const d=way(name,dir),s=Math.max(soft||0,1.5/Math.max(W,H)),E=e*(1+s);let g;
  const alongX=d==='left'||d==='right',flip=d==='left'||d==='up';
  if(name==='iris')g=x.createRadialGradient(W/2,H/2,0,W/2,H/2,Math.hypot(W,H)/2);
  else if(name==='clock')g=x.createConicGradient(-Math.PI/2,W/2,H/2);
  else if(name==='diagonal'){const nx=(d==='left'?-1:1)/(2*W),ny=(d==='up'?-1:1)/(2*H),q=nx*nx+ny*ny,ox=d==='left'?W:0,oy=d==='up'?H:0;g=x.createLinearGradient(ox,oy,ox+nx/q,oy+ny/q)}
  else{const L=alongX?W:H,a=flip?L:0,b=flip?0:L;g=alongX?x.createLinearGradient(a,0,b,0):x.createLinearGradient(0,a,0,b)}
  const alpha=q=>lim((E-q)/s,0,1),stop=(at,v)=>g.addColorStop(lim(at,0,1),'color-mix(in srgb, var(--fg) '+(v*100).toFixed(1)+'%, transparent)');
  const points=[0,E-s,E,1].filter(q=>q>=0&&q<=1).sort((a,b)=>a-b);
  if(name==='split'){for(const q of points.slice().reverse())stop(.5-q/2,alpha(q));for(const q of points)stop(.5+q/2,alpha(q))}
  else if(name==='clock'&&d==='left')for(const q of points.slice().reverse())stop(1-q,alpha(q));
  else for(const q of points)stop(q,alpha(q));
  x.save();x.setTransform(1,0,0,1,0,0);x.filter='none';x.globalAlpha=1;x.globalCompositeOperation='destination-in';x.fillStyle=g;x.fillRect(0,0,W,H);x.restore()}

// The expressions of the rows, read into functions of {x,y,a,l,k,e,dx,dy}.
const CALLS={sin:Math.sin,cos:Math.cos,abs:Math.abs,min:Math.min,max:Math.max,pow:Math.pow,hypot:Math.hypot,atan2:Math.atan2,floor:Math.floor,mod:(p,q)=>p%q,lt:(p,q)=>p<q?1:0,if:(c,p,q)=>c?p:q},read=new Map();
function formula(text){const known=read.get(text);if(known)return known;const parts=text.match(/[\d.]+|[A-Za-z]\w*|[-+*/(),]/g);let i=0;
  const one=()=>{const t=parts[i++];if(t==='('){const f=sum();i++;return f}if(t==='-'){const f=one();return v=>-f(v)}if(/^[\d.]/.test(t)){const n=+t;return()=>n}
    if(parts[i]==='('){i++;const args=[sum()];while(parts[i]===','){i++;args.push(sum())}i++;const fn=CALLS[t],[p,q,r]=args;return r?v=>fn(p(v),q(v),r(v)):q?v=>fn(p(v),q(v)):v=>fn(p(v))}
    return t==='PI'?()=>Math.PI:v=>v[t]};
  const product=()=>{let f=one();while(parts[i]==='*'||parts[i]==='/'){const g=f,times=parts[i++]==='*',h=one();f=times?v=>g(v)*h(v):v=>g(v)/h(v)}return f};
  const sum=()=>{let f=product();while(parts[i]==='+'||parts[i]==='-'){const g=f,plus=parts[i++]==='+',h=product();f=plus?v=>g(v)+h(v):v=>g(v)-h(v)}return f};
  const f=sum();read.set(text,f);return f}
function lookWay(name,dir){const q=LOOKS[name],ways=q.ways||[];if(ways.includes(dir))return dir;const twin={left:'right',up:'down'}[dir];return twin&&ways.length===2&&ways[0]==='right'&&ways[1]==='down'?twin:q.way||'right'}
const lookEase=(name,k,mode)=>curve(k,mode||LOOKS[name].curve||'inOut',LOOKS[name].power||3);
const canvas=(w,h)=>{const q=document.createElement('canvas');q.width=w;q.height=h;return q};
// The pixel a picture goes to; library.py says why it is three quarters.
const up=v=>Math.floor(v+.25);
// On a frame the progress is that of the frame, not a hair later: fast moves are then on the pixel the export has.
const onFrame=(k,d,fps)=>{const n=k*d*fps,m=Math.round(n);return Math.abs(n-m)<.01?m/(d*fps):k};
// Working canvases by name and size: thumbnails and preview keep their own.
const spare=new Map();
function sheet(name,w,h){const key=name+w+'x'+h;let q=spare.get(key);if(!q){if(spare.size>24)spare.clear();spare.set(key,q=canvas(w,h))}
  const x=q.getContext('2d');x.setTransform(1,0,0,1,0,0);x.globalAlpha=1;x.globalCompositeOperation='source-over';x.filter='none';x.imageSmoothingEnabled=true;x.clearRect(0,0,w,h);return q}
// Red to one side, blue to the other, by whole pixels; the edge goes on, as the export has it.
function apart(img,s,W,H){const sum=sheet('sum',W,H),all=sum.getContext('2d');all.globalCompositeOperation='lighter';
  [1,0,-1].forEach((side,i)=>{const one=sheet('one',W,H),y=one.getContext('2d');y.drawImage(img,0,0);y.globalCompositeOperation='multiply';y.fillStyle='rgb('+[0,1,2].map(n=>n===i?255:0)+')';y.fillRect(0,0,W,H);y.globalCompositeOperation='destination-in';y.drawImage(img,0,0);
    all.drawImage(one,side*s,0);if(side)all.drawImage(one,side>0?0:W-1,0,1,H,side>0?0:W-s,0,s,H)});return sum}
// The picture with its outermost pixels going on past the edges, so a blur does not darken them.
function wider(img,W,H,m){const P=sheet('wide',W+2*m,H+2*m),y=P.getContext('2d');y.imageSmoothingEnabled=false;
  for(const[sx,sw,dx,dw]of[[0,1,0,m],[W-1,1,m+W,m],[0,W,m,W]])for(const[sy,sh,dy,dh]of[[0,1,0,m],[H-1,1,m+H,m],[0,H,m,H]])y.drawImage(img,sx,sy,sw,sh,dx,dy,dw,dh);return P}
// The margin goes in steps of 16, so a blur that changes needs only a few canvases.
function soft(img,r,W,H){const m=Math.ceil(r*3/16)*16,from=wider(img,W,H,m),out=sheet('soft',W,H),y=out.getContext('2d');y.filter='blur('+r.toFixed(3)+'px)';y.drawImage(from,-m,-m);y.filter='none';return out}
// Drawn out along the way it moves, reach pixels to each side: three times the average of four copies.
function smear(img,reach,d,W,H){const m=reach+2,w=W+2*m,h=H+2*m;let from=wider(img,W,H,m);for(let k=1;k<=3;k++){const to=sheet('smear'+k,w,h),y=to.getContext('2d');y.globalCompositeOperation='lighter';y.globalAlpha=.25;for(let i=0;i<4;i++){const o=(i-1.5)/4**k*(2*reach+1);y.drawImage(from,o*Math.abs(d[0]),o*Math.abs(d[1]))}from=to}
  const out=sheet('soft',W,H);out.getContext('2d').drawImage(from,-m,-m);return out}
// When each point of the new picture shows, on a small grid; it never changes, so it is worked out once.
const maps=new Map();
function posMap(name,d,w,h){const key=[name,d,w,h].join(),known=maps.get(key);if(known)return known;const f=formula(LOOKS[name].pos),out=new Float32Array(w*h),v={a:d==='up'||d==='down'?h/w:w/h};
  for(let j=0;j<h;j++)for(let i=0;i<w;i++){const px=(i+.5)/w,py=(j+.5)/h;v.x=d==='left'?1-px:d==='down'?py:d==='up'?1-py:px;v.y=d==='down'||d==='up'?px:py;out[j*w+i]=f(v)}
  if(maps.size>60)maps.clear();maps.set(key,out);return out}
// The reveal as a small picture whose alpha is what shows; ahead: the white rim in front of it.
function revealMask(name,d,soft,e,W,H,ahead=0,picture=null){const q=LOOKS[name],w=Math.min(W,320),h=Math.max(2,Math.round(w*H/W)),small=canvas(w,h),x=small.getContext('2d'),bright=/\bl\b/.test(q.pos),s=Math.max(soft||q.soft||0,.004),edge=q.edge||0,E=e*(1+s+edge);
  let data;if(bright){x.drawImage(picture,0,0,w,h);data=x.getImageData(0,0,w,h)}else data=x.createImageData(w,h);
  const px=data.data,map=bright?null:posMap(name,d,w,h),f=bright&&formula(q.pos);
  for(let i=0;i<w*h;i++){const at=bright?f({l:(px[i*4]*.299+px[i*4+1]*.587+px[i*4+2]*.114)/255}):map[i];px[i*4]=px[i*4+1]=px[i*4+2]=255;px[i*4+3]=255*lim((E-at-edge+ahead)/s,0,1)}
  x.putImageData(data,0,0);return small}
// Where zoompan puts the picture: it cuts whole pixels out of a frame (padded to 1/0.6 when it starts small) and scales them up.
function zoomed(name,e,W,H){const small=name!=='zoomOut',z=small?(.6+.4*e)/.6:1.5-.5*e,axis=L=>{const P=small?Math.round(L/.6):L,cut=Math.trunc(P/z),from=Math.trunc((P-P/z)/2),k=L/cut;return[(Math.trunc((P-L)/2)-from)*k,L*k]},[x,w]=axis(W),[y,h]=axis(H);return[x,y,w,h]}
function pose(name,side,v){const q=LOOKS[name][side]||{},g=(key,none)=>q[key]?formula(q[key])(v):none;return{zoom:g('zoom',1),wide:g('wide',1),tall:g('tall',1),turn:g('turn',0),x:g('x',0),y:g('y',0),blur:g('blur',0),shift:g('shift',0)}}

const rate=media=>{for(const m of media||[])if(m.kind==='video'&&m.fps){const[a,b]=String(m.fps).split('/').map(Number),v=b?a/b:a;if(v>0&&Number.isFinite(v))return v}return 30};
window.IMKTransitions={cuts,widen,gain,curve,rate,aligned,ROWS,LOOKS,posMap,lookWay,lookEase,pose};
if(typeof TRANS!=='undefined')for(const [name,label,glyph] of ROWS)if(!TRANS.some(q=>q[0]===name))TRANS.push([name,label,glyph]);
const F=c=>c.state;
EXT.sound({match:c=>!!(c._xin||c._xout),level:(c,p,v)=>v*gain(c,p)});
EXT.mixin(Base=>class extends Base{
  // The preview plays the widened clips; the timeline and the saved project keep the real ones.
  trClips(){const{clips,media}=this.state,q=this.trCache;if(q&&q.clips===clips&&q.media===media)return q.out;const out=widen(clips||[],id=>this.md(id),rate(media));this.trCache={clips,media,out};return out}
  trWith(run){const keep=this.state,clips=this.trClips();if(clips===keep.clips)return run();this.state={...keep,clips};try{return run()}finally{this.state=keep}}
  draw(t){return this.trWith(()=>super.draw(t))}
  sync(t,playing){return this.trWith(()=>super.sync(t,playing))}
  setClip(id,patch){if(FIELDS.some(k=>k in patch)){patch={...patch};for(const k of FIELDS)if(k in patch&&!patch[k])patch[k]=undefined}return super.setClip(id,patch)}
  composite(x,c,p,a,W,H,tr,k,to,ko){
    if(LOOKS[tr]){this.trEnter(x,c,p,a,W,H,tr,k,to,ko);return}
    if(!tr){if(c._exit&&LOOKS[c._exit.name]&&p>=c._exit.at){this.trLeave(x,c,p,a,W,H,c._exit.name,lim((p-c._exit.at)/c._exit.d,0,1),c._exit);return}
      if(k<1){const next=this.state.clips.find(q=>q!==c&&q.track===c.track&&Math.abs(end(c)-q.start)<TOUCH);if(next&&LOOKS[next.trans]?.out){this.trLeave(x,c,p,a,W,H,next.trans,k,next);return}}}
    // Whatever moves, turns or blurs is drawn here, on the whole pixels the export uses; the editor draws the rest.
    let look=null;
    if(c._exit&&p>=c._exit.at&&!tr)look={leave:true,name:c._exit.name,dir:c._exit.transDir,mode:c._exit.transEase,d:c._exit.d,k:lim((p-c._exit.at)/c._exit.d,0,1)};
    else if((tr==='pushPrev'||tr==='whipPrev'||tr==='pixelPrev')){const next=this.state.clips.find(q=>q!==c&&q.track===c.track&&Math.abs(end(c)-q.start)<TOUCH);
      if(next&&(styled(next)||tr!=='pixelPrev'))look={leave:true,name:tr.replace('Prev','').replace('pixel','pixelate'),dir:next.transDir,mode:next.transEase,d:next.transDur||.5,k}}
    else if(tr&&!DIPS.includes(tr)&&(styled(c)||MOVES.includes(tr)||ZOOMS.includes(tr)||tr==='blurDissolve'))look={name:tr,dir:c.transDir,mode:c.transEase,soft:c.transSoft,d:c.transDur||.5,k};
    if(!look)return super.composite(x,c,p,a,W,H,tr,k,to,ko);
    if(a<=.001)return;
    const L=this.layer,lx=L.getContext('2d');lx.setTransform(1,0,0,1,0,0);lx.globalAlpha=1;lx.globalCompositeOperation='source-over';lx.filter='none';lx.clearRect(0,0,W,H);
    if(!this.renderClip(lx,c,p,W,H))return;EXT.paint('placed',c,lx,c,{W,H,p},this);
    const n=look.name,q=onFrame(look.k,look.d,rate(this.state.media)),e=curve(q,look.mode,n==='whip'?5:3),d=VEC[way(n,look.dir)]||[0,0],min=Math.min(W,H)/24,block=Math.max(4,Math.round(min));
    if(n==='pixelate'&&q<1)this.pixelateLayer(L,W,H,q<.6?block:Math.max(2,Math.floor(block/3)));
    if(!look.leave&&SOFT.includes(n))reveal(lx,n,look.dir,look.soft,e,W,H);
    x.save();x.globalCompositeOperation=c.blend||'source-over';let al=a;if(to==='cross'||to==='pixelate')al*=1-ko;
    let from=L,at=[0,0,W,H];
    if(look.leave){if(n!=='pixelate')x.translate(up(d[0]*e*W),up(d[1]*e*H))}
    else{if(FADES.includes(n))al*=look.mode?e:q;if(MOVES.includes(n))x.translate(up(-d[0]*(1-e)*W),up(-d[1]*(1-e)*H));
      const long=Math.max(W,H);if(n==='whip'&&q<.7)from=smear(L,Math.max(1,Math.round(28*long/1920)),d,W,H);
      if(n==='blurDissolve'&&q<1)from=soft(L,(1-q)*10*Math.max(long,640)/1280,W,H);// on a thumbnail it still has to be seen
      if(ZOOMS.includes(n)){at=zoomed(n,e,W,H);if(n==='spin'){x.translate(W/2,H/2);x.rotate(-(1-e)*Math.PI/2);x.translate(-W/2,-H/2)}}}
    x.globalAlpha=lim(al,0,1);x.drawImage(from,...at);x.restore()}
  // ---- the families ----
  trLayer(c,p,W,H){const L=this.layer,lx=L.getContext('2d');lx.setTransform(1,0,0,1,0,0);lx.globalAlpha=1;lx.globalCompositeOperation='source-over';lx.filter='none';lx.clearRect(0,0,W,H);
    if(!this.renderClip(lx,c,p,W,H))return null;EXT.paint('placed',c,lx,c,{W,H,p},this);return lx}
  trDraw(x,q,alpha,blend,W,H){let from=this.layer;const s=Math.min(255,Math.floor(q.shift*W+.5));if(s>0)from=apart(from,s,W,H);if(q.blur*W>=1)from=soft(from,q.blur*W*.6,W,H);
    // Even sizes and whole positions, as in library.py.
    const w=Math.max(2,up(W*q.zoom*q.wide/2)*2),h=Math.max(2,up(H*q.zoom*q.tall/2)*2);
    // A canvas that shrinks a lot skips pixels, halves never do.
    let fw=W,fh=H;while(fw>=w*2||fh>=h*2){const nw=fw>=w*2?Math.ceil(fw/2):fw,nh=fh>=h*2?Math.ceil(fh/2):fh,to=sheet(from.half?'half2':'half1',W,H);to.half=!from.half;to.getContext('2d').drawImage(from,0,0,fw,fh,0,0,nw,nh);from=to;fw=nw;fh=nh}
    x.save();x.globalCompositeOperation=blend||'source-over';x.globalAlpha=lim(alpha,0,1);
    x.translate(up((W-w)/2+q.x*W)+w/2,up((H-h)/2+q.y*H)+h/2);x.scale(w/W,h/H);x.rotate(q.turn*Math.PI/180);x.drawImage(from,0,0,fw,fh,-W/2,-H/2,W,H);x.restore()}
  trVals(name,k,o){k=onFrame(k,o.d||o.transDur||.5,rate(this.state.media));const[dx,dy]=VEC[lookWay(name,o.transDir)];return{k,e:lookEase(name,k,o.transEase),dx,dy}}
  trLeave(x,c,p,a,W,H,name,k,o){if(a<=.001||!this.trLayer(c,p,W,H))return;this.trDraw(x,pose(name,'out',this.trVals(name,k,o)),a,c.blend,W,H)}
  trEnter(x,c,p,a,W,H,name,k,to,ko){const q=LOOKS[name],v=this.trVals(name,k,c);let lx=null;
    if(a>.001&&(q.fade!=='cut'||k>=.5)&&(lx=this.trLayer(c,p,W,H))){let al=a;if(q.fade==='cross')al*=v.e;if(to==='cross'||to==='pixelate')al*=1-ko;
      if(q.pos){const d=lookWay(name,c.transDir);if(q.edge)x.drawImage(revealMask(name,d,c.transSoft,v.e,W,H,q.edge),0,0,W,H);
        let mask=null;try{mask=revealMask(name,d,c.transSoft,v.e,W,H,0,this.layer)}catch(_){al*=v.e}
        if(mask){lx.save();lx.setTransform(1,0,0,1,0,0);lx.filter='none';lx.globalAlpha=1;lx.globalCompositeOperation='destination-in';lx.drawImage(mask,0,0,W,H);lx.restore()}}
      this.trDraw(x,pose(name,'in',v),al,c.blend,W,H)}
    if(q.veil){x.save();x.globalAlpha=lim(formula(q.veil)(v),0,1);x.fillStyle=c.transColor||q.color;x.fillRect(0,0,W,H);x.restore()}
    if(to==='dipBlack'||to==='dipWhite'){x.save();x.globalAlpha=lim(ko,0,1);x.fillStyle=to==='dipBlack'?'var(--bg)':'var(--fg-inverse)';x.fillRect(0,0,W,H);x.restore()}}

  // ---- choosing one ----
  // A first transition on a cut sits on it with both clips playing, when they have the footage for it.
  trPut(clip,name){const patch={trans:name,transDur:clip.transDur||.5};
    if(name!=='none'&&(clip.trans||'none')==='none'&&!clip.transAlign){const s=this.state,row=cuts(s.clips.map(q=>q===clip?{...q,...patch,transAlign:'center'}:q),id=>this.md(id),rate(s.media)).find(r=>r.clip.id===clip.id);if(row&&row.longest.center>=row.want)patch.transAlign='center'}
    this.setClip(clip.id,patch)}
  applyTrans(name){const c=this.selClip();if(this.state.trEdge==='out'||!c||this.kindOf(c)==='audio')return super.applyTrans(name);this.trPut(c,name)}
  // A tile dropped on a track goes onto the nearest cut, or into the clip under it.
  laneDrop(id){const other=super.laneDrop(id);return e=>{const d=e.dataTransfer.getData('text/plain');if(!d||d.indexOf('trans:')!==0)return other(e);e.preventDefault();
    const t=(e.clientX-e.currentTarget.getBoundingClientRect().left)/this.state.pps,on=this.state.clips.filter(c=>c.track===id&&this.kindOf(c)!=='audio');
    const near=on.slice().sort((a,b)=>Math.abs(a.start-t)-Math.abs(b.start-t))[0],clip=near&&Math.abs(near.start-t)*this.state.pps<=24?near:on.find(c=>t>=c.start&&t<end(c));
    if(!clip){this.toast('Drop it where two clips meet');return}this.trPut(clip,d.slice(6));this.setState({sel:[clip.id],trEdge:'in',rTab:'transition'})}}
  // How long it runs, drawn on the clips, with a handle to pull.
  laneVals(s,o){const out=super.laneVals(s,o),rows=new Map(cuts(s.clips,id=>this.md(id),rate(s.media)).map(r=>[r.clip.id,r])),bars=new Map(),pps=o.pps;
    for(const c of s.clips){if((c.trans||'none')==='none')continue;const r=rows.get(c.id),put=(id,side,sec,times,sign)=>{const w=sec*pps;bars.set(id,{...bars.get(id),[side]:{w:w+'px',at:Math.max(w-4,side==='trIn'?31:10)+'px',grip:!!times,title:'Drag for the length: '+(r?r.frames/r.fps:c.transDur||.5).toFixed(2)+' s',onDown:this.trLength(c,r,times,sign)}})};
      if(!r)put(c.id,'trIn',Math.min(c.transDur||.5,len(c)),1,1);else{if(r.after)put(c.id,'trIn',r.after/r.fps,r.align==='center'?2:1,1);if(r.before)put(r.previous.id,'trOut',r.before/r.fps,r.align==='end'?1:r.align==='center'?2:0,-1)}}
    if(bars.size)for(const row of out.laneRows)row.clips=row.clips.map(q=>bars.has(q.cid)?{...q,...bars.get(q.cid)}:q);return out}
  trLength(c,r,times,sign){return e=>{e.stopPropagation();e.preventDefault();const x0=e.clientX,from=r?r.frames/r.fps:c.transDur||.5,most=r?Math.max(1/r.fps,r.longest[r.align]/r.fps):Math.min(60,len(c)),pps=this.state.pps;let moved=false;
    const move=ev=>{const want=lim(from+(ev.clientX-x0)*sign*times/pps,r?1/r.fps:.05,most),v=r?Math.round(want*r.fps)/r.fps:Math.round(want*100)/100;if(!moved&&Math.abs(ev.clientX-x0)<2)return;if(!moved){moved=true;this.commitHistory()}
      this.guarded(st=>({clips:st.clips.map(q=>q.id===c.id?{...q,transDur:v}:q)}))};
    const up=()=>{window.removeEventListener('mousemove',move);window.removeEventListener('mouseup',up);if(!moved)this.setState({sel:[c.id],rOpen:true,rTab:'transition',trEdge:'in'})};window.addEventListener('mousemove',move);window.addEventListener('mouseup',up)}}

  // ---- live thumbnails: the two clips of the cut, through the same drawing as the preview ----
  trPictures(clip,W,H){const prev=clip&&this.state.clips.find(q=>q.track===clip.track&&q!==clip&&Math.abs(end(q)-clip.start)<TOUCH);
    const ready=q=>{const m=q&&this.md(q.mediaId);return!m?'':m.kind==='image'?!!this.imgOf(m)?.naturalWidth:(this.pool[q.id]?.readyState||0)>=2},key=[prev?.id,ready(prev),clip?.id,ready(clip)].join();
    if(this.trPics?.key===key)return this.trPics;const pics=[[prev,'A','var(--blue)','var(--purple)'],[clip,'B','var(--amber)','var(--green)']].map(([q,letter,c1,c2],i)=>{const cv=canvas(W,H),x=cv.getContext('2d');let ok=false;
      if(q&&ready(q))try{ok=this.renderClip(x,q,i?0:Math.max(0,len(q)-.05),W,H);if(ok)x.getImageData(0,0,1,1)}catch(_){ok=false}
      if(ok)return cv;const own=canvas(W,H),y=own.getContext('2d'),g=y.createLinearGradient(0,0,W,H);g.addColorStop(0,c1);g.addColorStop(1,c2);y.fillStyle=g;y.fillRect(0,0,W,H);y.fillStyle='var(--fg-inverse)';y.font='700 '+Math.round(H*.6)+'px Geist, sans-serif';y.textAlign='center';y.textBaseline='middle';y.fillText(letter,W/2,H/2);return own});
    return this.trPics={key,pics,made:new Map()}}
  trThumb(name,clip,k){const W=112,H=63,store=this.trPictures(clip,W,H),same=clip&&clip.trans===name?clip:{},key=[name,k.toFixed(2),...FIELDS.map(f=>same[f]||'')].join();let url=store.made.get(key);if(url)return url;
    const pen=Object.create(this),out=canvas(W,H),x=out.getContext('2d'),plain={track:'t',in:0,out:1,speed:1,opacity:1},A={...plain,id:'A',start:0},B={...plain,id:'B',start:1,trans:name};for(const f of FIELDS)if(f!=='transAlign')B[f]=same[f];
    Object.assign(pen,{layer:canvas(W,H),layer2:canvas(W,H),pxCv:null,state:{...this.state,clips:[A,B]},renderClip:(y,q)=>{y.drawImage(store.pics[q===A?0:1],0,0);return true}});
    pen.composite(x,A,.999,1,W,H,{push:'pushPrev',whip:'whipPrev',pixelate:'pixelPrev'}[name]||null,DIPS.includes(name)?1:k,null,0);pen.composite(x,B,k/2,1,W,H,name,k,null,0);
    url='url('+out.toDataURL()+')';if(store.made.size>400)store.made.clear();store.made.set(key,url);return url}
});
const tiles=(c,s,clip,k)=>{const fam=s.trFam||'basic',hover=s.trHover||{},now=clip?.trans||'none';
  const names=TRANS.filter(([id])=>(LOOKS[id]?.family||'basic')===fam);
  return[k.Bk('seg',{label:'',opts:k.seg(FAMILIES,fam,v=>c.setState({trFam:v,trHover:null}))}),k.Bk('tiles',{min:'72px',items:names.map(([id,label])=>k.TI({label,hasGlyph:id==='none',glyph:'⌀',hasImg:id!=='none',img:id==='none'?'none':EXT.guard('thumbnail '+id,()=>c.trThumb(id,clip,hover.id===id?hover.k:.5),'none'),
    ring:clip&&now===id?RING:'none',onClick:()=>c.applyTrans(id),onDragStart:e=>{e.dataTransfer.setData('text/plain','trans:'+id);e.dataTransfer.effectAllowed='copy'},
    onMove:e=>{const r=e.currentTarget.getBoundingClientRect(),at=lim(Math.round((e.clientX-r.left)/Math.max(1,r.width)*20)/20,0,.99);if(hover.id!==id||hover.k!==at)c.setState({trHover:{id,k:at}})},onLeave:()=>{if(c.state.trHover?.id===id)c.setState({trHover:null})}}))})]};
EXT.leftTab({key:'transitions',glyph:'⇄',label:'Transitions',title:'Transitions',count:()=>typeof TRANS==='undefined'?'':String(TRANS.length-1),blocks(c,s,k){const clip=c.selClip(),can=clip&&c.kindOf(clip)!=='audio';
  return[k.Bk('note',{text:can?'Plays at the start of the selected clip. Move over one to see it.':'Drag one onto a cut, or click ⇄ where two clips meet.'}),...tiles(c,s,can?clip:null,k)]}});
EXT.block('trcolor','<input type="color" aria-label="{{ bk.label }}" value="{{ bk.value }}" sc-camel-on-change="{{ bk.onChange }}" style="width:100%;height:28px;padding:2px;border:1px solid var(--border);border-radius:3px;background:var(--input-bg);cursor:pointer">');
EXT.part('clip',String.raw`<sc-if value="{{ c.trIn }}"><div style="position:absolute;left:0;top:0;bottom:0;width:{{ c.trIn.w }};background:color-mix(in srgb, var(--accent) 32%, transparent);pointer-events:none"></div><sc-if value="{{ c.trIn.grip }}"><div data-tr-grip="in" sc-camel-on-mouse-down="{{ c.trIn.onDown }}" title="{{ c.trIn.title }}" style="position:absolute;left:{{ c.trIn.at }};top:0;bottom:0;width:8px;cursor:col-resize;display:grid;place-items:center"><div style="width:2px;height:50%;border-radius:1px;background:var(--fg);box-shadow:0 0 2px var(--bg)"></div></div></sc-if></sc-if><sc-if value="{{ c.trOut }}"><div style="position:absolute;right:0;top:0;bottom:0;width:{{ c.trOut.w }};background:color-mix(in srgb, var(--accent) 32%, transparent);pointer-events:none"></div><sc-if value="{{ c.trOut.grip }}"><div data-tr-grip="out" sc-camel-on-mouse-down="{{ c.trOut.onDown }}" title="{{ c.trOut.title }}" style="position:absolute;right:{{ c.trOut.at }};top:0;bottom:0;width:8px;cursor:col-resize;display:grid;place-items:center"><div style="width:2px;height:50%;border-radius:1px;background:var(--fg);box-shadow:0 0 2px var(--bg)"></div></div></sc-if></sc-if>
`);

// The Transition tab: the tiles as before, then where it sits, how it moves and how the sound changes.
function fitNote(c,clip){const s=F(c),md=id=>c.md(id),probe=aligned(clip)?s.clips:s.clips.map(q=>q===clip?{...q,transAlign:'center'}:q),row=cuts(probe,md,rate(s.media)).find(r=>r.clip.id===clip.id);
  if(!row)return'No clip touches this one, so there is no cut to blend over.';
  const sec=n=>(n/row.fps).toFixed(2)+' s',most=row.longest;
  if(!aligned(clip))return'The clip before holds its last frame. With real footage it can be up to '+sec(Math.max(...Object.values(most)))+' long here.';
  if(!row.frames)return'No unused footage here, so this is a hard cut. Trim a clip, or hold the last frame.';
  return(row.frames<row.want?'Shortened to '+sec(row.frames)+', all the unused footage there is. ':'')+row.before+' frames before the cut, '+row.after+' after. Longest here: '+sec(most.start)+' at the start, '+sec(most.center)+' centred, '+sec(most.end)+' at the end.'}
EXT.rightTab({key:'transition',glyph:'⇄',label:'Transition',title:'Transition',kinds:['video','image','text'],blocks(c,s,clip,k){
  const out=s.trEdge==='out',name=clip.trans||'none',put=p=>c.setClip(clip.id,p),edge=k.SG('Edge',[['in','In · how it starts'],['out','Out · how it ends']],out?'out':'in',v=>c.setState({trEdge:v}));
  if(out)return[edge,k.Bk('tiles',{min:'68px',items:k.outTiles}),k.S('Outro length','transOutDur',.1,3,.05,1,'s',.5),k.Bk('note',{text:'How this clip leaves over its last seconds. Use it on the last shot for the ending, or before a gap.'})];
  const rows=[edge,...tiles(c,s,clip,k),k.S('Blend length','transDur',.1,2,.05,1,'s',.5)];
  if(name==='none')return[...rows,k.Bk('note',{text:'Blends from the clip before. On the first clip it is the intro, from black.'})];
  rows.push(k.SG('Place on the cut',[['','Hold last frame'],['start','Start'],['center','Centre'],['end','End']],clip.transAlign||'',v=>put({transAlign:v})),k.Bk('note',{text:fitNote(c,clip)}));
  const own=LOOKS[name],WAY={left:'Left',right:'Right',up:'Up',down:'Down'},ways=own?(own.ways?[['','Default'],...own.ways.filter(w=>w!==own.way).map(w=>[w,own.ways.length===2&&w==='down'?'Up and down':WAY[w]])]:null):name==='diagonal'?[['','Default'],['left','Left'],['up','Up']]:name==='clock'?[['','Clockwise'],['left','Counter']]:name==='split'?[['','Sideways'],['up','Up and down']]:MOVES.includes(name)||LINEAR.includes(name)?[['','Default'],['left','Left'],['right','Right'],['up','Up'],['down','Down']]:null;
  if(ways)rows.push(k.SG('Direction',ways,clip.transDir||'',v=>put({transDir:v})));
  if(own?own.fade==='cross'||own.pos||/\be\b/.test(JSON.stringify([own.in,own.out])):!DIPS.includes(name))rows.push(k.SG('Speed curve',[['','Default'],['linear','Even'],['in','Slow start'],['out','Slow end'],['inOut','Both']],clip.transEase||'',v=>put({transEase:v})));
  if(own?.color)rows.push(k.Bk('trcolor',{label:'Colour',value:clip.transColor||own.color,onChange:e=>put({transColor:e.target.value})}));
  if(own?own.pos:SOFT.includes(name))rows.push(k.S('Soft edge','transSoft',0,100,1,100,'%',0));
  if(aligned(clip))rows.push(k.SG('Sound',[['','Crossfade'],['linear','Even fade'],['cut','Change at the cut']],clip.transAudio||'',v=>put({transAudio:v})));
  return rows}});
if(typeof LIMITS!=='undefined')LIMITS.transSoft=[0,1];
})();
