/* Trim tools, source view, J K L and your own shortcuts (Timeline screen). Plugs in through ui/ext.js.

   IMKTrim is the same maths as backend/edit/ops: trims by `by` timeline seconds, putting footage in and cutting
   a clip. It takes {clips, lanes, media, seqs} and answers {clips, applied, limited, ids}; nothing is changed in place.
   Linked picture and sound change together unless `alone`. What changes the structure (groups, links, detached
   sound, videos inside videos, adjustment clips) goes through imk_edit_ops itself. */
(()=>{
'use strict';
const EXT=window.IMKExt,FRAME=1/30,NEAR=1e-3,ENDLESS=1e9,lim=(v,a,b)=>Math.max(a,Math.min(b,v)),r4=v=>Math.round(v*1e4)/1e4,newId=()=>Math.random().toString(36).slice(2,9);
const len=c=>EXT.length(c),end=c=>c.start+len(c),timed=(st,c)=>{if(c.kind==='seq')return{duration:Math.max(0,...((st.seqs||[]).find(q=>q.id===c.seqId)?.clips||[]).map(q=>end(q)))};const m=(st.media||[]).find(q=>q.id===c.mediaId);return m&&(m.kind==='video'||m.kind==='audio')?m:null};
const stop=text=>{throw Error(text)},plain=c=>c.rev||c.ramp?.length||c.hold?.length?stop('This clip has a ramp, reverse or freeze. Take that off to change its edges.'):c;
const synced=st=>new Set(st.lanes.filter(l=>l.sync&&!l.lock).map(l=>l.id));
const held=(st,c)=>st.lanes.find(l=>l.id===c.track)?.lock?stop('This track is locked'):c,mates=(st,c,alone)=>alone?[held(st,c)]:TOGETHER(st.clips,[c.id],false).map(id=>held(st,st.clips.find(q=>q.id===id)));
const shift=(clips,tracks,from,by)=>DISPLACE(clips,c=>tracks.has(c.track)&&c.start>=from-NEAR?by:0);
const around=(st,c)=>{const same=st.clips.filter(q=>q.track===c.track&&q.id!==c.id);return[same.find(q=>Math.abs(end(q)-c.start)<=NEAR),same.find(q=>Math.abs(q.start-end(c))<=NEAR)]};
const headRoom=(st,c)=>[timed(st,c)?-c.in/c.speed:-ENDLESS,len(c)-FRAME],tailRoom=(st,c)=>{const m=timed(st,c);return[FRAME-len(c),m?(m.duration-c.out)/c.speed:ENDLESS]};
// A picture or a title has no footage before it: only its length changes.
const head=(st,c,by)=>timed(st,c)?{...c,in:Math.max(0,c.in+by*c.speed)}:{...c,out:c.out-by*c.speed};
const tail=(st,c,by)=>{const m=timed(st,c),out=c.out+by*c.speed;return{...c,out:m?Math.min(out,m.duration):out}};
const within=(by,rooms)=>Math.min(Math.max(by,Math.min(0,Math.max(...rooms.map(r=>r[0])))),Math.max(0,Math.min(...rooms.map(r=>r[1]))));
// Clips by id, changed one after the other.
const change=(clips,rows)=>{const now=new Map(clips.map(c=>[c.id,c]));for(const [id,fn] of rows)now.set(id,fn(now.get(id)));return clips.map(c=>now.get(c.id))};
const TRIM={
 ripple(st,c,by,edge,alone){plain(c);const at=edge==='in'?q=>q.start:end,rows=mates(st,c,alone).filter(q=>Math.abs(at(q)-at(c))<=NEAR).map(plain),v=within(by,rows.map(q=>(edge==='in'?headRoom:tailRoom)(st,q))),after=new Map([...synced(st)].map(t=>[t,end(c)]));
  for(const q of rows)after.set(q.track,end(q));const grown=edge==='in'?-v:v,moved=DISPLACE(st.clips,q=>after.has(q.track)&&q.start>=after.get(q.track)-NEAR?grown:0,rows.map(q=>q.id));
  return{v,clips:change(moved,rows.map(q=>[q.id,x=>(edge==='in'?head:tail)(st,x,v)])),ids:[c.id]}},
 // What touches the cut on the track of a linked clip belongs to the same cut.
 roll(st,a,by,edge,alone){plain(a);const b=around(st,a)[1];if(!b)stop('No clip touches this edge');const at=end(a),own=x=>[x.id,plain(held(st,x))],ends=new Map(mates(st,a,alone).filter(x=>Math.abs(end(x)-at)<=NEAR).map(own)),starts=new Map(mates(st,b,alone).filter(y=>Math.abs(y.start-at)<=NEAR).map(own));
  for(const x of [...ends.values()]){const y=around(st,x)[1];if(y)starts.set(...own(y))}for(const y of [...starts.values()]){const x=around(st,y)[0];if(x)ends.set(...own(x))}
  const rooms=[...[...ends.values()].map(x=>tailRoom(st,x)),...[...starts.values()].map(y=>headRoom(st,y))];
  for(const x of ends.values())if(!around(st,x)[1])rooms.push([-ENDLESS,Math.min(ENDLESS,...st.clips.filter(y=>y.track===x.track&&y.start>at+NEAR).map(y=>y.start))-at]);
  for(const y of starts.values())if(!around(st,y)[0])rooms.push([Math.max(0,...st.clips.filter(x=>x.track===y.track&&end(x)<at-NEAR).map(x=>end(x)))-at,ENDLESS]);
  const v=within(by,rooms);return{v,clips:change(st.clips,[...[...ends.keys()].map(id=>[id,x=>tail(st,x,v)]),...[...starts.keys()].map(id=>[id,y=>{const n=head(st,y,v);return{...n,start:n.start+v}}])]),ids:[a.id,b.id]}},
 slip(st,c,by,edge,alone){plain(c);if(!timed(st,c))stop('A picture or title has no other footage to show');const rows=mates(st,c,alone).filter(q=>(q.mediaId||null)===(c.mediaId||null)).map(plain),v=within(by,rows.map(q=>[-q.in/q.speed,(timed(st,q).duration-q.out)/q.speed]));
  return{v,clips:change(st.clips,rows.map(q=>[q.id,x=>{const span=x.out-x.in,a=Math.min(Math.max(0,x.in+v*x.speed),timed(st,x).duration-span);return{...x,in:a,out:a+span}}])),ids:[c.id]}},
 slide(st,c,by,edge,alone){const jobs=[],rooms=[];for(const x of mates(st,c,alone)){const [l,r]=around(st,x),same=st.clips.filter(q=>q.track===x.track&&q.id!==x.id);
   rooms.push(l?tailRoom(st,plain(l)):[Math.max(0,...same.map(q=>end(q)).filter(t=>t<=x.start))-x.start,ENDLESS],r?headRoom(st,plain(r)):[-ENDLESS,Math.min(ENDLESS,...same.map(q=>q.start).filter(t=>t>=end(x)))-end(x)]);jobs.push([l,x,r])}
  const v=within(by,rooms),rows=[];for(const [l,x,r] of jobs){if(l)rows.push([l.id,q=>tail(st,q,v)]);if(r)rows.push([r.id,q=>{const n=head(st,q,v);return{...n,start:n.start+v}}]);rows.push([x.id,q=>({...q,start:Math.max(0,q.start+v)})])}
  return{v,clips:change(st.clips,rows),ids:[c.id]}}
};
function trim(st,op,id,by,edge='out',alone=false){const c=st.clips.find(q=>q.id===id);if(!c)stop('Select a clip first');held(st,c);const r=TRIM[op](st,c,by,edge,alone);if(st.clips.some((q,i)=>q!==r.clips[i]&&st.lanes.find(l=>l.id===q.track)?.lock))stop('This track is locked');return{clips:r.clips,ids:r.ids,applied:r.v,limited:Math.abs(r.v-by)>1e-6}}
// The animation from `off` seconds on, counted from there. A curved step that is cut through is followed with short straight ones.
function laterKeys(keys,off){if(!Array.isArray(keys)||!keys.length)return keys;const A=window.IMKAnim,OWN=['x','y','scale','rot','opacity'];
 // The values a key sets: x, scale… on a clip, the effect's own settings in an effect.
 const props=[...new Set(keys.flatMap(k=>Object.keys(k).filter(p=>p!=='t'&&typeof k[p]==='number')))].sort(),value=(p,t)=>OWN.includes(p)?A.value(keys,p,t):A.value(keys.filter(k=>p in k).map(k=>({t:k.t,ease:k.ease,x:k[p]})),'x',t);
 const build=steps=>{const rows=[];for(const p of props){const pts=keys.filter(k=>p in k);rows.push({t:0,[p]:r4(value(p,off))});
   pts.filter(k=>k.t>off).forEach((k,i)=>{let ease=k.ease;if(!i&&pts[0].t>off)ease=undefined;else if(!i&&ease&&ease!=='linear'){for(let j=1;j<=steps;j++){const at=(k.t-off)*j/(steps+1);rows.push({t:r4(at),[p]:r4(value(p,off+at))})}ease=undefined}
     rows.push({t:r4(k.t-off),[p]:k[p],...(ease?{ease}:{})})})}
  const merged=new Map();for(const row of rows){const key=row.t+'|'+(row.ease||'');merged.set(key,Object.assign(merged.get(key)||{},row))}return[...merged.values()].sort((a,b)=>a.t-b.t)};
 let rows;for(const steps of [11,7,3,1]){rows=build(steps);if(rows.length<=(A.MAX_KEYS||32))break}return rows}
// Both halves show what the clip showed.
function cut(c,at){plain(c);const off=at-c.start,src=c.in+off*c.speed,a={...c,out:src,fadeOut:0},b={...c,id:newId(),start:at,in:src,fadeIn:0,trans:'none'};if((a.transOut||'none')!=='none')a.transOut='none';
 // Picture and sound cut at the same moment stay partners; the two halves are no longer linked.
 if(c.link)b.link=SIG(c.link+'@'+Math.round(at*1000));
 if(b.anim?.length)b.anim=laterKeys(b.anim,off);
 if(Array.isArray(b.fx))b.fx=b.fx.filter(f=>!(f.end>0&&f.end<=off)).map(f=>({...f,...(f.end>0?{end:f.end-off}:{}),...(typeof f.start==='number'?{start:Math.max(0,f.start-off)}:{}),...(f.anim?.length?{anim:laterKeys(f.anim,off)}:{})}));return[a,b]}
const openAt=(clips,track,at)=>{const plays=c=>c.start<at-NEAR&&end(c)>at+NEAR,ids=TOGETHER(clips,clips.filter(c=>c.track===track&&plays(c)).map(c=>c.id),false);return clips.flatMap(c=>ids.includes(c.id)&&plays(c)?cut(c,at):[c])};
function carve(clips,track,from,to){return clips.flatMap(c=>{if(c.track!==track||c.start>=to-NEAR||end(c)<=from+NEAR)return[c];const out=[];let rest=c,id=c.id;if(c.start<from-NEAR){const [l,r]=cut(c,from);out.push(l);rest=r;id=r.id}if(end(rest)>to+NEAR)out.push({...cut(rest,to)[1],id});return out})}
// Footage onto a track: insert makes room, overwrite takes the place, append goes behind the last clip.
function put(st,how,clip){let clips=st.clips,c=clip;if(how==='insert')clips=shift(openAt(clips,c.track,c.start),new Set([c.track,...synced(st)]),c.start,len(c));else if(how==='overwrite')clips=carve(clips,c.track,c.start,end(c));
 else c={...c,start:Math.max(0,...clips.filter(q=>q.track===c.track).map(end))};return{clips:[...clips,c],id:c.id,end:end(c)}}
window.IMKTrim={trim,cut,put,laterKeys};
if(!EXT)return;

// ---------- shortcuts ----------
// [id, name, default keys, run, group]. The keys can be changed in the Shortcuts window.
const src=c=>c.state.srcView,ACTIONS=[
 ['play','Play or pause',['Space'],c=>c.togglePlay(),'Play'],['forward','Forward, again for faster',['L'],c=>c.shuttle(1),'Play'],['stop','Stop',['K'],c=>c.shuttle(0),'Play'],['back','Backward, again for faster',['J'],c=>c.shuttle(-1),'Play'],
 ['frameBack','One frame back',['ArrowLeft'],c=>c.stepBy(-FRAME),'Play'],['frameOn','One frame on',['ArrowRight'],c=>c.stepBy(FRAME),'Play'],['secBack','One second back',['Shift+ArrowLeft'],c=>c.stepBy(-1),'Play'],['secOn','One second on',['Shift+ArrowRight'],c=>c.stepBy(1),'Play'],
 ['prev','Previous cut',['ArrowUp'],c=>c.prevEdit(),'Play'],['next','Next cut',['ArrowDown'],c=>c.nextEdit(),'Play'],['home','Start',['Home'],c=>src(c)?c.srcSeek(0):c.seek(0),'Play'],['end','End',['End'],c=>src(c)?c.srcSeek(1e9):c.seek(c.dur()),'Play'],
 ['select','Select tool',['V'],c=>c.setTool('select'),'Tools'],['blade','Blade tool',['B'],c=>c.setTool('blade'),'Tools'],['ripple','Ripple tool',['R'],c=>c.setTool('ripple'),'Tools'],['roll','Roll tool',['E'],c=>c.setTool('roll'),'Tools'],['slip','Slip tool',['Y'],c=>c.setTool('slip'),'Tools'],['slide','Slide tool',['U'],c=>c.setTool('slide'),'Tools'],
 ['nudgeBack','Tool: one frame back',['Alt+ArrowLeft'],c=>c.trimKey(-1),'Tools'],['nudgeOn','Tool: one frame on',['Alt+ArrowRight'],c=>c.trimKey(1),'Tools'],['nudgeBack10','Tool: ten frames back',['Alt+Shift+ArrowLeft'],c=>c.trimKey(-10),'Tools'],['nudgeOn10','Tool: ten frames on',['Alt+Shift+ArrowRight'],c=>c.trimKey(10),'Tools'],
 ['cutStart','Ripple the start to the playhead',['Q'],c=>c.trimHere('in'),'Edit'],['cutEnd','Ripple the end to the playhead',['W'],c=>c.trimHere('out'),'Edit'],['split','Split',['S'],c=>c.split(),'Edit'],
 ['delete','Delete',['Delete','Backspace'],c=>c.kfIds?.().size?c.kfDelete():c.del(c.state.ripple),'Edit'],['deleteGap','Delete and close the gap',['Shift+Delete','Shift+Backspace'],c=>c.del(true),'Edit'],['duplicate','Duplicate',['Ctrl+D'],c=>c.dup(),'Edit'],
 ['group','Group',['Ctrl+G'],c=>c.groupSel(true),'Edit'],['ungroup','Ungroup',['Ctrl+Shift+G'],c=>c.groupSel(false),'Edit'],
 ['link','Link picture and sound',['Alt+L'],c=>c.linkSel(true),'Edit'],['unlink','Unlink',['Alt+Shift+L'],c=>c.linkSel(false),'Edit'],['detach','Detach the sound',['Alt+D'],c=>c.detachSound(),'Edit'],['nest','Make a nested video',['Alt+N'],c=>c.nestSel(),'Edit'],['openNested','Open the nested video',['Enter'],c=>c.nestOpen(c.selClip()),'Edit'],['adjustment','Add an adjustment clip',['Alt+A'],c=>c.addAdjustment(),'Edit'],['marker','Add a marker',['M'],c=>c.addMarker(),'Edit'],['title','Add a title',['T'],c=>c.addTitle(),'Edit'],
 ['in','In point',['I'],c=>src(c)?c.srcMark('in'):c.setIn(),'Edit'],['out','Out point',['O'],c=>src(c)?c.srcMark('out'):c.setOut(),'Edit'],['snap','Snapping',['N'],c=>c.setState({snap:!c.state.snap}),'Edit'],
 ['source','Source view of this frame',['F'],c=>c.srcToggle(true),'Source'],['insert','Insert the source',[','],c=>c.srcPut('insert'),'Source'],['overwrite','Overwrite with the source',['.'],c=>c.srcPut('overwrite'),'Source'],['append','Source to the end',['P'],c=>c.srcPut('append'),'Source'],
 ['keys','Shortcuts',['?'],c=>c.keysOpen(),'Source']].map(([id,name,keys,run,group])=>({id,name,keys,run,group}));
// What the panel does itself while its key was not changed. These always come from here.
const MINE=new Set(['play','forward','stop','back','frameBack','frameOn','secBack','secOn','home','end','ripple','roll','slip','slide','nudgeBack','nudgeOn','nudgeBack10','nudgeOn10','cutStart','cutEnd','group','ungroup','link','unlink','detach','nest','openNested','adjustment','in','out','source','insert','overwrite','append','keys']);
const combo=e=>{const k=e.key===' '?'Space':e.key.length===1?e.key.toUpperCase():e.key,sign=e.key.length===1&&!/[a-z0-9 ]/i.test(e.key);return[(e.ctrlKey||e.metaKey)&&'Ctrl',e.altKey&&'Alt',e.shiftKey&&!sign&&'Shift',k].filter(Boolean).join('+')};
const NAMES={ArrowLeft:'←',ArrowRight:'→',ArrowUp:'↑',ArrowDown:'↓',Delete:'Del',Backspace:'⌫'},shown=k=>k.split('+').map(q=>NAMES[q]||q).join(' ')||'+';
const TOOLS=[['ripple','⇥','Ripple: drag an edge, what follows moves along'],['roll','⇹','Roll: move a cut, the length stays'],['slip','⇆','Slip: show other footage in the same place'],['slide','⟷','Slide: move a clip, the ones beside it make room']];
const MODES=new Set(TOOLS.map(t=>t[0])),keyOf=(c,id)=>shown((c.keyMap[id]||ACTIONS.find(a=>a.id===id).keys)[0]||'');
for(const [id,glyph,title] of TOOLS)EXT.tool({key:'trim-'+id,glyph,title,side:'right',on:(c,s)=>s.tool===id,run:c=>c.setTool(id)});
EXT.tool({key:'group',glyph:'⛓',label:'Group',title:'Clips that are picked and moved together (Ctrl+G). Alt+click picks one alone.',side:'right',show:(c,s)=>s.sel.length>1||c.isGrouped(),on:c=>c.isGrouped(),run:c=>c.groupSel(!c.isGrouped())});
EXT.tool({key:'videos',glyph:'❐',title:'Put another video of this project into this one',side:'right',show:(c,s)=>(s.seqs||[]).length>1,run:c=>c.videoMenu()});
EXT.tool({key:'source',glyph:'▭',label:'Source',title:'Look through the footage, set in and out, then insert or overwrite',side:'right',on:(c,s)=>!!s.srcView,run:c=>c.srcToggle(false)});
EXT.tool({key:'shortcuts',glyph:'⌨',title:'Shortcuts',side:'right',run:c=>c.keysOpen()});

EXT.mixin(Base=>class extends Base{
  keyMap={};srcRef=React.createRef();srcMarks={};shut=0;
  keysReady=Promise.resolve().then(()=>IMK.host('data.get',{key:'panel.shortcuts'})).then(r=>{const v=r&&r.value;if(v&&typeof v==='object')for(const a of ACTIONS)if(Array.isArray(v[a.id]))this.keyMap[a.id]=v[a.id].filter(k=>typeof k==='string').slice(0,3)}).catch(()=>{});
  baseKey=this.onKey;baseToggle=this.togglePlay;basePause=this.pause;
  onKey=e=>{const s=this.state,tg=e.target;if(s.keysOpen){this.keysPress(e);return}
    if(!s.pid||s.tab!=='video'||s.exportOpen||s.atOpen||(tg&&((tg.tagName==='INPUT'&&tg.type!=='range')||tg.tagName==='TEXTAREA'||tg.tagName==='SELECT'||tg.isContentEditable)))return this.baseKey(e);
    if(e.key==='Escape'&&s.srcView){e.preventDefault();this.srcClose();return}
    const now=combo(e),a=ACTIONS.find(q=>(this.keyMap[q.id]||q.keys).includes(now));
    if(e.key==='Enter'&&tg?.tagName==='BUTTON')return;
    if(a&&(MINE.has(a.id)||this.keyMap[a.id])){e.preventDefault();a.run(this);return}
    // A key that was given away does nothing any more.
    if(!a&&ACTIONS.some(q=>this.keyMap[q.id]&&q.keys.includes(now))){e.preventDefault();return}
    return this.baseKey(e)};
  setTool(tool){this.setState({tool})}
  // The playhead an edit uses. While paused that is state.t: right after a jump the frame loop still has the old time in tNow.
  headAt(){return this.state.playing||this.shut?this.tNow:this.state.t}

  // ---------- J K L ----------
  togglePlay=()=>{if(this.state.srcView){this.srcPlay();return}if(this.shut){this.shuttle(0);return}this.baseToggle()};
  pause=quiet=>{this.starting=false;this.shutEnd();this.basePause(quiet)};
  shutEnd(){if(!this.shut)return;this.shut=0;cancelAnimationFrame(this.shutRaf);this.setState({shut:0})}
  // Each press doubles the speed, up to 8 times; the other direction starts at 1 again.
  shuttle(way){const v=this.state.srcView&&this.srcRef.current,on=v?this.shut||(v.paused?0:v.playbackRate):this.shut||(this.state.playing||this.starting?1:0),next=!way?0:way>0?(on>=1?Math.min(8,on*2):1):(on<=-1?Math.max(-8,on*2):-1);
    const going=this.state.playing||this.starting;this.shutEnd();this.starting=false;if(v){v.pause();v.playbackRate=1}else if(going&&next!==1)this.basePause();
    if(!next)return;if(v&&next>0){v.playbackRate=next;v.play().catch(()=>{});this.shut=next;this.setState({shut:next});return}
    if(!v&&next===1){this.starting=true;if(!this.state.playing)this.play();return}  // starting: pressed again before playing is drawn
    this.shut=next;this.setState({shut:next});let last=performance.now();const step=now=>{if(this.shut!==next)return;const dt=Math.min(.1,(now-last)/1000);last=now;if(this.state.tab!=='video'){this.shutEnd();return}
      if(v){const t=v.currentTime+dt*next;if(t<=0||this.srcRef.current!==v){if(t<=0)v.currentTime=0;this.shutEnd();return}if(!v.seeking)v.currentTime=t}
      else{const t=this.tNow+dt*next,stopAt=this.dur();if(t<=0||t>=stopAt){this.seek(t<=0?0:stopAt);this.shutEnd();return}this.seek(t)}this.shutRaf=requestAnimationFrame(step)};this.shutRaf=requestAnimationFrame(step)}
  stepBy(d){this.shutEnd();if(this.state.srcView)this.srcSeek(this.state.srcView.t+d);else this.seek(this.headAt()+d)}

  // ---------- trim tools ----------
  clipDown(c){const plainDown=super.clipDown(c);return e=>MODES.has(this.state.tool)&&!e.button&&!e.shiftKey&&!e.ctrlKey&&!e.metaKey?this.trimDrag(e,c,null):plainDown(e)}
  trimDown(c,side){const plainDown=super.trimDown(c,side);return e=>MODES.has(this.state.tool)&&!e.button?this.trimDrag(e,c,side):plainDown(e)}
  // What the tool does to this clip: a roll on a left edge belongs to the clip before it.
  trimJob(c,side){const op=this.state.tool;if(op==='ripple')return{op,id:c.id,edge:side==='l'?'in':'out'};if(op!=='roll'||side!=='l')return{op,id:c.id};
    const left=this.state.clips.find(q=>q.track===c.track&&q.id!==c.id&&Math.abs(cend(q)-c.start)<=NEAR);return left?{op,id:left.id}:null}
  trimDrag(e,c,side){e.stopPropagation();const s=this.state;if(!side){const b=e.currentTarget.getBoundingClientRect();side=e.clientX<b.left+b.width/2?'l':'r'}
    this.setState({sel:[c.id],trimEdge:side});if(this.laneOf(c).lock){this.toast('This track is locked');return}
    const job=this.trimJob(c,side);if(!job){this.toast('No clip touches this edge');return}
    const base={clips:s.clips,lanes:s.lanes,media:s.media,seqs:s.seqs},alone=e.altKey,a=s.clips.find(q=>q.id===job.id),x0=e.clientX,edges=job.op==='slide'?[a.start,cend(a)]:[job.edge==='in'?a.start:cend(a)];let moved=false;
    try{trim(base,job.op,job.id,0,job.edge,alone)}catch(error){this.toast(error.message);return}
    const mv=ev=>{const px=ev.clientX-x0;if(!moved&&Math.abs(px)<3)return;if(!moved){moved=true;this.commitHistory()}let by=px/this.state.pps,at=null;
      // Slipping pulls the footage along with the mouse: to the right shows what came before.
      if(job.op==='slip')by=-Math.round(by*30)/30;else{by=Math.round((edges[0]+by)*30)/30-edges[0];if(this.state.snap)for(const q of edges){const t=this.snapT(q+by,[c.id,job.id]);if(t!==q+by){by=t-q;at=t;break}}}
      const r=trim(base,job.op,job.id,by,job.edge,alone);this.guarded(()=>({clips:r.clips,snapX:at,cutView:this.cutFrames(r,job)}))};
    const up=()=>{window.removeEventListener('mousemove',mv);window.removeEventListener('mouseup',up);if(moved)this.setState(st=>({snapX:null,cutView:null,clips:this.resolve(st.clips)}))};
    window.addEventListener('mousemove',mv);window.addEventListener('mouseup',up)}
  // The two pictures that meet at the cut; for a slip, the first and last picture of the clip.
  cutFrames(r,job){const all=r.clips,c=all.find(q=>q.id===job.id),L=clen(c),same=all.filter(q=>q.track===c.track&&q.id!==c.id),before=same.find(q=>Math.abs(cend(q)-c.start)<=.05),after=same.find(q=>Math.abs(q.start-c.start-L)<=.05);
    const shot=(q,last,label)=>{if(!q)return{label,has:false,none:true,text:'Nothing',time:''};const m=this.md(q.mediaId),t=EXT.at(q,last?Math.max(0,clen(q)-FRAME):0),kind=this.kindOf(q),film=kind==='video'&&!!m?.url;return{label,none:!film&&kind!=='image',isFilm:film,isImage:kind==='image',src:m?.url||'',at:String(t),time:kind==='video'||kind==='audio'?tc(t):'',text:kind==='text'?(q.text||'Title').split('\n')[0]:kind==='adjust'?'Adjustment':(m||this.nested(q))?.name||''}};
    const pair=job.op==='slip'?[shot(c,false,'First'),shot(c,true,'Last')]:job.op==='slide'?[shot(before,true,'Before'),shot(after,false,'After')]:job.op==='ripple'&&job.edge==='in'?[shot(before,true,'Before'),shot(c,false,'After')]:[shot(c,true,'Before'),shot(after,false,'After')];
    const f=Math.round(r.applied*30);return{pair,note:(f>0?'+':'')+f+(Math.abs(f)===1?' frame':' frames')+(r.limited?' · no more footage or room':'')}}
  // The small players show the newest wanted moment, one seek at a time.
  cutSeek(){for(const v of document.querySelectorAll('video[data-cut]')){v.want=+v.getAttribute('data-at');if(!v.ready){v.ready=true;const go=()=>{if(v.readyState&&!v.seeking&&Math.abs(v.currentTime-v.want)>.005)v.currentTime=v.want};v.addEventListener('loadedmetadata',go);v.addEventListener('seeked',go);v.go=go}v.go()}}
  trimKey(frames){const s=this.state,c=this.selClip();if(!c){this.toast('Select a clip first');return}const by=frames*FRAME;
    if(!MODES.has(s.tool)){const ids=new Set(s.sel),first=Math.min(...s.clips.filter(q=>ids.has(q.id)).map(q=>q.start)),d=Math.max(by,-first);this.edit(st=>({clips:this.resolve(st.clips.map(q=>ids.has(q.id)?{...q,start:q.start+d}:q))}));return}
    const job=this.trimJob(c,s.trimEdge||'r');if(!job){this.toast('No clip touches this edge');return}this.trimRun(job,by)}
  trimRun(job,by){const s=this.state;let r;try{r=trim(s,job.op,job.id,by,job.edge)}catch(error){this.toast(error.message);return}
    this.edit(()=>({clips:this.resolve(r.clips),cutView:this.cutFrames(r,job)}));clearTimeout(this.cutTimer);this.cutTimer=setTimeout(()=>this.setState({cutView:null}),1500)}
  // Q and W: the start or the end of the clip under the playhead comes to the playhead, the rest moves along.
  trimHere(edge){const t=this.headAt(),s=this.state,over=s.clips.filter(c=>t>c.start+NEAR&&t<cend(c)-NEAR&&!this.laneOf(c).lock),c=over.find(q=>s.sel.includes(q.id))||over.find(q=>q.track===this.mainId())||over[0];if(!c){this.toast('Move the playhead over a clip first');return}
    this.trimRun({op:'ripple',id:c.id,edge},edge==='in'?t-c.start:t-cend(c));if(edge==='in')this.seek(c.start)}
  // A cut keeps the animation and the effects' own times on both halves.
  splitAt(ids,t){ids=TOGETHER(this.state.clips,ids,false);const hit=this.state.clips.filter(c=>ids.includes(c.id)&&t>c.start+.03&&t<cend(c)-.03);if(!hit.length||hit.some(c=>c.rev||c.ramp?.length||c.hold?.length))return super.splitAt(ids,t);
    this.edit(st=>({clips:this.resolve(st.clips.flatMap(c=>hit.some(h=>h.id===c.id)?cut(c,t):[c])),sel:[]}))}

  // ---------- groups, links, nested videos, adjustment clips: imk_edit_ops ----------
  // What is on screen is saved first, the edit is made there, and the result comes back as one step of this history.
  async editOps(action,payload={}){if(this.opsRun)return null;this.opsRun=true;const{pid,seqCur,sel}=this.state;
    try{this.pause();this.commitHistory();if(await this.save()!==true)return null;const r=await IMK.rpc('imk_edit_ops',{project_id:pid,sequence_id:seqCur,action,payload,context:{selection:sel,tNow:this.headAt()},expected_revision:0,origin_id:IMK.origin});
      if(this.state.pid!==pid)return null;this.myEdit=true;await IMK.projects.refresh(true);await new Promise(ok=>this.setState(st=>({sel:(r.selection||[]).filter(id=>st.clips.some(c=>c.id===id))}),ok));return r}
    catch(e){this.toast(e.message);return null}finally{this.opsRun=false}}
  commitHistory(source='you'){if(source==='ai'&&this.myEdit){this.myEdit=false;source='you'}return super.commitHistory(source)}
  isGrouped(){const s=this.state,c=s.clips.find(q=>q.id===s.sel[0]);return !!(c&&c.group)}
  isLinked(){return this.state.clips.some(c=>c.link&&this.state.sel.includes(c.id))}
  groupSel(on){const ids=this.state.sel;if(on&&ids.length<2){this.toast('Select two or more clips to group');return}if(!on&&!this.isGrouped()){this.toast('These clips are not grouped');return}return this.editOps(on?'group':'ungroup',{clip_ids:ids})}
  linkSel(on){const ids=this.state.sel;if(on&&ids.length<2){this.toast('Select a picture and its sound');return}if(!on&&!this.isLinked()){this.toast('These clips are not linked');return}return this.editOps(on?'link':'unlink',{clip_ids:ids})}
  hasSound(c){const m=c&&this.md(c.mediaId);return !!m&&!c.kind&&m.kind==='video'&&m.has_audio!==false&&!c.muted}
  detachSound(){const c=this.selClip();if(!this.hasSound(c)){this.toast('Select a video that has sound');return}return this.editOps('detach_sound',{clip_id:c.id})}
  nestSel(){const s=this.state;if(!s.sel.length){this.toast('Select clips first');return}const n=(s.seqs||[]).filter(q=>/^Nested video/.test(q.name||'')).length;return this.editOps('nest',{clip_ids:s.sel,name:'Nested video '+(n+1)})}
  // Over the picked clips, or five seconds from the playhead.
  addAdjustment(){const s=this.state,on=s.clips.filter(c=>s.sel.includes(c.id));return this.editOps('adjustment',on.length?{start:Math.min(...on.map(c=>c.start)),stop:Math.max(...on.map(cend))}:{start:this.headAt(),length:5})}
  nestOpen(c){const q=c&&this.nested(c);if(!q){this.toast('Select a nested video first');return}const s=this.state;this.setState({nestPath:[...(s.nestPath||[]),{id:s.seqCur,t:this.headAt(),child:q.id}],clipMenu:null});this.switchSeq(q.id)}
  nestUp(s=this.state){const p=(s.nestPath||[]).slice(-1)[0];return p&&p.child===s.seqCur&&(s.seqs||[]).some(q=>q.id===p.id)?p:null}
  nestBack(){const p=this.nestUp();if(!p)return;this.switchSeq(p.id);this.setState(st=>({nestPath:st.nestPath.slice(0,-1)}),()=>this.seek(p.t))}
  // Another video as one clip: in a free place it just goes there, otherwise what follows makes room.
  dropVideo(id,track,t){const s=this.state,q=(s.seqs||[]).find(x=>x.id===id);if(!q)return;if(id===s.seqCur){this.toast('This is the video you are in');return}const L=(q.clips||[]).reduce((a,c)=>Math.max(a,cend(c)),0),on=this.lane(track)?track:this.mainId(),free=!s.clips.some(c=>c.track===on&&c.start<t+L-NEAR&&cend(c)>t+NEAR);
    this.setState({clipMenu:null});return this.editOps(free?'overwrite':'insert',{sequence_id:id,at:t,track:on})}

  // ---------- the menu of a clip ----------
  openMenu(x,y,videos){this.setState({clipMenu:{x,y,videos}});const off=e=>{if(e.target.closest?.('[data-clip-menu]'))return;window.removeEventListener('mousedown',off,true);this.setState({clipMenu:null})};window.addEventListener('mousedown',off,true)}
  clipMenu(c){return e=>{e.preventDefault();e.stopPropagation();if(!this.state.sel.includes(c.id))this.setState({sel:this.mates([c.id])});this.openMenu(e.clientX,e.clientY,false)}}
  videoMenu(){const b=[...document.querySelectorAll('button')].find(q=>q.title.startsWith('Put another video'))?.getBoundingClientRect();this.openMenu(b?b.left:40,b?b.bottom+4:40,true)}
  menuRows(s){const c=this.selClip(),n=s.sel.length,row=(id,label,show=true)=>show&&{label,hint:keyOf(this,id),drag:false,onClick:()=>{this.setState({clipMenu:null});ACTIONS.find(a=>a.id===id).run(this)},onDrag:()=>{}};
    if(s.clipMenu.videos)return(s.seqs||[]).filter(q=>q.id!==s.seqCur).map(q=>({label:q.name||'Video',hint:fmtS((q.clips||[]).reduce((a,x)=>Math.max(a,cend(x)),0)),drag:true,onClick:()=>this.dropVideo(q.id,this.mainId(),this.headAt()),onDrag:e=>{e.dataTransfer.setData('text/plain','seq:'+q.id);e.dataTransfer.effectAllowed='copy'}}));
    return[row('openNested','Open the nested video',c?.kind==='seq'),row('split','Split at the playhead'),row('duplicate','Duplicate'),row('group','Group',n>1&&!this.isGrouped()),row('ungroup','Ungroup',this.isGrouped()),row('link','Link picture and sound',n>1&&!this.isLinked()),row('unlink','Unlink',this.isLinked()),row('detach','Detach the sound',this.hasSound(c)),row('nest','Make a nested video'),row('adjustment','Add an adjustment clip above'),row('delete','Delete'),row('deleteGap','Delete and close the gap')].filter(Boolean)}

  // ---------- source view ----------
  // here: the footage of this very frame. Otherwise what is picked in the media list comes first.
  srcToggle(here){const s=this.state,t=this.headAt();if(s.srcView&&!here){this.srcClose();return}const on=s.clips.filter(c=>c.mediaId&&t>=c.start-NEAR&&t<cend(c)),clip=on.find(c=>s.sel.includes(c.id))||on.find(c=>c.track===this.mainId())||on[0]||s.clips.find(c=>c.mediaId&&c.id===s.sel[0]);
    const m=(!here&&this.md(s.pickedMedia))||(clip&&this.md(clip.mediaId))||(s.media||[]).find(q=>q.kind!=='image');if(!m){this.toast('Import footage first');return}
    if(!m.url){this.toast('This file is not ready yet');return}this.pause();const at=clip&&clip.mediaId===m.id&&t>=clip.start&&t<cend(clip)?EXT.at(clip,t-clip.start):this.srcMarks[m.id]?.in||0;this.srcOpen(m,at)}
  srcOpen(m,t=0){const mark=this.srcMarks[m.id]||{},total=m.kind==='image'?5:m.duration||0;this.srcFirst=t;this.setState({srcView:{id:m.id,t,in:mark.in??0,out:mark.out??total,total}},()=>{const v=this.srcRef.current;if(v&&v.readyState)v.currentTime=t})}
  srcClose(){this.shutEnd();this.srcRef.current?.pause?.();this.setState({srcView:null})}
  srcPlay(){const v=this.srcRef.current;if(!v||!v.play)return;if(this.shut){this.shuttle(0);return}v.playbackRate=1;if(v.paused)v.play().catch(()=>{});else v.pause();this.setState({})}
  srcSeek(t){const q=this.state.srcView,v=this.srcRef.current;if(!q)return;t=lim(t,0,q.total);if(v&&v.readyState)v.currentTime=Math.min(t,Math.max(0,q.total-.001));this.setState({srcView:{...q,t}})}
  srcMark(which){const q=this.state.srcView,t=r4(this.srcRef.current?.readyState?this.srcRef.current.currentTime:q.t),n={...q,[which]:t};if(which==='in'&&n.out<=t+NEAR)n.out=q.total;if(which==='out'&&n.in>=t-NEAR)n.in=0;if(n.out-n.in<FRAME){this.toast('In and out are the same frame');return}this.srcMarks[q.id]={in:n.in,out:n.out};this.setState({srcView:n})}
  // The part between in and out goes to the playhead (or behind the last clip), on the picked clip's track when that fits.
  srcPut(how){const q=this.state.srcView,m=q&&this.md(q.id);if(!m){this.toast('Open the source view first');return}const s=this.state;let lanes=s.lanes,track=this.mainId();
    if(m.kind==='audio'){const below=lanes.slice(lanes.findIndex(l=>l.main)+1),used=new Set(s.clips.filter(c=>this.kindOf(c)==='audio').map(c=>c.track)),l=below.find(x=>used.has(x.id)&&!x.lock&&!x.vo);if(l)track=l.id;else{const n=this.mkLane();lanes=[...lanes,n];track=n.id}}
    if((lanes.find(l=>l.id===track)||{}).lock){this.toast('This track is locked');return}
    let r;try{r=put({clips:s.clips,lanes},how,{...CLIP0,id:newId(),mediaId:m.id,start:Math.max(0,this.headAt()),in:q.in,out:q.out,track})}catch(error){this.toast(error.message);return}
    this.edit(()=>({lanes,clips:this.resolve(r.clips),sel:[r.id]}));this.tNow=r.end;this.setState({t:r.end});this.toast(how==='insert'?'Inserted':how==='overwrite'?'Overwritten':'Added at the end')}
  srcBarDown=e=>{if(e.button)return;e.preventDefault();const b=e.currentTarget.getBoundingClientRect(),go=ev=>this.srcSeek((ev.clientX-b.left)/b.width*(this.state.srcView?.total||0));go(e);const up=()=>{window.removeEventListener('mousemove',go);window.removeEventListener('mouseup',up)};window.addEventListener('mousemove',go);window.addEventListener('mouseup',up)};

  // ---------- the shortcuts window ----------
  keysOpen(){this.pause();this.setState({keysOpen:true,keyCap:null,keyNote:''})}
  keysPress(e){const s=this.state;if(!s.keyCap){if(e.key==='Escape'){e.preventDefault();this.setState({keysOpen:false})}return}if(['Shift','Control','Alt','Meta'].includes(e.key))return;e.preventDefault();e.stopPropagation();e.target?.blur?.();
    if(e.key==='Escape'){this.setState({keyCap:null,keyNote:''});return}const k=combo(e),a=ACTIONS.find(q=>q.id===s.keyCap),other=ACTIONS.find(q=>q!==a&&(this.keyMap[q.id]||q.keys).includes(k));
    if(/^Ctrl\+(Shift\+)?[ZYACV]$/.test(k)){this.setState({keyNote:shown(k)+' stays with undo, select all, copy and paste.'});return}
    if(other)this.keyMap[other.id]=(this.keyMap[other.id]||other.keys).filter(q=>q!==k);this.keyMap[a.id]=[k];this.keysSave();this.setState({keyCap:null,keyNote:other?shown(k)+' was “'+other.name+'”. That has '+((this.keyMap[other.id][0]&&shown(this.keyMap[other.id][0]))||'no key')+' now.':''})}
  keysSave(){for(const a of ACTIONS)if(this.keyMap[a.id]&&this.keyMap[a.id].join()===a.keys.join())delete this.keyMap[a.id];Promise.resolve().then(()=>IMK.host('data.put',{key:'panel.shortcuts',value:{...this.keyMap}})).catch(()=>this.toast('Could not save the shortcuts'))}
});

const btn='border:0;border-radius:3px;height:28px;padding:0 10px;font:inherit;font-size:12px;font-weight:600;cursor:pointer;background:var(--btn-bg);color:var(--fg)',time='font-family:var(--font-mono);font-size:11px;color:var(--fg)';
EXT.part('previewOverlay',String.raw`<sc-if value="{{ cutOn }}"><div data-cut-view="1" style="position:absolute;inset:14px;z-index:3;display:flex;gap:6px;background:var(--bg);pointer-events:none">
  <sc-for list="{{ cutPair }}" as="q" hint-placeholder-count="0"><div style="position:relative;flex:1;min-width:0;display:flex;align-items:center;justify-content:center;background:var(--bg-panel);overflow:hidden">
    <sc-if value="{{ q.isFilm }}"><video data-cut="1" data-at="{{ q.at }}" src="{{ q.src }}" preload="auto" sc-camel-plays-inline="{{ true }}" style="width:100%;height:100%;object-fit:contain"></video></sc-if>
    <sc-if value="{{ q.isImage }}"><img alt="" src="{{ q.src }}" style="max-width:100%;max-height:100%;object-fit:contain"></sc-if>
    <sc-if value="{{ q.none }}"><span style="font-size:13px;color:var(--muted);padding:0 12px;text-align:center">{{ q.text }}</span></sc-if>
    <div style="position:absolute;top:8px;left:8px;display:flex;gap:6px;background:color-mix(in srgb, var(--bg) 80%, transparent);border-radius:3px;padding:3px 7px;font-size:11px;font-weight:600"><span>{{ q.label }}</span><span style="${time}">{{ q.time }}</span></div></div></sc-for>
  <div style="position:absolute;left:50%;bottom:10px;transform:translateX(-50%);background:var(--accent);color:var(--fg-inverse);border-radius:3px;padding:3px 9px;font-size:11px;font-weight:700;white-space:nowrap">{{ cutNote }}</div></div></sc-if>
<sc-if value="{{ srcOn }}" leave=""><div data-anim="screen" data-source="1" style="position:absolute;inset:0;z-index:3;display:flex;flex-direction:column;gap:8px;padding:10px 14px;background:var(--bg)">
  <div style="display:flex;align-items:center;gap:8px;font-size:12px"><span style="font-weight:700">Source</span><span style="flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;color:var(--fg-dim)">{{ srcName }}</span><button sc-camel-on-click="{{ onSrcClose }}" title="Back to the video (Esc)" aria-label="Close the source view" style="border:0;background:transparent;color:var(--fg-dim);font:inherit;font-size:16px;width:26px;height:26px;border-radius:3px;cursor:pointer;padding:0" style-hover="background:var(--bg-hover)">×</button></div>
  <div style="flex:1;min-height:0;display:flex;align-items:center;justify-content:center;background:var(--bg-panel);overflow:hidden">
    <sc-if value="{{ srcFilm }}"><video ref="{{ srcRef }}" src="{{ srcUrl }}" preload="auto" sc-camel-plays-inline="{{ true }}" sc-camel-on-loaded-metadata="{{ onSrcReady }}" sc-camel-on-time-update="{{ onSrcTime }}" sc-camel-on-play="{{ onSrcState }}" sc-camel-on-pause="{{ onSrcState }}" sc-camel-on-click="{{ onSrcPlay }}" style="width:100%;height:100%;object-fit:contain"></video></sc-if>
    <sc-if value="{{ srcImage }}"><img alt="" src="{{ srcUrl }}" style="max-width:100%;max-height:100%;object-fit:contain"></sc-if></div>
  <div data-source-bar="1" sc-camel-on-mouse-down="{{ onSrcBar }}" style="position:relative;height:18px;border-radius:3px;background:var(--bg-hover);cursor:ew-resize"><div style="position:absolute;top:0;bottom:0;left:{{ srcL }};width:{{ srcW }};background:color-mix(in srgb, var(--accent) 45%, transparent);border-radius:3px"></div><div style="position:absolute;top:-2px;bottom:-2px;width:2px;margin-left:-1px;left:{{ srcX }};background:var(--fg)"></div></div>
  <div style="display:flex;align-items:center;gap:6px;flex-wrap:wrap"><button sc-camel-on-click="{{ onSrcPlay }}" title="Play or pause" style="${btn}">{{ srcGlyph }}</button><span style="${time}">{{ srcT }}</span>
    <button sc-camel-on-click="{{ onSrcIn }}" title="In point" style="${btn}">[ In</button><button sc-camel-on-click="{{ onSrcOut }}" title="Out point" style="${btn}">] Out</button><span style="${time};color:var(--muted)">{{ srcLen }}</span><span style="flex:1"></span>
    <sc-for list="{{ srcPuts }}" as="b" hint-placeholder-count="3"><button sc-camel-on-click="{{ b.onClick }}" title="{{ b.title }}" style="${btn}">{{ b.label }}</button></sc-for></div></div></sc-if>
<sc-if value="{{ shutOn }}"><div data-shuttle="1" style="position:absolute;top:22px;right:22px;z-index:4;background:var(--accent);color:var(--fg-inverse);border-radius:3px;padding:3px 8px;font-size:11px;font-weight:700;pointer-events:none">{{ shutLabel }}</div></sc-if>`);
EXT.part('dialogs',String.raw`<sc-if value="{{ menuOn }}" leave=""><div data-anim="menu" data-clip-menu="1" role="menu" style="position:fixed;left:{{ menuX }};top:{{ menuY }};z-index:55;width:250px;max-height:60vh;overflow:auto;padding:4px;background:var(--card);border:1px solid var(--border);border-radius:4px;box-shadow:0 12px 32px color-mix(in srgb, var(--bg) 60%, transparent)"><sc-for list="{{ menuRows }}" as="q" hint-placeholder-count="0"><button role="menuitem" draggable="{{ q.drag }}" sc-camel-on-drag-start="{{ q.onDrag }}" sc-camel-on-click="{{ q.onClick }}" style="width:100%;height:28px;display:flex;align-items:center;gap:10px;border:0;border-radius:3px;padding:0 8px;background:transparent;color:var(--fg);font:inherit;font-size:12px;text-align:left;cursor:pointer" style-hover="background:var(--bg-hover)"><span style="flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap">{{ q.label }}</span><span style="font-family:var(--font-mono);font-size:10px;color:var(--muted)">{{ q.hint }}</span></button></sc-for></div></sc-if>`);
EXT.part('dialogs',String.raw`<sc-if value="{{ keysOn }}" leave=""><div data-anim="shade" sc-camel-on-click="{{ onKeysClose }}" style="position:fixed;inset:0;z-index:60;display:grid;place-items:center;background:color-mix(in srgb, var(--bg) 70%, transparent)"><div role="dialog" aria-label="Shortcuts" sc-camel-on-click="{{ stop }}" style="width:min(760px,94vw);max-height:86vh;display:flex;flex-direction:column;background:var(--card);border:1px solid var(--border);border-radius:4px;overflow:hidden">
  <div style="display:flex;align-items:center;gap:8px;padding:12px 16px;border-bottom:1px solid var(--border-subtle)"><b style="font-size:14px">Shortcuts</b><span style="flex:1;font-size:12px;color:var(--muted)">{{ keysHint }}</span><button sc-camel-on-click="{{ onKeysReset }}" style="${btn}">Reset all</button><button sc-camel-on-click="{{ onKeysClose }}" aria-label="Close" style="${btn}">Close</button></div>
  <div style="overflow:auto;padding:6px 16px 16px;columns:2 300px;column-gap:28px"><sc-for list="{{ keyGroups }}" as="g" hint-placeholder-count="4"><div style="break-inside:avoid-column"><div style="font-size:11px;font-weight:700;color:var(--muted);padding:12px 0 4px">{{ g.name }}</div><sc-for list="{{ g.rows }}" as="q" hint-placeholder-count="0"><div style="display:flex;align-items:center;gap:8px;min-height:28px;font-size:12px;break-inside:avoid"><span style="flex:1;min-width:0">{{ q.name }}</span><button data-shortcut="{{ q.id }}" sc-camel-on-click="{{ q.onClick }}" title="Click, then press the new keys" style="border:1px solid {{ q.border }};border-radius:3px;min-width:52px;height:24px;padding:0 8px;background:var(--input-bg);color:{{ q.color }};font-family:var(--font-mono);font-size:11px;cursor:pointer;white-space:nowrap">{{ q.keys }}</button></div></sc-for></div></sc-for></div>
</div></div></sc-if>`);
EXT.vals((c,s)=>{const q=s.srcView,m=q&&c.md(q.id),v=c.srcRef.current,pct=t=>(q&&q.total?lim(t/q.total*100,0,100):0).toFixed(3)+'%',cv=s.cutView;if(cv)queueMicrotask(()=>setTimeout(()=>c.cutSeek(),0));
  const out={cutOn:!!cv&&!m,cutPair:cv?cv.pair:[],cutNote:cv?cv.note:'',srcOn:!!m,shutOn:!!s.shut,shutLabel:s.shut<0?'◀ '+-s.shut+'×':'▶ '+(s.shut||0)+'×',srcRef:c.srcRef,keysOn:!!s.keysOpen,srcPuts:[],keyGroups:[],menuOn:!!s.clipMenu,menuRows:[],nestedIn:'',onNestBack:()=>c.nestBack()};
  const up=c.nestUp(s);if(up)out.nestedIn=(s.seqs.find(x=>x.id===up.id)||{}).name||'Back';
  if(s.clipMenu){const rows=c.menuRows(s);Object.assign(out,{menuRows:rows,menuX:lim(s.clipMenu.x,4,Math.max(4,innerWidth-258))+'px',menuY:lim(s.clipMenu.y,4,Math.max(4,innerHeight-rows.length*28-14))+'px'})}
  if(m)Object.assign(out,{srcName:m.name||'',srcFilm:m.kind!=='image',srcImage:m.kind==='image',srcUrl:m.url||'',srcT:tc(q.t),srcLen:tc(q.in)+' → '+tc(q.out)+' · '+(q.out-q.in).toFixed(1)+'s',srcL:pct(q.in),srcW:pct(q.out-q.in),srcX:pct(q.t),srcGlyph:v&&!v.paused?'❚❚':'▶',
    onSrcClose:()=>c.srcClose(),onSrcPlay:()=>c.srcPlay(),onSrcIn:()=>c.srcMark('in'),onSrcOut:()=>c.srcMark('out'),onSrcBar:c.srcBarDown,onSrcState:()=>c.setState({}),onSrcReady:e=>{e.currentTarget.currentTime=c.srcFirst||0},
    onSrcTime:e=>{const t=e.currentTarget.currentTime;c.setState(st=>st.srcView?{srcView:{...st.srcView,t}}:null)},
    srcPuts:[['insert','Insert','Put it at the playhead, the rest moves along'],['overwrite','Overwrite','Put it at the playhead over what is there'],['append','Add to the end','Put it behind the last clip']].map(([id,label,title])=>({label,title:title+' ('+keyOf(c,id)+')',onClick:()=>c.srcPut(id)}))});
  if(s.keysOpen)Object.assign(out,{keysHint:s.keyNote||(s.keyCap?'Press the new keys, Esc to cancel':'Click a key to change it'),onKeysClose:()=>c.setState({keysOpen:false,keyCap:null}),onKeysReset:()=>{c.keyMap={};c.keysSave();c.setState({keyCap:null,keyNote:'Every key is back to how it came.'})},
    keyGroups:['Play','Tools','Edit','Source'].map(name=>({name,rows:ACTIONS.filter(a=>a.group===name).map(a=>{const cap=s.keyCap===a.id,mine=!!c.keyMap[a.id],keys=(c.keyMap[a.id]||a.keys).map(shown).join(', ');return{id:a.id,name:a.name,keys:cap?'…':keys||'none',border:cap?ACC:'var(--border)',color:mine?ACC:'var(--fg)',onClick:()=>c.setState({keyCap:cap?null:a.id,keyNote:''})}})}))});
  return out});
})();
