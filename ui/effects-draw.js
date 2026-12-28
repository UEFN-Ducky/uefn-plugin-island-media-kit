/* The effects a clip can stack, their settings, and how each is drawn in the preview. Plugs in through ui/ext.js.

   A clip's stack is clip.fx = [{id, on, mix, params, seed, start, end, anim}], drawn from the first to the last.
   Only what differs from the default is stored: on true, mix 1 (0..1), seed 1, start 0 and end (the clip's end)
   in seconds into the clip, params by key in the unit shown. anim = [{t, <param or mix>: value, ease}], t in
   seconds into the clip, the same curves as clip.anim. An effect's own clock (attack, decay, repeats) starts at
   its start. Sizes are parts of the frame, so every resolution looks alike, and random ones come from the seed
   and the time alone: jumping to a moment shows what playing to it shows. */
(()=>{
'use strict';
const lim=(v,a,b)=>Math.max(a,Math.min(b,v)),TAU=Math.PI*2;
// 0..1 from a counter and a seed. Whole numbers below 2^53 only: backend/effects/stack.py and the export's
// own expressions get exactly the same values.
const PRIME=1000003,hash=(n,seed)=>{let x=(n*7919+seed*104729+17)%PRIME;x=(x*x+x*31+7)%PRIME;x=(x*x+x*17+3)%PRIME;return x/PRIME};
// Smooth -1..1 noise along t.
const noise=(t,seed)=>{const i=Math.floor(t),k=t-i,s=k*k*(3-2*k),a=hash(i,seed),b=hash(i+1,seed);return(a+(b-a)*s)*2-1};
const EASE={linear:k=>k,out:k=>1-Math.pow(1-k,3),in:k=>k*k*k,inOut:k=>k<.5?4*k*k*k:1-Math.pow(-2*k+2,3)/2};

// ---- canvases ----
const spare={};
function sheet(name,w,h,read){let c=spare[name];if(!c){c=spare[name]=document.createElement('canvas');c.ctx=c.getContext('2d',read?{willReadFrequently:true}:undefined)}
  if(c.width!==w||c.height!==h){c.width=w;c.height=h}
  const x=c.ctx;x.setTransform(1,0,0,1,0,0);x.globalAlpha=1;x.globalCompositeOperation='source-over';x.filter='none';x.imageSmoothingEnabled=true;x.clearRect(0,0,w,h);return c}
const put=(x,img,filter='none',alpha=1,op='source-over')=>{x.save();x.filter=filter;x.globalAlpha=lim(alpha,0,1);x.globalCompositeOperation=op;x.drawImage(img,0,0);x.restore()};
// Smaller by averaging: a canvas alone skips pixels when it shrinks a lot, halves never do.
function shrink(img,W,H,w,h){let k=Math.max(0,Math.floor(Math.log2(Math.min(W/w,H/h)))),from=img,fw=W,fh=H;for(;k>=0;k--){const tw=w*2**k,th=h*2**k,c=sheet('half'+k,tw,th);c.ctx.drawImage(from,0,0,fw,fh,0,0,tw,th);from=c;fw=tw;fh=th}return from}
// Paint only where the picture is.
const wash=(x,W,H,color,alpha)=>{x.save();x.globalCompositeOperation='source-atop';x.globalAlpha=lim(alpha,0,1);x.fillStyle=color;x.fillRect(0,0,W,H);x.restore()};
// The picture with its outermost pixels going on past the edges.
function wider(img,W,H,m){const P=sheet('pad',W+2*m,H+2*m),q=P.ctx;q.imageSmoothingEnabled=false;
  q.drawImage(img,0,0,W,1,m,0,W,m);q.drawImage(img,0,H-1,W,1,m,m+H,W,m);q.drawImage(img,0,0,1,H,0,m,m,H);q.drawImage(img,W-1,0,1,H,m+W,m,m,H);
  for(const[sx,sy,dx,dy]of[[0,0,0,0],[W-1,0,m+W,0],[0,H-1,0,m+H],[W-1,H-1,m+W,m+H]])q.drawImage(img,sx,sy,1,1,dx,dy,m,m);
  q.drawImage(img,m,m);return P}
// A blur that does not darken the edges of the frame.
function soft(x,img,W,H,r){if(r<.05){x.drawImage(img,0,0);return}const m=Math.ceil(r*3),P=wider(img,W,H,m);x.save();x.filter='blur('+r.toFixed(2)+'px)';x.drawImage(P,-m,-m);x.restore()}
// Moved, turned and zoomed around a point (fractions of the frame).
function camera(x,img,W,H,{z=1,dx=0,dy=0,rot=0,px=.5,py=.5,mirror=false}){x.save();x.translate(px*W+dx,py*H+dy);x.rotate(rot);x.scale(z,z);x.translate(-px*W,-py*H);
  if(mirror)for(let i=-1;i<2;i++)for(let j=-1;j<2;j++){if(!i&&!j)continue;x.save();x.translate(i?(i<0?0:2*W):0,j?(j<0?0:2*H):0);x.scale(i?-1:1,j?-1:1);x.drawImage(img,0,0);x.restore()}
  x.drawImage(img,0,0);x.restore()}
// The three colours of the picture apart: red one way, blue the other, green stays.
function split(x,img,W,H,dx,dy){dx=Math.round(dx);dy=Math.round(dy);if(!dx&&!dy){x.drawImage(img,0,0);return}const m=Math.max(Math.abs(dx),Math.abs(dy)),parts=[['rgb(255 0 0)',1],['rgb(0 255 0)',0],['rgb(0 0 255)',-1]];x.save();x.globalCompositeOperation='lighter';
  for(const[color,way]of parts){const c=sheet('channel',W,H),q=c.ctx;q.drawImage(img,0,0);q.globalCompositeOperation='multiply';q.fillStyle=color;q.fillRect(0,0,W,H);q.globalCompositeOperation='destination-in';q.drawImage(img,0,0);x.drawImage(way?wider(c,W,H,m):c,way?dx*way-m:0,way?dy*way-m:0)}
  x.restore()}
function shade(x,W,H,color,amount,size){const c=sheet('shade',W,H),q=c.ctx,g=q.createRadialGradient(W/2,H/2,Math.min(W,H)*size/100,W/2,H/2,Math.max(Math.hypot(W,H)/2,Math.min(W,H)*size/100+1));
  q.fillStyle=color;q.fillRect(0,0,W,H);q.globalCompositeOperation='destination-in';g.addColorStop(0,'rgb(0 0 0 / 0)');g.addColorStop(1,'rgb(0 0 0 / 1)');q.fillStyle=g;q.fillRect(0,0,W,H);put(x,c,'none',amount,'source-atop')}
let dots=null;
function speckles(){if(dots)return dots;dots=document.createElement('canvas');dots.width=dots.height=256;const q=dots.getContext('2d'),d=q.createImageData(256,256);for(let i=0;i<65536;i++){const v=Math.floor(hash(i,77)*256);d.data[i*4]=d.data[i*4+1]=d.data[i*4+2]=v;d.data[i*4+3]=255}q.putImageData(d,0,0);return dots}
const rgbOf=color=>{const q=sheet('probe',1,1,true).ctx;q.fillStyle=color;q.fillRect(0,0,1,1);return q.getImageData(0,0,1,1).data};

// ---- settings ----
// num: [key, label, unit, default, slider from, to, step, {hard: [lowest, highest], of: 'w'|'h'|'s', tip, off}]
// `of` names what a % is of (width, height, short edge); off(values) says why a setting does nothing now;
// still: one value for the whole clip, no keyframes. backend/effects/registry.py is the same list (test_effects.py compares them).
const N=(key,label,unit,def,lo,hi,step,more={})=>({kind:'num',key,label,unit,def,lo,hi,step,hard:[lo,hi],...more});
const C=(key,label,def,options,more={})=>({kind:'choice',key,label,def,options,...more});
const K=(key,label,def,none,more={})=>({kind:'color',key,label,def,none:!!none,...more});
const FAST='More than 3 flashes a second can harm sensitive viewers.';
const FOCUS=[N('px','Focus X','%',50,0,100,1),N('py','Focus Y','%',50,0,100,1)];
const GROUPS=[['camera','Camera'],['light','Light'],['color','Color'],['focus','Focus'],['analog','Analog'],['digital','Digital']];

function crashAt(q,t){const T=Math.max(.01,q.time),up=T*.6,f=EASE[q.ease]||EASE.out;if(t<=0)return 1;
  if(t<up)return 1+(q.peak-100)/100*f(t/up);if(t<T)return(q.peak+(q.settle-q.peak)*EASE.inOut((t-up)/(T-up)))/100;return q.settle/100}
const shakeZoom=(q,W,H)=>{const a=q.rotation*Math.PI/180;return 1+2*q.amount/100*Math.max(q.wx/100,q.wy/100*W/H)+Math.abs(Math.sin(a))*Math.max(W/H,H/W)};

const LIST=[
 {id:'shake',label:'Camera shake',group:'camera',find:'handheld impact jitter quake',seeded:true,at:.32,show:{amount:4,rotation:3},
  params:[N('amount','Amount','%',.6,0,5,.05,{hard:[0,50],of:'w'}),N('rate','Speed','Hz',8,.5,30,.5,{hard:[.05,60]}),N('rotation','Rotation','°',.35,0,10,.05,{hard:[0,180]}),N('attack','Attack','s',.15,0,2,.05,{hard:[0,60]}),N('decay','Decay','s',.25,0,2,.05,{hard:[0,60]}),
   N('wx','Sideways','%',100,0,100,1),N('wy','Up and down','%',100,0,100,1),C('edge','Edges','zoom',[['zoom','Zoom in'],['mirror','Mirror'],['none','Leave open']])],
  note:q=>q.edge==='zoom'&&q.amount>0?'Zooms in '+((shakeZoom(q,16,9)-1)*100).toFixed(1)+'% to hide the edges. A HUD at the edge can be cut off.':'',
  draw(x,A,q,o){const env=Math.min(q.attack>0?lim(o.t/q.attack,0,1):1,q.decay>0?lim((o.len-o.t)/q.decay,0,1):1),n=k=>noise(o.t*q.rate,o.seed*4+k)*env;
   camera(x,A,o.W,o.H,{z:q.edge==='zoom'?shakeZoom(q,o.W,o.H):1,mirror:q.edge==='mirror',dx:n(0)*q.amount/100*q.wx/100*o.W,dy:n(1)*q.amount/100*q.wy/100*o.W,rot:n(2)*q.rotation*Math.PI/180})}},
 {id:'crash',label:'Crash zoom',group:'camera',find:'punch in impact snap',at:.2,
  params:[N('peak','Zoom to','%',125,100,200,1,{hard:[100,1000]}),N('settle','Settle at','%',103,100,200,1,{hard:[100,1000]}),N('time','Time','s',.35,.05,2,.05,{hard:[.02,60]}),...FOCUS,N('blur','Motion blur','%',50,0,100,1),C('ease','Movement','out',[['out','Fast start'],['inOut','Smooth'],['in','Slow start'],['linear','Even']])],
  draw(x,A,q,o){const back=q.blur/100/30,moving=back>0&&Math.abs(crashAt(q,o.t)-crashAt(q,o.t-back))>.002,n=moving?10:1;x.save();
   for(let i=0;i<n;i++){x.globalAlpha=1/(i+1);camera(x,A,o.W,o.H,{z:crashAt(q,o.t-back*i/n),px:q.px/100,py:q.py/100})}x.restore()}},
 {id:'slow',label:'Slow zoom',group:'camera',find:'push in pull out ken burns',at:3,
  params:[N('speed','Speed','%/s',3.5,-15,15,.5,{hard:[-100,100],tip:'Below 0 zooms out'}),...FOCUS],
  draw(x,A,q,o){const s=q.speed/100;camera(x,A,o.W,o.H,{z:1+Math.abs(s)*(s<0?o.len-o.t:o.t),px:q.px/100,py:q.py/100})}},
 {id:'pan',label:'Pan',group:'camera',find:'move left right up down slide',at:.4,
  params:[C('way','Direction','left',[['left','Left'],['right','Right'],['up','Up'],['down','Down']]),N('travel','Distance','%',8,0,50,.5,{hard:[0,200]}),N('zoom','Zoom','%',110,100,200,1,{hard:[100,1000]})],
  note:q=>q.travel>q.zoom-100?'Zoom to '+(100+q.travel)+'% or more to keep the edges out of view.':'',
  draw(x,A,q,o){const[ax,ay]={left:[-1,0],right:[1,0],up:[0,-1],down:[0,1]}[q.way]||[-1,0],k=q.travel/200*(1-2*lim(o.t/Math.max(.001,o.len),0,1));camera(x,A,o.W,o.H,{z:q.zoom/100,dx:-ax*k*o.W,dy:-ay*k*o.H})}},
 {id:'punch',label:'Beat punch',group:'camera',find:'beat zoom bump bounce',at:.02,
  params:[N('amount','Zoom','%',8,0,50,1,{hard:[0,500]}),N('every','Every','s',.5,.1,4,.05,{hard:[.05,600]}),N('fall','Falls in','s',.15,.02,1,.01,{hard:[.01,60]}),...FOCUS],
  draw(x,A,q,o){camera(x,A,o.W,o.H,{z:1+q.amount/100*Math.max(0,1-(o.t%q.every)/q.fall),px:q.px/100,py:q.py/100})}},

 {id:'glow',label:'Glow',group:'light',find:'bloom shine soft',at:.5,show:{threshold:.35,intensity:1},
  params:[N('threshold','From brightness','',.75,0,1,.01),N('knee','Softness','',.1,0,.5,.01,{hard:[0,1]}),N('radius','Radius','%',1.5,0,10,.1,{hard:[0,40],of:'s'}),N('intensity','Strength','',.5,0,2,.05,{hard:[0,8]}),K('tint','Tint',null,true),N('protect','Keep highlights','%',100,0,100,1,{tip:'Lower lets bright parts burn out to white'})],
  draw(x,A,q,o){x.drawImage(A,0,0);if(q.intensity<=0)return;const w=Math.max(1,Math.round(o.W/4)),h=Math.max(1,Math.round(o.H/4)),B=sheet('bright',w,h,true),b=B.ctx;b.drawImage(shrink(A,o.W,o.H,w,h),0,0);
   // Brightness becomes coverage, so a glow around text stays clean on dark and on light.
   const d=b.getImageData(0,0,w,h),p=d.data,tint=q.tint?rgbOf(q.tint):null,lo=q.threshold-q.knee,wide=Math.max(.001,2*q.knee);
   for(let i=0;i<p.length;i+=4){if(!p[i+3])continue;const L=(.2126*p[i]+.7152*p[i+1]+.0722*p[i+2])/255,k=L<=lo?0:L>=lo+wide?1:(L-lo)/wide;if(tint){p[i]=tint[0]*L;p[i+1]=tint[1]*L;p[i+2]=tint[2]*L}p[i+3]*=k}
   b.putImageData(d,0,0);const G=sheet('glow',w,h);soft(G.ctx,B,w,h,q.radius/100*o.S/4);
   x.save();for(const[op,part]of[['screen',q.protect/100],['lighter',1-q.protect/100]])for(let left=q.intensity*part;left>.001;left-=1){x.globalCompositeOperation=op;x.globalAlpha=Math.min(1,left);x.drawImage(G,0,0,o.W,o.H)}x.restore()}},
 {id:'flash',label:'Flash',group:'light',find:'hit white blink exposure',at:.03,
  params:[K('color','Color','var(--fg-inverse)'),N('strength','Strength','%',85,0,100,1),N('decay','Decay','s',.12,.02,2,.01,{hard:[.01,60]}),N('repeat','Repeat every','s',0,0,5,.1,{hard:[0,600],tip:'0 flashes once'}),N('cap','Never above','%',85,0,100,1),C('calm','Reduced flashing','off',[['off','Off'],['on','On']],{tip:'One soft pulse, at most 30%'})],
  note:q=>q.calm!=='on'&&q.repeat>0&&q.repeat<1/3?FAST:'',
  draw(x,A,q,o){x.drawImage(A,0,0);const calm=q.calm==='on',decay=calm?Math.max(.4,q.decay):q.decay,t=q.repeat>0&&!calm?o.t%q.repeat:o.t,f=1-t/decay;if(f>0)wash(x,o.W,o.H,q.color,Math.min(q.strength,q.cap,calm?30:100)/100*f*f)}},
 {id:'strobe',label:'Strobe',group:'light',find:'blink flicker club',at:.01,
  params:[N('rate','Per second','',8,.5,20,.5,{hard:[.05,60]}),N('strength','Strength','%',80,0,200,5,{hard:[0,1000]}),N('duty','Bright for','%',50,5,95,5,{hard:[1,99]})],
  note:q=>q.rate>3&&q.strength>10?FAST:'',
  draw(x,A,q,o){put(x,A,(o.t*q.rate)%1<q.duty/100&&q.strength?'brightness('+(1+q.strength/100)+')':'none')}},
 {id:'pulse',label:'Pulse',group:'light',find:'breathe brightness',at:.25,
  params:[N('strength','Strength','%',20,0,100,1,{hard:[0,1000]}),N('rate','Per second','',1,.1,8,.1,{hard:[.01,60]})],
  draw(x,A,q,o){put(x,A,'brightness('+(1+q.strength/100*Math.max(0,Math.sin(o.t*q.rate*TAU)))+')')}},
 {id:'vignette',label:'Vignette',group:'light',find:'dark corners edges',at:.5,
  params:[N('amount','Strength','%',75,0,100,1),N('size','Clear center','%',30,0,80,1,{hard:[0,100],of:'s',still:true}),K('color','Color','var(--bg)')],
  draw(x,A,q,o){x.drawImage(A,0,0);shade(x,o.W,o.H,q.color,q.amount/100,q.size)}},

 {id:'bw',label:'Black & white',group:'color',find:'mono grey gray desaturate',at:.5,params:[N('amount','Strength','%',100,0,100,1),N('contrast','Contrast','%',100,50,200,1,{hard:[0,800]})],
  draw(x,A,q){put(x,A,'grayscale('+q.amount/100+') contrast('+q.contrast/100+')')}},
 {id:'filmic',label:'Filmic',group:'color',find:'film print warm cinema',at:.5,params:[N('warmth','Warmth','%',25,0,100,1),N('contrast','Contrast','%',112,50,200,1,{hard:[0,800]}),N('vignette','Dark corners','%',75,0,100,1)],
  draw(x,A,q,o){put(x,A,'sepia('+q.warmth/100+') contrast('+q.contrast/100+')');if(q.vignette)shade(x,o.W,o.H,'var(--bg)',q.vignette/100,30)}},
 {id:'vapor',label:'Vaporwave',group:'color',find:'retro neon purple',at:.5,params:[N('hue','Hue','°',280,0,360,1,{hard:[-3600,3600]}),N('saturation','Saturation','%',150,0,300,1,{hard:[0,800]}),K('tint','Tint','var(--amber)'),N('strength','Tint strength','%',18,0,100,1)],
  draw(x,A,q,o){put(x,A,'hue-rotate('+q.hue+'deg) saturate('+q.saturation/100+')');wash(x,o.W,o.H,q.tint,q.strength/100)}},
 {id:'shift',label:'Color shift',group:'color',find:'hue rainbow cycle',at:1,params:[N('speed','Speed','°/s',120,-360,360,5,{hard:[-7200,7200]}),N('from','Starts at','°',0,0,360,1,{hard:[-3600,3600]})],
  draw(x,A,q,o){put(x,A,'hue-rotate('+((q.from+q.speed*o.t)%360).toFixed(2)+'deg)')}},
 {id:'comic',label:'Comic',group:'color',find:'cartoon strong punchy',at:.5,params:[N('contrast','Contrast','%',170,100,300,1,{hard:[0,800]}),N('saturation','Saturation','%',180,0,300,1,{hard:[0,800]})],
  draw(x,A,q){put(x,A,'contrast('+q.contrast/100+') saturate('+q.saturation/100+')')}},

 {id:'blur',label:'Blur',group:'focus',find:'gaussian soft defocus',at:.5,params:[N('radius','Radius','%',.8,0,8,.05,{hard:[0,30],of:'s'})],
  draw(x,A,q,o){soft(x,A,o.W,o.H,q.radius/100*o.S)}},
 {id:'blurIn',label:'Focus in',group:'focus',find:'focus pull rack sharpen start',at:.15,params:[N('radius','Starts at','%',1.1,0,8,.05,{hard:[0,30],of:'s'}),N('time','Sharp after','s',.6,.05,4,.05,{hard:[.02,600]})],
  draw(x,A,q,o){soft(x,A,o.W,o.H,q.radius/100*o.S*Math.max(0,1-o.t/q.time))}},
 {id:'pixelate',label:'Pixelate',group:'focus',find:'mosaic blocks censor',at:.5,params:[N('size','Block size','%',6.25,.3,25,.05,{hard:[.1,100],of:'w'})],
  draw(x,A,q,o){const s=Math.max(1,q.size/100*o.W),w=Math.max(1,Math.round(o.W/s)),h=Math.max(1,Math.round(o.H/s)),P=shrink(A,o.W,o.H,w,h);x.save();x.imageSmoothingEnabled=false;x.drawImage(P,0,0,o.W,o.H);x.restore()}},

 {id:'grain',label:'Film grain',group:'analog',find:'noise texture iso',seeded:true,at:.5,show:{strength:25},params:[N('strength','Strength','%',9,0,60,1,{hard:[0,100]}),N('size','Size','%',.15,.1,1,.01,{hard:[.1,5],of:'s',still:true}),N('rate','Changes per second','',24,1,60,1,{hard:[0,120]})],
  draw(x,A,q,o){x.drawImage(A,0,0);const k=Math.floor(o.t*q.rate),z=Math.max(1,q.size/100*o.S),at=n=>-Math.round(Math.floor(hash(k*2+n,o.seed)*256)*z),fill=x.createPattern(speckles(),'repeat');fill.setTransform(new DOMMatrix([z,0,0,z,at(0),at(1)]));wash(x,o.W,o.H,fill,q.strength/100)}},
 {id:'vhs',label:'VHS',group:'analog',find:'tape scanlines retro tracking',at:.6,params:[N('saturation','Saturation','%',130,0,300,1,{hard:[0,800]}),N('contrast','Contrast','%',110,50,200,1,{hard:[0,800]}),N('lines','Line strength','%',20,0,100,1),N('gap','Line spacing','%',.55,.2,4,.05,{hard:[.1,50],of:'h',still:true}),N('band','Band strength','%',12,0,100,1),N('roll','Band speed','/s',.35,-2,2,.05,{hard:[-30,30],off:q=>q.band?'':'The band is at 0%'}),N('tall','Band height','%',4,1,40,1,{hard:[.1,100],of:'h',still:true,off:q=>q.band?'':'The band is at 0%'})],
  draw(x,A,q,o){put(x,A,'saturate('+q.saturation/100+') contrast('+q.contrast/100+')');const g=Math.max(2,q.gap/100*o.H);x.save();x.globalCompositeOperation='source-atop';x.globalAlpha=q.lines/100;x.fillStyle='var(--bg)';if(q.lines)for(let y=0;y<o.H;y+=g)x.fillRect(0,y,o.W,g/2);
   if(q.band){const y=(((o.t*q.roll)%1)+1)%1*o.H,h=q.tall/100*o.H;x.globalAlpha=q.band/100;x.fillStyle='var(--fg-inverse)';x.fillRect(0,y,o.W,h);x.fillRect(0,y-o.H,o.W,h)}x.restore()}},
 {id:'letterbox',label:'Letterbox',group:'analog',find:'cinema bars widescreen black',at:.5,params:[N('size','Bar height','%',12.55,0,40,.05,{hard:[0,50],of:'h'}),K('color','Color','var(--bg)')],
  draw(x,A,q,o){x.drawImage(A,0,0);const b=Math.round(q.size/100*o.H);x.fillStyle=q.color;x.fillRect(0,0,o.W,b);x.fillRect(0,o.H-b,o.W,b)}},

 {id:'glitch',label:'Glitch',group:'digital',find:'error broken signal slices',seeded:true,at:.05,show:{chance:100,shift:6,split:1},
  params:[N('bands','Bands','',6,1,30,1,{hard:[0,100]}),N('shift','Offset','%',1.2,0,20,.1,{hard:[0,100],of:'w'}),N('split','Color split','%',.2,0,3,.05,{hard:[0,50],of:'w'}),N('chance','How often','%',55,0,100,1),N('rate','Changes per second','',10,1,30,1,{hard:[.05,120]}),N('time','Stops after','s',0,0,5,.1,{hard:[0,600],tip:'0 keeps going'})],
  draw(x,A,q,o){const k=Math.floor(o.t*q.rate);if(q.time>0&&o.t>=q.time||hash(k,o.seed)>=q.chance/100){x.drawImage(A,0,0);return}
   const B=sheet('bands',o.W,o.H),b=B.ctx;b.drawImage(A,0,0);for(let i=0;i<Math.round(q.bands);i++){const r=j=>hash(k*1009+i*3+j,o.seed+1),h=Math.max(1,Math.round((.02+.08*r(1))*o.H)),y=Math.floor(r(0)*(o.H-h)),d=Math.round((r(2)*2-1)*q.shift/100*o.W);b.clearRect(0,y,o.W,h);for(const e of[d,d-Math.sign(d||1)*o.W])b.drawImage(A,0,y,o.W,h,e,y,o.W,h)}
   split(x,B,o.W,o.H,q.split/100*o.W,0)}},
 {id:'chroma',label:'RGB split',group:'digital',find:'chromatic aberration color fringe',at:.5,show:{shift:2},params:[N('shift','Offset','%',.55,0,5,.05,{hard:[0,50],of:'w'}),N('angle','Angle','°',0,-180,180,1,{hard:[-3600,3600],off:q=>q.shift?'':'The offset is 0'})],
  draw(x,A,q,o){const a=q.angle*Math.PI/180,d=q.shift/100*o.W;split(x,A,o.W,o.H,Math.cos(a)*d,Math.sin(a)*d)}},
 {id:'mirror',label:'Mirror',group:'digital',find:'reflect symmetry flip half',at:.5,params:[C('side','Keep','left',[['left','Left'],['right','Right'],['top','Top'],['bottom','Bottom']])],
  draw(x,A,q,o){const{W,H}=o,s=q.side,wide=s==='left'||s==='right',keep=()=>x.drawImage(A,...(wide?[s==='left'?0:W/2,0,W/2,H,s==='left'?0:W/2,0,W/2,H]:[0,s==='top'?0:H/2,W,H/2,0,s==='top'?0:H/2,W,H/2]));keep();x.save();x.translate(wide?W:0,wide?0:H);x.scale(wide?-1:1,wide?1:-1);keep();x.restore()}}
];
const BY=Object.fromEntries(LIST.map(d=>[d.id,d]));
// The one effect a clip had before stacks, as an entry with settings close to it.
const OLD={flash:{repeat:1,decay:.25},crash:{peak:130,settle:130,time:.42,blur:0},shake:{amount:3,rate:30,rotation:0,attack:0,decay:0,edge:'none'},glow:{threshold:0,knee:0,radius:1.67,intensity:.6},glitch:{bands:7,shift:5,split:0},
 panLeft:['pan',{way:'left'}],panRight:['pan',{way:'right'}],panUp:['pan',{way:'up'}],panDown:['pan',{way:'down'}]};
function fromOld(name){const o=OLD[name],id=Array.isArray(o)?o[0]:name;if(!BY[id])return null;const params=Array.isArray(o)?o[1]:o;return{id,...(params?{params:{...params}}:{})}}

// ---- evaluating and drawing a stack ----
const keyed=(e,key)=>(e.anim||[]).some(k=>typeof k[key]==='number');
function at(e,key,p,def){return keyed(e,key)&&window.IMKAnim?window.IMKAnim.value(e.anim,key,p):def}
function values(e,p){const d=BY[e.id],q={};if(!d)return q;for(const s of d.params){let v=e.params&&e.params[s.key]!==undefined?e.params[s.key]:s.def;if(s.kind==='num'){if(!s.still)v=at(e,s.key,p,v);v=Number.isFinite(+v)?lim(+v,s.hard[0],s.hard[1]):s.def}else if(s.kind==='choice'&&!s.options.some(o=>o[0]===v))v=s.def;q[s.key]=v}return q}
const mixAt=(e,p)=>lim(at(e,'mix',p,e.mix==null?1:+e.mix),0,1);
function span(e,len){const a=lim(+e.start||0,0,len),b=e.end==null?len:lim(+e.end,a,len);return[a,b]}
function active(e,p,len){if(!e||e.on===false||!BY[e.id])return false;const[a,b]=span(e,len);return p>=a&&p<b}
function run(x,fx,W,H,p,len){for(const e of fx){if(!active(e,p,len))continue;const m=mixAt(e,p);if(m<=0)continue;const[a,b]=span(e,len),A=sheet('before',W,H);A.ctx.drawImage(x.canvas,0,0);
  x.save();try{x.setTransform(1,0,0,1,0,0);x.globalAlpha=1;x.globalCompositeOperation='source-over';x.filter='none';x.clearRect(0,0,W,H);
   BY[e.id].draw(x,A,values(e,p),{W,H,S:Math.min(W,H),p,t:p-a,len:b-a,seed:e.seed==null?1:e.seed|0});
   if(m<1){const B=sheet('after',W,H);B.ctx.drawImage(x.canvas,0,0);x.clearRect(0,0,W,H);x.globalCompositeOperation='lighter';x.globalAlpha=1-m;x.drawImage(A,0,0);x.globalAlpha=m;x.drawImage(B,0,0)}}
  catch(error){x.setTransform(1,0,0,1,0,0);x.globalAlpha=1;x.globalCompositeOperation='copy';x.filter='none';x.drawImage(A,0,0);window.IMKExt?.guard('effect '+e.id,()=>{throw error})}
  finally{x.restore()}}}
window.IMKFx={LIST,BY,GROUPS,hash,noise,values,mixAt,span,active,run,keyed,fromOld,crashAt};
window.IMKExt?.draw({stage:'placed',match:c=>!!(c.fx&&c.fx.length),run(x,c,info){run(x,c.fx,info.W,info.H,info.p,clen(c))}});
})();
