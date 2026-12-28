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
// Grey noise over the picture, another part of the sheet at each step.
const specks=(x,o,k,size,alpha)=>{const z=Math.max(1,size/100*o.S),at=n=>-Math.round(Math.floor(hash(k*2+n,o.seed)*256)*z),real=v=>{const n=Math.ceil(v/z)+257;return Math.max(v,Math.round(n*z))/n},fill=x.createPattern(speckles(),'repeat');fill.setTransform(new DOMMatrix([real(o.W),0,0,real(o.H),at(0),at(1)]));wash(x,o.W,o.H,fill,alpha)};
const rgbOf=color=>{const q=sheet('probe',1,1,true).ctx;q.fillStyle=color;q.fillRect(0,0,1,1);return q.getImageData(0,0,1,1).data};
const vec=color=>[...rgbOf(color)].slice(0,3).map(v=>v/255);
// How often something that changes `rate` times a second has changed; a time right on a change counts as after it.
const tick=(t,rate)=>Math.floor(t*rate+1e-6);
const mod=(v,n)=>((v%n)+n)%n;
const aim=(deg,k=1)=>[Math.cos(deg*Math.PI/180)*k,Math.sin(deg*Math.PI/180)*k];

// ---- per-pixel work, on the graphics card ----
// code holds vec4 pixel(vec2 p): p in pixels from the top left, colors multiplied by alpha. A: the picture, B: a second one.
const HEAD=`#version 300 es
precision highp float;uniform sampler2D A,B;uniform vec2 R;uniform float S;out vec4 color;const float PI=3.14159265358979;
vec4 pic(vec2 p){return texture(A,p/R);}
float lum(vec3 c){return dot(c,vec3(.2126,.7152,.0722));}
vec2 fold(vec2 p){vec2 t=mod(abs(p),2.*R);return min(t,2.*R-t);}
vec4 over(vec4 a,vec3 c){return vec4(clamp(c,0.,1.)*a.a,a.a);}
`;
let GL=null;
function glOf(w,h){if(GL&&GL.g.isContextLost())GL=null;if(!GL){const c=document.createElement('canvas'),g=c.getContext('webgl2',{premultipliedAlpha:true,antialias:false,depth:false});if(!g)throw new Error('This effect needs WebGL in the preview');
    c.width=c.height=1;GL={c,g,made:{},tex:[0,1].map(i=>{const t=g.createTexture();g.activeTexture(g.TEXTURE0+i);g.bindTexture(g.TEXTURE_2D,t);for(const[k,v]of[[g.TEXTURE_MIN_FILTER,g.LINEAR],[g.TEXTURE_MAG_FILTER,g.LINEAR],[g.TEXTURE_WRAP_S,g.CLAMP_TO_EDGE],[g.TEXTURE_WRAP_T,g.CLAMP_TO_EDGE]])g.texParameteri(g.TEXTURE_2D,k,v);return t})};g.pixelStorei(g.UNPACK_PREMULTIPLY_ALPHA_WEBGL,true)}
  if(GL.c.width<w||GL.c.height<h){GL.c.width=Math.max(GL.c.width,w);GL.c.height=Math.max(GL.c.height,h)}return GL}
function program(id,code,u){const m=GL.made[id];if(m)return m;const g=GL.g,p=g.createProgram(),decl=Object.entries(u).map(([k,v])=>'uniform '+(Array.isArray(v)?'vec'+v.length:'float')+' '+k+';').join('');
  for(const[kind,text]of[[g.VERTEX_SHADER,'#version 300 es\nvoid main(){gl_Position=vec4(gl_VertexID==1?3.:-1.,gl_VertexID==2?3.:-1.,0.,1.);}'],[g.FRAGMENT_SHADER,HEAD+decl+code+'\nvoid main(){color=pixel(vec2(gl_FragCoord.x,R.y-gl_FragCoord.y));}']]){const s=g.createShader(kind);g.shaderSource(s,text);g.compileShader(s);if(!g.getShaderParameter(s,g.COMPILE_STATUS))throw new Error(id+': '+g.getShaderInfoLog(s));g.attachShader(p,s)}
  g.linkProgram(p);return GL.made[id]={p,at:{}}}
function shader(x,id,code,W,H,pics,u){const{c,g,tex}=glOf(W,H),m=program(id,code,u),at=k=>k in m.at?m.at[k]:m.at[k]=g.getUniformLocation(m.p,k);g.useProgram(m.p);g.viewport(0,0,W,H);
  pics.forEach((q,i)=>{g.activeTexture(g.TEXTURE0+i);g.bindTexture(g.TEXTURE_2D,tex[i]);g.texImage2D(g.TEXTURE_2D,0,g.RGBA,g.RGBA,g.UNSIGNED_BYTE,q)});
  g.uniform1i(at('A'),0);g.uniform1i(at('B'),1);g.uniform2f(at('R'),W,H);g.uniform1f(at('S'),Math.min(W,H));for(const[k,v]of Object.entries(u))Array.isArray(v)?g['uniform'+v.length+'fv'](at(k),v):g.uniform1f(at(k),v);
  g.drawArrays(g.TRIANGLES,0,3);x.drawImage(c,0,c.height-H,W,H,0,0,W,H)}
// A new color for each color, a new place to take each pixel from, light on top.
const grade=(x,id,A,o,u,code)=>shader(x,id,'vec3 f(vec3 c){'+code+'}vec4 pixel(vec2 p){vec4 a=pic(p);return a.a<=0.?a:over(a,f(a.rgb/a.a));}',o.W,o.H,[A],u);
const warp=(x,id,A,o,u,code)=>shader(x,id,'vec2 f(vec2 p){'+code+'}vec4 pixel(vec2 p){return pic(fold(f(p)));}',o.W,o.H,[A],u);
const lit=(x,id,A,o,u,code)=>shader(x,id,'vec3 f(vec2 p){'+code+'}vec4 pixel(vec2 p){vec4 a=pic(p);if(a.a<=0.)return a;vec3 c=a.rgb/a.a;return over(a,1.-(1.-c)*(1.-clamp(f(p),0.,1.)));}',o.W,o.H,[A],u);

// ---- moved copies ----
// Moved by whole pixels, mirrored past the edges.
function slide(x,img,W,H,dx,dy){x.save();x.translate(Math.floor(dx+.5),Math.floor(dy+.5));for(let i=-1;i<2;i++)for(let j=-1;j<2;j++){x.save();x.translate(i?(i<0?0:2*W):0,j?(j<0?0:2*H):0);x.scale(i?-1:1,j?-1:1);x.drawImage(img,0,0);x.restore()}x.restore()}
// The mean of 4 copies, and again of what came out: 4^passes places along a path. place(q, img, part, pass): part from -.5 to .5.
function smear(x,A,o,passes,place){let from=A;for(let k=1;k<=passes;k++){const c=k===passes?null:sheet('smear'+k,o.W,o.H),q=c?c.ctx:x;q.save();q.globalCompositeOperation='lighter';q.globalAlpha=.25;for(let i=0;i<4;i++)place(q,from,(i-1.5)/4**k,k);q.restore();from=c}}

