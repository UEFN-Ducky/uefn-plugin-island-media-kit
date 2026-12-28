/* The timeline: placing, dragging, trimming and splitting clips, tracks, zoom, snapping and shortcuts. Mixed into the panel component (logic.js). */
const TRACK_H=[28,240],TRACK_COLORS=[['blue','Blue'],['purple','Purple'],['green','Green'],['amber','Amber'],['yellow','Yellow'],['red','Red']];
const TRACK_ICON={eye:'M1.5 8S4 3.5 8 3.5 14.5 8 14.5 8 12 12.5 8 12.5 1.5 8 1.5 8ZM8 6a2 2 0 1 0 0 4 2 2 0 0 0 0-4Z',eyeOff:'M1.5 8S4 3.5 8 3.5 14.5 8 14.5 8 12 12.5 8 12.5 1.5 8 1.5 8ZM2.5 13.5l11-11',
  lock:'M4 7.5h8v6H4zM5.5 7.5V5a2.5 2.5 0 0 1 5 0v2.5',unlock:'M4 7.5h8v6H4zM5.5 7.5V5a2.5 2.5 0 0 1 4.8-1',sync:'M6.5 9.5l3-3M7 5l1.6-1.6a2.4 2.4 0 0 1 3.4 3.4L10.5 8.4M9 11l-1.6 1.6A2.4 2.4 0 0 1 4 9.2l1.5-1.6'};
