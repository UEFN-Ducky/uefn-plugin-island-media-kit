/* Transitions between two clips (Transitions). Plugs in through ui/ext.js.
   transAlign start, center or end lays both clips over their cut with footage they had cut off; the sums are those of
   backend/transitions/plan.py, and the curves and directions those of look.py. Without it a transition is as before. */
(()=>{
'use strict';
const EXT=window.IMKExt;if(!EXT)return;
const ALIGNS=['start','center','end'],DIPS=['dipBlack','dipWhite'],TOUCH=.05,ROOM=.06,FREE=3600,OUT=['push','whip','pixelate'];
const VEC={left:[-1,0],right:[1,0],up:[0,-1],down:[0,1]};
const NATURAL={slide:'left',push:'left',whip:'left',slideRight:'right',slideUp:'up',slideDown:'down',wipe:'right',wipeDown:'down',wipeLeft:'left',wipeUp:'up',split:'right',diagonal:'right',clock:'right'};
const MOVES=['slide','push','whip','slideRight','slideUp','slideDown'],LINEAR=['wipe','wipeDown','wipeLeft','wipeUp'],SOFT=[...LINEAR,'split','diagonal','clock','iris'],FADES=['cross','zoom','pixelate','zoomOut','spin','blurDissolve'];
const FIELDS=['transAlign','transDir','transEase','transSoft','transAudio'];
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

const rate=media=>{for(const m of media||[])if(m.kind==='video'&&m.fps){const[a,b]=String(m.fps).split('/').map(Number),v=b?a/b:a;if(v>0&&Number.isFinite(v))return v}return 30};
window.IMKTransitions={cuts,widen,gain,curve,rate,aligned};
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
    let look=null;
    if(c._exit&&p>=c._exit.at&&!tr)look={leave:true,name:c._exit.name,dir:c._exit.transDir,mode:c._exit.transEase,k:lim((p-c._exit.at)/c._exit.d,0,1)};
    else if((tr==='pushPrev'||tr==='whipPrev'||tr==='pixelPrev')){const next=this.state.clips.find(q=>q!==c&&q.track===c.track&&Math.abs(end(c)-q.start)<TOUCH);
      if(next&&styled(next))look={leave:true,name:tr.replace('Prev','').replace('pixel','pixelate'),dir:next.transDir,mode:next.transEase,k}}
    else if(tr&&!DIPS.includes(tr)&&styled(c))look={name:tr,dir:c.transDir,mode:c.transEase,soft:c.transSoft,k};
    if(!look)return super.composite(x,c,p,a,W,H,tr,k,to,ko);
    if(a<=.001)return;
    const L=this.layer,lx=L.getContext('2d');lx.setTransform(1,0,0,1,0,0);lx.globalAlpha=1;lx.globalCompositeOperation='source-over';lx.filter='none';lx.clearRect(0,0,W,H);
    if(!this.renderClip(lx,c,p,W,H))return;EXT.paint('placed',c,lx,c,{W,H,p},this);
    const n=look.name,q=look.k,e=curve(q,look.mode,n==='whip'?5:3),d=VEC[way(n,look.dir)]||[0,0],min=Math.min(W,H)/24,block=Math.max(4,Math.round(min));
    if(n==='pixelate'&&q<1)this.pixelateLayer(L,W,H,q<.6?block:Math.max(2,Math.floor(block/3)));
    if(!look.leave&&SOFT.includes(n))reveal(lx,n,look.dir,look.soft,e,W,H);
    x.save();x.globalCompositeOperation=c.blend||'source-over';let al=a;if(to==='cross'||to==='pixelate')al*=1-ko;
    if(look.leave){if(n!=='pixelate')x.translate(d[0]*e*W,d[1]*e*H)}
    else{if(FADES.includes(n))al*=look.mode?e:q;if(MOVES.includes(n))x.translate(-d[0]*(1-e)*W,-d[1]*(1-e)*H);
      if(n==='whip'&&q<.7)x.filter='blur(6px)';if(n==='blurDissolve')x.filter='blur('+((1-q)*10).toFixed(2)+'px)';
      if(n==='zoom'||n==='zoomOut'||n==='spin'){const z=n==='zoomOut'?1.5-.5*e:.6+.4*e;x.translate(W/2,H/2);if(n==='spin')x.rotate(-(1-e)*Math.PI/2);x.scale(z,z);x.translate(-W/2,-H/2)}}
    x.globalAlpha=lim(al,0,1);x.drawImage(L,0,0);x.restore()}
});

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
  const rows=[edge,k.Bk('tiles',{min:'68px',items:k.trTiles}),k.S('Blend length','transDur',.1,2,.05,1,'s',.5)];
  if(name==='none')return[...rows,k.Bk('note',{text:'Blends from the clip before. On the first clip it is the intro, from black.'})];
  rows.push(k.SG('Place on the cut',[['','Hold last frame'],['start','Start'],['center','Centre'],['end','End']],clip.transAlign||'',v=>put({transAlign:v})),k.Bk('note',{text:fitNote(c,clip)}));
  const ways=name==='diagonal'?[['','Default'],['left','Left'],['up','Up']]:name==='clock'?[['','Clockwise'],['left','Counter']]:name==='split'?[['','Sideways'],['up','Up and down']]:MOVES.includes(name)||LINEAR.includes(name)?[['','Default'],['left','Left'],['right','Right'],['up','Up'],['down','Down']]:null;
  if(ways)rows.push(k.SG('Direction',ways,clip.transDir||'',v=>put({transDir:v})));
  if(!DIPS.includes(name))rows.push(k.SG('Speed curve',[['','Default'],['linear','Even'],['in','Slow start'],['out','Slow end'],['inOut','Both']],clip.transEase||'',v=>put({transEase:v})));
  if(SOFT.includes(name))rows.push(k.S('Soft edge','transSoft',0,100,1,100,'%',0));
  if(aligned(clip))rows.push(k.SG('Sound',[['','Crossfade'],['linear','Even fade'],['cut','Change at the cut']],clip.transAudio||'',v=>put({transAudio:v})));
  return rows}});
if(typeof LIMITS!=='undefined')LIMITS.transSoft=[0,1];
})();
