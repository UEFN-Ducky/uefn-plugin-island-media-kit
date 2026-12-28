/* Speed ramps, reverse and freeze (Speed ramps). Plugs in through ui/ext.js.

   What a clip stores; a field at its default is left out:
     rev   true                      plays from out to in
     ramp  [{t, v, e}]               t: source seconds, v: times the clip's speed, e: the way to the next point, 'smooth', 'hold' (jump) or straight
     hold  [{t, d}]                  the picture at source second t stands still for d seconds
     sampling                        slow parts in the export: 'blend' or 'flow' instead of whole frames
   Everything is tied to the source, so a trim or a split never moves the curve over the footage.
   Between two points the speed runs straight over the source: the time that takes, and where the source is after
   a given time, are exact formulas. A smooth stretch is SMOOTH straight ones. */
(()=>{
'use strict';
const SMOOTH=16,EDGE=.001,GAP=.02,LO=.1,HI=10,SPEED=[.05,100],r4=n=>Math.round(n*1e4)/1e4,lim=(v,a,b)=>Math.max(a,Math.min(b,v));
const retimed=c=>c.kind!=='text'&&!!(c.rev||c.ramp?.length||c.hold?.length);

// ---------- the clock ----------
// The curve over the whole source: [from, to, speed at from, speed at to], in source order.
function curve(c){const R=[...(c.ramp||[])].sort((a,b)=>a.t-b.t),out=[],sp=c.speed||1,v=q=>lim(sp*q,...SPEED);if(!R.length)return[[-Infinity,Infinity,v(1),v(1)]];
 out.push([-Infinity,R[0].t,v(R[0].v),v(R[0].v)]);
 for(let i=0;i+1<R.length;i++){const a=R[i],b=R[i+1],n=a.e==='smooth'?SMOOTH:1,at=u=>v(a.v+(b.v-a.v)*(n>1?u*u*(3-2*u):u));if(!(b.t>a.t))continue;
  if(a.e==='hold')out.push([a.t,b.t,v(a.v),v(a.v)]);else for(let k=0;k<n;k++)out.push([a.t+(b.t-a.t)*k/n,a.t+(b.t-a.t)*(k+1)/n,at(k/n),at((k+1)/n)])}
 const z=R[R.length-1];out.push([z.t,Infinity,v(z.v),v(z.v)]);return out}
const mix=([a,b,va,vb],s)=>va===vb?va:va+(vb-va)*(s-a)/(b-a);
const speedAt=(c,s)=>{const q=curve(c);return mix(q.find(x=>s<x[1])||q[q.length-1],s)};
const took=(len,va,vb)=>{const x=Math.log(vb/va);return len/va*(Math.abs(x)<1e-9?1:x/Math.expm1(x))};
// What plays, in playing order: {p: seconds into the clip, d: how long, a, b: source from and to, va, vb: speed there}; va 0 stands still.
const known=new WeakMap();
function pieces(c){const got=known.get(c);if(got&&got.key===c.in+'|'+c.out+'|'+c.speed+'|'+!!c.rev&&got.ramp===c.ramp&&got.hold===c.hold)return got.list;
 const holds=(c.hold||[]).filter(h=>h.d>0&&h.t>=c.in-1e-6&&h.t<=c.out+1e-6).map(h=>({t:lim(h.t,c.in,c.out),d:h.d})).sort((x,y)=>x.t-y.t),list=[],still=h=>list.push({a:h.t,b:h.t,va:0,vb:0,d:h.d});let n=0;
 for(const q of curve(c)){let a=Math.max(q[0],c.in);const b=Math.min(q[1],c.out);if(!(b>a))continue;
  const run=(x,y)=>{if(y>x){const va=mix(q,x),vb=mix(q,y);list.push({a:x,b:y,va,vb,d:took(y-x,va,vb)})}};
  while(n<holds.length&&holds[n].t<b){run(a,holds[n].t);a=holds[n].t;still(holds[n++])}run(a,b)}
 while(n<holds.length)still(holds[n++]);
 if(c.rev){list.reverse();for(const q of list)[q.a,q.b,q.va,q.vb]=[q.b,q.a,q.vb,q.va]}
 let p=0;for(const q of list){q.p=p;p+=q.d}
 known.set(c,{key:c.in+'|'+c.out+'|'+c.speed+'|'+!!c.rev,ramp:c.ramp,hold:c.hold,list});return list}
const length=c=>{const l=pieces(c),q=l[l.length-1];return q?q.p+q.d:0};
const pieceAt=(c,p)=>{const l=pieces(c);let a=0,b=l.length-1;while(a<b){const m=(a+b+1)>>1;if(l[m].p<=p)a=m;else b=m-1}return l[a]};
// How fast the speed itself changes in a piece (per second of the clip).
const bend=q=>q.a===q.b?0:(q.vb-q.va)/Math.abs(q.b-q.a);
function source(c,p){const q=pieceAt(c,p);if(!q)return c.in;const u=lim(p-q.p,0,q.d),k=bend(q),go=Math.abs(k)<1e-9?q.va*u:q.va*Math.expm1(k*u)/k;return q.b>=q.a?Math.min(q.b,q.a+go):Math.max(q.b,q.a-go)}
// Speed at p; below zero while it runs backwards, 0 while it stands still.
function rate(c,p){const q=pieceAt(c,p);if(!q||!q.va)return 0;return q.va*Math.exp(bend(q)*lim(p-q.p,0,q.d))*(c.rev?-1:1)}
// Seconds into the clip where source second s plays; at a freeze, where the freeze starts.
function when(c,s){for(const q of pieces(c)){const lo=Math.min(q.a,q.b),hi=Math.max(q.a,q.b);if(s<lo-1e-9||s>hi+1e-9)continue;if(!q.va)return q.p;const go=lim(Math.abs(s-q.a),0,hi-lo),k=bend(q);return q.p+Math.min(q.d,Math.abs(k)<1e-9?go/q.va:Math.log1p(k*go/q.va)/k)}
 return(s<c.in)!==!!c.rev?0:length(c)}

// ---------- edits ----------
// A clip with the patch; what is back at its default is not stored.
function put(c,patch){const n={...c,...patch};if(!n.rev)delete n.rev;if(n.sampling==='sharp')delete n.sampling;for(const k of ['ramp','hold'])if(!n[k]?.length)delete n[k];else if(patch[k])n[k]=patch[k].map(q=>({...q,t:r4(q.t)})).sort((a,b)=>a.t-b.t);return n}
// Cut at p seconds into the clip: [what plays before, what plays after]. A freeze that is cut goes on in the second one.
function cut(c,p){const s=lim(source(c,p),c.in+EDGE,c.out-EDGE),A=[],B=[];
 for(const h of c.hold||[]){if(h.t<c.in-1e-6||h.t>c.out+1e-6)continue;const at=when(c,h.t);if(at+h.d<=p+1e-6)A.push(h);else if(at>=p-1e-6)B.push(h);else{A.push({t:h.t,d:p-at});B.push({t:h.t,d:at+h.d-p})}}
 const a=c.rev?{in:s,out:c.out}:{in:c.in,out:s},b=c.rev?{in:c.in,out:s}:{in:s,out:c.out},fit=(L,q)=>L.map(h=>({...h,t:lim(h.t,q.in,q.out)}));
 return[put({...c,...a},{hold:fit(A,a)}),put({...c,...b},{hold:fit(B,b)})]}
// A new point keeps the curve as it is; the first one brings a point at each end with it.
function addPoint(c,t){const R=c.ramp?.length?c.ramp:[{t:c.in,v:1,e:'smooth'},{t:c.out,v:1,e:'smooth'}],near=R.findIndex(q=>Math.abs(q.t-t)<GAP);if(near>=0)return{ramp:R,i:near};
 const last=R.filter(q=>q.t<t).pop(),n={t:r4(t),v:r4(speedAt({...c,ramp:R},t)/(c.speed||1)),e:last?.e||'smooth'},ramp=[...R,n].sort((a,b)=>a.t-b.t);return{ramp,i:ramp.indexOf(n)}}
// Ready curves. The slow middle sits around `at` (source seconds).
function preset(c,id,at){const n=c.out-c.in,p=(t,v)=>({t:r4(t),v,e:'smooth'});if(id==='up')return[p(c.in,.5),p(c.out,2)];if(id==='down')return[p(c.in,2),p(c.out,.5)];if(id!=='slow')return[];
 const w=Math.min(1,n/4),m=lim(at,c.in+w,c.out-w);return[p(m-w,1),p(m-w*.3,.3),p(m+w*.3,.3),p(m+w,1)]}
window.IMKRetime={retimed,pieces,length,source,rate,when,speedAt,cut,addPoint,preset,put};

const EXT=window.IMKExt;if(!EXT)return;
EXT.timing({match:retimed,length,source,rate});

// ---------- the graph ----------
const yOf=v=>(1-Math.log(lim(v,LO,HI)/LO)/Math.log(HI/LO))*100,vOf=y=>LO*Math.pow(HI/LO,1-lim(y,0,100)/100),xOf=(c,t)=>{const f=(t-c.in)/(c.out-c.in)*100;return c.rev?100-f:f};
const times=v=>+(v<1?v.toFixed(2):v.toFixed(v<10?2:1))+'×';
const line=(n,x,y)=>Array.from({length:n+1},(_,i)=>x(i/n).toFixed(2)+','+y(i/n).toFixed(2)).join(' ');
const dot='position:absolute;width:12px;height:12px;margin:-6px 0 0 -6px;border-radius:50%;border:2px solid var(--fg);cursor:grab;pointer-events:auto;box-sizing:border-box;';
EXT.block('ramp',String.raw`<div data-ramp="1" sc-camel-on-mouse-down="{{ bk.onAdd }}" title="Click to add a point, drag it, double-click to remove it" style="position:relative;height:124px;background:var(--input-bg);border:1px solid var(--border);border-radius:3px;cursor:crosshair;user-select:none">
  <sc-for list="{{ bk.lines }}" as="g" hint-placeholder-count="0"><div style="position:absolute;left:0;right:0;top:{{ g.top }};height:1px;background:{{ g.bg }};pointer-events:none"><span style="position:absolute;right:4px;bottom:1px;font-family:var(--font-mono);font-size:9px;color:var(--muted)">{{ g.label }}</span></div></sc-for>
  <svg viewBox="0 0 100 100" preserveAspectRatio="none" style="position:absolute;inset:0;width:100%;height:100%;overflow:visible;pointer-events:none"><polyline points="{{ bk.path }}" style="fill:none;stroke:var(--accent);stroke-width:2px;vector-effect:non-scaling-stroke"></polyline></svg>
  <sc-for list="{{ bk.holds }}" as="q" hint-placeholder-count="0"><div title="{{ q.title }}" style="position:absolute;top:0;bottom:0;width:2px;margin-left:-1px;left:{{ q.left }};background:var(--blue);pointer-events:none"></div></sc-for>
  <sc-if value="{{ bk.hasHead }}"><div style="position:absolute;top:0;bottom:0;width:1px;left:{{ bk.head }};background:var(--fg);opacity:.6;pointer-events:none"></div></sc-if>
  <sc-for list="{{ bk.points }}" as="q" hint-placeholder-count="0"><div sc-camel-on-mouse-down="{{ q.onDown }}" sc-camel-on-double-click="{{ q.onRemove }}" title="{{ q.title }}" style="${dot}left:{{ q.left }};top:{{ q.top }};background:{{ q.bg }}"></div></sc-for>
</div>`);
EXT.block('rtrow',String.raw`<div style="display:flex;align-items:center;gap:8px;min-height:28px"><span style="flex:1;min-width:0;font-size:12px;color:var(--fg-dim);overflow:hidden;text-overflow:ellipsis;white-space:nowrap">{{ bk.name }}</span>
  <sc-for list="{{ bk.fields }}" as="f" hint-placeholder-count="0"><input value="{{ f.value }}" title="{{ f.title }}" aria-label="{{ f.title }}" inputmode="decimal" sc-camel-spell-check="false" sc-camel-on-focus="{{ f.onFocus }}" sc-camel-on-change="{{ f.onChange }}" sc-camel-on-blur="{{ f.onBlur }}" sc-camel-on-key-down="{{ f.onKey }}" style="font-family:var(--font-mono);font-size:11px;color:var(--fg);flex:0 0 58px;width:58px;min-width:0;text-align:right;background:var(--input-bg);border:1px solid var(--border);border-radius:3px;padding:3px 6px;outline:none" style-focus="border-color:var(--accent)"></sc-for>
  <button sc-camel-on-click="{{ bk.onRemove }}" title="Remove" aria-label="Remove" style="border:0;background:transparent;color:var(--muted);width:24px;height:24px;border-radius:3px;cursor:pointer;font:inherit;font-size:13px;padding:0" style-hover="color:var(--red)">×</button></div>`);
// On the clip itself: the sound in its new timing, freezes, the curve and, while the clip is selected, its points.
EXT.part('clip',String.raw`<sc-if value="{{ c.rt }}"><div style="position:absolute;inset:0;pointer-events:none">
  <sc-for list="{{ c.rt.waves }}" as="w" hint-placeholder-count="0"><div style="position:absolute;bottom:0;height:{{ c.rt.waveH }};left:{{ w.left }};width:{{ w.width }};background-image:{{ c.wave }};background-size:{{ w.size }};background-position:{{ w.pos }};background-repeat:no-repeat;transform:{{ w.flip }}"></div></sc-for>
  <sc-for list="{{ c.rt.holds }}" as="q" hint-placeholder-count="0"><div style="position:absolute;top:0;bottom:0;left:{{ q.left }};width:{{ q.width }};background:color-mix(in srgb, var(--blue) 35%, transparent)"></div></sc-for>
  <div style="position:absolute;left:0;right:0;top:22px;bottom:7px"><sc-if value="{{ c.rt.path }}"><svg viewBox="0 0 100 100" preserveAspectRatio="none" style="position:absolute;inset:0;width:100%;height:100%;overflow:visible"><polyline points="{{ c.rt.path }}" style="fill:none;stroke:var(--accent);stroke-width:2px;vector-effect:non-scaling-stroke"></polyline></svg></sc-if>
    <sc-for list="{{ c.rt.points }}" as="q" hint-placeholder-count="0"><div sc-camel-on-mouse-down="{{ q.onDown }}" sc-camel-on-double-click="{{ q.onRemove }}" title="{{ q.title }}" style="${dot}left:{{ q.left }};top:{{ q.top }};background:{{ q.bg }}"></div></sc-for></div>
</div></sc-if>`);

EXT.mixin(Base=>class extends Base{
 // Change how a clip runs. Clips behind it make room (with ripple on they close up again too, on tracks in sync as
 // well), its linked sound gets the same change, and markers over a clip of the main track stay on their picture.
 // `from`: the state a drag began with, so a drag always starts from there.
 rtSet(id,patch,from){this.setState(st=>{const base=from||st,o=base.clips.find(c=>c.id===id);if(!o)return null;
   const mate=c=>c.id===id||!!o.link&&c.link===o.link&&c.mediaId===o.mediaId&&!this.laneOf(c).lock,n=put(o,patch),L0=EXT.length(o),L1=EXT.length(n),end=o.start+L0,by=L1-L0;
   const clips=(st.ripple?this.shift(base.clips,st.lanes,o.track,end,by):base.clips).map(c=>mate(c)?put(c,patch):c),out={clips:this.resolve(clips)};
   if(o.track===this.mainId()&&(base.markers||[]).length)out.markers=base.markers.map(m=>m>=o.start&&m<end?r4(o.start+(retimed(n)?when(n,EXT.at(o,m-o.start)):(EXT.at(o,m-o.start)-n.in)/n.speed)):st.ripple&&m>=end?m+by:m);
   return out})}
 rtEdit(id,patch){if(!this.unlocked([id]).length)return;this.commitHistory();this.rtSet(id,patch)}
 rtPoint(id,i,patch){const c=this.state.clips.find(q=>q.id===id);if(!c?.ramp?.[i])return;this.rtEdit(id,{ramp:c.ramp.map((q,j)=>j===i?{...q,...patch}:q)})}
 rtRemove(id,i){const c=this.state.clips.find(q=>q.id===id);if(!c?.ramp)return;const ramp=c.ramp.filter((_,j)=>j!==i);this.setState({rtPt:null});this.rtEdit(id,{ramp:ramp.length<2?[]:ramp})}
 // Drag point i of the clip. where(event) gives {t: source second, y: height in the graph}. ramp: the points when one was just added.
 rtDrag(e,id,i,where,ramp){if(e.button)return;e.stopPropagation();e.preventDefault();const s=this.state,o=s.clips.find(c=>c.id===id);if(!o||this.laneOf(o).lock)return;
   this.commitHistory();const from={clips:s.clips,markers:s.markers},R=ramp||o.ramp;if(!R?.[i])return;this.setState({rtPt:{id,i}});if(ramp)this.rtSet(id,{ramp},from);
   const lo=Math.max(o.in,i>0?R[i-1].t+GAP:-Infinity),hi=Math.min(o.out,i+1<R.length?R[i+1].t-GAP:Infinity),sx=e.clientX,sy=e.clientY,t0=where(e).t,y0=yOf(R[i].v*(o.speed||1));let moved=false;
   const mv=ev=>{if(!moved&&Math.abs(ev.clientX-sx)<3&&Math.abs(ev.clientY-sy)<3)return;moved=true;const w=where(ev),by=w.y-where(e).y;let v=vOf(y0+by);if(!ev.shiftKey&&Math.abs(yOf(v)-yOf(1))<3)v=1;
    const t=hi>lo?lim(R[i].t+w.t-t0,lo,hi):R[i].t;this.rtSet(id,{ramp:R.map((q,j)=>j===i?{...q,t,v:r4(v/(o.speed||1))}:q)},from)};
   const up=()=>{window.removeEventListener('mousemove',mv);window.removeEventListener('mouseup',up)};window.addEventListener('mousemove',mv);window.addEventListener('mouseup',up)}
 rtInGraph(c,box){return ev=>{const f=(ev.clientX-box.left)/box.width;return{t:c.in+(c.rev?1-f:f)*(c.out-c.in),y:(ev.clientY-box.top)/box.height*100}}}
 // The source second under the playhead, or null when it is beside the clip.
 rtHere(c){const p=this.tNow-c.start;return p>=0&&p<EXT.length(c)?EXT.at(c,p):null}
 rtFreeze(id,d=1){const c=this.state.clips.find(q=>q.id===id);if(!c)return;const t=this.rtHere(c);if(t==null){this.toast('Move the playhead over this clip first');return}
   const H=c.hold||[],i=H.findIndex(h=>Math.abs(h.t-t)<GAP);this.rtEdit(id,{hold:i<0?[...H,{t,d}]:H.map((h,j)=>j===i?{...h,d:r4(h.d+d)}:h)})}
 // A typed number: written while it has the focus, checked when it is left.
 rtField(id,value,title,lo,hi,unit,set){const q=this.state.rtNum,mine=q&&q.id===id,raw=String(+value.toFixed(3));
   return{value:mine?q.text:raw+unit,title,onFocus:e=>{const el=e.currentTarget;this.setState({rtNum:{id,text:raw}});setTimeout(()=>{try{el.select()}catch(_){}},0)},onChange:e=>{const text=e.target.value;this.setState({rtNum:{id,text}})},
    onKey:e=>{if(e.key==='Enter')e.currentTarget.blur();else if(e.key==='Escape'){this.rtSkip=true;e.currentTarget.blur()}},
    onBlur:()=>{const now=this.state.rtNum,skip=this.rtSkip;this.rtSkip=false;this.setState({rtNum:null});if(skip||!now||now.id!==id||now.text===raw)return;const n=parseFloat(String(now.text).replace(',','.'));if(!Number.isFinite(n))return;const v=lim(n,lo,hi);if(v!==n)this.toast('Goes from '+(+lo.toFixed(2))+unit+' to '+(+hi.toFixed(2))+unit);set(v)}}}
 splitAt(ids,t){const hit=c=>ids.includes(c.id)&&t>c.start+.03&&t<c.start+EXT.length(c)-.03;if(!this.state.clips.some(c=>hit(c)&&retimed(c)))return super.splitAt(ids,t);
   this.edit(st=>({clips:this.resolve(st.clips.flatMap(c=>{if(!hit(c))return[c];const id=Math.random().toString(36).slice(2,9),q=(t-c.start)*c.speed+c.in,[a,b]=retimed(c)?cut(c,t-c.start):[{...c,out:q},{...c,in:q}];return[{...a,fadeOut:0},{...b,id,start:t,fadeIn:0,trans:'none'}]})),sel:[]}))}
 // Trimming follows the clip's own clock: the other end stays on its picture. A reversed clip starts at its out point.
 trimDown(c,side){if(!retimed(c))return super.trimDown(c,side);return e=>{if(e.button!==0)return;e.stopPropagation();e.preventDefault();const s=this.state;if(this.laneOf(c).lock||s.tool==='blade')return;this.setState({sel:[c.id],rOpen:true});
   this.commitHistory();const o={...c},base=s.clips,L0=length(o),end=o.start+L0,key=(side==='r')!==!!o.rev?'out':'in',m=this.md(o.mediaId),wide={...o,[key]:key==='in'?0:Math.max(o.out,m?.duration||o.out)},LW=length(wide);
   const same=base.filter(x=>x.track===o.track&&x.id!==o.id),prev=same.map(x=>x.start+EXT.length(x)).filter(x=>x<=o.start+1e-3).reduce((a,b)=>Math.max(a,b),0),next=same.filter(x=>x.start>=end-1e-3).reduce((a,x)=>Math.min(a,x.start),1e9),sx=e.clientX;let moved=false;
   const mv=ev=>{moved=true;const dt=(ev.clientX-sx)/this.state.pps,at=this.snapT((side==='r'?end:o.start)+dt,[o.id]);let want=side==='r'?at-o.start:end-at;if(!(side==='r'&&this.state.ripple))want=Math.min(want,side==='r'?next-o.start:end-prev);
    const s1=source(wide,side==='r'?lim(want,0,LW):lim(LW-want,0,LW)),n={...o,[key]:r4(key==='in'?Math.min(s1,o.out-.1):Math.max(s1,o.in+.1))},L1=length(n);if(side==='l')n.start=Math.max(0,end-L1);
    this.setState({snapX:at,clips:(side==='r'&&this.state.ripple?this.shift(base,this.state.lanes,o.track,end,L1-L0):base).map(x=>x.id===o.id?n:x)})};
   const up=()=>{window.removeEventListener('mousemove',mv);window.removeEventListener('mouseup',up);if(moved)this.setState(st=>({snapX:null,clips:this.resolve(st.clips)}))};window.addEventListener('mousemove',mv);window.addEventListener('mouseup',up)}}
 // The timeline row draws a clip at one speed; a retimed one gets its own pictures, sound and curve.
 laneVals(s,k){const out=super.laneVals(s,k);if(!s.clips.some(retimed))return out;const by=new Map(s.clips.filter(retimed).map(c=>[c.id,c]));
   for(const row of out.laneRows)row.clips=row.clips.map(v=>{const c=by.get(v.cid);return c?{...v,...this.rtClip(c,v,s)}:v});return out}
 rtClip(c,v,s){const m=this.md(c.mediaId),pps=s.pps,L=length(c),w=Math.max(6,L*pps),scr=s.scr||{sx:0,cw:3000},from=(scr.sx-scr.cw)/pps-c.start,to=(scr.sx+2*scr.cw)/pps-c.start,seen=q=>q.p+q.d>from&&q.p<to,list=pieces(c),px=n=>n.toFixed(2)+'px';
   const tiles=v.isFilm?v.tiles.map(t=>({...t,img:'url('+m.frames[lim(Math.floor(source(c,(parseFloat(t.left)+40)/pps)/m.duration*m.frames.length),0,m.frames.length-1)]+')'})):v.tiles;
   const waves=v.hasWave?list.filter(q=>q.va&&seen(q)&&q.d*pps>.5).map(q=>{const z=q.d*pps/Math.abs(q.b-q.a);return{left:px(q.p*pps),width:px(q.d*pps+.5),size:px(m.duration*z)+' 100%',pos:px(-Math.min(q.a,q.b)*z)+' 0',flip:c.rev?'scaleX(-1)':'none'}}):[];
   const sp=c.speed!==1&&!c.ramp?' · '+Math.round(c.speed*100)+'%':'',show=v.sel&&w>=60&&!this.laneOf(c).lock,where=ev=>{const q=ev.box;return{t:source(c,(ev.clientX-q.left)/pps),y:(ev.clientY-q.top)/q.height*100}};
   const flags=(m?.scenes||[]).filter(q=>q.flag&&q.end>c.in&&q.start<c.out).map(q=>{const a=when(c,Math.max(q.start,c.in)),b=when(c,Math.min(q.end,c.out));return{left:Math.min(a,b)*pps+'px',width:Math.abs(b-a)*pps+'px'}});
   return{tiles,flags,hasWave:false,sub:L.toFixed(1)+'s'+sp+(c.rev?' · reversed':'')+(c.ramp?' · ramp':''),rt:{waves,waveH:this.kindOf(c)==='audio'?'calc(100% - 18px)':v.waveH,holds:list.filter(q=>!q.va&&seen(q)).map(q=>({left:q.p*pps+'px',width:q.d*pps+'px'})),
    path:c.ramp?line(60,f=>f*100,f=>{const r=Math.abs(rate(c,f*L*.9999));return r?yOf(r):100}):'',
    points:c.ramp&&show?this.rtPoints(c,t=>lim(when(c,t)/L*100,800/w,100-800/w),e=>{const box=e.currentTarget.parentElement.getBoundingClientRect();return ev=>where({clientX:ev.clientX,clientY:ev.clientY,box})}):[]}}}
 // The points of a graph: x(source second) in percent, over(event) makes the drag's where().
 rtPoints(c,x,over){const cur=this.state.rtPt;return(c.ramp||[]).map((q,i)=>({q,i})).filter(({q})=>q.t>=c.in-1e-6&&q.t<=c.out+1e-6).map(({q,i})=>({left:x(q.t).toFixed(2)+'%',top:yOf(q.v*(c.speed||1)).toFixed(2)+'%',title:times(lim(q.v*(c.speed||1),...SPEED))+' · drag, double-click to remove',bg:cur&&cur.id===c.id&&cur.i===i?'var(--fg)':'var(--accent)',
   onDown:e=>this.rtDrag(e,c.id,i,over(e)),onRemove:e=>{e.stopPropagation();this.rtRemove(c.id,i)}}))}
 rtBlocks(s,c,k){const{Bk,S,SG}=k,L=EXT.length(c),here=this.rtHere(c),R=c.ramp||[],i=s.rtPt&&s.rtPt.id===c.id&&R[s.rtPt.i]?s.rtPt.i:-1,sp=c.speed||1,video=this.kindOf(c)==='video',box=e=>e.currentTarget.closest('[data-ramp]').getBoundingClientRect(),out=[];
   out.push(S('Speed','speed',25,400,5,100,'%',1),SG('Presets',[[.25,'0.25×'],[.5,'0.5×'],[1,'1×'],[1.5,'1.5×'],[2,'2×'],[4,'4×'],[8,'8×'],[16,'16×']],this.isMixed('speed',1)?null:c.speed,v=>this.setNum({ids:s.sel,key:'speed',mult:100,unit:'%',step:5,def:1},()=>v)));
   out.push(Bk('ramp',{label:'Speed ramp',path:line(120,f=>f*100,f=>yOf(speedAt(c,c.in+(c.rev?1-f:f)*(c.out-c.in)))),lines:[4,2,1,.5,.25].map(v=>({top:yOf(v).toFixed(2)+'%',label:v+'×',bg:v===1?'var(--border-light)':'var(--border-subtle)'})),
     holds:(c.hold||[]).filter(h=>h.t>=c.in&&h.t<=c.out).map(h=>({left:xOf(c,h.t).toFixed(2)+'%',title:'Freeze'})),hasHead:here!=null,head:(here!=null?xOf(c,here):0).toFixed(2)+'%',
     points:this.rtPoints(c,t=>xOf(c,t),e=>this.rtInGraph(c,box(e))),
     onAdd:e=>{if(e.button)return;const w=this.rtInGraph(c,box(e)),a=addPoint(c,lim(w(e).t,c.in,c.out));this.rtDrag(e,c.id,a.i,w,a.ramp)}}));
   out.push(SG('',[['off','Off'],['slow','Slow-mo'],['up','Faster'],['down','Slower']],R.length?null:'off',id=>{this.setState({rtPt:null});this.rtEdit(c.id,{ramp:preset(c,id,here!=null?here:(c.in+c.out)/2)})}));
   if(i>=0){const q=R[i],lo=Math.max(c.in,i?R[i-1].t+GAP:c.in),hi=Math.min(c.out,i+1<R.length?R[i+1].t-GAP:c.out),key=c.id+'.p'+i,a=when(c,lo),b=when(c,hi);
    out.push(Bk('rtrow',{name:'Point '+((c.rev?R.length-1-i:i)+1),fields:[this.rtField(key+'t',when(c,q.t),'Seconds into the clip',Math.min(a,b),Math.max(a,b),'s',p=>this.rtPoint(c.id,i,{t:source(c,p)})),this.rtField(key+'v',lim(q.v*sp,...SPEED),'Speed at this point',...SPEED,'×',v=>this.rtPoint(c.id,i,{v:r4(v/sp)}))],onRemove:()=>this.rtRemove(c.id,i)}));
    const j=c.rev?i-1:i;if(j>=0&&j<R.length-1)out.push(SG('To the next point',[['smooth','Smooth'],['linear','Straight'],['hold','Jump']],R[j].e||'linear',e=>this.rtPoint(c.id,j,{e})))}
   out.push(SG('Direction',[[false,'Forward'],[true,'Reversed']],!!c.rev,rev=>this.rtEdit(c.id,{rev})));
   if(video){out.push(SG('Slow parts in the export',[['sharp','Sharp'],['blend','Blended'],['flow','Calculated']],c.sampling||'sharp',sampling=>this.rtEdit(c.id,{sampling})));
    if(c.sampling)out.push(Bk('note',{text:c.hold?.length?'A clip with a freeze keeps whole frames.':c.sampling==='flow'?'Slow to export. Can smear around HUD text, particles, cuts and fast edges.':'Mixes two frames where there is none in between.'}));
    out.push(Bk('button',{label:'Freeze',text:'Freeze here for 1 s',onClick:()=>this.rtFreeze(c.id)}));
    (c.hold||[]).forEach((h,n)=>{if(h.t<c.in-1e-6||h.t>c.out+1e-6)return;const all=c.hold;out.push(Bk('rtrow',{name:'At '+when(c,h.t).toFixed(2)+'s',fields:[this.rtField(c.id+'.h'+n,h.d,'How long the picture stands still',.05,600,'s',d=>this.rtEdit(c.id,{hold:all.map((x,j)=>j===n?{...x,d:r4(d)}:x)}))],onRemove:()=>this.rtEdit(c.id,{hold:all.filter((_,j)=>j!==n)})}))})}
   out.push(Bk('note',{text:'Clip length on timeline: '+L.toFixed(2)+'s.'+(c.rev?' The preview plays reversed clips without sound.':'')}));return out}
});
EXT.rightTab({key:'speed',glyph:'»',label:'Speed',kinds:['video','audio'],blocks:(c,s,clip,k)=>c.rtBlocks(s,clip,k)});
})();