// Clips that belong together (as backend/edit/timeline.py): a group is moved, copied and deleted as one, linked picture and sound are trimmed together too.
const TOGETHER=(clips,ids,groups=true)=>{const found=new Set(ids);for(;;){const keys=new Set(),n=found.size;for(const c of clips)if(found.has(c.id)){if(c.link)keys.add('l'+c.link);if(groups&&c.group)keys.add('g'+c.group)}for(const c of clips)if((c.link&&keys.has('l'+c.link))||(groups&&c.group&&keys.has('g'+c.group)))found.add(c.id);if(found.size===n)return[...new Set([...ids,...clips.filter(c=>found.has(c.id)).map(c=>c.id)])]}};
// Each clip moves by delta(clip) seconds; what is linked to a moved one goes along.
const DISPLACE=(clips,delta,skip=[])=>{const by=new Map(),links=new Map();for(const c of clips)if(!skip.includes(c.id)){const d=delta(c);by.set(c.id,d);if(d&&c.link)links.set(c.link,d)}return clips.map(c=>{const d=by.has(c.id)?by.get(c.id)||(c.link&&links.get(c.link))||0:0;return d?{...c,start:Math.max(0,c.start+d)}:c})};
// Solo is for listening only: it never reaches a recording, a reference capture or the export.
EXT.sound({level:(c,p,v,panel)=>{const s=panel.state;return s.recording||panel.referenceCapture||!(s.lanes||[]).some(l=>l.solo)||panel.laneOf(c).solo?v:0}});
EXT.vals(c=>({headW:c.headW()+'px',headScrollLeft:'calc('+c.headW()+'px + 20px)',headRef:c.headRef,onTlScroll:c.onTlScroll,onHeadWheel:c.onHeadWheel}));
window.IMKTimelineMixin=Base=>class extends Base{
  headRef=React.createRef();
  // ---------- video editor ----------
  dur(){return (this.state.clips||[]).reduce((a,c)=>Math.max(a,cend(c)),0)}
  md(id){return (this.state.media||[]).find(m=>m.id===id)}
  kindOf(c){if(c.kind)return c.kind;const m=this.md(c.mediaId);return m?m.kind:'video'}
  lane(id){return (this.state.lanes||[]).find(l=>l.id===id)}
  laneOf(c){return this.lane(c.track)||{}}
  mainId(){return ((this.state.lanes||[]).find(l=>l.main)||{}).id||'V1'}
  mkLane(){return{id:uid(),hide:false,mute:false,lock:false}}
  laneFits(lanes,id){return !!lanes.find(q=>q.id===id)}
  freeAt(st,lanes,clip,ids){const end=cend(clip);return ids.map(id=>lanes.find(l=>l.id===id)).find(l=>l&&!l.lock&&!st.clips.some(c=>c.track===l.id&&c.start<end-1e-3&&cend(c)>clip.start+1e-3))}
  closeGap(id,a,len){this.edit(st=>({clips:this.resolve(this.shift(st.clips,st.lanes,id,a+len,-len))}))}
  // A ripple moves what comes after `from` on its own track and on every track that keeps in sync; a locked one stays.
  shift(clips,lanes,track,from,by,skip){const move=new Set([track,...lanes.filter(l=>l.sync&&!l.lock).map(l=>l.id)]);return DISPLACE(clips,c=>move.has(c.track)&&c.start>=from-1e-3?by:0,skip)}
  // Close the holes removed clips leave. A track in sync moves once, also when picture and sound went together.
  closeUp(clips,lanes,gone){const merge=rows=>rows.sort((a,b)=>a[0]-b[0]).reduce((out,[a,b])=>{const z=out[out.length-1];if(z&&a<=z[1]+1e-3)z[1]=Math.max(z[1],b);else out.push([a,b]);return out},[]),of=t=>merge(gone.filter(r=>t==null||r.track===t).map(r=>[r.start,cend(r)])),holes=new Map(gone.map(r=>[r.track,of(r.track)]));
    for(const l of lanes)if(l.sync&&!l.lock&&!holes.has(l.id))holes.set(l.id,of(null));return DISPLACE(clips,c=>(holes.get(c.track)||[]).reduce((d,[a,b])=>b<=c.start+1e-3?d+a-b:d,0))}
  // Would these clips change anything on a locked track? Agents get the same refusal from backend/edit/timeline.py.
  touchesLock(st,clips){if(clips===st.clips)return false;return st.lanes.some(l=>{if(!l.lock)return false;const was=new Map(st.clips.filter(c=>c.track===l.id).map(c=>[c.id,c])),now=clips.filter(c=>c.track===l.id);return now.length!==was.size||now.some(c=>{const o=was.get(c.id);return !o||(o!==c&&SIG(o)!==SIG(c))})})}
  guarded(fn){let refused=false;this.setState(st=>{const p=typeof fn==='function'?fn(st):fn;refused=!!(p&&p.clips&&this.touchesLock(st,p.clips));return refused?null:p},()=>{if(refused)this.toast('This track is locked')})}
  snapshot(){return JSON.stringify({clips:this.state.clips,markers:this.state.markers,lanes:this.state.lanes})}
  // Every discrete edit closes the step before it, so each shows up as its own history step.
  edit(fn){this.commitHistory();this.guarded(fn)}
  resolve(cl){const out=[];[...new Set(cl.map(c=>c.track))].forEach(k=>{let e=0;cl.filter(c=>c.track===k).sort((a,b)=>a.start-b.start).forEach(c=>{const st=Math.max(c.start,e-1e-6);const n=st!==c.start?{...c,start:st}:c;out.push(n);e=cend(n)})});return out}
  tidy=()=>{this.setState(st=>{const used=new Set(st.clips.map(c=>c.track));const ln=st.lanes.filter(l=>l.main||l.name||used.has(l.id));return ln.length!==st.lanes.length?{lanes:ln}:null})};
  setClip(id,patch){if(!this.burst)this.commitHistory();clearTimeout(this.burst);this.burst=setTimeout(()=>{this.burst=null},600);
    this.guarded(st=>({clips:this.resolve(st.clips.map(c=>c.id===id?{...c,...patch}:c))}))}
  snapPoints(ex){const s=this.state,p=[0,this.tNow,...s.markers];if(s.inPt!=null)p.push(s.inPt);if(s.outPt!=null)p.push(s.outPt);s.clips.forEach(c=>{if(!ex.includes(c.id))p.push(c.start,cend(c))});return p}
  snapT(t,ex){if(!this.state.snap)return t;const thr=8/this.state.pps;let best=null;this.snapPoints(ex).forEach(q=>{if(Math.abs(q-t)<thr&&(best==null||Math.abs(q-t)<Math.abs(best-t)))best=q});return best!=null?best:t}
  placeMedia(m,trk,t){if(m.source_kind==='linked'&&(!(m.duration>0)||!Number.isFinite(m.duration))){this.toast('Media metadata is still processing.');return}const kind=m.kind,c={...CLIP0,id:uid(),mediaId:m.id,start:Math.max(0,t),in:0,out:kind==='image'?5:m.duration};
    this.edit(st=>{let lanes=st.lanes,id=trk;
      if(!(id&&this.laneFits(lanes,id))){if(id==='__top'){const nl=this.mkLane();lanes=[nl,...lanes];id=nl.id}else if(id==='__bottom'){const nl=this.mkLane();lanes=[...lanes,nl];id=nl.id}
        else if(kind==='audio'){const mi=lanes.findIndex(l=>l.main),below=lanes.slice(mi+1).map(l=>l.id);const fl=this.freeAt(st,lanes,c,below);if(fl)id=fl.id;else{const nl=this.mkLane();lanes=[...lanes,nl];id=nl.id}}
        else id=(lanes.find(l=>l.main)||lanes[0]).id}
      return{lanes,clips:this.resolve([...st.clips,{...c,track:id}]),sel:[c.id],...(this.isNarrow()?{rOpen:false}:{rOpen:true})}})}
  isNarrow(){return typeof window!=='undefined'&&window.innerWidth<1200}
  appendMedia(m){const s=this.state;if(m.kind==='audio'){const mi=s.lanes.findIndex(l=>l.main),below=s.lanes.slice(mi+1).filter(l=>!l.lock&&s.clips.some(c=>c.track===l.id&&this.kindOf(c)==='audio'));
      if(below.length){const l=below[0],end=s.clips.filter(c=>c.track===l.id).reduce((a,c)=>Math.max(a,cend(c)),0);this.placeMedia(m,l.id,end)}else this.placeMedia(m,'__bottom',0);return}
    const id=this.mainId(),end=s.clips.filter(c=>c.track===id).reduce((a,c)=>Math.max(a,cend(c)),0);this.placeMedia(m,id,end)}
  textClip(p,t){return{...CLIP0,id:uid(),mediaId:null,kind:'text',text:p.text,font:p.font||'Geist',weight:p.weight||800,size:p.size||56,color:p.color||'var(--fg-inverse)',outline:p.outline||0,outlineColor:p.outlineColor||'var(--bg)',bg:p.bg||null,align:p.align||'center',ty:p.ty!=null?p.ty:.5,glow:!!p.glow,start:Math.max(0,t),in:0,out:3,track:null}}
  placeOnFree(st,clip){let lanes=st.lanes;const mi=lanes.findIndex(l=>l.main),cand=lanes.slice(0,Math.max(0,mi)).reverse(),end=cend(clip);
    let l=cand.find(q=>!q.lock&&!st.clips.some(c=>c.track===q.id&&c.start<end-1e-3&&cend(c)>clip.start+1e-3));if(!l){l=this.mkLane();lanes=[l,...lanes]}
    return{lanes,clips:this.resolve([...st.clips,{...clip,track:l.id}])}}
  addText(p,laneId,t){const c=this.textClip(p,t!=null?t:this.tNow);
    this.edit(st=>{if(laneId&&laneId!=='__top'&&laneId!=='__bottom'&&this.laneFits(st.lanes,laneId))return{clips:this.resolve([...st.clips,{...c,track:laneId}]),sel:[c.id],rTab:'text',...(this.isNarrow()?{rOpen:false}:{rOpen:true})};
      if(laneId==='__top'||laneId==='__bottom'){const nl=this.mkLane(),top=laneId==='__top';return{lanes:top?[nl,...st.lanes]:[...st.lanes,nl],clips:[...st.clips,{...c,track:nl.id}],sel:[c.id],rTab:'text',...(this.isNarrow()?{rOpen:false}:{rOpen:true})}}
      return{...this.placeOnFree(st,c),sel:[c.id],rTab:'text',...(this.isNarrow()?{rOpen:false}:{rOpen:true})}})}
  addTitle=()=>this.addText(TEXTP[0]);
  laneDrop(id){return e=>{e.preventDefault();const r=e.currentTarget.getBoundingClientRect();const t=Math.max(0,(e.clientX-r.left)/this.state.pps);const d=e.dataTransfer.getData('text/plain');
    if(d&&d.indexOf('media:')===0){const m=this.md(d.slice(6));if(m)this.placeMedia(m,id,this.snapT(t,[]))}
    else if(d&&d.indexOf('text:')===0){const p=TEXTP.find(q=>q.id===d.slice(5));if(p)this.addText(p,id,this.snapT(t,[]))}
    else if(d&&d.indexOf('seq:')===0)this.dropVideo?.(d.slice(4),id,this.snapT(t,[]));  // ui/keys.js
    else if(e.dataTransfer.files.length)this.importFiles(e.dataTransfer.files,{track:id,t})}}
  laneDown=e=>{if(e.target!==e.currentTarget)return;const r=e.currentTarget.getBoundingClientRect();this.seek((e.clientX-r.left)/this.state.pps);this.setState({sel:[]})};
  rulerDown=e=>{e.stopPropagation();const r=e.currentTarget.getBoundingClientRect();if(this.state.playing)this.pause();const f=ev=>this.seek(this.snapT((ev.clientX-r.left)/this.state.pps,[]));f(e);
    const up=()=>{window.removeEventListener('mousemove',f);window.removeEventListener('mouseup',up)};window.addEventListener('mousemove',f);window.addEventListener('mouseup',up)};
  onTlMove=e=>{const el=this.tlRef.current;if(!el)return;const r=el.getBoundingClientRect(),t=(e.clientX-r.left-HW+el.scrollLeft)/this.state.pps;const v=t>=0?Math.round(t*30)/30:null;if(v===this.state.hoverT)return;this.hoverPending=v;if(!this.hoverRaf)this.hoverRaf=requestAnimationFrame(()=>{this.hoverRaf=null;if(this.hoverPending!==this.state.hoverT)this.setState({hoverT:this.hoverPending})})};
  onTlLeave=()=>this.setState({hoverT:null});
  defTlH(){return clamp(Math.round((window.innerHeight||800)*.38),250,400)}
  defFw(){const m=this.mainRef.current,mw=m?m.clientWidth:900,mh=m?m.clientHeight:600,[W,H]=ASPECTS[this.state.aspect||'16:9']||ASPECTS['16:9'],w=Math.round(clamp(mw*.34,260,440)),hh=w*H/W+32;return{x:Math.max(0,mw-w-24),y:Math.max(0,mh-hh-70),w}}
  onSplitDown=e=>{e.preventDefault();const m=this.mainRef.current;if(!m)return;const mh=m.clientHeight,sy=e.clientY,h0=this.state.float?mh:(this.state.tlH||this.defTlH());
    const mv=ev=>{const nh=clamp(h0-(ev.clientY-sy),160,mh);if(mh-nh<240){if(!this.state.float)this.setState({float:true,tlH:Math.max(160,mh-260),fw:this.state.fw||this.defFw()})}else this.setState({float:false,tlH:nh})};
    const up=()=>{window.removeEventListener('mousemove',mv);window.removeEventListener('mouseup',up)};window.addEventListener('mousemove',mv);window.addEventListener('mouseup',up)};
  toggleFloat=()=>{if(this.state.float)this.setState({float:false,tlH:this.defTlH()});else this.setState({float:true,fw:this.state.fw||this.defFw()})};
  dockPreview=()=>this.setState({float:false,tlH:this.defTlH()});
  onFwDrag=e=>{if(e.target.closest('button'))return;e.preventDefault();const m=this.mainRef.current;if(!m)return;const f0=this.state.fw||this.defFw(),sx=e.clientX,sy=e.clientY,mw=m.clientWidth,mh=m.clientHeight;
    const mv=ev=>this.setState({fw:{...f0,x:clamp(f0.x+ev.clientX-sx,0,mw-f0.w),y:clamp(f0.y+ev.clientY-sy,0,mh-40)}});
    const up=()=>{window.removeEventListener('mousemove',mv);window.removeEventListener('mouseup',up)};window.addEventListener('mousemove',mv);window.addEventListener('mouseup',up)};
  onFwResize=e=>{e.preventDefault();e.stopPropagation();const m=this.mainRef.current;if(!m)return;const f0=this.state.fw||this.defFw(),sx=e.clientX,mw=m.clientWidth;
    const mv=ev=>this.setState({fw:{...f0,w:clamp(f0.w+ev.clientX-sx,220,Math.min(mw-f0.x,1100))}});
    const up=()=>{window.removeEventListener('mousemove',mv);window.removeEventListener('mouseup',up)};window.addEventListener('mousemove',mv);window.addEventListener('mouseup',up)};
  onTlDown=e=>{if(e.button!==0||e.target.closest('[data-clip]'))return;const wrap=e.currentTarget,r=wrap.getBoundingClientRect(),x0=e.clientX-r.left,y0=e.clientY-r.top,add=e.shiftKey||e.metaKey||e.ctrlKey,base=add?this.state.sel.slice():[];let moved=false;
    const mv=ev=>{const x1=ev.clientX-r.left,y1=ev.clientY-r.top;if(!moved&&Math.hypot(x1-x0,y1-y0)<4)return;moved=true;
      const L=Math.min(ev.clientX,e.clientX),Rr=Math.max(ev.clientX,e.clientX),T=Math.min(ev.clientY,e.clientY),Bt=Math.max(ev.clientY,e.clientY);
      const hit=[...wrap.querySelectorAll('[data-clip]')].filter(el=>{const id=el.getAttribute('data-clip');if(!id)return false;const b=el.getBoundingClientRect();return b.right>L&&b.left<Rr&&b.bottom>T&&b.top<Bt}).map(el=>el.getAttribute('data-clip'));
      this.setState({marq:{l:Math.min(x0,x1),t:Math.min(y0,y1),w:Math.abs(x1-x0),h:Math.abs(y1-y0)},sel:[...new Set([...base,...this.mates(hit)])]})};
    const up=()=>{window.removeEventListener('mousemove',mv);window.removeEventListener('mouseup',up);if(moved)this.setState({marq:null});else{const t2=(x0-HW)/this.state.pps;if(t2>=0)this.seek(this.snapT(t2,[]));if(!add)this.setState({sel:[]})}};
    window.addEventListener('mousemove',mv);window.addEventListener('mouseup',up)};
  zoomAt(p,clientX){const el=this.tlRef.current,np=zoomOf(p);if(!el){this.setState({pps:np});return}const r=el.getBoundingClientRect(),ox=clientX-r.left,at=(ox-HW+el.scrollLeft)/this.state.pps;this.setState({pps:np},()=>{el.scrollLeft=Math.max(0,at*np+HW-ox)})}
  onWheel=e=>{const el=this.tlRef.current;if(!el||this.state.tab!=='video'||!el.contains(e.target))return;
    if(e.ctrlKey||e.metaKey){e.preventDefault();this.zoomAt(this.state.pps*Math.exp(-e.deltaY*.0018),e.clientX);return}
    if(!e.shiftKey&&Math.abs(e.deltaY)>Math.abs(e.deltaX)&&el.scrollHeight<=el.clientHeight+2){e.preventDefault();el.scrollLeft+=e.deltaY}};
  onThumbDown=e=>{e.stopPropagation();e.preventDefault();const el=this.tlRef.current;if(!el)return;const tr=e.currentTarget.parentElement.getBoundingClientRect(),sx=e.clientX,s0=el.scrollLeft,ratio=el.scrollWidth/tr.width;
    const mv=ev=>{el.scrollLeft=s0+(ev.clientX-sx)*ratio};const up=()=>{window.removeEventListener('mousemove',mv);window.removeEventListener('mouseup',up)};window.addEventListener('mousemove',mv);window.addEventListener('mouseup',up)};
  onTrackDown=e=>{const el=this.tlRef.current;if(!el)return;const tr=e.currentTarget.getBoundingClientRect();el.scrollTo({left:(e.clientX-tr.left)/tr.width*el.scrollWidth-el.clientWidth/2,behavior:'smooth'})};
  clipDown(c){return e=>{if(e.button!==0)return;e.stopPropagation();const s=this.state;const lane=e.currentTarget.closest('[data-lane]');const rect=lane.getBoundingClientRect();const lk=this.laneOf(c).lock;
    if(s.tool==='blade'){if(!lk)this.splitAt([c.id],this.snapT((e.clientX-rect.left)/s.pps,[]));return}
    const mates=e.altKey?[c.id]:this.mates([c.id]);
    if(e.shiftKey||e.metaKey||e.ctrlKey){this.setState({sel:s.sel.includes(c.id)?s.sel.filter(i=>!mates.includes(i)):[...new Set([...s.sel,...mates])]});return}
    const sel=s.sel.includes(c.id)&&!e.altKey?s.sel:mates;this.setState({sel,rOpen:true});if(lk)return;
    const orig=s.clips.filter(x=>sel.includes(x.id)&&!this.laneOf(x).lock).map(x=>({...x})),lone=sel.length===mates.length,sx=e.clientX;let moved=false;
    if(!e.altKey&&TOGETHER(s.clips,orig.map(x=>x.id)).some(id=>{const x=s.clips.find(q=>q.id===id);return sel.includes(id)&&this.laneOf(x).lock})){this.toast('Part of this group is on a locked track');return}
    const snap=this.commitHistory();
    const mv=ev=>{if(!moved&&Math.abs(ev.clientX-sx)<3&&Math.abs(ev.clientY-e.clientY)<6)return;moved=true;const pps=this.state.pps;let d=(ev.clientX-sx)/pps;const minS=Math.min(...orig.map(o=>o.start));if(minS+d<0)d=-minS;
      let best=null;if(this.state.snap){const pts=this.snapPoints(sel),thr=8/pps;orig.forEach(o=>[o.start+d,cend(o)+d].forEach(p=>pts.forEach(q=>{const df=q-p;if(Math.abs(df)<thr&&(!best||Math.abs(df)<Math.abs(best.df)))best={df,at:q}})))}
      if(best)d+=best.df;let trk=null;if(lone){const el=document.elementFromPoint(ev.clientX,ev.clientY),row=el&&el.closest('[data-track]');if(row){const id=row.getAttribute('data-track');
        if(id==='__top'||id==='__bottom')trk=id;else if(id&&this.laneFits(this.state.lanes,id)&&!(this.lane(id)||{}).lock)trk=id}}
      this.setState(st=>({snapX:best?best.at:null,clips:st.clips.map(x=>{const o=orig.find(q=>q.id===x.id);return o?{...x,start:Math.max(0,o.start+d),track:x.id===c.id&&trk||o.track}:x})}))};
    const up=()=>{window.removeEventListener('mousemove',mv);window.removeEventListener('mouseup',up);if(moved){
      this.setState(st=>{let lanes=st.lanes,cl=st.clips;['__top','__bottom'].forEach(k=>{if(cl.some(q=>q.track===k)){const nl=this.mkLane();lanes=k==='__top'?[nl,...lanes]:[...lanes,nl];cl=cl.map(q=>q.track===k?{...q,track:nl.id}:q)}});return{snapX:null,lanes,clips:this.resolve(cl)}},this.tidy)}else if(sel.length>mates.length)this.setState({sel:mates})};
    window.addEventListener('mousemove',mv);window.addEventListener('mouseup',up)}}
  trimDown(c,side){return e=>{if(e.button!==0)return;e.stopPropagation();e.preventDefault();const s=this.state;if(this.laneOf(c).lock||s.tool==='blade')return;this.setState({sel:[c.id],rOpen:true});
    // Linked picture and sound are trimmed together where they have the same edge; with Alt this clip alone.
    const edge=x=>side==='r'?cend(x):x.start,rows=s.clips.filter(x=>x.id===c.id||!e.altKey&&Math.abs(edge(x)-edge(c))<=1e-3&&!x.rev&&!x.ramp?.length&&!x.hold?.length&&TOGETHER(s.clips,[c.id],false).includes(x.id)),ids=rows.map(x=>x.id);
    if(rows.some(x=>this.laneOf(x).lock)){this.toast('The linked clip is on a locked track');return}
    const snap=this.commitHistory(),o={...c},base=s.clips.map(x=>({...x})),sx=e.clientX;let moved=false;
    const room=rows.map(x=>{const full=this.fullLen(x),same=s.clips.filter(q=>q.track===x.track&&q.id!==x.id),sp=x.speed;return side==='r'?[.1/sp-clen(x),Math.min(((full??1e5)-x.out)/sp,this.state.ripple?1e9:same.filter(q=>q.start>=cend(x)-1e-3).reduce((a,q)=>Math.min(a,q.start),1e9)-cend(x))]
      :[Math.max(same.filter(q=>cend(q)<=x.start+1e-3).reduce((a,q)=>Math.max(a,cend(q)),0)-x.start,full==null?-1e9:-x.in/sp),clen(x)-.1/sp]}),lo=Math.max(...room.map(q=>q[0])),hi=Math.min(...room.map(q=>q[1]));
    const mv=ev=>{moved=true;const pps=this.state.pps,dt=(ev.clientX-sx)/pps;
      const at=this.snapT(edge(o)+dt,ids),d=clamp(at-edge(o),lo,hi);
      if(side==='r'){const along=new Set([...rows.map(x=>x.track),...this.state.lanes.filter(l=>l.sync&&!l.lock).map(l=>l.id)]);
        this.setState({snapX:at,clips:(this.state.ripple?DISPLACE(base,x=>along.has(x.track)&&x.start>=edge(o)-1e-3?d:0,ids):base).map(x=>ids.includes(x.id)?{...x,out:x.out+d*x.speed}:x)})}
      else this.setState({snapX:at,clips:base.map(x=>ids.includes(x.id)?{...x,in:x.in+d*x.speed,start:x.start+d}:x)})};
    const up=()=>{window.removeEventListener('mousemove',mv);window.removeEventListener('mouseup',up);if(moved){this.setState(st=>({snapX:null,clips:this.resolve(st.clips)}))}};
    window.addEventListener('mousemove',mv);window.addEventListener('mouseup',up)}}
  splitAt(ids,t){const s=this.state;const hit=s.clips.filter(c=>ids.includes(c.id)&&t>c.start+.03&&t<cend(c)-.03);if(!hit.length){this.toast('Move the playhead over a clip to split');return}
    this.edit(st=>({clips:this.resolve(st.clips.flatMap(c=>{if(!hit.find(x=>x.id===c.id))return[c];const cut=c.in+(t-c.start)*c.speed;return[{...c,out:cut,fadeOut:0},{...c,id:uid(),start:t,in:cut,fadeIn:0,trans:'none'}]})),sel:[]}))}
  split=()=>{const s=this.state,t=this.tNow;const ids=s.sel.length?s.sel:s.clips.filter(c=>!this.laneOf(c).lock&&t>c.start&&t<cend(c)).map(c=>c.id);this.splitAt(ids,t)};
  del(ripple){const s=this.state;if(!s.sel.length)return;const rm=s.clips.filter(c=>s.sel.includes(c.id));
    this.edit(st=>{let cl=st.clips.filter(c=>!st.sel.includes(c.id));if(ripple)cl=this.closeUp(cl,st.lanes,rm);return{clips:ripple?this.resolve(cl):cl,sel:[]}});setTimeout(this.tidy,0)}
  dup=()=>{const s=this.state;if(!s.sel.length)return;const src=s.clips.filter(c=>s.sel.includes(c.id));const off=Math.max(...src.map(cend))-Math.min(...src.map(c=>c.start));const names=new Map(),again=k=>{if(!names.has(k))names.set(k,uid());return names.get(k)},nc=src.map(c=>({...c,id:uid(),start:c.start+off,...(c.group?{group:again('g'+c.group)}:{}),...(c.link?{link:again('l'+c.link)}:{})}));this.edit(st=>({clips:this.resolve([...st.clips,...nc]),sel:nc.map(c=>c.id)}))};
  addMarker=()=>{const t=this.tNow;this.edit(st=>({markers:[...st.markers.filter(m=>Math.abs(m-t)>.05),t].sort((a,b)=>a-b)}))};
  setIn=()=>this.setState(s=>({inPt:this.tNow,outPt:s.outPt!=null&&s.outPt<=this.tNow?null:s.outPt}));
  setOut=()=>this.setState(s=>({outPt:this.tNow,inPt:s.inPt!=null&&s.inPt>=this.tNow?null:s.inPt}));
  edits(){const p=new Set([0]);this.state.clips.forEach(c=>{p.add(+c.start.toFixed(3));p.add(+cend(c).toFixed(3))});this.state.markers.forEach(m=>p.add(m));return[...p].sort((a,b)=>a-b)}
  prevEdit=()=>{const t=this.tNow,p=this.edits().filter(x=>x<t-.02);this.seek(p.length?p[p.length-1]:0)};
  nextEdit=()=>{const t=this.tNow,p=this.edits().find(x=>x>t+.02);if(p!=null)this.seek(p)};
  setZoom(p){const el=this.tlRef.current,old=this.state.pps,np=zoomOf(p);if(el){const tc0=this.tNow*old+HW-el.scrollLeft;this.setState({pps:np},()=>{el.scrollLeft=Math.max(0,this.tNow*np+HW-tc0)})}else this.setState({pps:np})}
  zoomFit=()=>{const el=this.tlRef.current;const w=(el?el.clientWidth:900)-HW-40;this.setZoom(w/Math.max(this.dur(),10));if(el)el.scrollLeft=0};
  // ---------- track headers ----------
  headW(){return typeof window!=='undefined'&&window.innerWidth<760?116:196}
  laneName(l,i){return l.name||(l.vo?'Voice-over':l.main?'Main':'Track '+(i+1))}
  // A setting at its default is not stored, so an old project stays as it was.
  setLane(id,patch){this.edit(st=>({lanes:st.lanes.map(l=>{if(l.id!==id)return l;const n={...l,...patch};for(const k of ['name','solo','sync','height','color'])if(!n[k])delete n[k];return n})}))}
  toggleLane(id,k){this.setLane(id,{[k]:!(this.lane(id)||{})[k]})}
  moveLane(id,at){const from=this.state.lanes.findIndex(l=>l.id===id);if(from<0||at===from||at===from+1)return;this.edit(st=>{const lanes=st.lanes.slice(),[l]=lanes.splice(from,1);lanes.splice(at>from?at-1:at,0,l);return{lanes}})}
  renameLane(id){this.laneEditing=id;this.setState({laneEdit:id,lanePick:null})}
  laneNamed(id,value){if(this.laneEditing!==id)return;this.laneEditing=null;this.setState({laneEdit:null});if(value==null)return;const i=this.state.lanes.findIndex(l=>l.id===id),l=this.state.lanes[i];if(!l)return;
    const name=String(value).trim().slice(0,60),plain=this.laneName({...l,name:''},i),next=name===plain?'':name;if(next!==(l.name||''))this.setLane(id,{name:next})}
  onTlScroll=e=>{const h=this.headRef.current;if(h)h.style.transform='translateY('+-e.currentTarget.scrollTop+'px)'};
  onHeadWheel=e=>{const el=this.tlRef.current;if(el)el.scrollTop+=e.deltaY};
  // Dragging a header up or down reorders the tracks; what is higher is drawn on top.
  headDown(id){return e=>{if(e.button!==0||e.target.closest('button,input'))return;const y0=e.clientY,box=e.currentTarget.closest('[data-heads]');let moved=false;
    const mv=ev=>{if(!moved&&Math.abs(ev.clientY-y0)<5)return;if(!moved&&this.laneOf({track:id}).lock){this.toast('This track is locked');up();return}moved=true;
      const rows=[...box.querySelectorAll('[data-head]')];let at=rows.findIndex(r=>{const b=r.getBoundingClientRect();return ev.clientY<b.top+b.height/2});if(at<0)at=rows.length;if((this.state.laneDrag||{}).at!==at)this.setState({laneDrag:{id,at}})};
    const up=()=>{window.removeEventListener('mousemove',mv);window.removeEventListener('mouseup',up);const d=this.state.laneDrag;if(d){this.setState({laneDrag:null});this.moveLane(d.id,d.at)}};
    window.addEventListener('mousemove',mv);window.addEventListener('mouseup',up)}}
  headResize(id){return e=>{if(e.button!==0)return;e.preventDefault();e.stopPropagation();const y0=e.clientY,h0=e.currentTarget.closest('[data-head]').offsetHeight;let h=null;
    const mv=ev=>{h=clamp(Math.round(h0+ev.clientY-y0),...TRACK_H);this.setState({laneSize:{id,h}})};
    const up=()=>{window.removeEventListener('mousemove',mv);window.removeEventListener('mouseup',up);this.setState({laneSize:null});if(h!=null&&h!==h0)this.setLane(id,{height:h})};
    window.addEventListener('mousemove',mv);window.addEventListener('mouseup',up)}}
  headVals(s,l,i,n){const small=this.headW()<150,ink=on=>on?'var(--fg)':'var(--muted)',B=(k,on,title,o)=>({key:k,title,on:!!on,label:'',hasIcon:!!o.d,d:o.d||'',bg:o.bg||'transparent',color:o.color||ink(on),onClick:()=>this.toggleLane(l.id,k),...(o.label?{label:o.label}:{})});
    const btns=[B('hide',l.hide,l.hide?'Show this track':'Hide this track',{d:l.hide?TRACK_ICON.eyeOff:TRACK_ICON.eye,color:l.hide?'var(--muted)':'var(--fg-dim)'}),
      B('mute',l.mute,l.mute?'Turn the sound on':'Mute: no sound here or in the export',{label:'M',bg:l.mute?'var(--red)':'transparent',color:l.mute?INK:'var(--fg-dim)'}),
      B('solo',l.solo,l.solo?'Hear every track again':'Solo: hear only this track while editing',{label:'S',bg:l.solo?ACC:'transparent',color:l.solo?INK:'var(--fg-dim)'}),
      B('lock',l.lock,l.lock?'Unlock this track':'Lock: nobody can change it, AI agents included',{d:l.lock?TRACK_ICON.lock:TRACK_ICON.unlock,color:l.lock?ACC:'var(--fg-dim)'}),
      B('sync',l.sync,l.sync?'Stop moving along':'Keep in sync: move along when another track ripples',{d:TRACK_ICON.sync,color:l.sync?ACC:'var(--fg-dim)'})].filter(b=>!small||!['solo','sync'].includes(b.key));
    const d=s.laneDrag,line=d&&d.at===i?'inset 0 2px 0 var(--accent)':d&&d.at===n&&i===n-1?'inset 0 -2px 0 var(--accent)':'none',picking=s.lanePick===l.id,editing=s.laneEdit===l.id;
    return{isHead:true,name:this.laneName(l,i),editing,naming:!editing,picking,notPicking:!picking&&!editing,btns,line,headDim:d&&d.id===l.id?.5:l.hide?.6:1,dot:l.color||'var(--border-light)',
      onDot:()=>this.setState({lanePick:picking?null:l.id}),onHead:this.headDown(l.id),onSize:this.headResize(l.id),onAutoSize:()=>this.setLane(l.id,{height:0}),onName:()=>this.renameLane(l.id),
      onNamed:e=>this.laneNamed(l.id,e.target.value),onNameKey:e=>{if(e.key==='Enter')this.laneNamed(l.id,e.target.value);else if(e.key==='Escape'){e.stopPropagation();this.laneNamed(l.id,null)}},
      swatches:[['','No colour'],...TRACK_COLORS].map(([k,label])=>{const c=k?'var(--'+k+')':'';return{label,c:c||'var(--border-light)',ring:(l.color||'')===c?RING:'none',onClick:()=>{this.setState({lanePick:null});this.setLane(l.id,{color:c})}}})}}
  // Clips in one group, and a picture with its linked sound, are picked together.
  mates(ids){return TOGETHER(this.state.clips,ids)}
  // A video that plays inside this one.
  nested(c){return c.kind==='seq'?(this.state.seqs||[]).find(q=>q.id===c.seqId):null}
  // Where the footage of a clip ends, or null for a picture, a title or an adjustment.
  fullLen(c){if(c.kind==='seq')return(this.nested(c)?.clips||[]).reduce((a,q)=>Math.max(a,cend(q)),0);const m=this.md(c.mediaId);return m&&(m.kind==='video'||m.kind==='audio')?m.duration:null}
  selClip(){const s=this.state;return s.clips.find(c=>c.id===s.sel[0])}
  onKey=e=>{const s=this.state;if(!s.pid||s.exportOpen||s.atOpen)return;const tg=e.target;if(tg&&((tg.tagName==='INPUT'&&tg.type!=='range')||tg.tagName==='TEXTAREA'||tg.tagName==='SELECT'||tg.isContentEditable))return;if(EXT.pressed(this,e))return;
    const k=e.key.length===1?e.key.toLowerCase():e.key,mod=e.metaKey||e.ctrlKey;
    if(mod&&(k==='z'||k==='y')){e.preventDefault();(k==='y'||e.shiftKey)?this.redo():this.undo();return}
    if(s.tab!=='video')return;
    if(mod&&k==='d'){e.preventDefault();this.dup();return}
    if(mod&&(k==='='||k==='+'||k==='-'||k==='0')){e.preventDefault();if(k==='0')this.zoomFit();else this.setZoom(s.pps*(k==='-'?1/1.25:1.25));return}
    if(mod&&k==='a'){e.preventDefault();this.setState({sel:s.clips.map(c=>c.id)});return}
    if(mod)return;
    const map={' ':this.togglePlay,'k':this.pause,'l':this.play,'j':()=>{this.pause();this.seek(this.tNow-2)},'v':()=>this.setState({tool:'select'}),'b':()=>this.setState({tool:'blade'}),'s':this.split,'n':()=>this.setState({snap:!s.snap}),'m':this.addMarker,'i':this.setIn,'o':this.setOut,'t':this.addTitle,
      'Delete':()=>this.del(e.shiftKey||s.ripple),'Backspace':()=>this.del(e.shiftKey||s.ripple),'ArrowLeft':()=>this.seek(this.tNow-(e.shiftKey?1:1/30)),'ArrowRight':()=>this.seek(this.tNow+(e.shiftKey?1:1/30)),'ArrowUp':this.prevEdit,'ArrowDown':this.nextEdit,
      'Home':()=>this.seek(0),'End':()=>this.seek(this.dur()),'=':()=>this.setZoom(s.pps*1.25),'+':()=>this.setZoom(s.pps*1.25),'-':()=>this.setZoom(s.pps/1.25),'Escape':()=>this.setState({sel:[]})};
    const fn=map[k];if(fn){e.preventDefault();fn()}};

  // The timeline: ruler, tracks, clips, gaps and the markers between clips.
  laneVals(s,{clips,lanes,pps,dur}){
    const total=Math.max(dur+30,60),steps=[.1,.2,.5,1,2,5,10,15,30,60,120,300,600,900,1800,3600],step=steps.find(x=>x*pps>=80)||3600,ticks=[],dots=[];
    // Long recordings make hundreds of thousands of pixels of timeline; only the ticks around the visible window exist in the DOM.
    const scr=s.scr||{sx:0,cw:3000},vis0=Math.max(0,(scr.sx-scr.cw-HW)/pps),vis1=Math.min(total,(scr.sx+2*scr.cw)/pps);
    for(let x=Math.floor(vis0/step)*step;x<=vis1;x+=step){ticks.push({left:x*pps+'px',shift:x===0?'none':'translateX(-50%)',label:x===0?'0':step<1?fmtT(x):fmtS(x)});for(let j=1;j<5;j++)dots.push({left:(x+step*j/5)*pps+'px'})}
    const TBn=(label,on,fn,title)=>({label,title,onClick:fn,bg:on?ACC:'var(--bg-hover)',color:on?INK:'var(--muted)'});
    const laneRow=(l,li)=>{const mine=clips.filter(c=>c.track===l.id),ks=mine.map(c=>this.kindOf(c)),hh=(s.laneSize&&s.laneSize.id===l.id?s.laneSize.h:0)||+l.height||(ks.some(k=>k==='video'||k==='image'||k==='seq')||(l.main&&!mine.length)?70:ks.some(k=>k==='audio')?44:36);
      const gaps=[];let ge=0;mine.slice().sort((a,b)=>a.start-b.start).forEach((c,i)=>{if((i>0||l.main)&&c.start-ge>.05&&(c.start-ge)*pps>22)gaps.push({left:ge*pps+'px',width:(c.start-ge)*pps+'px',icon:'⌫',onDown:(a=>e=>{e.stopPropagation();this.closeGap(l.id,a,c.start-a)})(ge)});ge=Math.max(ge,cend(c))});
      const sorted=mine.slice().sort((a,b)=>a.start-b.start),joins=[];sorted.forEach((c,i)=>{if(this.kindOf(c)==='audio')return;const pv=sorted[i-1],nx=sorted[i+1],touch=pv&&Math.abs(cend(pv)-c.start)<.05,w=clen(c)*pps,inset=Math.min(20,w/4);  // clear of the grip at the clip's edge
        const pick=edge=>e=>{e.stopPropagation();this.setState({sel:[c.id],lOpen:true,lTab:'transitions',rOpen:true,rTab:'transition',trEdge:edge})};
        // The marker sits inside the clip it belongs to: a clip owns how it comes IN (left edge).
        if((touch||i===0)&&w>=24){const on=c.trans&&c.trans!=='none';joins.push({left:(c.start*pps+inset)+'px',bg:on?ACC:'var(--card)',fg:on?INK:'var(--fg)',glyph:touch?'⇄':'▶',title:touch?'Transition into this clip':'Intro: how the video starts',onDown:pick('in')})}
        // Only the last clip on the track gets an outro marker, at its end.
        if(!nx&&w>=48){const on=c.transOut&&c.transOut!=='none';joins.push({left:(cend(c)*pps-inset)+'px',bg:on?ACC:'var(--card)',fg:on?INK:'var(--fg)',glyph:'■',title:'Outro: how the video ends',onDown:pick('out')})}});
      const kf=this.kfVals?this.kfVals(s,l,pps):null;  // ui/keyframes.js
      return{...this.headVals(s,l,li,lanes.length),id:l.id,hasKf:!!kf,kf,h:hh+'px',pad:'3px',bg:l.color?'color-mix(in srgb, '+l.color+' 10%, var(--bg-panel))':'var(--bg-panel)',border:'1px solid transparent',gaps,onDrop:this.laneDrop(l.id),empty:!mine.length,hint:l.lock?'Locked':'Drag media or text here',joins:s.tool==='select'||s.tool==='blade'?joins:[],  // a trim tool needs the edges free

        clips:mine.map(c=>{const m=this.md(c.mediaId),kind=c.kind||(m&&m.kind)||'video',sel=s.sel.includes(c.id),Ln=clen(c),wpx=Math.max(6,Ln*pps),film=(kind==='video'||kind==='image')&&m&&m.frames&&m.frames.length>0,wave=(kind==='video'||kind==='audio')&&m&&m.wave;
          const n=film?Math.ceil(wpx/80):0,tiles=[];const scr=s.scr||{sx:0,cw:3000},cx0=c.start*pps,tv0=scr.sx-scr.cw-HW-cx0,tv1=scr.sx+2*scr.cw-cx0;for(let i=Math.max(0,Math.floor(tv0/80)-1);i<n&&i*80<=tv1;i++){const px=i*80;if(px+80<tv0)continue;const tt=c.in+((px+40)/pps)*c.speed,fi=kind==='image'?0:clamp(Math.floor(tt/m.duration*m.frames.length),0,m.frames.length-1);tiles.push({img:'url('+m.frames[fi]+')',left:px+'px'})}
          const fxn=c.effect&&c.effect!=='none'?(EFFECTS.find(q=>q[0]===c.effect)||[])[1]:'';
          const vo=this.voClip?this.voClip(c,m):null;
          return{cid:c.id,left:c.start*pps+'px',width:wpx+'px',bg:vo&&vo.bg?vo.bg:kind==='seq'?'color-mix(in srgb, var(--accent) 38%, var(--card))':kind==='adjust'?'repeating-linear-gradient(135deg,color-mix(in srgb, var(--purple) 34%, var(--card)) 0 8px,color-mix(in srgb, var(--purple) 22%, var(--card)) 8px 16px)':kind==='text'?'var(--purple-dim)':kind==='audio'?'var(--blue-dim)':(m&&m.demo?IMK.hue(m.hue,true):'var(--border-light)'),
            ring:sel?'0 0 0 2px var(--accent)':'inset 0 0 0 1px color-mix(in srgb, var(--fg) 8%, transparent)',isFilm:film,tiles,hasWave:!!wave,wave:wave?'url('+m.wave+')':'none',waveH:kind==='audio'?'100%':'16px',waveBg:kind==='audio'?'transparent':'color-mix(in srgb, var(--bg) 45%, transparent)',
            waveSize:(m?m.duration/c.speed*pps:0)+'px 100%',wavePos:(m?-(c.in/c.speed)*pps:0)+'px 0',labelH:kind==='audio'?'18px':(kind==='text'?'100%':'22px'),labelPad:kind==='text'?'0 '+(wpx>=48?'34px':'12px')+' 0 '+(wpx>=24?'34px':'12px'):'0 12px',labelBg:kind==='text'?'transparent':'linear-gradient(color-mix(in srgb, var(--bg) 55%, transparent),transparent)',
            icon:vo?vo.icon:kind==='seq'?'❐':kind==='adjust'?'◐':kind==='text'?'T':kind==='audio'?'♪':kind==='image'?'▣':'▶',label:vo?vo.label:kind==='seq'?this.nested(c)?.name||'Missing video':kind==='adjust'?'Adjustment':kind==='text'?(c.text||'').split('\n')[0]:(m?m.name:'Missing media'),sub:kind==='text'&&wpx<170?'':Ln.toFixed(1)+'s'+(c.speed!==1?' · '+Math.round(c.speed*100)+'%':''),hasFx:!!fxn,fx:'✦ '+fxn,sel,
            fadeInW:(c.fadeIn||0)*pps+'px',fadeOutW:(c.fadeOut||0)*pps+'px',flags:m&&m.scenes?m.scenes.filter(q=>q.flag&&q.end>c.in&&q.start<c.out).map(q=>({left:(Math.max(q.start,c.in)-c.in)/c.speed*pps+'px',width:(Math.min(q.end,c.out)-Math.max(q.start,c.in))/c.speed*pps+'px'})):[],
            cursor:s.tool==='blade'?'crosshair':l.lock?'not-allowed':s.tool==='ripple'||s.tool==='roll'?'col-resize':s.tool==='slip'||s.tool==='slide'?'ew-resize':'grab',dim:(l.hide||(l.mute&&kind==='audio'))?.45:1,onDown:this.clipDown(c),onMenu:this.clipMenu?.(c),onTwice:kind==='seq'?()=>this.nestOpen?.(c):()=>{},onTrimL:this.trimDown(c,'l'),onTrimR:this.trimDown(c,'r')}})}};
    const newRow=(id)=>{const has=clips.some(c=>c.track===id);return{id,h:has?'40px':'16px',pad:'2px',bg:has?'color-mix(in srgb, var(--accent) 6%, transparent)':'transparent',border:'1px solid transparent',isHead:false,hasKf:false,kf:null,btns:[],swatches:[],gaps:[],onDrop:this.laneDrop(id),empty:false,hint:'',joins:[],clips:clips.filter(c=>c.track===id).map(c=>({cid:'',left:c.start*pps+'px',width:Math.max(6,clen(c)*pps)+'px',bg:'var(--border-light)',ring:RING,isFilm:false,tiles:[],hasWave:false,labelH:'100%',labelPad:'0 12px',labelBg:'transparent',icon:'+',label:'New track',sub:'',hasFx:false,sel:false,fadeInW:'0px',fadeOutW:'0px',flags:[],cursor:'grabbing',dim:1}))}};
    const laneRows=[newRow('__top'),...lanes.map(laneRow),newRow('__bottom')];
    return{laneRows,ticks,dots,total}}
};