// ---- the pixel font of time codes and badges: 7 rows of 5 dots for each sign ----
const FONT={'0':[14,17,19,21,25,17,14],'1':[4,12,4,4,4,4,14],'2':[14,17,1,2,4,8,31],'3':[31,2,4,2,1,17,14],'4':[2,6,10,18,31,2,2],'5':[31,16,30,1,1,17,14],'6':[6,8,16,30,17,17,14],'7':[31,1,2,4,8,8,8],'8':[14,17,17,14,17,17,14],'9':[14,17,17,15,1,2,12],':':[0,4,4,0,4,4,0],
 A:[14,17,17,31,17,17,17],C:[14,17,16,16,16,17,14],E:[31,16,16,30,16,16,31],I:[14,4,4,4,4,4,14],L:[16,16,16,16,16,16,31],N:[17,25,21,19,17,17,17],P:[30,17,17,30,16,16,16],R:[30,17,17,30,20,18,17],V:[17,17,17,17,17,10,4],W:[17,17,17,21,21,27,17],Y:[17,17,10,4,4,4,4]};
const PLACE=[['tl','Top left'],['tc','Top'],['tr','Top right'],['mc','Middle'],['bl','Bottom left'],['bc','Bottom'],['br','Bottom right']];
function placed(place,W,H,w,h){const m=Math.floor(Math.min(W,H)*.05+.5);return[place[1]==='l'?m:place[1]==='r'?W-m-w:Math.floor((W-w)/2),place[0]==='t'?m:place[0]==='b'?H-m-h:Math.floor((H-h)/2)]}
// Text in dots of u pixels on a plate that is 2 dots wider all around; dot: a square before it, lit or not.
function stamp(x,A,o,text,q,dot){const u=Math.max(1,Math.floor(q.size/100*o.S/7+.5)),lead=dot==null?0:8,w=(text.length*6-1+4+lead)*u,h=11*u,[X,Y]=placed(q.place,o.W,o.H,w,h);x.drawImage(A,0,0);x.save();x.globalCompositeOperation='source-atop';
  if(q.plate>0){x.globalAlpha=q.plate/100;x.fillStyle=q.back;x.fillRect(X,Y,w,h);x.globalAlpha=1}x.fillStyle=q.color;if(dot)x.fillRect(X+2*u,Y+3*u,5*u,5*u);
  for(let i=0;i<text.length;i++)for(let r=0;r<7;r++)for(let b=0;b<5;b++)if(FONT[text[i]][r]>>(4-b)&1)x.fillRect(X+(2+lead+i*6+b)*u,Y+(2+r)*u,u,u);x.restore()}
// The specks of an old print, at most one in each square cell; drawn once, twice the frame, and moved about.
function dirt(W,H,cell,size,amount){const key=[W,H,cell,size,amount].join(),had=spare.dirt;if(had&&had.key===key)return had;const cols=Math.ceil(W/cell)*2,rows=Math.ceil(H/cell)*2,c=sheet('dirt',cols*cell,rows*cell),q=c.ctx;q.fillStyle='rgb(0 0 0)';c.key=key;
  for(let j=0;j<rows;j++)for(let i=0;i<cols;i++){const n=(j*4099+i)*4;if(hash(n,31)>=amount)continue;q.beginPath();q.arc((i+.25+.5*hash(n+2,31))*cell,(j+.25+.5*hash(n+3,31))*cell,size*(.35+.65*hash(n+1,31)),0,TAU);q.fill()}return c}

