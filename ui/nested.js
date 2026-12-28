/* Nested videos, adjustment clips and detached sound in the preview. Plugs in through ui/ext.js.
   The backend turns such a video into plain clips for the export (imk_edit_resolved); the preview plays that same
   list. The timeline, the selection and the saved project keep the real clips. A video with none of these asks nothing.
   The answer is about the saved project, so it is asked for once an edit is stored; until then the last answer is
   used with what changed on the timeline since. */
(()=>{
'use strict';
const EXT=window.IMKExt;if(!EXT)return;
const HOLD=3000;  // how long the last picture stays when there is no answer yet
const special=(c,md)=>c.kind==='seq'||c.kind==='adjust'||(c.kind==='audio'&&md(c.mediaId)?.kind==='video');
const texts=new WeakMap(),text=q=>{let t=texts.get(q);if(!t)texts.set(q,t=JSON.stringify([q.id,q.name,q.aspect,q.clips,q.lanes]));return t};
// Everything the answer depends on: these clips, the videos inside them, the tracks, and what an adjustment clip lies over.
function keyOf(s,list){const out=[s.aspect,list,s.lanes.map(l=>[l.id,l.main,l.hide,l.mute,l.bus])],seen=new Set([s.seqCur]);
  const walk=clips=>{for(const c of clips||[])if(c.kind==='seq'&&!seen.has(c.seqId)){seen.add(c.seqId);const q=(s.seqs||[]).find(x=>x.id===c.seqId);out.push(q?text(q):c.seqId);if(q)walk(q.clips)}};
  walk(list);if(list.some(c=>c.kind==='adjust'))out.push(s.clips.map(c=>[c.id,c.track,c.start,EXT.length(c)]));
  return JSON.stringify(out)}
const outerOf=(id,was)=>{for(let i=id.indexOf('.');i>0;i=id.indexOf('.',i+1)){const c=was.get(id.slice(0,i));if(c)return c}return null};
// The answer, with what changed on the timeline since it was asked.
function merge(row,s,md){const now=new Map(s.clips.map(c=>[c.id,c])),was=row.clips,clips=[];
  for(const r of row.item.clips){const o=was.get(r.id)||outerOf(r.id,was),c=o&&now.get(o.id);if(!c)continue;
    if(c===o){clips.push(r);continue}
    if(r.id!==o.id){const loud=(c.volume??1)/((o.volume??1)||1);clips.push({...r,start:r.start+c.start-o.start,volume:(r.volume??1)*loud,muted:!!(c.muted||(!o.muted&&r.muted))});continue}
    const m={...c,track:c.track===o.track?r.track:c.track},added=(r.fx||[]).slice((o.fx||[]).length);if(added.length)m.fx=[...(c.fx||[]),...added];
    if(!r.kind)delete m.kind;clips.push(m)}
  for(const c of s.clips)if(!was.has(c.id)&&!special(c,md))clips.push(c);
  // Hidden, muted and solo tracks count at once; the tracks made for a nested video or a detached sound follow theirs.
  const live=new Map(s.lanes.map(l=>[l.id,l])),lanes=row.item.lanes.map(l=>{const q=live.get(l.id);if(q)return q;
    const o=outerOf(l.id,was),base=live.get(o?o.track:l.id.replace(/\.sound$/,''));return base&&!!base.solo!==!!l.solo?{...l,solo:base.solo}:l});
  const known=new Set(lanes.map(l=>l.id)),first=s.lanes.findIndex(l=>known.has(l.id));
  s.lanes.forEach((l,i)=>{if(!known.has(l.id))i<first?lanes.splice(i,0,l):lanes.push(l)});
  return{clips,lanes,opened:true}}

let panel=null;const attach=IMK.attach;IMK.attach=c=>{panel=c;return attach(c)};
window.IMKNested={
  // A saved video with its nested videos opened, as the export gets it: their titles need their fonts captured too.
  async open(sequence){if(!sequence.clips.some(c=>c.kind==='seq'))return sequence;
    return(await IMK.rpc('imk_edit_resolved',{project_id:panel.state.pid,sequence_id:sequence.id})).item}
};

EXT.part('clip',String.raw`<sc-if value="{{ c.nsError }}"><div data-nested-error="1" title="{{ c.nsError }}" style="position:absolute;left:0;right:0;bottom:0;padding:1px 12px;background:var(--red);color:var(--fg-inverse);font-size:10px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">{{ c.nsError }}</div></sc-if>`);
EXT.mixin(Base=>class extends Base{
  nsRows=new Map();nsTick=0;
  // What the preview plays instead of the timeline's clips, or null. Runs with every frame, works only after a change.
  nsView(){const s=this.state,q=this.nsSeen;
    if(q&&q.clips===s.clips&&q.lanes===s.lanes&&q.seqs===s.seqs&&q.media===s.media&&q.seqCur===s.seqCur&&q.aspect===s.aspect&&q.pid===s.pid&&q.tick===this.nsTick)return q.out;
    const seen=this.nsSeen={clips:s.clips,lanes:s.lanes,seqs:s.seqs,media:s.media,seqCur:s.seqCur,aspect:s.aspect,pid:s.pid,tick:this.nsTick,out:null},md=id=>this.md(id),list=s.pid?(s.clips||[]).filter(c=>special(c,md)):[];
    if(!list.length)return null;
    const id=s.pid+':'+s.seqCur,row=this.nsRows.get(id);seen.id=id;seen.key=keyOf(s,list);
    if(!row||row.key!==seen.key)this.nsWant();
    // Without an answer the plain clips play; a detached sound has a picture nobody should see.
    return seen.out=row&&row.item?merge(row,s,md):{clips:s.clips.filter(c=>!special(c,md)),lanes:s.lanes,waits:!row}}
  // The clips and tracks of this video as the export gets them; null while they are not known, or when they are the timeline's own.
  nsOpen(){const v=this.nsView();return v&&v.opened?v:null}
  nsWant(){if(this.nsBusy)return;this.nsBusy=true;clearTimeout(this.nsTimer);this.nsTimer=setTimeout(()=>this.nsAsk(),60)}
  async nsAsk(wait=250){const again=()=>{this.nsTimer=setTimeout(()=>this.nsAsk(Math.min(2000,wait*1.5)),wait)};
    if(!this.state.pid){this.nsBusy=false;return}
    // The answer describes what is stored: a drag or an edit that is not saved yet comes first.
    if(this.loading||this.inflight||this.dragging()||this.persistSig()!==this.savedSig)return again();
    this.nsView();const s=this.state,q=this.nsSeen,done=()=>{this.nsBusy=false;this.nsTick++;this.dirty=true};
    if(!q.key||this.nsRows.get(q.id)?.key===q.key)return done();
    let item=null,error='';
    try{item=(await IMK.rpc('imk_edit_resolved',{project_id:s.pid,sequence_id:s.seqCur})).item}
    catch(e){if(!e.code&&!this.nsFailed){this.nsFailed=true;return again()}error=String(e.message||e)}
    this.nsFailed=false;if(this.nsRows.size>20)this.nsRows.clear();
    this.nsRows.set(q.id,{key:q.key,item,error,clips:new Map(s.clips.map(c=>[c.id,c]))});done();
    if((this.state.nsError||'')!==error)this.setState({nsError:error})}
  nsWith(view,run){if(!view||this.nsIn)return run();const keep=this.state;this.nsIn=true;this.state={...keep,clips:view.clips,lanes:view.lanes};try{return run()}finally{this.state=keep;this.nsIn=false}}
  draw(t){const v=this.nsIn?null:this.nsView(),seq=this.state.pid+':'+this.state.seqCur;
    if(v&&v.waits&&this.nsDrawn===seq){const now=performance.now();if(!this.nsSince){this.nsSince=now;setTimeout(()=>{this.dirty=true},HOLD+50)}if(now-this.nsSince<HOLD)return}
    else this.nsSince=0;
    this.nsDrawn=seq;return this.nsWith(v,()=>super.draw(t))}
  sync(t,playing){return this.nsWith(this.nsIn?null:this.nsView(),()=>super.sync(t,playing))}
  ensureAudio(){return this.nsWith(this.nsIn?null:this.nsView(),()=>super.ensureAudio())}
  // A click on the picture of a nested video picks its clip; there is nothing to move or turn, its look is changed inside it.
  gzDown=(down=>e=>{if(e.button===0&&this.state.tab==='video'&&!this.state.playing){const seen=this.gzVisible(),at=seen.findIndex(c=>c.kind==='seq'),hit=at<0?null:this.gzHit(this.gzPoint(e));
      if(at>=0&&!(hit&&((this.state.sel||[])[0]===hit.clip.id||seen.indexOf(hit.clip)<at))){e.preventDefault();e.stopPropagation();this.setState({sel:[seen[at].id]});this.gzDirty=true;return}}
    return down(e)})(this.gzDown);
  laneVals(s,k){const out=super.laneVals(s,k),odd=new Map(s.clips.filter(c=>c.kind==='seq'||c.kind==='adjust').map(c=>[c.id,c])),row=this.nsRows.get(s.pid+':'+s.seqCur),error=row?row.error:'';
    if(!odd.size&&!error)return out;
    const video=c=>(s.seqs||[]).find(q=>q.id===c.seqId),nested=[...odd.values()].filter(c=>c.kind==='seq');
    let guilty=error?nested.filter(c=>{const q=video(c);return!q||(q.aspect||'16:9')!==(s.aspect||'16:9')||error.includes('"'+q.name+'"')}):[];
    if(error&&!guilty.length)guilty=nested.length?nested:s.clips.filter(c=>special(c,id=>this.md(id)));const bad=new Set(guilty.map(c=>c.id));
    for(const r of out.laneRows)r.clips=r.clips.map(v=>{const c=odd.get(v.cid);if(!c&&!bad.has(v.cid))return v;
      return{...v,...(c?c.kind==='seq'?{icon:'⧉',label:video(c)?.name||'Missing video'}:{icon:'◐',label:'Adjustment'}:{}),nsError:bad.has(v.cid)?error:''}});
    return out}
});
})();
