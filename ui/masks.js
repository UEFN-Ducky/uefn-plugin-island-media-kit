/* Masks, green screen, tracking and steadying (Masks). Plugs in through ui/ext.js.
   The first half is the math, the same as backend/masks/*.py does for the export: outlines, paths, the key's matte, the
   steadying. Then the drawing in the preview, the handles on it, and the Mask tab. Fields of a clip: masks, key, stab, tracked. */
(()=>{
'use strict';
const lim=(v,a,b)=>Math.max(a,Math.min(b,v)),rad=Math.PI/180,E=window.IMKExt;
const NUM={x:.5,y:.5,w:.5,h:.5,rot:0,round:0,feather:0,grow:0,opacity:1,amount:50},ANIM=['x','y','w','h','rot','round','feather','grow','opacity'];
const KEY={type:'chroma',color:'#00ff00',tol:35,soft:15,spill:100,choke:10};
const drawn=m=>m.shape==='polygon'||m.shape==='pen';
const ease=(n,k)=>{k=lim(k,0,1);return n==='in'?k**3:n==='out'?1-(1-k)**3:n==='inOut'?(k<.5?4*k**3:1-(-2*k+2)**3/2):n==='back'?1+2.70158*(k-1)**3+1.70158*(k-1)**2:k};
// ---------- paths of tracked targets: keys [t, x, y, w, h] in source seconds ----------
const itemOf=(clip,id)=>(clip?.tracked?.items||[]).find(i=>i.id===id);
function position(it,t){const K=it.keys;let a=0,b=K.length;while(a<b){const m=(a+b)>>1;if(K[m][0]<=t)a=m+1;else b=m}
  const as=k=>({x:k[1],y:k[2],w:k[3],h:k[4]});if(!a||a===K.length)return as(K[Math.max(0,a-1)]);
  const p=K[a-1],q=K[a],k=q[0]>p[0]?(t-p[0])/(q[0]-p[0]):1;return as(p.map((v,i)=>v+(q[i]-v)*k))}
const lostAt=(it,t)=>(it.lost||[]).some(([a,b])=>a<=t&&t<=b);
function gaps(it,lo,hi){const K=it.keys,rows=(it.lost||[]).map(s=>[...s]);if(K[0][0]>lo+.1)rows.push([lo,K[0][0]]);if(K[K.length-1][0]<hi-.1)rows.push([K[K.length-1][0],hi]);
  const out=[];for(const [a,b] of rows.filter(([a,b])=>b>lo&&a<hi).map(([a,b])=>[Math.max(lo,a),Math.min(hi,b)]).sort((a,b)=>a[0]-b[0])){const l=out[out.length-1];if(l&&a<=l[1]+1e-6)l[1]=Math.max(l[1],b);else out.push([a,b])}return out}
// A place set by hand; inside a lost stretch it anchors the path there.
function corrected(it,t,x,y){const size=position(it,t),r=v=>Math.round(v*1e5)/1e5;t=r(t);const hole=(it.lost||[]).find(s=>s[0]<=t&&t<=s[1]),fixes=[...new Set([...(it.fixes||[]),t])].sort((a,b)=>a-b);
  const hand=k=>k[0]!==t&&fixes.some(f=>Math.abs(k[0]-f)<1e-4),[a,b]=hole||[t-.15,t+.15],keys=[...it.keys.filter(k=>hand(k)||k[0]<a||k[0]>b),[t,r(x),r(y),size.w,size.h]].sort((p,q)=>p[0]-q[0]);
  const lost=(it.lost||[]).flatMap(s=>s===hole?[[s[0],t],[t,s[1]]].filter(q=>q[1]-q[0]>.4):[s]),out={...it,keys,fixes,lost};if(!lost.length)delete out.lost;return out}
// ---------- masks ----------
function between(keys,name,t){const K=keys.filter(k=>k[name]!=null);if(!K.length)return null;if(t<=K[0].t)return[K[0][name],K[0][name],0];
  for(let i=1;i<K.length;i++)if(t<K[i].t)return[K[i-1][name],K[i][name],ease(K[i].ease||'linear',(t-K[i-1].t)/(K[i].t-K[i-1].t))];const l=K[K.length-1][name];return[l,l,0]}
// The mask at source second t, moved with what it follows.
function stateOf(m,t,clip){const s={points:m.points},keys=m.keys||[];for(const k in NUM)s[k]=m[k]!=null?m[k]:drawn(m)&&(k==='w'||k==='h')?1:NUM[k];
  for(const k of ANIM){const f=between(keys,k,t);if(f)s[k]=f[0]+(f[1]-f[0])*f[2]}
  const f=between(keys,'points',t);if(f)s.points=f[0].map((p,i)=>{const q=f[1][i],o={};for(const n of new Set([...Object.keys(p),...Object.keys(q)]))o[n]=(p[n]||0)+((q[n]||0)-(p[n]||0))*f[2];return o});
  const g=followed(m,t,clip);if(g){s.x=g.now.x+(s.x-g.ref.x)*g.kw;s.y=g.now.y+(s.y-g.ref.y)*g.kh;s.w*=g.kw;s.h*=g.kh}return s}
function followed(m,t,clip){const it=m.follow&&itemOf(clip,m.follow.item);if(!it)return null;const now=position(it,t),ref=position(it,m.follow.ref),by=m.follow.size!==false&&it.kind==='area';
  return{now,ref,kw:by?now.w/Math.max(1e-6,ref.w):1,kh:by?now.h/Math.max(1e-6,ref.h):1}}
function outline(m,s,W,H){const bw=s.w*W,bh=s.h*H;let P=[];
  if(m.shape==='rect'){const r=s.round*Math.min(bw,bh)/2;if(r<.01)P=[[-bw/2,-bh/2],[bw/2,-bh/2],[bw/2,bh/2],[-bw/2,bh/2]];
    else[[bw/2-r,-bh/2+r],[bw/2-r,bh/2-r],[-bw/2+r,bh/2-r],[-bw/2+r,-bh/2+r]].forEach(([cx,cy],n)=>{for(let i=0;i<17;i++){const a=(n-1+i/16)*Math.PI/2;P.push([cx+Math.cos(a)*r,cy+Math.sin(a)*r])}})}
  else if(m.shape==='ellipse')for(let i=0;i<128;i++)P.push([Math.cos(i*Math.PI/64)*bw/2,Math.sin(i*Math.PI/64)*bh/2]);
  else if(m.shape==='polygon')P=s.points.map(p=>[(p.x-.5)*bw,(p.y-.5)*bh]);
  else s.points.forEach((p,j)=>{const q=s.points[(j+1)%s.points.length],a=[p.x,p.y],d=[q.x,q.y],b=[p.x+(p.ox||0),p.y+(p.oy||0)],c=[q.x+(q.ix||0),q.y+(q.iy||0)],steps=a[0]===b[0]&&a[1]===b[1]&&c[0]===d[0]&&c[1]===d[1]?1:24;
    for(let i=0;i<steps;i++){const k=i/steps,u=1-k,at=n=>u**3*a[n]+3*u*u*k*b[n]+3*u*k*k*c[n]+k**3*d[n];P.push([(at(0)-.5)*bw,(at(1)-.5)*bh])}});
  const c=Math.cos(s.rot*rad),d=Math.sin(s.rot*rad);return P.map(([x,y])=>[s.x*W+x*c-y*d,s.y*H+x*d+y*c])}
const active=(clip,use)=>(clip.masks||[]).filter(m=>m.on!==false&&(!use||(m.use||'cut')===use));
// ---------- steadying ----------
const steadied=new WeakMap();
function average(row,h){const n=row.length,size=2*h+1,at=i=>row[lim(i,0,n-1)],out=new Float64Array(n);let sum=0;for(let i=-h;i<=h;i++)sum+=at(i);for(let i=0;i<n;i++){out[i]=sum/size;sum+=at(i+h+1)-at(i-h)}return out}
function corrections(s,ratio){let q=steadied.get(s);if(q&&q.ratio===ratio)return q;const bin=atob(s.path),v=new DataView(new ArrayBuffer(bin.length));for(let i=0;i<bin.length;i++)v.setUint8(i,bin.charCodeAt(i));
  const n=bin.length/6|0,sums=[0,1,2].map(k=>{const r=new Float64Array(n);let a=0;for(let i=0;i<n;i++){a+=v.getInt16((i*3+k)*2,true)/(k<2?32768:20000);r[i]=a}return r}),half=Math.round((s.strength==null?50:s.strength)/100*1.2*s.fps);
  const want=sums.map(r=>{let m=r;for(let i=0;half&&i<3;i++)m=average(m,half);return r.map((x,i)=>m[i]-x)});let zoom=s.zoom||0;
  if(!zoom){let need=0;for(let i=0;i<n;i++)need=Math.max(need,Math.abs(want[0][i])+Math.abs(want[2][i])/2/ratio,Math.abs(want[1][i])+Math.abs(want[2][i])/2*ratio);zoom=need?Math.min(1.35,1/Math.max(.01,1-2*need)):1}
  const room=(1-1/zoom)/2,most=room/Math.max(1e-9,Math.max(1/ratio,ratio)/2),rows=[];
  for(let i=0;i<n;i++){const r=lim(want[2][i],-most,most),rx=Math.max(0,room-Math.abs(r)/2/ratio),ry=Math.max(0,room-Math.abs(r)/2*ratio);rows.push([lim(want[0][i],-rx,rx),lim(want[1][i],-ry,ry),r])}
  q={ratio,zoom,rows};steadied.set(s,q);return q}
function steady(clip,md,t){const s=clip.stab;if(!s||!s.path||s.on===false||s.strength===0)return null;const {zoom,rows}=corrections(s,md.w/md.h),at=lim((t-s.t0)*s.fps,0,rows.length-1),n=Math.floor(at),a=rows[n],b=rows[Math.min(rows.length-1,n+1)];
  return[...a.map((v,i)=>v+(b[i]-v)*(at-n)),zoom]}
function steadyPoint(clip,md,t,u,v){const s=steady(clip,md,t);if(!s)return[u,v];const r=md.w/md.h,x=(u-.5)*r,y=v-.5,c=Math.cos(s[2]),d=Math.sin(s[2]);return[.5+((x*c-y*d)/r+s[0])*s[3],.5+(x*d+y*c+s[1])*s[3]]}
// ---------- from the picture to the finished frame ----------
// (u, v) of the whole picture -> pixels of the frame, as a 3 x 3 matrix: steadied, then drawn with the clip's corners,
// stretch, skew and anchor (IMKShape in gizmo.js). A crop only hides edges: nothing moves.
function mapOf(clip,md,p,W,H){const S=window.IMKShape;
  const q=clip.anim?.length&&window.IMKAnim?window.IMKAnim.at(clip,p).clip:clip,zs=clip.effect==='crash'?1+.3*(1-(1-Math.min(1,p/.25))**3):clip.effect==='slow'?1+.035*p:1;
  const k=(clip.fit==='cover'?Math.max:Math.min)(W/md.w,H/md.h)*zs,m=S.frame(q,md.w*k,md.h*k,W,H),s=steady(clip,md,E.at(clip,p));if(!s)return m;
  const r=md.w/md.h,z=s[3],c=Math.cos(s[2])*z,d=Math.sin(s[2])*z;return S.mul(m,[c,-d/r,.5-c/2+d/r/2+s[0]*z,d*r,c,.5-d*r/2-c/2+s[1]*z,0,0,1])}
const unzoomed=(clip,md,p,u,v,W,H)=>window.IMKShape.at(mapOf(clip,md,p,W,H),u,v);
// What part of the frame a zoom shows: [left, top, amount]. Half a second is averaged: no jitter.
function focus(clip,md,p,W,H){const z=clip.tracked?.zoom,it=z&&itemOf(clip,z.item);if(!it||z.amount<=1)return null;const L=E.length(clip);let sx=0,sy=0;
  for(let n=-5;n<6;n++){const q=lim(p+n*.05,0,L),o=position(it,E.at(clip,q)),[x,y]=unzoomed(clip,md,q,o.x,o.y,W,H);sx+=x/11;sy+=y/11}const w=W/z.amount,h=H/z.amount;return[lim(sx-w/2,0,W-w),lim(sy-h/2,0,H-h),z.amount]}
function toFrame(clip,md,p,u,v,W,H){const [x,y]=unzoomed(clip,md,p,u,v,W,H),f=focus(clip,md,p,W,H);return f?[(x-f[0])*f[2],(y-f[1])*f[2]]:[x,y]}
// How far a clip that sticks to a target of host goes: [dx, dy, shown].
function shift(clip,host,md,p,W,H){const f=clip.tracked.follow,it=itemOf(host,f.item);if(!it)return[0,0,true];const q=lim(clip.start+p-host.start,0,E.length(host)),t=E.at(host,q),o=position(it,t),[x,y]=toFrame(host,md,q,o.x,o.y,W,H);
  return[x-f.at[0]*W,y-f.at[1]*H,f.lost==='hold'||!lostAt(it,t)]}
// ---------- the key's matte: the distance in Cb/Cr averaged over 3 x 3 pixels, as FFmpeg's chromakey ----------
const uv=(r,g,b)=>[128+224/255*(-.114572*r-.385428*g+.5*b),128+224/255*(.5*r-.454153*g-.045847*b)];
function keyPixels(d,W,H,key){const k={...KEY,...key},choke=k.choke/100*.9,tight=a=>lim((a-choke)/(1-choke),0,1),n=W*H;
  if(k.type==='luma'){const soft=Math.max(.004,k.soft/100),low=k.bright?1-k.tol/100-soft:k.tol/100;for(let i=0;i<n;i++){const j=i*4,y=(.2126*d[j]+.7152*d[j+1]+.0722*d[j+2])/255,a=lim((y-low)/soft,0,1);d[j+3]*=tight(k.bright?1-a:a)}return}
  const [R,G,B]=[1,3,5].map(i=>parseInt(k.color.slice(i,i+2),16)),[cu,cv]=uv(R,G,B).map(Math.round),sim=Math.max(.00001,k.tol/200),soft=k.soft/200,D=new Float32Array(n),X=new Float32Array(n),unit=1/(255*Math.SQRT2);
  for(let i=0;i<n;i++){const j=i*4,r=d[j],g=d[j+1],b=d[j+2],du=128+.878431*(-.114572*r-.385428*g+.5*b)-cu,dv=128+.878431*(.5*r-.454153*g-.045847*b)-cv;D[i]=Math.sqrt(du*du+dv*dv)*unit}
  for(let y=0;y<H;y++)for(let x=0,o=y*W;x<W;x++)X[o+x]=D[o+x]+D[o+(x?x-1:0)]+D[o+(x<W-1?x+1:x)];
  const shine=G>R&&G>=B?1:B>R?2:0,spill=shine?k.spill/100:0;
  for(let y=0;y<H;y++){const o=y*W,up=(y?y-1:0)*W,down=(y<H-1?y+1:y)*W;for(let x=0;x<W;x++){const m=(X[o+x]+X[up+x]+X[down+x])/9,a=soft>.0001?lim((m-sim)/soft,0,1):m>sim?1:0,j=(o+x)*4;d[j+3]*=tight(a);
    if(spill&&d[j+3]){const c=j+shine,over=d[c]-(d[j]+d[j+3-shine])/2;if(over>0)d[c]-=over*spill}}}}
window.IMKMasks={position,gaps,corrected,stateOf,outline,corrections,steady,steadyPoint,toFrame,focus,shift,keyPixels};
if(!E||typeof document==='undefined')return;

// ================= drawing =================
const rooms={};
// Canvases kept by name; each use starts empty.
function room(name,w,h,read){let q=rooms[name];w=Math.max(1,Math.round(w));h=Math.max(1,Math.round(h));if(!q){const cv=document.createElement('canvas');q=rooms[name]={cv,x:cv.getContext('2d',read?{willReadFrequently:true}:undefined)}}
  if(q.cv.width!==w||q.cv.height!==h){q.cv.width=w;q.cv.height=h}const x=q.x;x.setTransform(1,0,0,1,0,0);x.globalAlpha=1;x.globalCompositeOperation='source-over';x.filter='none';x.imageSmoothingEnabled=true;x.clearRect(0,0,w,h);return q}
const SOLID='var(--fg)';
function trace(x,P){x.beginPath();P.forEach((p,i)=>i?x.lineTo(p[0],p[1]):x.moveTo(p[0],p[1]));x.closePath()}
function maskOf(rows,t,clip,W,H){const whole=room('whole',W,H),short=Math.min(W,H);
  rows.forEach((m,i)=>{const s=stateOf(m,t,clip),sigma=s.feather/200*short,grow=s.grow/100*short,pad=Math.ceil(3*sigma)+2,mode=m.mode||'add',a=room('shape',W+2*pad,H+2*pad);
    a.x.fillStyle=a.x.strokeStyle=SOLID;a.x.translate(pad,pad);trace(a.x,outline(m,s,W,H));a.x.fill();if(Math.abs(grow)>.01){a.x.lineJoin='round';a.x.lineWidth=Math.abs(grow)*2;if(grow<0)a.x.globalCompositeOperation='destination-out';a.x.stroke()}
    const b=room('soft',W,H);if(sigma>.05)b.x.filter='blur('+sigma+'px)';b.x.drawImage(a.cv,-pad,-pad);b.x.filter='none';if(m.invert){b.x.globalCompositeOperation='source-out';b.x.fillStyle=SOLID;b.x.fillRect(0,0,W,H)}
    if(!i&&mode!=='add'){whole.x.fillStyle=SOLID;whole.x.fillRect(0,0,W,H)}
    whole.x.globalAlpha=s.opacity;whole.x.globalCompositeOperation=mode==='add'?'source-over':mode==='subtract'?'destination-out':'destination-in';whole.x.drawImage(b.cv,0,0);whole.x.globalAlpha=1;whole.x.globalCompositeOperation='source-over'});
  return whole.cv}
function treat(use,amount,pic,W,H){const f=room('treated',W,H),short=Math.min(W,H);
  if(use==='blur'){f.x.filter='blur('+Math.max(.1,amount/100*.08*short)+'px)';f.x.globalCompositeOperation='destination-over';for(let i=0;i<4;i++)f.x.drawImage(pic,0,0)}// again behind itself: the rim of the picture stays solid
  else if(use==='pixelate'){const b=Math.max(2,Math.round(amount/100*.16*short)),w=Math.ceil(W/b),h=Math.ceil(H/b);let k=2**Math.ceil(Math.log2(b)),q=room('small',w*k,h*k);q.x.drawImage(pic,0,0,W*k/b,H*k/b);
    // Halving step by step gives each block the mean of its pixels.
    for(let i=0;k>1;i++){k/=2;const n=room(i%2?'small':'smaller',w*k,h*k);n.x.drawImage(q.cv,0,0,w*k,h*k);q=n}
    f.x.imageSmoothingEnabled=false;f.x.drawImage(q.cv,0,0,w,h,0,0,w*b,h*b)}
  else{f.x.filter='brightness('+(1-amount/100)+')';f.x.drawImage(pic,0,0)}
  f.x.filter='none';f.x.globalCompositeOperation='destination-in';return f}
const sizeOf=(c,clip)=>{const m=c.md(clip.mediaId)||{},e=c.pool&&c.pool[clip.id];return{w:e&&e.videoWidth||m.w||1280,h:e&&e.videoHeight||m.h||720}};
const steadyOn=c=>c.stab&&c.stab.path&&c.stab.on!==false&&c.stab.strength!==0,keyOn=c=>c.key&&c.key.type&&c.key.on!==false;
const touched=c=>c.kind!=='text'&&!!(active(c).length||keyOn(c)||steadyOn(c));
const pictureStage={stage:'source',match:touched,run({src,sw,sh},clip,{W,H,p},c){const k=Math.min(1,Math.max(W,H)*lim(clip.scale||1,1,2)/Math.max(sw,sh)),w=Math.max(1,Math.round(sw*k)),h=Math.max(1,Math.round(sh*k)),t=E.at(clip,p);
  const key=keyOn(clip)?clip.key:null;let q=room(key?'keyed':'picture',w,h,!!key);q.x.drawImage(src,0,0,w,h);
  for(const use of ['blur','pixelate','dim']){const rows=active(clip,use);if(!rows.length)continue;const f=treat(use,rows[0].amount==null?50:rows[0].amount,q.cv,w,h);f.x.drawImage(maskOf(rows,t,clip,w,h),0,0);q.x.drawImage(f.cv,0,0)}
  if(key){const d=q.x.getImageData(0,0,w,h);keyPixels(d.data,w,h,key);q.x.putImageData(d,0,0)}
  const cuts=active(clip,'cut');if(cuts.length){const m=maskOf(cuts,t,clip,w,h);q.x.globalCompositeOperation='destination-in';q.x.drawImage(m,0,0);q.x.globalCompositeOperation='source-over'}
  // The edge view: what stays is light, what goes is dark. For looking only, never in a recording.
  if(c?.state?.maskMatte===clip.id&&!c.state.recording&&!c.referenceCapture){q.x.globalCompositeOperation='source-in';q.x.fillStyle='var(--fg)';q.x.fillRect(0,0,w,h);q.x.globalCompositeOperation='destination-over';q.x.fillStyle='var(--bg)';q.x.fillRect(0,0,w,h)}
  const s=steady(clip,{w:sw,h:sh},t);if(s){const o=room('steady',w,h);o.x.translate(w/2+s[0]*s[3]*w,h/2+s[1]*s[3]*h);o.x.scale(s[3],s[3]);o.x.rotate(s[2]);o.x.drawImage(q.cv,-w/2,-h/2);q=o}
  return{src:q.cv,sw:w,sh:h}}};
E.draw(pictureStage);
// Masks and tracks are measured on the whole picture, so this comes before a crop, as in the export.
{const L=E.lists.draws.source;L.unshift(L.pop())}
E.draw({stage:'placed',match:c=>!!(c.tracked&&(c.tracked.zoom||c.tracked.follow)),run(x,clip,{W,H,p},c){const again=fn=>{const q=room('placed',W,H);q.x.drawImage(x.canvas,0,0);x.save();x.setTransform(1,0,0,1,0,0);x.globalAlpha=1;x.globalCompositeOperation='source-over';x.filter='none';x.clearRect(0,0,W,H);fn(q.cv);x.restore()};
  const f=focus(clip,sizeOf(c,clip),p,W,H);if(f)again(cv=>x.drawImage(cv,-f[0]*f[2],-f[1]*f[2],W*f[2],H*f[2]));
  const host=clip.tracked.follow&&c.state.clips.find(q=>q.id===clip.tracked.follow.clip);if(host){const [dx,dy,shown]=shift(clip,host,sizeOf(c,host),p,W,H);again(cv=>{if(shown)x.drawImage(cv,Math.round(dx),Math.round(dy))})}}});

// ================= the panel =================
const NAMES={rect:'Rectangle',ellipse:'Ellipse',polygon:'Polygon',pen:'Pen'},HIT=11,newId=()=>Math.random().toString(36).slice(2,10);
const pic=k=>k==='video'||k==='image',clean=(m,k,v)=>{const n={...m,[k]:v};if(v===undefined||v===(k==='w'||k==='h'?(drawn(m)?1:.5):NUM[k]))delete n[k];return n};
E.mixin(Base=>class extends Base{
  // While a shape is drawn or something is picked in the preview, Enter and Esc are for that, before any other shortcut.
  mkBaseKey=this.onKey;
  onKey=e=>{const s=this.state,tg=e.target;if(s.tab!=='video'||s.rTab!=='masks'||!(s.maskDraw||s.maskPick)||!['Enter','Escape'].includes(e.key)||tg&&(tg.tagName==='INPUT'&&tg.type!=='range'||tg.tagName==='TEXTAREA'||tg.tagName==='SELECT'))return this.mkBaseKey(e);
    e.preventDefault();if(e.key==='Enter'){if(s.maskDraw)this.mkClosePath();return}this.mkPts=[];this.mkBox=null;this.mkDrag=null;this.setState({maskDraw:null,maskPick:null})};
  // ---------- the clip and the time the tab works on ----------
  mkClip(){const c=this.selClip&&this.selClip();return c&&this.kindOf(c)!=='audio'?c:null}
  mkNow(c){return lim((this.tNow!=null?this.tNow:this.state.t||0)-c.start,0,Math.max(0,E.length(c)-1e-4))}
  mkT(c){return E.at(c,this.mkNow(c))}
  mkShows(c){const p=(this.tNow!=null?this.tNow:this.state.t||0)-c.start;return p>=0&&p<E.length(c)}
  // The timeline second at which a clip shows a source second.
  mkSeek(c,t){const L=E.length(c);let best=[1e9,0];for(let n=0;n<=600;n++){const p=L*n/600,d=Math.abs(E.at(c,p)-t);if(d<best[0])best=[d,p]}this.seek(c.start+Math.min(best[1],L-.01))}
  mkPut(c,patch){this.setPicked(patch,[c.id]);this.dirty=true}
  mkMasks(c,rows){this.mkPut(c,{masks:rows.length?rows:undefined})}
  // A number of a mask at the playhead: an animated mask gets a key there. s holds what the preview shows.
  mkEdit(id,patch){const c=this.mkClip();if(!c)return;const t=Math.round(this.mkT(c)*1e4)/1e4;this.mkMasks(c,(c.masks||[]).map(m=>{if(m.id!==id)return m;const g=followed(m,t,c),q={...patch};
      if(g){if(q.x!=null)q.x=g.ref.x+(q.x-g.now.x)/g.kw;if(q.y!=null)q.y=g.ref.y+(q.y-g.now.y)/g.kh;if(q.w!=null)q.w/=g.kw;if(q.h!=null)q.h/=g.kh}
      for(const k in q)if(typeof q[k]==='number')q[k]=Math.round(q[k]*1e5)/1e5;
      if(m.keys&&Object.keys(q).every(k=>ANIM.includes(k)||k==='points')){const at=m.keys.find(k=>Math.abs(k.t-t)<.02);return{...m,keys:at?m.keys.map(k=>k===at?{...k,...q}:k):[...m.keys,{t,...q}].sort((a,b)=>a.t-b.t)}}
      let n=m;for(const k in q)n=clean(n,k,q[k]);return n}))}
  mkAdd(shape,more={}){const c=this.mkClip();if(!c)return;if(drawn({shape})&&!more.points){this.setState({maskDraw:shape,maskSel:null});this.mkPts=[];this.toast(shape==='pen'?'Click for corners, drag for curves. Click the first point to close.':'Click the corners. Click the first point to close.');return}
    const md=sizeOf(this,c),m={id:newId(),shape,...(shape==='ellipse'||shape==='rect'?{w:.5*Math.min(1,md.h/md.w),h:.5*Math.min(1,md.w/md.h)}:{}),...more};this.mkMasks(c,[...(c.masks||[]),m]);this.setState({maskSel:m.id,maskDraw:null})}
  mkClosePath(){const c=this.mkClip(),P=this.mkPts||[];if(!c||P.length<3){this.setState({maskDraw:null});this.mkPts=[];return}const r=v=>Math.round(v*1e4)/1e4,shape=this.state.maskDraw;this.mkPts=[];
    this.mkAdd(shape,{points:P.map(p=>{const o={};for(const k in p)if(k==='x'||k==='y'||p[k])o[k]=r(p[k]);return o})})}
  mkKeyHere(m,c){const t=Math.round(this.mkT(c)*1e4)/1e4,plain=stateOf({...m,follow:null},t,c),k={t};for(const n of ANIM)if(plain[n]!==NUM[n]||(m.keys||[]).some(q=>q[n]!=null)||'xywh'.includes(n))k[n]=Math.round(plain[n]*1e5)/1e5;if(plain.points)k.points=plain.points;
    this.mkMasks(c,c.masks.map(q=>q===m?{...m,keys:[...(m.keys||[]).filter(q=>Math.abs(q.t-t)>=.02),k].sort((a,b)=>a.t-b.t)}:q))}
  // ---------- tracking ----------
  mkItems(c,items,more={}){const q={...(c.tracked||{}),items,...more};for(const k in q)if(!q[k]||Array.isArray(q[k])&&!q[k].length)delete q[k];this.mkPut(c,{tracked:Object.keys(q).length?q:undefined})}
  async mkMeasure(args,done){const c=this.mkClip();if(!c||this.state.maskJob)return;const pid=this.state.pid;this.setState({maskJob:{progress:0,what:args.what||'target'},maskPick:null});
    try{if(await this.save()!==true)throw Error('Save the project first.');let job=(await IMK.rpc('imk_track_start',{project_id:pid,sequence_id:this.state.seqCur||'',clip_id:c.id,save_result:false,...args})).item;this.mkJobId=job.id;
      while(job.status==='queued'||job.status==='running'){await new Promise(r=>setTimeout(r,400));if(this.state.pid!==pid){IMK.rpc('imk_track_cancel',{job_id:job.id}).catch(()=>{});return}job=(await IMK.rpc('imk_track_status',{job_id:job.id})).item;this.setState({maskJob:{progress:job.progress,what:job.what}})}
      if(job.status==='failed')throw Error(job.error||'Tracking failed.');const now=this.state.clips.find(q=>q.id===c.id);if(job.status==='completed'&&now)done(now,job)}
    catch(e){this.toast(IMK.errorSummary?IMK.errorSummary(e).message:e.message)}finally{this.mkJobId=null;this.setState({maskJob:null})}}
  mkStop=()=>{if(this.mkJobId)IMK.rpc('imk_track_cancel',{job_id:this.mkJobId}).catch(()=>{})};
  mkTrack(box,kind,id){const c=this.mkClip();if(!c)return;const n=(c.tracked?.items||[]).length+1;this.mkMeasure({box:box||null,kind,item_id:id||'',name:'Target '+n,time_s:this.mkT(c)},(now,job)=>{const it=job.item;
      this.mkItems(now,[...(now.tracked?.items||[]).filter(q=>q.id!==it.id),it]);this.setState({maskItem:it.id});this.toast(it.lost?'Tracked. '+it.lost.length+(it.lost.length===1?' stretch':' stretches')+' to check':'Tracked to the end')})}
  mkBlur(c,it,use){const p=position(it,it.keys[0][0]),r=v=>Math.round(v*1e5)/1e5,m={id:newId(),shape:use==='blur'?'ellipse':'rect',use,name:it.name,x:r(p.x),y:r(p.y),w:r(p.w*1.3),h:r(p.h*1.3),amount:60,...(use==='blur'?{feather:2}:{}),privacy:true,follow:{item:it.id,ref:it.keys[0][0]}};
    this.mkMasks(c,[...(c.masks||[]),m]);this.setState({maskPart:'shapes',maskSel:m.id})}
  // A clip sticks from where it is at the playhead.
  mkStick(clip,host,it){const cv=this.canvasRef.current,W=cv?cv.width:1280,H=cv?cv.height:720,q=lim((this.tNow||0)-host.start,0,E.length(host)),o=position(it,E.at(host,q)),[x,y]=toFrame(host,sizeOf(this,host),q,o.x,o.y,W,H),r=v=>Math.round(v*1e5)/1e5;
    return{...clip,tracked:{...(clip.tracked||{}),follow:{clip:host.id,item:it.id,at:[r(x/W),r(y/H)]}}}}
  mkLabel(c,it,arrow){const cv=this.canvasRef.current,W=cv?cv.width:1280,H=cv?cv.height:720,q=this.mkNow(c),o=position(it,E.at(c,q)),[x,y]=toFrame(c,sizeOf(this,c),q,o.x,o.y,W,H),[,top]=toFrame(c,sizeOf(this,c),q,o.x,o.y-o.h/2,W,H);
    const base=this.textClip({text:arrow?'▼':it.name,size:arrow?64:36,weight:800,bg:arrow?null:'color-mix(in srgb, var(--bg) 75%, transparent)',color:'var(--fg-inverse)',ty:.5},c.start);base.out=Math.max(.2,E.length(c));base.x=Math.round((x/W-.5)*1000)/10;base.y=Math.round(((Math.min(y,top)/H)-.5-.06)*1000)/10;
    const made=this.mkStick(base,c,it);this.edit(st=>({...this.placeOnFree(st,made),sel:[made.id],rTab:arrow?'masks':'text'}))}
  mkProblems(c){const out=[],L=E.length(c);let lo=1e9,hi=-1e9;for(let n=0;n<=60;n++){const t=E.at(c,L*n/60);lo=Math.min(lo,t);hi=Math.max(hi,t)}
    for(const m of active(c)){if(!m.privacy||!m.follow)continue;const it=itemOf(c,m.follow.item);if(!it)out.push({m,t:lo,text:'The blur “'+(m.name||'Blur')+'” has no target any more.'});else for(const [a,b] of gaps(it,lo,hi))out.push({m,it,t:a,end:b,text:'The blur “'+(m.name||'Blur')+'” loses its target for '+(b-a).toFixed(1)+' s. The export stops until its place is corrected.'})}return out}
  // The tracked stretch under each clip, red where the target was lost.
  laneVals(s,info){const v=super.laneVals(s,info),by=new Map(s.clips.map(c=>[c.id,c]));for(const row of v.laneRows)for(const q of row.clips){const c=by.get(q.cid),items=c&&c.tracked&&c.tracked.items;q.mkSeen=[];if(!items||!s.sel.includes(c.id)&&!items.some(i=>i.lost))continue;
      const bar=(a,b,color,title)=>{a=lim(a,Math.min(c.in,c.out),Math.max(c.in,c.out));b=lim(b,Math.min(c.in,c.out),Math.max(c.in,c.out));if(b<=a)return;const L=E.length(c),find=t=>{let k=[1e9,0];for(let n=0;n<=120;n++){const d=Math.abs(E.at(c,L*n/120)-t);if(d<k[0])k=[d,L*n/120]}return k[1]},x=find(a),y=find(b);
        q.mkSeen.push({left:Math.min(x,y)*s.pps+'px',width:Math.max(3,Math.abs(y-x)*s.pps)+'px',color,title})};
      for(const i of items){if(s.sel.includes(c.id))bar(i.keys[0][0],i.keys[i.keys.length-1][0],'var(--green)',i.name+': tracked');for(const [a,b] of i.lost||[])bar(a,b,'var(--red)',i.name+': target lost')}}
    return v}
  // ---------- handles on the preview ----------
  gizmoTick(){if(super.gizmoTick)super.gizmoTick();this.mkTick()}
  mkMode(){const s=this.state,c=this.mkClip();if(!c||s.tab!=='video'||!s.rOpen||s.rTab!=='masks'||s.playing||s.recording||!this.mkShows(c)||!pic(this.kindOf(c))||this.laneOf(c).lock)return null;
    const part=s.maskPart||'shapes';if(part==='shapes'){if(s.maskDraw)return{c,how:'draw'};const m=(c.masks||[]).find(q=>q.id===s.maskSel);return m?{c,m,how:'shape'}:null}
    if(part==='key')return s.maskPick==='color'?{c,how:'color'}:null;if(part==='track'){if(s.maskPick==='box')return{c,how:'box'};const it=itemOf(c,s.maskItem);return it?{c,it,how:'item'}:null}return null}
  mkMap(c){const cv=this.canvasRef.current,W=cv.width,H=cv.height,md=sizeOf(this,c),p=this.mkNow(c),S=window.IMKShape,f=focus(c,md,p,W,H);let m=mapOf(c,md,p,W,H);if(f)m=S.mul([f[2],0,-f[0]*f[2],0,f[2],-f[1]*f[2],0,0,1],m);
    // A picture slanted into a line has no way back: the pointer then stays at the middle.
    const n=S.inv(m);return{md,out:(u,v)=>S.at(m,u,v),back:(x,y)=>n?S.at(n,x,y):[.5,.5]}}
  // Places of the handles in canvas pixels: [kind, index, x, y].
  mkHandles(q){const M=this.mkMap(q.c),t=this.mkT(q.c),{w,h}=M.md;
    if(q.how==='item'){const o=position(q.it,t);return{M,s:o,path:[[-1,-1],[1,-1],[1,1],[-1,1]].map(([i,j])=>M.out(o.x+i*o.w/2,o.y+j*o.h/2)),at:[]}}
    const s=stateOf(q.m,t,q.c),c=Math.cos(s.rot*rad),d=Math.sin(s.rot*rad),spot=(x,y)=>{x*=s.w*w;y*=s.h*h;return M.out(s.x+(x*c-y*d)/w,s.y+(x*d+y*c)/h)},at=[];
    if(drawn(q.m))s.points.forEach((p,i)=>{at.push(['point',i,...spot(p.x-.5,p.y-.5)]);if(q.m.shape==='pen'&&this.mkPoint===i){at.push(['in',i,...spot(p.x+(p.ix||0)-.5,p.y+(p.iy||0)-.5)]);at.push(['out',i,...spot(p.x+(p.ox||0)-.5,p.y+(p.oy||0)-.5)])}});
    else{[[-.5,-.5],[.5,-.5],[.5,.5],[-.5,.5]].forEach(([x,y],i)=>at.push(['corner',i,...spot(x,y)]));[[0,-.5],[.5,0],[0,.5],[-.5,0]].forEach(([x,y],i)=>at.push(['side',i,...spot(x,y)]));const top=spot(0,-.5),mid=M.out(s.x,s.y),L=Math.hypot(top[0]-mid[0],top[1]-mid[1])||1,far=26*this.mkPx();at.push(['turn',0,top[0]+(top[0]-mid[0])/L*far,top[1]+(top[1]-mid[1])/L*far])}
    // A point of the preview as a place in the mask's own box.
    const inner=(x,y)=>{const [u,v]=M.back(x,y),px=(u-s.x)*w,py=(v-s.y)*h;return[(px*c+py*d)/(s.w*w)+.5,(-px*d+py*c)/(s.h*h)+.5]};
    return{M,s,at,inner,path:outline(q.m,s,w,h).map(([x,y])=>M.out(x/w,y/h))}}
  mkPx(){const cv=this.canvasRef.current,r=cv.getBoundingClientRect();return r.width?cv.width/r.width:1}
  mkTick(){const cv=this.canvasRef&&this.canvasRef.current,parent=cv&&cv.parentElement;if(!parent)return;const q=this.mkMode();let o=this.mkLayer;if(!q){if(o&&o.style.display!=='none'){o.style.display='none';this.mkSeen=''}return}
    if(!o||o.parentElement!==parent){if(o)o.remove();o=this.mkLayer=document.createElement('canvas');o.className='imk-masks';o.setAttribute('aria-label','Mask handles');o.style.cssText='position:absolute;z-index:3;touch-action:none';o.addEventListener('pointerdown',this.mkDown);o.addEventListener('pointermove',this.mkMove);o.addEventListener('pointerup',this.mkUp);o.addEventListener('pointercancel',this.mkUp);o.addEventListener('dblclick',this.mkDouble);parent.appendChild(o)}
    const dpr=window.devicePixelRatio||1,w=Math.round(cv.offsetWidth*dpr),h=Math.round(cv.offsetHeight*dpr),box=[cv.offsetLeft,cv.offsetTop,cv.offsetWidth,cv.offsetHeight].join(),seen=[box,w,h,this.tNow,q.how,this.mkPoint,this.mkStamp||0].join();if(o.style.display==='none')o.style.display='';
    if(seen===this.mkSeen&&this.mkWas===q.c&&this.mkWasSel===(q.m||q.it))return;this.mkSeen=seen;this.mkWas=q.c;this.mkWasSel=q.m||q.it;
    if(o.width!==w||o.height!==h){o.width=w;o.height=h}[['left',cv.offsetLeft],['top',cv.offsetTop],['width',cv.offsetWidth],['height',cv.offsetHeight]].forEach(([k,v])=>{o.style[k]=v+'px'});o.style.cursor=q.how==='shape'||q.how==='item'?'default':'crosshair';
    const x=o.getContext('2d'),f=w/cv.width;x.setTransform(1,0,0,1,0,0);x.clearRect(0,0,w,h);const line=P=>{x.lineWidth=3.5*dpr;x.strokeStyle='color-mix(in srgb, var(--bg) 60%, transparent)';x.stroke(P);x.lineWidth=1.5*dpr;x.strokeStyle='var(--accent)';x.stroke(P)},dot=(px,py,r,full)=>{x.beginPath();x.arc(px*f,py*f,r*dpr,0,7);x.fillStyle=full?'var(--accent)':'var(--fg-inverse)';x.fill();x.lineWidth=1.5*dpr;x.strokeStyle='var(--accent)';x.stroke()};
    const poly=(P,closed)=>{const g=new Path2D();P.forEach((p,i)=>i?g.lineTo(p[0]*f,p[1]*f):g.moveTo(p[0]*f,p[1]*f));if(closed)g.closePath();line(g)};
    if(q.how==='draw'){const M=this.mkMap(q.c),P=this.mkPts||[];if(P.length>1){const {w:mw,h:mh}=M.md,m={shape:this.state.maskDraw,points:P};poly(outline(m,{...NUM,w:1,h:1,points:P},mw,mh).slice(0,this.state.maskDraw==='pen'?undefined:P.length).map(([a,b])=>M.out(a/mw,b/mh)),false)}P.forEach((p,i)=>dot(...M.out(p.x,p.y),i?4:6,!i));return}
    if(q.how==='box'){const b=this.mkBox;if(b)poly([[b[0],b[1]],[b[2],b[1]],[b[2],b[3]],[b[0],b[3]]],true);return}
    if(q.how==='color')return;const H=this.mkHandles(q);
    if(q.how==='item'&&lostAt(q.it,this.mkT(q.c)))x.setLineDash([6*dpr,5*dpr]);poly(H.path,true);x.setLineDash([]);if(q.how==='item')dot(...H.M.out(H.s.x,H.s.y),4,true);
    const by=n=>H.at.find(a=>a[0]==='point'&&a[1]===n);for(const a of H.at)if(a[0]==='in'||a[0]==='out')poly([by(a[1]).slice(2),a.slice(2)],false);for(const a of H.at)dot(a[2],a[3],a[0]==='corner'?5:a[0]==='turn'?5.5:4,a[0]==='point'&&this.mkPoint===a[1]||a[0]==='turn')}
  mkAt(e){const cv=this.canvasRef.current,r=cv.getBoundingClientRect();return[(e.clientX-r.left)*cv.width/r.width,(e.clientY-r.top)*cv.height/r.height]}
  mkRedraw(){this.mkStamp=(this.mkStamp||0)+1}
  mkDown=e=>{const q=this.mkMode();if(!q||e.button)return;const [x,y]=this.mkAt(e),near=HIT*this.mkPx();e.preventDefault();e.stopPropagation();const hold=()=>{try{this.mkLayer.setPointerCapture(e.pointerId)}catch(_){}};
    if(q.how==='color'){this.mkPickColor(q.c,x,y);return}
    if(q.how==='box'){hold();this.mkBox=[x,y,x,y];this.mkDrag={how:'box'};this.mkRedraw();return}
    const M=this.mkMap(q.c);
    if(q.how==='draw'){const P=this.mkPts=this.mkPts||[],[u,v]=M.back(x,y);if(P.length>2){const o=M.out(P[0].x,P[0].y);if(Math.hypot(o[0]-x,o[1]-y)<near){this.mkClosePath();return}}P.push({x:u,y:v});hold();this.mkDrag={how:'draw',M,p:P[P.length-1]};this.mkRedraw();return}
    const H=this.mkHandles(q),hit=H.at.filter(a=>a[0]!=='point').concat(H.at.filter(a=>a[0]==='point')).map(a=>[Math.hypot(a[2]-x,a[3]-y),a]).filter(a=>a[0]<near).sort((a,b)=>a[0]-b[0])[0],g=new Path2D();H.path.forEach((p,i)=>i?g.lineTo(...p):g.moveTo(...p));
    const inside=this.mkLayer.getContext('2d').isPointInPath(g,x,y)||q.how==='item'&&Math.hypot(H.M.out(H.s.x,H.s.y)[0]-x,H.M.out(H.s.x,H.s.y)[1]-y)<near*2;
    // Beside the shape the preview's own handles go on as always.
    if(!hit&&!inside){this.mkPoint=null;if(this.gzDown)this.gzDown(e);return}
    if(hit&&hit[1][0]==='point')this.mkPoint=hit[1][1];hold();this.mkDrag={how:hit?hit[1][0]:'move',i:hit?hit[1][1]:0,H,q,from:M.back(x,y),start:[x,y]};this.mkRedraw()};
  mkMove=e=>{const d=this.mkDrag;if(!d)return;e.preventDefault();const [x,y]=this.mkAt(e);
    if(d.how==='box'){this.mkBox=[this.mkBox[0],this.mkBox[1],x,y];this.mkRedraw();return}
    if(d.how==='draw'){if(this.state.maskDraw==='pen'){const [u,v]=d.M.back(x,y),p=d.p;p.ox=u-p.x;p.oy=v-p.y;p.ix=-p.ox;p.iy=-p.oy;this.mkRedraw()}return}
    const {H,q}=d,s=H.s,[u,v]=H.M.back(x,y),{w,h}=H.M.md;
    if(q.how==='item'){const c=this.mkClip(),t=this.mkT(c);this.mkItems(c,c.tracked.items.map(i=>i.id===q.it.id?corrected(q.it,t,lim(s.x+u-d.from[0],0,1),lim(s.y+v-d.from[1],0,1)):i));return}
    const put=patch=>this.mkEdit(q.m.id,patch);
    if(d.how==='move'){let nx=s.x+u-d.from[0],ny=s.y+v-d.from[1];if(Math.abs(nx-.5)<.012)nx=.5;if(Math.abs(ny-.5)<.012)ny=.5;put({x:nx,y:ny});return}
    if(d.how==='turn'){let a=Math.atan2((u-s.x)*w,-(v-s.y)*h)/rad;const n=Math.round(a/15)*15;if(e.shiftKey||Math.abs(a-n)<2.5)a=n;put({rot:Math.round(a*10)/10});return}
    const [px,py]=H.inner(x,y);
    if(d.how==='corner'){let nw=Math.abs(px-.5)*2*s.w,nh=Math.abs(py-.5)*2*s.h;if(e.shiftKey){const k=Math.max(nw/s.w,nh/s.h);nw=s.w*k;nh=s.h*k}put({w:Math.max(.005,nw),h:Math.max(.005,nh)});return}
    if(d.how==='side'){put(d.i%2?{w:Math.max(.005,Math.abs(px-.5)*2*s.w)}:{h:Math.max(.005,Math.abs(py-.5)*2*s.h)});return}
    const r=n=>Math.round(n*1e4)/1e4;put({points:s.points.map((p,i)=>{if(i!==d.i)return p;if(d.how==='point')return{...p,x:r(px),y:r(py)};const a=d.how==='in'?'i':'o',b=a==='i'?'o':'i',n={...p,[a+'x']:r(px-p.x),[a+'y']:r(py-p.y)};if(!e.altKey){n[b+'x']=-n[a+'x'];n[b+'y']=-n[a+'y']}return n})})};
  mkUp=()=>{const d=this.mkDrag;this.mkDrag=null;if(!d)return;this.mkRedraw();if(d.how!=='box')return;const b=this.mkBox,c=this.mkClip();this.mkBox=null;if(!c||!b)return;const M=this.mkMap(c),P=[[b[0],b[1]],[b[2],b[1]],[b[2],b[3]],[b[0],b[3]]].map(p=>M.back(...p)),X=P.map(p=>lim(p[0],0,1)),Y=P.map(p=>lim(p[1],0,1)),x0=Math.min(...X),x1=Math.max(...X),y0=Math.min(...Y),y1=Math.max(...Y);
    // A click instead of a frame around the target: a small patch, followed by its place only.
    if((x1-x0)*M.md.w<12||(y1-y0)*M.md.h<12){const x=(x0+x1)/2,y=(y0+y1)/2;if(x>0&&x<1&&y>0&&y<1)this.mkTrack({x,y},'point')}else this.mkTrack({x:(x0+x1)/2,y:(y0+y1)/2,w:x1-x0,h:y1-y0},'area')};
  // Twice on a point takes it away, twice on the line adds one.
  mkDouble=e=>{const q=this.mkMode();if(!q||q.how!=='shape'||!drawn(q.m))return;const [x,y]=this.mkAt(e),H=this.mkHandles(q),near=HIT*this.mkPx(),pt=H.at.find(a=>a[0]==='point'&&Math.hypot(a[2]-x,a[3]-y)<near),change=fn=>this.mkMasks(q.c,q.c.masks.map(m=>m.id!==q.m.id?m:{...m,points:fn(m.points),...(m.keys?{keys:m.keys.map(k=>k.points?{...k,points:fn(k.points)}:k)}:{})}));
    if(pt){if(q.m.points.length<4){this.toast('A shape needs three points');return}this.mkPoint=null;change(P=>P.filter((_,i)=>i!==pt[1]));return}
    const P=H.s.points,O=H.at.filter(a=>a[0]==='point');let best=[1e9,0];O.forEach((a,i)=>{const b=O[(i+1)%O.length],dx=b[2]-a[2],dy=b[3]-a[3],k=lim(((x-a[2])*dx+(y-a[3])*dy)/(dx*dx+dy*dy||1),0,1),d=Math.hypot(a[2]+dx*k-x,a[3]+dy*k-y);if(d<best[0])best=[d,i,k]});
    if(P.length<200)change(L=>{const a=L[best[1]],b=L[(best[1]+1)%L.length],k=best[2],out=L.slice();out.splice(best[1]+1,0,{x:a.x+(b.x-a.x)*k,y:a.y+(b.y-a.y)*k});return out})};
  // The screen's colour, averaged around the click on the clip's own picture.
  mkPickColor(c,x,y){const [u,v]=this.mkMap(c).back(x,y),m=this.md(c.mediaId)||{},src=m.kind==='image'?this.imgOf(m):m.demo?this.demoCv:this.pool[c.id],w=src&&(src.videoWidth||src.naturalWidth||src.width);this.setState({maskPick:null});if(!w||u<0||u>1||v<0||v>1)return;const h=src.videoHeight||src.naturalHeight||src.height,n=Math.max(3,Math.round(w/120)),q=room('sample',n,n,true);
    q.x.drawImage(src,lim(u*w-n/2,0,w-n),lim(v*h-n/2,0,h-n),n,n,0,0,n,n);const d=q.x.getImageData(0,0,n,n).data,a=[0,0,0];for(let i=0;i<d.length;i+=4)for(let k=0;k<3;k++)a[k]+=d[i+k];this.mkKey(c,{color:'#'+a.map(v=>Math.round(v/(n*n)).toString(16).padStart(2,'0')).join('')})}
  mkKey(c,patch){const k={type:'chroma',...(c.key||{}),...patch};for(const n in KEY)if(n!=='type'&&k[n]===KEY[n])delete k[n];for(const n of ['on','bright'])if(k[n]===(n==='on'))delete k[n];this.mkPut(c,{key:k})}
  mkStab(c,patch){const k={...(c.stab||{}),...patch};for(const n in k)if(k[n]===undefined||['denoise','deflicker','sharpen','zoom'].includes(n)&&!k[n]||n==='on'&&k[n]===true)delete k[n];this.mkPut(c,{stab:Object.keys(k).length?k:undefined})}
});
E.part('clip','<sc-for list="{{ c.mkSeen }}" as="g" hint-placeholder-count="0"><div title="{{ g.title }}" style="position:absolute;left:{{ g.left }};width:{{ g.width }};bottom:0;height:4px;background:{{ g.color }};pointer-events:none"></div></sc-for>');
E.block('masklist','<div style="display:flex;flex-direction:column;gap:3px"><sc-for list="{{ bk.items }}" as="r" hint-placeholder-count="0"><div data-anim="swap" style="display:flex;align-items:center;gap:6px;border-radius:3px;background:{{ r.bg }}"><button sc-camel-on-click="{{ r.onPick }}" style="flex:1;min-width:0;border:0;background:transparent;color:{{ r.color }};font:inherit;font-size:12px;font-weight:600;padding:7px 8px;text-align:start;cursor:pointer;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">{{ r.name }}</button><span style="font-size:11px;color:{{ r.noteColor }};white-space:nowrap">{{ r.note }}</span><button sc-camel-on-click="{{ r.onToggle }}" title="{{ r.toggleTitle }}" aria-label="{{ r.toggleTitle }}" style="border:0;background:transparent;color:{{ r.color }};font:inherit;font-size:12px;width:24px;height:26px;cursor:pointer;padding:0">{{ r.toggle }}</button><button sc-camel-on-click="{{ r.onRemove }}" title="Remove" aria-label="Remove" style="border:0;background:transparent;color:{{ r.color }};font:inherit;font-size:14px;width:24px;height:26px;cursor:pointer;padding:0">×</button></div></sc-for></div>');
E.block('maskjob','<div style="display:flex;align-items:center;gap:8px"><div style="flex:1;height:4px;border-radius:2px;overflow:hidden;background:var(--border-light)"><div style="height:100%;width:{{ bk.pct }};background:var(--accent);transition:width .3s"></div></div><button sc-camel-on-click="{{ bk.onStop }}" style="border:1px solid var(--border);background:transparent;color:var(--fg);font:inherit;font-size:11px;font-weight:600;height:24px;padding:0 9px;border-radius:3px;cursor:pointer">Stop</button></div>');

function blocks(c,s,sc,{Bk,seg}){
  const kind=c.kindOf(sc),out=[],note=text=>Bk('note',{text}),button=(text,onClick)=>Bk('button',{text,onClick}),switchOf=(label,on,fn)=>Bk('seg',{label,opts:seg([[false,'Off'],[true,'On']],!!on,fn)});
  // A slider with a typed value for a number inside a mask, key or target.
  const N=(label,value,min,max,step,unit,def,set)=>{const id=sc.id+label,q=s.maskNum,shown=Math.round(value*10)/10+unit,take=text=>{const v=parseFloat(String(text).replace(',','.'));if(Number.isFinite(v))set(v)};
    return Bk('slider',{label,value:+value.toFixed(3),val:shown,num:q&&q.id===id?q.text:shown,numHint:'',numTitle:'Type any value, ↑ ↓ to step, double-click to reset.',min,max,step,track:'var(--border-light)',onChange:e=>set(+e.target.value),onReset:()=>set(def),onNumDown:()=>{},onNumReset:()=>{c.setState({maskNum:null});set(def)},
      onNumFocus:e=>{const el=e.currentTarget;c.setState({maskNum:{id,text:String(+value.toFixed(2))}});setTimeout(()=>el.select&&el.select(),0)},onNum:e=>c.setState({maskNum:{id,text:e.target.value}}),onNumBlur:()=>{const n=c.state.maskNum;c.setState({maskNum:null});if(n&&n.id===id&&n.text!==String(+value.toFixed(2)))take(n.text)},
      onNumKey:e=>{if(e.key==='Enter')e.currentTarget.blur();else if(e.key==='Escape'){c.setState({maskNum:null});e.currentTarget.blur()}else if(e.key==='ArrowUp'||e.key==='ArrowDown'){e.preventDefault();const v=value+step*(e.shiftKey?10:1)*(e.key==='ArrowUp'?1:-1);set(v);c.setState({maskNum:{id,text:String(+v.toFixed(2))}})}}})};
  // ---------- a title or picture that sticks to a target of another clip ----------
  const targets=s.clips.flatMap(q=>q.id===sc.id?[]:(q.tracked?.items||[]).map(it=>({v:q.id+'/'+it.id,label:it.name+' · '+((c.md(q.mediaId)||{}).name||'clip'),host:q,it}))),f=sc.tracked?.follow;
  const stick=()=>{if(!targets.length){if(kind==='text')out.push(note('Nothing is tracked yet. Select a video clip, open Mask › Track and draw a frame around what to follow.'));return}
    out.push(Bk('select',{label:'Stick to',value:f?f.clip+'/'+f.item:'',options:[{v:'',label:'Nothing'},...targets.map(({v,label})=>({v,label}))],onChange:e=>{const t=targets.find(q=>q.v===e.target.value),rest={...(sc.tracked||{})};delete rest.follow;c.mkPut(sc,{tracked:t?c.mkStick({...sc,tracked:rest},t.host,t.it).tracked:Object.keys(rest).length?rest:undefined})}}));
    if(f)out.push(Bk('seg',{label:'While the target is gone',opts:seg([['hide','Hide'],['hold','Stay']],f.lost||'hide',k=>c.mkPut(sc,{tracked:{...sc.tracked,follow:{...f,lost:k}}}))}));else out.push(note('It moves along from where it stands at the playhead.'))};
  if(!pic(kind)){stick();return out}
  const part=s.maskPart||'shapes';out.push(Bk('seg',{opts:seg([['shapes','Shapes'],['key','Key'],['track','Track'],['clean','Clean']],part,k=>c.setState({maskPart:k,maskDraw:null,maskPick:null}))}));
  const row=(o,on)=>({bg:on?'var(--accent)':'var(--btn-bg)',color:on?'var(--fg-inverse)':'var(--fg)',note:'',noteColor:on?'var(--fg-inverse)':'var(--muted)',toggle:'',toggleTitle:'',onToggle:()=>{},...o});
  if(s.maskJob){out.push(note((s.maskJob.what==='camera'?'Measuring the camera: ':'Following the target: ')+Math.round(s.maskJob.progress)+'%'),Bk('maskjob',{pct:s.maskJob.progress+'%',onStop:c.mkStop}))}
  const wrong=c.mkProblems(sc);if(wrong.length)out.push(note(wrong[0].text),button('Go there',()=>{c.mkSeek(sc,wrong[0].t);c.setState({maskPart:'track',maskItem:wrong[0].it?.id||null})}));
  if(part==='shapes'){const rows=sc.masks||[],m=rows.find(q=>q.id===s.maskSel);
    out.push(Bk('seg',{label:'Add',opts:seg(Object.entries(NAMES),s.maskDraw,k=>c.mkAdd(k))}));
    if(s.maskDraw)out.push(note('Click in the preview to set points. Click the first one or press Enter to close, Esc to stop.'));else if(!rows.length)out.push(note('Everything outside the shape goes. An ellipse makes a round picture in picture.'));
    if(rows.length)out.push(Bk('masklist',{label:'On this clip',items:rows.map(q=>row({name:q.name||NAMES[q.shape],note:{subtract:'minus',intersect:'only inside'}[q.mode]||(q.use&&q.use!=='cut'?q.use:''),toggle:q.on===false?'○':'●',toggleTitle:q.on===false?'Turn on':'Turn off',onPick:()=>c.setState({maskSel:q.id===s.maskSel?null:q.id,maskDraw:null}),
      onToggle:()=>c.mkMasks(sc,rows.map(z=>{if(z!==q)return z;const n={...z,on:false};if(z.on===false)delete n.on;return n})),onRemove:()=>c.mkMasks(sc,rows.filter(z=>z!==q))},q.id===s.maskSel))}));
    if(m){const v=stateOf(m,c.mkT(sc),sc),set=patch=>c.mkEdit(m.id,patch),raw=patch=>c.mkMasks(sc,rows.map(q=>{if(q!==m)return q;const n={...q,...patch};for(const k in patch)if(patch[k]===undefined)delete n[k];return n})),use=m.use||'cut';
      out.push(Bk('seg',{label:'What happens inside',opts:seg([['cut','Keep'],['blur','Blur'],['pixelate','Pixels'],['dim','Dim']],use,k=>raw({use:k==='cut'?undefined:k}))}));
      if(rows.filter(q=>(q.use||'cut')===use)[0]!==m)out.push(Bk('seg',{label:'With the shapes above',opts:seg([['add','Add'],['subtract','Subtract'],['intersect','Overlap']],m.mode||'add',k=>raw({mode:k==='add'?undefined:k}))}));
      if(use!=='cut')out.push(N('Amount',v.amount,0,100,1,'%',50,n=>set({amount:lim(n,0,100)})));
      out.push(switchOf('Outside instead',m.invert,k=>raw({invert:k||undefined})),N('Feather',v.feather,0,20,.1,'%',0,n=>set({feather:lim(n,0,50)})),N('Grow',v.grow,-20,20,.1,'%',0,n=>set({grow:lim(n,-50,50)})),N('Opacity',v.opacity*100,0,100,1,'%',100,n=>set({opacity:lim(n/100,0,1)})));
      if(m.shape==='rect')out.push(N('Round corners',v.round*100,0,100,1,'%',0,n=>set({round:lim(n/100,0,1)})));
      out.push(N('Center X',v.x*100,0,100,.1,'%',50,n=>set({x:lim(n/100,-5,6)})),N('Center Y',v.y*100,0,100,.1,'%',50,n=>set({y:lim(n/100,-5,6)})),N('Width',v.w*100,1,150,.1,'%',50,n=>set({w:lim(n/100,.001,10)})),N('Height',v.h*100,1,150,.1,'%',50,n=>set({h:lim(n/100,.001,10)})),N('Rotation',v.rot,-180,180,1,'°',0,n=>set({rot:lim(n,-3600,3600)})));
      const items=sc.tracked?.items||[];if(items.length){out.push(Bk('select',{label:'Follow',value:m.follow?.item||'',options:[{v:'',label:'Nothing'},...items.map(i=>({v:i.id,label:i.name}))],onChange:e=>raw({follow:e.target.value?{item:e.target.value,ref:Math.round(c.mkT(sc)*1e4)/1e4}:undefined})}));
        if(m.follow&&use!=='cut')out.push(switchOf('Stop the export when the target is lost',m.privacy,k=>raw({privacy:k||undefined})))}
      const n=(m.keys||[]).length;out.push(button(n?'Set a key here ('+n+')':'Animate from here',()=>c.mkKeyHere(m,sc)));if(n)out.push(button('Remove the animation',()=>{const flat=stateOf({...m,follow:null},c.mkT(sc),sc),keep={keys:undefined};for(const k of ANIM)if(m.keys.some(q=>q[k]!=null))keep[k]=Math.round(flat[k]*1e5)/1e5;if(m.keys.some(q=>q.points))keep.points=flat.points;raw(keep)}))}}
  else if(part==='key'){const k={...KEY,...(sc.key||{})},on=!!(sc.key&&sc.key.type);
    out.push(Bk('seg',{label:'Take out',opts:seg([['','Nothing'],['chroma','A colour'],['luma','Brightness']],on?k.type:'',v=>v?c.mkKey(sc,{type:v}):(c.mkPut(sc,{key:undefined}),c.setState({maskMatte:null})))}));
    if(on){if(k.type==='chroma')out.push(Bk('sw',{label:'Screen colour',items:['#00ff00','#00b140','#0047bb',...(['#00ff00','#00b140','#0047bb'].includes(k.color)?[]:[k.color])].map(v=>({c:v,glyph:'',label:v,ring:k.color===v?'0 0 0 2px var(--accent)':'none',onClick:()=>c.mkKey(sc,{color:v})}))}),button(s.maskPick==='color'?'Click the screen in the preview…':'Pick it from the picture',()=>c.setState({maskPick:s.maskPick==='color'?null:'color'})));
      else out.push(Bk('seg',{label:'What goes',opts:seg([[false,'Dark parts'],[true,'Bright parts']],!!k.bright,v=>c.mkKey(sc,{bright:v}))}));
      const K=(label,n)=>N(label,k[n],0,100,1,'',KEY[n],v=>c.mkKey(sc,{[n]:lim(v,0,100)}));out.push(K('Tolerance','tol'),K('Softness','soft'),K('Tighten edge','choke'));if(k.type==='chroma')out.push(K('Remove shine','spill'));
      out.push(switchOf('Show the edge',s.maskMatte===sc.id,v=>{c.dirty=true;c.setState({maskMatte:v?sc.id:null})}),note('Light stays, dark goes. This view is never exported.'))}
    else out.push(note('Put a facecam with a green screen on the track above the gameplay, then take out its colour.'))}
  else if(part==='track'){
    if(kind==='video'){const items=sc.tracked?.items||[],it=items.find(q=>q.id===s.maskItem);
      if(!s.maskJob)out.push(button(s.maskPick==='box'?'Draw a frame around it in the preview…':'Follow something',()=>c.setState({maskPick:s.maskPick==='box'?null:'box',maskItem:null})));
      if(!items.length)out.push(note('Draw a frame around a car, a face or a name. Blurs, labels and a zoom can then stick to it.'));
      else out.push(Bk('masklist',{label:'Targets',items:items.map(q=>row({name:q.name,note:q.lost?q.lost.length+' lost':'',onPick:()=>c.setState({maskItem:q.id===s.maskItem?null:q.id,maskPick:null}),onRemove:()=>c.mkItems(sc,items.filter(z=>z!==q),{zoom:sc.tracked.zoom?.item===q.id?undefined:sc.tracked.zoom})},q.id===s.maskItem))}));
      if(it){const t=c.mkT(sc),hole=(it.lost||[]).find(([a,b])=>a<=t&&t<=b);
        out.push(Bk('text',{label:'Name',value:it.name,onChange:e=>c.mkItems(sc,items.map(q=>q===it?{...it,name:e.target.value.slice(0,60)||'Target'}:q))}));
        (it.lost||[]).slice(0,8).forEach(([a,b])=>out.push(button('Lost for '+(b-a).toFixed(1)+' s · go there',()=>c.mkSeek(sc,(a+b)/2))));
        out.push(note(hole?'Lost here. Drag the frame onto the target, or accept it when the target is not in the picture.':'Wrong somewhere? Go there and drag the frame onto the target.'));
        if(hole)out.push(button('It is not in the picture here',()=>c.mkItems(sc,items.map(q=>{if(q!==it)return q;const n={...it,lost:it.lost.filter(z=>z!==hole)};if(!n.lost.length)delete n.lost;return n}))));
        if(!s.maskJob)out.push(button('Track again from here',()=>c.mkTrack(null,it.kind,it.id)));
        out.push(button('Blur it',()=>c.mkBlur(sc,it,'blur')),button('Pixelate it',()=>c.mkBlur(sc,it,'pixelate')),button('Add a name tag',()=>c.mkLabel(sc,it,false)),button('Add an arrow',()=>c.mkLabel(sc,it,true)));
        const z=sc.tracked.zoom?.item===it.id?sc.tracked.zoom.amount:1;out.push(N('Zoom on it',z*100,100,400,5,'%',100,v=>c.mkItems(sc,items,{zoom:v>100?{item:it.id,amount:lim(v/100,1,5)}:undefined})))}}
    stick();if(kind==='image'&&!targets.length)out.push(note('A picture can stick to something tracked in a video clip.'))}
  else{const b=sc.stab||{};
    if(kind==='video'){if(b.path)out.push(switchOf('Steady',b.on!==false,v=>c.mkStab(sc,{on:v})),N('Strength',b.strength==null?50:b.strength,0,100,1,'%',50,v=>c.mkStab(sc,{strength:lim(v,0,100)})),N('Zoom',(b.zoom||corrections(b,sizeOf(c,sc).w/sizeOf(c,sc).h).zoom)*100,100,200,1,'%',0,v=>c.mkStab(sc,{zoom:v>=100?lim(v/100,1,2):undefined})),note('The zoom hides the moving edges. Double-click it for as much as is needed.'));
      if(!s.maskJob)out.push(button(b.path?'Measure the camera again':'Steady this clip',()=>c.mkMeasure({what:'camera'},(now,job)=>{c.mkPut(now,{stab:job.item});c.toast('Steadied')})))}
    out.push(N('Denoise',b.denoise||0,0,100,1,'%',0,v=>c.mkStab(sc,{denoise:lim(v,0,100)})));if(kind==='video')out.push(N('Remove flicker',b.deflicker||0,0,100,1,'%',0,v=>c.mkStab(sc,{deflicker:lim(v,0,100)})));out.push(N('Sharpen',b.sharpen||0,0,100,1,'%',0,v=>c.mkStab(sc,{sharpen:lim(v,0,100)})),note('Noise, flicker and sharpness show in the export, not in this preview.'))}
  return out}
E.rightTab({key:'masks',glyph:'◌',label:'Mask',title:'Mask',kinds:['video','image','text'],after:'effects',blocks});
})();