// ---- settings ----
// num: [key, label, unit, default, slider from, to, step, {hard: [lowest, highest], of: 'w'|'h'|'s', tip, off}]
// `of` names what a % is of (width, height, short edge); off(values) says why a setting does nothing now;
// still: one value for the whole clip, no keyframes. backend/effects/registry.py is the same list (test_effects.py compares them).
const N=(key,label,unit,def,lo,hi,step,more={})=>({kind:'num',key,label,unit,def,lo,hi,step,hard:[lo,hi],...more});
const C=(key,label,def,options,more={})=>({kind:'choice',key,label,def,options,...more});
const K=(key,label,def,none,more={})=>({kind:'color',key,label,def,none:!!none,...more});
const FAST='More than 3 flashes a second can harm sensitive viewers.';
const FOCUS=[N('px','Focus X','%',50,0,100,1),N('py','Focus Y','%',50,0,100,1)];
const GROUPS=[['camera','Camera'],['light','Light'],['color','Color'],['focus','Focus'],['shape','Shape'],['analog','Analog'],['digital','Digital'],['style','Style'],['guide','Callouts']];
const MIDDLE=[N('px','Center X','%',50,0,100,1,{hard:[-100,200]}),N('py','Center Y','%',50,0,100,1,{hard:[-100,200]})];
const PLATE=[C('place','Place','tl',PLACE),N('size','Size','%',5,2,30,.5,{hard:[1,60],of:'s',still:true}),K('color','Color','var(--fg-inverse)'),N('plate','Plate','%',50,0,100,1,{still:true}),K('back','Plate color','var(--bg)')];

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
 {id:'comic',label:'Comic',group:'style',find:'cartoon strong punchy',at:.5,params:[N('contrast','Contrast','%',170,100,300,1,{hard:[0,800]}),N('saturation','Saturation','%',180,0,300,1,{hard:[0,800]})],
  draw(x,A,q){put(x,A,'contrast('+q.contrast/100+') saturate('+q.saturation/100+')')}},

 {id:'blur',label:'Blur',group:'focus',find:'gaussian soft defocus',at:.5,params:[N('radius','Radius','%',.8,0,8,.05,{hard:[0,30],of:'s'})],
  draw(x,A,q,o){soft(x,A,o.W,o.H,q.radius/100*o.S)}},
 {id:'blurIn',label:'Focus in',group:'focus',find:'focus pull rack sharpen start',at:.15,params:[N('radius','Starts at','%',1.1,0,8,.05,{hard:[0,30],of:'s'}),N('time','Sharp after','s',.6,.05,4,.05,{hard:[.02,600]})],
  draw(x,A,q,o){soft(x,A,o.W,o.H,q.radius/100*o.S*Math.max(0,1-o.t/q.time))}},
 {id:'pixelate',label:'Pixelate',group:'focus',find:'mosaic blocks censor',at:.5,params:[N('size','Block size','%',6.25,.3,25,.05,{hard:[.1,100],of:'w'})],
  draw(x,A,q,o){const s=Math.max(1,q.size/100*o.W),w=Math.max(1,Math.round(o.W/s)),h=Math.max(1,Math.round(o.H/s)),P=shrink(A,o.W,o.H,w,h);x.save();x.imageSmoothingEnabled=false;x.drawImage(P,0,0,o.W,o.H);x.restore()}},

 {id:'grain',label:'Film grain',group:'analog',find:'noise texture iso',seeded:true,at:.5,show:{strength:25},params:[N('strength','Strength','%',9,0,60,1,{hard:[0,100]}),N('size','Size','%',.15,.1,1,.01,{hard:[.1,5],of:'s',still:true}),N('rate','Changes per second','',24,1,60,1,{hard:[0,120]})],
  draw(x,A,q,o){x.drawImage(A,0,0);specks(x,o,Math.floor(o.t*q.rate),q.size,q.strength/100)}},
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
 {id:'mirror',label:'Mirror',group:'shape',find:'reflect symmetry flip half',at:.5,params:[C('side','Keep','left',[['left','Left'],['right','Right'],['top','Top'],['bottom','Bottom']])],
  draw(x,A,q,o){const{W,H}=o,s=q.side,wide=s==='left'||s==='right',keep=()=>x.drawImage(A,...(wide?[s==='left'?0:W/2,0,W/2,H,s==='left'?0:W/2,0,W/2,H]:[0,s==='top'?0:H/2,W,H/2,0,s==='top'?0:H/2,W,H/2]));keep();x.save();x.translate(wide?W:0,wide?0:H);x.scale(wide?-1:1,wide?1:-1);keep();x.restore()}},

 {id:'levels',label:'Levels',group:'color',find:'black white gamma fade crushed contrast',at:.5,params:[N('black','Black from','%',5,0,50,1,{hard:[0,99]}),N('white','White from','%',95,50,100,1,{hard:[1,100]}),N('gamma','Gamma','',1,.2,3,.05,{hard:[.05,10],tip:'Above 1 lifts the middle'}),N('low','Black becomes','%',0,0,50,1,{hard:[0,100]}),N('high','White becomes','%',100,50,100,1,{hard:[0,100]})],
  draw(x,A,q,o){grade(x,'levels',A,o,{b:q.black/100,k:1/Math.max(.01,(q.white-q.black)/100),g:1/q.gamma,lo:q.low/100,hi:q.high/100},'return lo+(hi-lo)*pow(clamp((c-b)*k,0.,1.),vec3(g));')}},
 {id:'tone',label:'Light and tone',group:'color',find:'exposure shadows highlights whites blacks vibrance fade stops',at:.5,
  params:[N('exposure','Exposure','',.3,-3,3,.05,{hard:[-8,8],tip:'In stops: 1 is twice the light'}),N('shadows','Shadows','%',20,-100,100,1),N('highlights','Highlights','%',0,-100,100,1),N('blacks','Blacks','%',0,-100,100,1),N('whites','Whites','%',0,-100,100,1),N('vibrance','Vibrance','%',20,-100,100,1,{tip:'Pale colors change more than strong ones'}),N('fade','Fade','%',0,0,100,1)],
  draw(x,A,q,o){grade(x,'tone',A,o,{ex:2**(q.exposure/2.2),sh:q.shadows/100,hi:q.highlights/200,bl:q.blacks*.0015,wh:1+q.whites*.003,vi:q.vibrance/100,fa:q.fade/100},
   'c*=ex;float L=lum(clamp(c,0.,1.));c*=(1.+sh*(1.-L)*(1.-L)*(1.-L))*(1.+hi*L*L);c=clamp(c*wh+(1.-c)*bl,0.,1.);float w=max(c.r,max(c.g,c.b))-min(c.r,min(c.g,c.b));c=mix(vec3(lum(c)),c,1.+vi*(1.-w));return clamp(c,0.,1.)*(1.-.25*fa)+.12*fa;')}},
 {id:'balance',label:'White balance',group:'color',find:'temperature tint warm cold cool',at:.5,params:[N('temp','Temperature','%',30,-100,100,1,{tip:'Above 0 is warmer'}),N('tint','Tint','%',0,-100,100,1,{tip:'Above 0 is more magenta, below 0 greener'})],
  draw(x,A,q,o){const t=q.temp*.003,m=q.tint*.002,k=[1+t+m/2,1-m,1-t+m/2],n=.2126*k[0]+.7152*k[1]+.0722*k[2];grade(x,'balance',A,o,{k:k.map(v=>v/n)},'return c*k;')}},
 {id:'bleach',label:'Bleach bypass',group:'color',find:'silver harsh war desaturated look',at:.5,params:[N('amount','Strength','%',70,0,100,1)],
  draw(x,A,q,o){grade(x,'bleach',A,o,{s:q.amount/100},'float L=lum(c);c=mix(c,L<.5?2.*c*L:1.-2.*(1.-c)*(1.-L),s);return mix(c,vec3(lum(c)),s*.5);')}},
 {id:'duotone',label:'Duotone',group:'color',find:'two colors poster monochrome tint stencil look',at:.5,params:[K('dark','Dark','var(--bg)'),K('light','Light','var(--amber)'),N('contrast','Contrast','%',120,20,400,5,{hard:[0,5000]}),N('middle','Middle','%',50,0,100,1,{tip:'The brightness halfway between the two colors'})],
  draw(x,A,q,o){grade(x,'duotone',A,o,{D:vec(q.dark),L:vec(q.light),k:q.contrast/100,m:q.middle/100},'return mix(D,L,clamp((lum(c)-m)*k+.5,0.,1.));')}},
 {id:'splitTone',label:'Split tone',group:'color',find:'teal orange warm cool shadows highlights tint look',at:.5,params:[K('dark','Shadows','var(--blue)'),K('light','Highlights','var(--amber)'),N('strength','Strength','%',40,0,100,1),N('balance','Balance','%',0,-100,100,1,{tip:'Above 0 gives more to the highlight color'})],
  draw(x,A,q,o){grade(x,'splitTone',A,o,{D:vec(q.dark),L:vec(q.light),k:q.strength*.03,b:q.balance/100},'return c+(mix(D,L,clamp(lum(c)+b,0.,1.))-.5)*k*c*(1.-c);')}},
 {id:'night',label:'Day for night',group:'color',find:'moon dark blue evening look',at:.5,params:[N('dark','Darker','%',60,0,100,1),N('blue','Blue','%',70,0,100,1)],
  draw(x,A,q,o){grade(x,'night',A,o,{g:1-.0075*q.dark,b:q.blue/100},'c*=g;return mix(c,lum(c)*vec3(.6,.8,1.4),b);')}},

 {id:'motionBlur',label:'Motion blur',group:'focus',find:'directional speed streak',at:.5,params:[N('length','Length','%',4,0,20,.1,{hard:[0,50],of:'w'}),N('angle','Angle','°',0,-180,180,1,{hard:[-3600,3600]})],
  draw(x,A,q,o){if(q.length<=0){x.drawImage(A,0,0);return}const[a,b]=aim(q.angle,q.length/100*o.W);smear(x,A,o,3,(c,img,k)=>slide(c,img,o.W,o.H,a*k,b*k))}},
 {id:'zoomBlur',label:'Zoom blur',group:'focus',find:'radial spin rotate speed burst',at:.5,params:[C('kind','Kind','zoom',[['zoom','Zoom'],['spin','Spin']]),N('amount','Strength','',10,0,40,.5,{hard:[0,60]}),...FOCUS],
  draw(x,A,q,o){if(q.amount<=0){x.drawImage(A,0,0);return}const zoom=q.kind==='zoom';smear(x,A,o,3,(c,img,k,pass)=>camera(c,img,o.W,o.H,{px:q.px/100,py:q.py/100,mirror:!zoom,...(zoom?{z:(1+q.amount/100)**(k+1.5/4**pass)}:{rot:q.amount*k*Math.PI/180})}))}},
 {id:'tiltShift',label:'Tilt shift',group:'focus',find:'miniature focal band depth of field',at:.5,show:{radius:3},
  params:[N('radius','Blur','%',1.2,0,6,.05,{hard:[0,30],of:'s'}),C('shape','Sharp part','band',[['band','Band'],['circle','Circle']]),{...MIDDLE[0],off:q=>q.shape==='band'&&q.angle%180===0?'A level band goes all the way across':''},MIDDLE[1],N('size','Size','%',30,0,100,1,{hard:[0,400],of:'s'}),N('soft','Softness','%',30,1,100,1,{hard:[.1,400],of:'s'}),N('angle','Angle','°',0,-90,90,1,{hard:[-3600,3600],off:q=>q.shape==='band'?'':'A circle has no angle'})],
  draw(x,A,q,o){const B=sheet('tilt',o.W,o.H);soft(B.ctx,A,o.W,o.H,q.radius/100*o.S);shader(x,'tiltShift','vec4 pixel(vec2 p){vec2 v=p-c;float d=(round>.5?length(v):abs(dot(v,n)))-h,m=clamp(d/w,0.,1.);return mix(pic(p),texture(B,p/R),m*m*(3.-2.*m));}',o.W,o.H,[A,B],{c:[q.px/100*o.W,q.py/100*o.H],n:aim(q.angle+90),round:q.shape==='circle'?1:0,h:q.size/200*o.S,w:q.soft/100*o.S})}},
 {id:'sharpen',label:'Sharpen',group:'focus',find:'unsharp mask crisp detail clarity',at:.5,show:{amount:200},params:[N('amount','Strength','%',80,0,300,5,{hard:[0,1000]}),N('radius','Radius','%',.25,.05,5,.05,{hard:[.05,20],of:'s',tip:'Large values give clarity instead of sharp edges'})],
  draw(x,A,q,o){const B=sheet('tilt',o.W,o.H);soft(B.ctx,A,o.W,o.H,q.radius/100*o.S);shader(x,'sharpen','vec4 pixel(vec2 p){vec4 a=pic(p),b=texture(B,p/R);return vec4(clamp(a.rgb+(a.rgb-b.rgb)*k,0.,a.a),a.a);}',o.W,o.H,[A,B],{k:q.amount/100})}},

 {id:'leak',label:'Light leak',group:'light',find:'film burn warm orange edge',seeded:true,at:.5,params:[K('color','Color','var(--amber)'),K('second','Second color','var(--red)'),N('strength','Strength','%',70,0,100,1),N('size','Size','%',45,10,100,1,{hard:[1,400],of:'w'}),N('speed','Speed','/s',.2,-2,2,.05,{hard:[-30,30]})],
  draw(x,A,q,o){const u={C:vec(q.color),D:vec(q.second),k:q.strength/100,r:q.size/100*o.W};for(let i=0;i<3;i++){const h=n=>hash(i*3+n,o.seed);u['p'+i]=[(i%2?1.02:-.02)*o.W,(h(0)+.35*Math.sin(TAU*(o.t*q.speed*(.6+.8*h(1))+h(2))))*o.H]}
   lit(x,'leak',A,o,u,'vec2 a=(p-p0)/r,b=(p-p1)/r,c=(p-p2)/r;return k*(C*exp(-dot(a,a)*2.)+D*exp(-dot(b,b)*2.)+C*exp(-dot(c,c)*4.));')}},
 {id:'flare',label:'Lens flare',group:'light',find:'sun ghost streak',at:.5,params:[N('px','Light X','%',25,0,100,1,{hard:[-100,200]}),N('py','Light Y','%',25,0,100,1,{hard:[-100,200]}),N('strength','Strength','%',80,0,100,1),N('size','Size','%',100,20,300,5,{hard:[5,1000]}),K('color','Color','var(--amber)')],
  draw(x,A,q,o){lit(x,'flare',A,o,{c:[q.px/100*o.W,q.py/100*o.H],k:q.strength/100,z:q.size/100*o.S,C:vec(q.color)},
   'vec2 v=p-c,m=R/2.-c;float d=length(v)/z,core=exp(-d*9.),g=0.;g+=.18*clamp((.05-length(v-m*1.35)/z)/.02,0.,1.);g+=.14*clamp((.09-length(v-m*1.7)/z)/.03,0.,1.);g+=.1*clamp((.16-length(v-m*2.3)/z)/.04,0.,1.);return k*(C*(core+.35*exp(-d*3.)+g+.5*exp(-abs(v.y)/z*60.)*exp(-abs(v.x)/z*2.))+core*core*.7);')}},
 {id:'sweep',label:'Light sweep',group:'light',find:'shine gloss glint logo reflection',at:.4,params:[K('color','Color','var(--fg-inverse)'),N('strength','Strength','%',60,0,100,1),N('width','Width','%',10,2,60,1,{hard:[.5,400],of:'s'}),N('angle','Angle','°',20,-180,180,1,{hard:[-3600,3600]}),N('time','Time across','s',.8,.1,5,.05,{hard:[.03,600]}),N('every','Repeat every','s',2,0,10,.1,{hard:[0,600],tip:'0 sweeps once'})],
  draw(x,A,q,o){const w=q.width/100*o.S,n=aim(q.angle),L=(Math.abs(n[0])*o.W+Math.abs(n[1])*o.H)/2+2*w,k=(q.every>0?mod(o.t+1e-6,q.every):o.t)/q.time;if(k>=1){x.drawImage(A,0,0);return}lit(x,'sweep',A,o,{n,w,at:L*(2*k-1),k:q.strength/100,C:vec(q.color)},'float d=(dot(p-R/2.,n)-at)/w;return C*k*exp(-d*d);')}},
 {id:'shadow',label:'Drop shadow',group:'light',find:'soft shadow rim outline halo cut out',at:.5,params:[K('color','Color','var(--bg)'),N('strength','Strength','%',70,0,100,1),N('distance','Distance','%',1.5,0,15,.1,{hard:[0,100],of:'s',tip:'0 puts a halo around the picture'}),N('angle','Angle','°',45,-180,180,1,{hard:[-3600,3600],off:q=>q.distance?'':'The distance is 0'}),N('blur','Softness','%',1.5,0,8,.05,{hard:[0,30],of:'s'})],
  note:()=>'Shows where the clip does not fill the frame: smaller clips, cut-outs and text.',
  draw(x,A,q,o){const B=sheet('tilt',o.W,o.H),b=B.ctx,[a,c]=aim(q.angle,q.distance/100*o.S);b.drawImage(A,0,0);b.globalCompositeOperation='source-in';b.fillStyle=q.color;b.fillRect(0,0,o.W,o.H);const D=sheet('dropped',o.W,o.H);soft(D.ctx,B,o.W,o.H,q.blur/100*o.S);x.save();x.globalAlpha=q.strength/100;x.drawImage(D,Math.floor(a+.5),Math.floor(c+.5));x.restore();x.drawImage(A,0,0)}},
 {id:'whip',label:'Whip pan',group:'camera',find:'swish fast move transition smear',at:.06,params:[C('way','Comes from','right',[['right','Right'],['left','Left'],['down','Below'],['up','Above']]),C('when','When','in',[['in','At the start'],['out','At the end']]),N('distance','Distance','%',35,0,40,.5,{of:'s'}),N('time','Time','s',.35,.05,2,.05,{hard:[.03,60]}),N('blur','Motion blur','%',100,0,200,5,{hard:[0,400]})],
  draw(x,A,q,o){const s=q.when==='in'?o.t:o.len-o.t,off=v=>{const k=1-lim(v/q.time,0,1);return q.distance/100*o.S*k*k*k},[a,b]={right:[1,0],left:[-1,0],down:[0,1],up:[0,-1]}[q.way]||[1,0],d=off(s),v=Math.min(.2*o.S,(off(s)-off(s+1/30))*q.blur/100);if(d<=0){x.drawImage(A,0,0);return}
   smear(x,A,o,2,(c,img,k,pass)=>{const g=v*k+(pass===1?d:0);slide(c,img,o.W,o.H,a*g,b*g)})}},

 {id:'kaleido',label:'Kaleidoscope',group:'shape',find:'mirror symmetry pattern segments',at:.5,params:[N('count','Segments','',6,2,24,1,{hard:[1,100]}),N('turn','Turn','°',0,-180,180,1,{hard:[-36000,36000]}),N('spin','Spin','°/s',15,-180,180,1,{hard:[-7200,7200]}),...MIDDLE],
  draw(x,A,q,o){warp(x,'kaleido',A,o,{c:[q.px/100*o.W,q.py/100*o.H],w:Math.PI/Math.round(q.count),t:(q.turn+q.spin*o.t)*Math.PI/180},'vec2 v=p-c;float a=mod(atan(v.y,v.x)-t,2.*w);a=min(a,2.*w-a);return c+length(v)*vec2(cos(a),sin(a));')}},
 {id:'bulge',label:'Bulge and pinch',group:'shape',find:'big head zoom squeeze pucker inflate',at:.5,params:[N('amount','Amount','%',60,-100,100,1,{hard:[-400,400],tip:'Below 0 pinches'}),N('radius','Radius','%',45,5,120,1,{hard:[1,400],of:'s'}),...MIDDLE],
  draw(x,A,q,o){warp(x,'bulge',A,o,{c:[q.px/100*o.W,q.py/100*o.H],r:q.radius/100*o.S,e:q.amount>=0?q.amount/100:1/(1-q.amount/100)-1},'vec2 v=p-c;float d=length(v)/r;return d<1.?c+v*pow(max(d,1e-4),e):p;')}},
 {id:'swirl',label:'Swirl',group:'shape',find:'twist twirl vortex portal',at:.5,params:[N('angle','Angle','°',120,-720,720,5,{hard:[-7200,7200]}),N('radius','Radius','%',60,5,120,1,{hard:[1,400],of:'s'}),...MIDDLE],
  draw(x,A,q,o){warp(x,'swirl',A,o,{c:[q.px/100*o.W,q.py/100*o.H],r:q.radius/100*o.S,a:q.angle*Math.PI/180},'vec2 v=p-c;float k=max(0.,1.-length(v)/r),t=a*k*k;return c+vec2(v.x*cos(t)-v.y*sin(t),v.x*sin(t)+v.y*cos(t));')}},
 {id:'wave',label:'Wave',group:'shape',find:'water wobble flag heat haze underwater',at:.5,params:[N('amount','Amount','%',1.5,0,10,.1,{hard:[0,100],of:'s'}),N('length','Wave length','%',30,3,200,1,{hard:[1,1000],of:'s'}),N('speed','Speed','/s',.6,-5,5,.1,{hard:[-60,60]}),C('way','Moves','side',[['side','Sideways'],['up','Up and down'],['both','Both']])],
  draw(x,A,q,o){warp(x,'wave',A,o,{a:[q.way==='up'?0:q.amount/100*o.S,q.way==='side'?0:q.amount/100*o.S],l:q.length/100*o.S,t:o.t*q.speed},'return p+a*vec2(sin(2.*PI*(p.y/l+t)),sin(2.*PI*(p.x/l+t)));')}},
 {id:'ripple',label:'Ripple',group:'shape',find:'water drop shockwave rings impact',at:.5,params:[N('amount','Amount','%',1.5,0,10,.1,{hard:[0,100],of:'s'}),N('length','Wave length','%',14,3,100,1,{hard:[1,1000],of:'s'}),N('speed','Speed','/s',1.5,-10,10,.1,{hard:[-60,60]}),N('reach','Reach','%',60,5,300,5,{hard:[1,2000],of:'s',tip:'How far out the waves get before they fade'}),...MIDDLE],
  draw(x,A,q,o){warp(x,'ripple',A,o,{c:[q.px/100*o.W,q.py/100*o.H],a:q.amount/100*o.S,l:q.length/100*o.S,far:q.reach/100*o.S,t:o.t*q.speed},'vec2 v=p-c;float d=max(length(v),.001);return p+v/d*a*sin(2.*PI*(d/l-t))*exp(-d/far);')}},
 {id:'lens',label:'Fisheye',group:'shape',find:'barrel pincushion lens distortion wide angle action camera',at:.5,params:[N('amount','Amount','%',50,-60,200,1,{hard:[-90,1000],tip:'Below 0 bends the other way'}),N('zoom','Zoom','%',130,50,300,1,{hard:[10,1000]})],
  note:q=>q.amount>0&&q.zoom<100+q.amount?'The edges are filled with a mirrored picture. Zoom to '+Math.ceil(100+q.amount)+'% keeps them out of view.':'',
  draw(x,A,q,o){warp(x,'lens',A,o,{k:q.amount/100,z:100/q.zoom},'vec2 v=p-R/2.;return R/2.+v*z*(1.+k*dot(v,v)*4./dot(R,R));')}},

 {id:'crt',label:'CRT screen',group:'analog',find:'curvature tube monitor scanlines arcade tv',at:.5,params:[N('curve','Curve','%',12,0,50,1,{hard:[0,100],still:true}),N('lines','Line strength','%',30,0,100,1,{still:true}),N('gap','Line spacing','%',.6,.2,4,.05,{hard:[.1,50],of:'h',still:true,off:q=>q.lines?'':'The lines are at 0%'}),N('corners','Dark corners','%',50,0,100,1,{still:true})],
  draw(x,A,q,o){shader(x,'crt','float cover(float y){return floor(y/g)*g/2.+min(mod(y,g),g/2.);}vec4 pixel(vec2 p){vec2 v=(p-R/2.)/(R/2.);v*=1.+k*v.yx*v.yx;vec4 a=pic(R/2.+clamp(v,-1.,1.)*R/2.);vec2 e=clamp((1.-abs(v))*R/2.+.5,0.,1.);float m=1.-(1.-l*(cover(floor(p.y)+1.)-cover(floor(p.y))))*(1.-s*pow(min(1.,dot(v,v)/2.),2.))*e.x*e.y;return a.a<=0.?a:over(a,mix(a.rgb/a.a,D,m));}',o.W,o.H,[A],{k:q.curve/100,l:q.lines/100,g:Math.max(2,q.gap/100*o.H),s:q.corners/100,D:vec('var(--bg)')})}},
 {id:'dust',label:'Dust and scratches',group:'analog',find:'old film dirt hair print specks',seeded:true,at:.5,show:{amount:100,size:.8},params:[N('amount','Dust','%',40,0,100,1,{still:true}),N('size','Speck size','%',.35,.1,2,.05,{hard:[.05,2.5],of:'s',still:true}),N('scratches','Scratches','',2,0,6,1,{hard:[0,20]}),N('rate','Changes per second','',12,1,30,1,{hard:[0,60]}),N('strength','Strength','%',75,0,100,1,{still:true}),K('color','Color','var(--fg-inverse)')],
  draw(x,A,q,o){const cell=Math.max(8,Math.floor(o.S*.09+.5)),k=tick(o.t,q.rate),h=n=>hash(k*64+n,o.seed),D=sheet('dust',o.W,o.H),d=D.ctx,wide=Math.max(1,Math.floor(o.S/700+.5));if(q.amount>0)d.drawImage(dirt(o.W,o.H,cell,q.size/100*o.S,q.amount/100*.3),-Math.floor(h(0)*Math.ceil(o.W/cell)*cell),-Math.floor(h(1)*Math.ceil(o.H/cell)*cell));
   d.fillStyle='rgb(0 0 0 / .6)';for(let i=0;i<Math.round(q.scratches);i++)if(h(2+i*2)<.6)d.fillRect(Math.floor(h(3+i*2)*o.W),0,wide,o.H);d.globalCompositeOperation='source-in';d.fillStyle=q.color;d.fillRect(0,0,o.W,o.H);x.drawImage(A,0,0);put(x,D,'none',q.strength/100,'source-atop')}},
 {id:'tape',label:'Tape damage',group:'analog',find:'vhs tracking dropout tear interlace comb jitter',seeded:true,at:.6,show:{jitter:1,tear:12,drops:6},
  params:[N('jitter','Jitter','%',.25,0,3,.05,{hard:[0,50],of:'w'}),N('tear','Tracking tear','%',5,0,30,.5,{hard:[0,100],of:'w'}),N('roll','Tear speed','/s',.2,-2,2,.05,{hard:[-30,30],off:q=>q.tear?'':'The tear is at 0%'}),N('comb','Interlace comb','%',0,0,2,.05,{hard:[0,20],of:'w'}),N('drops','Dropouts','',3,0,8,1,{hard:[0,16]}),N('rate','Changes per second','',15,1,30,1,{hard:[0,60]}),K('color','Dropout color','var(--fg-inverse)')],
  draw(x,A,q,o){const{W,H}=o,rh=Math.max(1,Math.floor(H/270+.5)),k=tick(o.t,q.rate),yb=mod(o.t*q.roll+.4,1)*1.2-.1;for(let r=0;r*rh<H;r++){const h=hash(k*2053+r,o.seed),d=((r+.5)*rh/H-yb)/.08,e=Math.floor((q.jitter*(h*2-1)+q.comb*(r%2?1:-1)+(Math.abs(d)<1?q.tear*(1-d*d)*(.6+.4*h):0))/100*W+.5),y=r*rh,n=Math.min(rh,H-y);for(const g of e?[e,e-Math.sign(e)*W]:[0])x.drawImage(A,0,y,W,n,g,y,W,n)}
   const len=Math.ceil(W*.35);x.save();x.globalCompositeOperation='source-atop';for(let i=0;i<Math.round(q.drops);i++){const h=n=>hash(k*97+i*3+n,o.seed+3);if(h(0)>=.5)continue;const X=Math.floor((h(1)*1.2-.2)*W),g=x.createLinearGradient(X,0,X+len,0);g.addColorStop(0,'rgb(0 0 0 / .85)');g.addColorStop(1,'rgb(0 0 0 / 0)');const D=sheet('drop',W,rh*2),d=D.ctx;d.fillStyle=g;d.fillRect(X,0,len,rh*2);d.globalCompositeOperation='source-in';d.fillStyle=q.color;d.fillRect(0,0,W,rh*2);x.drawImage(D,0,Math.floor(h(2)*H))}x.restore()}},
 {id:'timecode',label:'Time code',group:'analog',find:'clock timer countdown count up down camera seconds',at:.5,params:[C('style','Shows','full',[['full','00:00:00:00'],['ms','00:00'],['s','Seconds']]),C('way','Counts','up',[['up','Up'],['down','Down']]),N('from','Starts at','s',0,0,60,1,{hard:[0,359999],still:true}),N('fps','Frames per second','',30,10,60,1,{hard:[1,120],still:true,off:q=>q.style==='full'?'':'Only the long form shows frames'}),...PLATE],
  draw(x,A,q,o){const up=q.way==='up',v=Math.max(0,up?q.from+o.t:q.from-o.t),s=q.style==='full'||up?Math.floor(v+1e-6):Math.ceil(v-1e-6),two=n=>String(n).padStart(2,'0'),mm=two(Math.floor(s/60)%60),ss=two(s%60);
   stamp(x,A,o,q.style==='full'?two(Math.floor(s/3600)%100)+':'+mm+':'+ss+':'+two(Math.floor((v-s)*q.fps+1e-4)):q.style==='ms'?mm+':'+ss:(up?q.from+o.len:q.from)>=10?two(s%100):String(s%10),q)}},

 {id:'fringe',label:'Lens fringe',group:'digital',find:'chromatic aberration radial color edges prism',at:.5,show:{amount:3},params:[N('amount','Amount','%',.8,0,6,.05,{hard:[0,50]})],
  draw(x,A,q,o){shader(x,'fringe','vec4 pixel(vec2 p){vec2 m=R/2.,v=p-m;vec4 r=pic(m+v/(1.+2.*k)),g=pic(m+v/(1.+k)),b=pic(p);return vec4(r.r,g.g,b.b,max(r.a,max(g.a,b.a)));}',o.W,o.H,[A],{k:q.amount/100})}},
 {id:'swap',label:'Channel swap',group:'digital',find:'rgb order infrared strange colors',at:.5,params:[C('order','Red, green, blue','brg',[['rbg','R B G'],['grb','G R B'],['gbr','G B R'],['brg','B R G'],['bgr','B G R']],{tip:'Which color goes where'})],
  draw(x,A,q,o){const m=[...q.order].map(c=>['r','g','b'].map(k=>k===c?1:0));grade(x,'swap',A,o,{a:m[0],b:m[1],d:m[2]},'return vec3(dot(c,a),dot(c,b),dot(c,d));')}},
 {id:'blocks',label:'Block corruption',group:'digital',find:'datamosh broken video codec macroblock error',seeded:true,at:.05,show:{chance:45,shift:15},params:[N('size','Block size','%',5,1,20,.5,{hard:[.5,50],of:'w',still:true}),N('chance','How many','%',25,0,100,1),N('shift','Offset','%',8,0,50,.5,{hard:[0,100],of:'w'}),N('rate','Changes per second','',8,1,30,1,{hard:[0,60]})],
  draw(x,A,q,o){const s=Math.max(2,Math.floor(q.size/100*o.W+.5)),k=tick(o.t,q.rate);x.drawImage(A,0,0);for(let j=0;j*s<o.H;j++)for(let i=0;i*s<o.W;i++){const n=k*4099+(j*201+i)*2;if(hash(n,o.seed)>=q.chance/100)continue;const X=i*s,Y=j*s,w=Math.min(s,o.W-X),h=Math.min(s,o.H-Y),from=lim(X+Math.floor((hash(n+1,o.seed)*2-1)*q.shift/100*o.W+.5),0,o.W-s);x.clearRect(X,Y,w,h);x.drawImage(A,from,Y,w,h,X,Y,w,h)}}},
 {id:'displace',label:'Scan displacement',group:'digital',find:'light shift depth hologram slices',at:.5,params:[N('amount','Amount','%',4,-20,20,.1,{hard:[-50,50],of:'w'})],
  draw(x,A,q,o){shader(x,'displace','vec4 pixel(vec2 p){vec4 a=pic(p);float L=a.a>0.?lum(a.rgb/a.a):0.;return pic(vec2(clamp(p.x+floor((L*2.-1.)*k+.5),.5,R.x-.5),p.y));}',o.W,o.H,[A],{k:q.amount/100*o.W})}},
 {id:'compress',label:'Low quality',group:'digital',find:'compression jpeg artifacts bad stream deep fried',at:.5,params:[N('size','Color blocks','%',2.5,.3,20,.1,{hard:[.1,100],of:'w'}),N('steps','Brightness steps','',12,3,64,1,{hard:[2,256]})],
  draw(x,A,q,o){const s=Math.max(1,q.size/100*o.W),w=Math.max(1,Math.round(o.W/s)),h=Math.max(1,Math.round(o.H/s)),B=sheet('coarse',o.W,o.H),b=B.ctx;b.imageSmoothingEnabled=false;b.drawImage(shrink(A,o.W,o.H,w,h),0,0,o.W,o.H);
   shader(x,'compress','vec4 pixel(vec2 p){vec4 a=pic(p),b=texture(B,p/R);if(a.a<=0.)return a;vec3 c=a.rgb/a.a,d=b.rgb/max(b.a,.004);d=clamp(d+lum(c)-lum(d),0.,1.);return over(a,floor(floor(d*255.+.5)*n/256.)/(n-1.));}',o.W,o.H,[A,B],{n:Math.round(q.steps)})}},
 {id:'signal',label:'Signal loss',group:'digital',find:'static tv noise no signal interference',seeded:true,at:.05,show:{chance:100},params:[N('chance','How often','%',45,0,100,1),N('noise','Noise','%',75,0,100,1),N('size','Noise size','%',.4,.1,3,.05,{hard:[.1,5],of:'s',still:true}),N('rate','Changes per second','',12,1,30,1,{hard:[0,60]})],
  draw(x,A,q,o){x.drawImage(A,0,0);const k=tick(o.t,q.rate);if(hash(Math.floor(k/3),o.seed+7)<q.chance/100)specks(x,o,k,q.size,q.noise/100)}},

 {id:'halftone',label:'Halftone',group:'style',find:'comic dots print newspaper ink',at:.5,show:{size:4},params:[N('size','Dot distance','%',1.4,.4,8,.1,{hard:[.3,40],of:'s',still:true}),N('angle','Angle','°',30,-90,90,1,{hard:[-3600,3600],still:true}),C('kind','Colors','ink',[['ink','Ink on paper'],['color','Of the picture']]),K('ink','Ink','var(--bg)'),K('paper','Paper','var(--fg-inverse)')],
  draw(x,A,q,o){const B=sheet('tilt',o.W,o.H),z=q.size/100*o.S;soft(B.ctx,A,o.W,o.H,z*.3);shader(x,'halftone','vec4 pixel(vec2 p){vec4 a=pic(p),b=texture(B,p/R);if(a.a<=0.)return a;vec3 c=b.rgb/max(b.a,.004);vec2 u=2.*PI*vec2(dot(p,n),dot(p,vec2(-n.y,n.x)))/z;float d=.25*(cos(u.x)+cos(u.y))-.5;return over(a,ink>.5?mix(I,P,clamp((lum(c)+d)*8.+.5,0.,1.)):clamp((c+d)*8.+.5,0.,1.));}',o.W,o.H,[A,B],{n:aim(q.angle),z,ink:q.kind==='ink'?1:0,I:vec(q.ink),P:vec(q.paper)})}},
 {id:'posterize',label:'Posterize',group:'style',find:'cel shading flat colors steps toon',at:.5,params:[N('steps','Steps','',5,2,16,1,{hard:[2,256]})],
  draw(x,A,q,o){grade(x,'posterize',A,o,{n:Math.round(q.steps)},'return floor(floor(c*255.+.5)*n/256.)/(n-1.);')}},
 {id:'edges',label:'Edge outline',group:'style',find:'neon sketch comic ink line drawing cel contour',at:.5,params:[N('width','Line width','%',.3,.05,2,.05,{hard:[.05,10],of:'s',still:true}),N('from','From strength','%',25,0,100,1,{hard:[0,400],tip:'Lower finds more lines'}),K('color','Color','var(--fg-inverse)'),K('back','Background',null,true,{tip:'None keeps the picture'})],
  draw(x,A,q,o){const z=Math.max(1,q.width/100*o.S),w=Math.max(2,Math.floor(o.W/z+.5)),h=Math.max(2,Math.floor(o.H/z+.5)),E=sheet('edge',w,h);
   shader(E.ctx,'edges','float g(vec2 p,float a,float b){return lum(texture(B,(p+vec2(a,b))/R).rgb);}vec4 pixel(vec2 p){float a=g(p,-1.,-1.),b=g(p,0.,-1.),c=g(p,1.,-1.),d=g(p,-1.,0.),e=g(p,1.,0.),f=g(p,-1.,1.),h=g(p,0.,1.),i=g(p,1.,1.);float m=length(vec2(c+2.*e+i-a-2.*d-f,f+2.*h+i-a-2.*b-c));return vec4(C,1.)*clamp((min(m,1.)-k)*4.,0.,1.);}',w,h,[E,shrink(A,o.W,o.H,w,h)],{k:q.from/100,C:vec(q.color)});
   x.drawImage(A,0,0);if(q.back)wash(x,o.W,o.H,q.back,1);x.save();x.globalCompositeOperation='source-atop';x.drawImage(E,0,0,o.W,o.H);x.restore()}},
 {id:'emboss',label:'Emboss',group:'style',find:'relief stamp metal carved',at:.5,params:[N('strength','Strength','%',200,0,600,10,{hard:[0,2000],still:true}),N('depth','Depth','%',.2,.1,2,.05,{hard:[.05,10],of:'s',still:true}),N('angle','Light from','°',45,-180,180,1,{hard:[-3600,3600],still:true})],
  draw(x,A,q,o){const[a,b]=aim(q.angle,Math.max(1,q.depth/100*o.S));shader(x,'emboss','vec4 pixel(vec2 p){vec4 a=pic(p),b=pic(p+d),c=pic(p-d);return over(a,vec3(.5+k*(lum(b.rgb)-lum(c.rgb))));}',o.W,o.H,[A],{d:[Math.floor(a+.5),Math.floor(b+.5)],k:q.strength/200})}},

 {id:'spot',label:'Spotlight',group:'guide',find:'dim focus attention highlight dark around',at:.5,params:[...MIDDLE,N('size','Size','%',25,2,100,1,{hard:[.5,400],of:'s'}),N('wide','Width','%',100,25,400,5,{hard:[5,2000],tip:'100 is a circle'}),N('soft','Softness','%',8,.5,60,.5,{hard:[.1,400],of:'s'}),N('dim','Darker around','%',70,0,100,1)],
  draw(x,A,q,o){shader(x,'spot','vec4 pixel(vec2 p){vec4 a=pic(p);float m=clamp((length((p-c)*vec2(w,1.))-r)/s,0.,1.);return vec4(a.rgb*(1.-k*m*m*(3.-2.*m)),a.a);}',o.W,o.H,[A],{c:[q.px/100*o.W,q.py/100*o.H],w:100/q.wide,r:q.size/100*o.S,s:q.soft/100*o.S,k:q.dim/100})}},
 {id:'loupe',label:'Magnifier',group:'guide',find:'zoom detail minimap circle picture in picture',at:.5,params:[N('px','Look at X','%',50,0,100,1),N('py','Look at Y','%',50,0,100,1),N('zoom','Zoom','%',200,100,600,5,{hard:[100,2000]}),N('tx','Show at X','%',78,0,100,1,{hard:[-50,150]}),N('ty','Show at Y','%',30,0,100,1,{hard:[-50,150]}),N('size','Size','%',40,10,100,1,{hard:[2,100],of:'s',still:true}),N('ring','Ring','%',1,0,5,.1,{hard:[0,20],of:'s',still:true}),K('color','Ring color','var(--fg-inverse)')],
  draw(x,A,q,o){const D=Math.max(4,2*Math.floor(q.size/200*o.S+.5)),z=q.zoom/100,X=Math.floor(q.tx/100*o.W-D/2+.5),Y=Math.floor(q.ty/100*o.H-D/2+.5),r=Math.min(D/2,q.ring/100*o.S);x.drawImage(A,0,0);x.save();x.beginPath();x.arc(X+D/2,Y+D/2,D/2,0,TAU);x.fillStyle='var(--bg)';x.fill();x.save();x.clip();x.translate(X+D/2,Y+D/2);x.scale(z,z);x.drawImage(A,-q.px/100*o.W,-q.py/100*o.H);x.restore();
   if(r>0){x.beginPath();x.arc(X+D/2,Y+D/2,D/2,0,TAU);x.arc(X+D/2,Y+D/2,D/2-r,0,TAU,true);x.fillStyle=q.color;x.fill()}x.restore()}},
 {id:'rings',label:'Click rings',group:'guide',find:'cursor halo tap pulse pointer mouse',at:.25,params:[...MIDDLE,N('size','Size','%',9,1,50,.5,{hard:[.5,200],of:'s'}),N('every','Repeat every','s',.8,0,5,.05,{hard:[0,600],tip:'0 rings once'}),N('time','Lasts','s',.6,.1,3,.05,{hard:[.03,600]}),N('halo','Halo','%',35,0,100,1,{tip:'A steady disc under the pointer'}),K('color','Color','var(--amber)')],
  draw(x,A,q,o){const k=(q.every>0?mod(o.t+1e-6,q.every):o.t)/q.time;shader(x,'rings','vec4 pixel(vec2 p){vec4 a=pic(p);float d=length(p-c)/r,e=(d-.25-.75*k)/.09;return a.a<=0.?a:over(a,mix(a.rgb/a.a,C,max((1.-k)*exp(-e*e),h*clamp((.45-d)/.08,0.,1.))));}',o.W,o.H,[A],{c:[q.px/100*o.W,q.py/100*o.H],r:q.size/100*o.S,k:Math.min(1,k),h:q.halo/100,C:vec(q.color)})}},
 {id:'redact',label:'Hide an area',group:'guide',find:'redaction box censor name plate chat blur private',at:.5,params:[...MIDDLE,N('wide','Width','%',30,1,100,1,{hard:[.5,100],of:'w',still:true}),N('tall','Height','%',18,1,100,1,{hard:[.5,100],of:'h',still:true}),C('how','Hides with','solid',[['solid','A solid color'],['blocks','Blocks'],['blur','Blur']]),N('strength','Block or blur size','%',5,.5,20,.5,{hard:[.2,30],of:'s',off:q=>q.how==='solid'?'A solid color has no size':''}),K('color','Color','var(--bg)')],
  note:q=>q.how==='solid'?'':'Blocks and blur can sometimes be read back. Use a solid color for anything private.',
  draw(x,A,q,o){const w=Math.max(2,Math.floor(q.wide/100*o.W+.5)),h=Math.max(2,Math.floor(q.tall/100*o.H+.5)),X=lim(Math.floor(q.px/100*o.W-w/2+.5),0,o.W-w),Y=lim(Math.floor(q.py/100*o.H-h/2+.5),0,o.H-h);x.drawImage(A,0,0);x.save();x.beginPath();x.rect(X,Y,w,h);x.clip();if(q.how==='solid'){x.globalCompositeOperation='source-atop';x.fillStyle=q.color;x.fillRect(X,Y,w,h)}
   else{x.clearRect(X,Y,w,h);if(q.how==='blur')soft(x,A,o.W,o.H,q.strength/200*o.S);else BY.pixelate.draw(x,A,{size:q.strength*o.S/o.W},o)}x.restore()}},
 {id:'badge',label:'Badge',group:'guide',find:'replay rec live win clip label sticker text',at:.2,params:[C('text','Says','REPLAY',['REPLAY','REC','LIVE','WIN','CLIP'].map(v=>[v,v])),...PLATE,N('blink','Blinks per second','',1,0,5,.1,{hard:[0,20],still:true,tip:'0 leaves the dot on'})],
  draw(x,A,q,o){stamp(x,A,o,q.text,q,q.blink<=0||mod(o.t*q.blink+1e-6,1)<.5)}}
];
// Ready-made stacks: known looks that are a few of the effects above.
const RECIPES=[
 ['handheld','Handheld','camera','natural documentary',[{id:'shake',params:{amount:.45,rate:1.4,rotation:.4,attack:0,decay:0}}]],
 ['impact','Impact shake','camera','hit explosion',[{id:'shake',params:{amount:2.2,rate:16,rotation:1.2,attack:0,decay:.4},end:.5},{id:'flash',params:{strength:35}}]],
 ['jitter','Micro jitter','camera','nervous tension',[{id:'shake',params:{amount:.15,rate:22,rotation:.1,attack:0,decay:0}}]],
 ['pullOut','Slow pull-out','camera','zoom out reveal',[{id:'slow',params:{speed:-3.5}}]],
 ['dream','Dream','light','soft glow bloom romantic',[{id:'glow',params:{threshold:.4,knee:.3,radius:3,intensity:.8}},{id:'tone',params:{exposure:.15,shadows:15,fade:35}}]],
 ['halation','Halation','light','film red halo highlights',[{id:'glow',params:{threshold:.8,radius:2.2,intensity:.9,tint:'var(--red)'}}]],
 ['tealOrange','Teal and orange','color','cinema blockbuster',[{id:'splitTone',params:{strength:60}},{id:'levels',params:{black:3,white:97}}]],
 ['crushed','Crushed blacks','color','dark contrast',[{id:'levels',params:{black:18,white:96}}]],
 ['vintage','Vintage wash','color','old photo faded warm',[{id:'tone',params:{exposure:.1,shadows:10,vibrance:-25,fade:80}},{id:'balance',params:{temp:40}},{id:'grain',params:{strength:12}}]],
 ['oldFilm','Old film','analog','silent movie gate weave sepia',[{id:'filmic',params:{warmth:90}},{id:'shake',params:{amount:.12,rate:9,rotation:.05,attack:0,decay:0}},{id:'dust'},{id:'grain',params:{strength:14,rate:16}}]],
 ['tapeNight','Worn tape','analog','vhs home video camcorder',[{id:'tape',params:{comb:.1}},{id:'chroma',params:{shift:.3}},{id:'vhs',params:{lines:12}}]],
 ['paper','Paper texture','style','print matte',[{id:'grain',params:{strength:14,size:.5,rate:0}},{id:'levels',params:{black:0,white:100,low:8,high:94}}]],
 ['toon','Cel shading','style','anime cartoon outline',[{id:'posterize'},{id:'edges',params:{color:'var(--bg)',width:.35}}]],
 ['neon','Neon edges','style','glow outline cyber',[{id:'edges',params:{color:'var(--blue)',back:'var(--bg)',from:15}},{id:'glow',params:{threshold:.1,intensity:1.6,radius:1.2}}]],
 ['sketch','Sketch','style','pencil drawing paper',[{id:'edges',params:{color:'var(--bg)',back:'var(--fg-inverse)',from:10,width:.2}},{id:'grain',params:{strength:10,rate:0,size:.3}}]],
 ['stencil','Stencil','style','threshold two colors graffiti',[{id:'duotone',params:{light:'var(--red)',contrast:2500}}]],
 ['countdown','Countdown','guide','timer 3 2 1 start',[{id:'timecode',params:{style:'s',way:'down',from:3,place:'mc',size:30,plate:0},end:3}]]
].map(([id,label,group,find,fx])=>({id,label,group,find,fx}));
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
window.IMKFx={LIST,BY,GROUPS,RECIPES,FONT,hash,noise,values,mixAt,span,active,run,keyed,fromOld,crashAt};
window.IMKExt?.draw({stage:'placed',match:c=>!!(c.fx&&c.fx.length),run(x,c,info){run(x,c.fx,info.W,info.H,info.p,clen(c))}});
})();
