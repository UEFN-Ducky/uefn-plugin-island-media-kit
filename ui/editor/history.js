/* Undo history, saving and merging: what a change is called, when it is stored, how a teammate's change comes in. Mixed into the panel component (logic.js). */
window.IMKHistoryMixin=Base=>class extends Base{
  mediaEdited(a,b){if(a===b)return false;if(!Array.isArray(a)||!Array.isArray(b)||a.length!==b.length)return true;const key=m=>JSON.stringify(m.source_kind==='linked'?{id:m.id,name:m.name,asset_ref:m.asset_ref,hue:m.hue,scenes:m.scenes??null}:{...m,url:undefined,blob:undefined,frames:undefined,wave:undefined,ingest_stage:undefined,ingest_progress:undefined,ingest_error:undefined});return a.some((m,i)=>key(m)!==key(b[i]))}
  scheduleSettle(ms=700){clearTimeout(this.st);this.st=setTimeout(this.settle,ms)}
  // An edit is saved once it settles (no change for a moment, mouse released), and only when the
  // stored content really differs from what the server has.
  settle=()=>{if(!this.state.pid)return;if(this.loading||this.dragging()||this.referenceCapture){this.scheduleSettle(400);return}this.commitHistory();if(this.persistSig()===this.savedSig){if(this.state.saveState==='Unsaved')this.setState({saveState:'Saved'});return}this.save()};
  persistSlice(s=this.state){const t={};TK.forEach(k=>t[k]=s[k]);const cur={};SK.forEach(k=>cur[k]=s[k]);
    return{name:s.projName||'',t,policy:s.policy||{},seqs:(s.seqs||[]).map(q=>q.id===s.seqCur?{...q,...cur}:q),media:(s.media||[]).map(MEDIA_KEY),exports:s.exports||{}}}
  persistSig(s=this.state){return SIG(this.persistSlice(s))}
  artSig(s=this.state){const o={};TK.forEach(k=>o[k]=s[k]);return SIG(o)}
  // The state on screen now equals the server's (opened, merged, variant switched by the server).
  serverSynced(){this.savedSig=this.persistSig();this.sigEpoch=(this.sigEpoch|0)+1;this.savedArt=this.artSig();this.histBase=this.histSnap()}
  save(force){const s=this.state;this.lastSaveError=null;if(!s.pid)return Promise.resolve(false);
    const sig=this.persistSig(s);
    if(!force&&sig===this.savedSig&&!this.inflight){if(s.saveState!=='Saved')this.setState({saveState:'Saved',saveError:null});return Promise.resolve(true)}
    if(!force&&this.inflight&&sig===this.inflightSig)return this.inflight;
    const cur=(s.projects||[]).find(p=>p.id===s.pid)||{};
    const thumbs={};TK.forEach(k=>thumbs[k]=s[k]);thumbs.out=s.out;thumbs.crops=s.crops;thumbs.contrast=s.contrast;thumbs.policy=s.policy||{};thumbs.vCur=s.vCur||'A';thumbs.variants=s.variants||{};const video={};VK.forEach(k=>video[k]=s[k]);video.seqs=this.seqList();video.media=(s.media||[]).map(m=>({...m,url:null}));
    const rec={id:s.pid,name:s.projName||'Untitled island',created:cur.created||Date.now(),updated:Date.now(),preview:(s.out&&s.out.preview)||(s.src?cur.preview:null)||null,thumbs,video};
    const pid=s.pid,epoch=this.sigEpoch|0,seq=this.saveSeq=(this.saveSeq|0)+1,art=this.artSig(s);
    // "Saving…" only shows when a save takes long enough to notice.
    clearTimeout(this.savingTimer);this.savingTimer=setTimeout(()=>{if(this.inflight&&this.state.pid===pid&&this.state.saveState!=='Saving…')this.setState({saveState:'Saving…'})},350);
    const task=DB.put(rec).then(()=>{if(this.state.pid!==pid)return true;const latest=seq===this.saveSeq;if(latest&&(this.sigEpoch|0)===epoch)this.savedSig=sig;
        const clean=this.persistSig()===this.savedSig,row={id:rec.id,name:rec.name,created:rec.created,updated:rec.updated,preview:rec.preview,_summary:true,summary:{art:!!(s.src||s.ownArt),previews:Object.entries(s.out||{}).filter(([k,v])=>k!=='sizes'&&k!=='preview'&&v).length,media:(s.media||[]).length,videos:(rec.video.seqs||[]).length}};
        this.setState(st=>({saveState:latest?(clean?'Saved':'Unsaved'):st.saveState,saveError:null,projects:[row,...(st.projects||[]).filter(p=>p.id!==rec.id)]}));
        if(latest&&!clean)this.scheduleSettle();
        // Artwork edits render the six export images once, in the background, after they settle.
        if(art!==this.savedArt){this.savedArt=art;IMK.artwork.ensureSoon?.(this)}
        return true},
      e=>{const saveError=IMK.errorSummary(e);if(this.state.pid===pid){this.lastSaveError=saveError;this.setState({saveState:'Save failed',saveError,panelError:saveError.operation+': '+saveError.message});this.toast(saveError.message)}else this.toast('Could not save '+rec.name+': '+saveError.message);return false});
    const tracked=task.finally(()=>{clearTimeout(this.savingTimer);if(this.inflight===tracked){this.inflight=null;this.inflightSig=null}});
    this.inflight=tracked;this.inflightSig=sig;return tracked}
  // ---------- history: every change to thumbnails and videos, undoable (Ctrl+Z / Ctrl+Y) ----------
  newHist(){return{list:[],redo:[],n:0}}
  hist(){if(!this.H)this.H=this.newHist();return this.H}
  histSnap(s=this.state){const t={};TK.forEach(k=>t[k]=s[k]);t.policy=s.policy||{};const seqs={},order=[],cur={};SK.forEach(k=>cur[k]=s[k]);
    (s.seqs||[]).forEach(q=>{seqs[q.id]=q.id===s.seqCur?{...q,...cur}:q;order.push(q.id)});
    const media=s.media||[];if(!this.mediaSeen)this.mediaSeen=new Map();for(const m of media)this.mediaSeen.set(m.id,m);
    return{t,variant:s.vCur||'A',seqs,order,media,sigT:SIG(t),sigS:Object.fromEntries(order.map(id=>[id,SIG(seqs[id])])),sigM:SIG(media.map(m=>[m.id,m.name]))}}
  commitHistory(source='you'){const base=this.histBase;if(!base||!this.state.pid)return null;const now=this.histSnap(),parts=[],labels=[];
    const mediaName=id=>{const m=now.media.find(x=>x.id===id)||base.media.find(x=>x.id===id);return m&&m.name};
    if(now.sigT!==base.sigT&&now.variant===base.variant){parts.push({kind:'thumbs',variant:now.variant,before:base.t,after:now.t});labels.push(...thumbsLabel(base.t,now.t))}
    for(const id of new Set([...base.order,...now.order])){const a=base.seqs[id]||null,b=now.seqs[id]||null;if(a&&b&&base.sigS[id]===now.sigS[id])continue;
      parts.push({kind:'seq',id,name:(b||a).name,before:a,after:b,beforeIndex:base.order.indexOf(id),afterIndex:now.order.indexOf(id)});labels.push(...seqLabel(a,b,mediaName))}
    if(now.sigM!==base.sigM){parts.push({kind:'media',before:base.media,after:now.media});labels.push(...mediaLabel(base.media,now.media))}
    this.histBase=now;if(!parts.length)return null;
    const H=this.hist(),keys=new Set(parts.map(HKEY));
    // A new change replaces the redo steps that touched the same thing.
    H.list=H.list.filter(x=>!(x.undone&&x.parts.some(p=>keys.has(HKEY(p)))));H.redo=H.redo.filter(x=>H.list.includes(x));
    const uniq=[...new Set(labels)],e={id:++H.n,time:Date.now(),source,label:(source==='ai'?'AI: ':'')+uniq.slice(0,2).join(' · ')+(uniq.length>2?' +'+(uniq.length-2)+' more':''),parts,undone:false};
    H.list.push(e);if(H.list.length>400)H.list.splice(0,H.list.length-400);this.setState(st=>({histTick:(st.histTick|0)+1}));return e}
  histWork(){const s=this.state,t={};TK.forEach(k=>t[k]=s[k]);t.policy=s.policy||{};return{t,tChanged:false,seqs:this.seqList(),seqCur:s.seqCur,media:s.media||[]}}
  histApply(w,e,side){for(const p of e.parts){const v=p[side];
      if(p.kind==='thumbs'){w.t={...w.t,...v};w.tChanged=true}
      else if(p.kind==='seq'){const i=w.seqs.findIndex(q=>q.id===p.id);if(v==null){if(i>=0&&w.seqs.length>1)w.seqs=w.seqs.filter(q=>q.id!==p.id)}else if(i>=0)w.seqs=w.seqs.map(q=>q.id===p.id?v:q);else{const at=Math.max(0,Math.min(w.seqs.length,side==='before'?p.beforeIndex:p.afterIndex));w.seqs=[...w.seqs.slice(0,at),v,...w.seqs.slice(at)]}}
      else if(p.kind==='media'){const live=new Map(w.media.map(m=>[m.id,m]));w.media=v.map(m=>live.get(m.id)||this.mediaSeen?.get(m.id)||m)}}
    return w}
  histCommitWork(w){const seqCur=w.seqs.some(q=>q.id===w.seqCur)?w.seqCur:w.seqs[0].id,q=w.seqs.find(x=>x.id===seqCur),V={};SK.forEach(k=>{if(q[k]!==undefined)V[k]=q[k]});if(!Array.isArray(V.lanes)||!V.lanes.length)V.lanes=LANES0();if(!Array.isArray(V.clips))V.clips=[];
    if(seqCur!==this.state.seqCur&&this.state.playing)this.pause(QUIET);
    this.loading=true;this.setState(st=>({...(w.tChanged?w.t:{}),seqs:w.seqs,seqCur,...V,media:w.media,sel:[],histTick:(st.histTick|0)+1}),()=>{this.loading=false;this.histBase=this.histSnap();this.scheduleSettle(300);if(w.tChanged)this.queue();this.draw?.(this.tNow||0)})}
  async histVariant(e){const p=e.parts.find(x=>x.kind==='thumbs');if(p&&p.variant!==(this.state.vCur||'A')){await this.switchVariant(p.variant);await new Promise(r=>this.setState({},r))}}
  canUndo(){return this.hist().list.some(e=>!e.undone)}
  canRedo(){const H=this.hist();return H.redo.some(e=>e.undone&&H.list.includes(e))}
  undo=async()=>{if(this.loading||!this.state.pid)return;this.commitHistory();const H=this.hist(),e=[...H.list].reverse().find(x=>!x.undone);if(!e){this.toast('Nothing to undo');return}
    await this.histVariant(e);const w=this.histApply(this.histWork(),e,'before');e.undone=true;H.redo.push(e);this.histCommitWork(w);this.toast('Undone: '+e.label)};
  redo=async()=>{if(this.loading||!this.state.pid)return;this.commitHistory();const H=this.hist();let e;while((e=H.redo.pop())&&!(e.undone&&H.list.includes(e)));if(!e){this.toast('Nothing to redo');return}
    await this.histVariant(e);const w=this.histApply(this.histWork(),e,'after');e.undone=false;this.histCommitWork(w);this.toast('Redone: '+e.label)};
  histMatch(e,f){return !f||f==='all'||(f==='thumbs'?e.parts.some(p=>p.kind==='thumbs'):f==='videos'?e.parts.some(p=>p.kind!=='thumbs'):e.parts.some(p=>p.kind==='seq'&&'seq:'+p.id===f))}
  // A click on a step: everything after it (in the list being looked at) is undone, or undone steps up
  // to it are redone. Steps of other videos or of the thumbnails stay as they are.
  histJump=async(target,filter)=>{if(this.loading||!this.state.pid)return;this.commitHistory();const H=this.hist(),match=e=>this.histMatch(e,filter);let w=null;
    const step=async(e,side)=>{const p=e.parts.find(x=>x.kind==='thumbs');if(p&&p.variant!==(this.state.vCur||'A')){if(w){this.histCommitWork(w);await new Promise(r=>this.setState({},r));w=null}await this.histVariant(e)}if(!w)w=this.histWork();this.histApply(w,e,side)};
    if(!target||!target.undone){for(const e of [...H.list].reverse()){if(e===target)break;if(!e.undone&&match(e)){await step(e,'before');e.undone=true;H.redo.push(e)}}}
    else{for(const e of H.list){if(e.undone&&match(e)){await step(e,'after');e.undone=false;H.redo=H.redo.filter(x=>x!==e)}if(e===target)break}}
    if(w)this.histCommitWork(w);else this.setState(st=>({histTick:(st.histTick|0)+1}))};
  histVals(s){const H=this.hist(),f=s.histFilter||'all',seqL=this.seqList(),seqName=id=>(seqL.find(q=>q.id===id)||{}).name;
    const scope=e=>[...new Set(e.parts.map(p=>p.kind==='thumbs'?'Thumbnails'+(p.variant==='B'?' B':''):p.kind==='seq'?(seqName(p.id)||p.name||'Video'):'Media'))].slice(0,2).join(' · ');
    const dot=e=>e.source==='ai'?'var(--amber)':e.parts.some(p=>p.kind==='thumbs')?'var(--purple)':e.parts.some(p=>p.kind==='media')?'var(--blue)':'var(--accent)';
    const filters=[['all','All'],['thumbs','Thumbnails'],['videos','Videos'],...seqL.map(q=>['seq:'+q.id,q.name])].map(([k,l])=>{const on=k===f;return{label:l,count:String(H.list.filter(e=>this.histMatch(e,k)).length),bg:on?'var(--accent)':'transparent',color:on?'var(--fg-inverse)':'var(--fg-dim)',border:on?'var(--accent)':'var(--border)',onClick:()=>this.setState({histFilter:k})}});
    const list=H.list.filter(e=>this.histMatch(e,f)),last=[...list].reverse().find(e=>!e.undone);
    const rows=[...list].reverse().map(e=>({label:e.label,title:e.label+(e.undone?' (undone: click to redo up to here)':' (click to go back to right after this)'),meta:[scope(e),ago(e.time),e.source==='ai'?'AI agent':'You',e.undone?'undone':''].filter(Boolean).join(' · '),dot:dot(e),bg:e===last?'var(--bg-hover)':'transparent',opacity:e.undone?'.5':'1',strike:e.undone?'line-through':'none',isCurrent:e===last,onClick:()=>this.histJump(e,f)}));
    rows.push({label:'Start',title:'Go back to how this was when you opened the project',meta:f==='all'?'How the project was when you opened it':'How this was when you opened the project',dot:'var(--muted)',bg:!last?'var(--bg-hover)':'transparent',opacity:'1',strike:'none',isCurrent:!last,onClick:()=>this.histJump(null,f)});
    const nextUndo=[...H.list].reverse().find(e=>!e.undone),nextRedo=[...H.redo].reverse().find(e=>e.undone&&H.list.includes(e));
    return{histOpen:!!s.histOpen,toggleHist:()=>{this.commitHistory();this.setState({histOpen:!s.histOpen,menuOpen:false,seqMenu:false})},closeHist:()=>this.setState({histOpen:false}),
      histUndo:()=>this.undo(),histRedo:()=>this.redo(),cantUndo:!nextUndo,cantRedo:!nextRedo,undoColor:nextUndo?'var(--fg)':'var(--muted)',redoColor:nextRedo?'var(--fg)':'var(--muted)',
      undoTitle:nextUndo?'Undo '+nextUndo.label+' (Ctrl+Z)':'Nothing to undo',redoTitle:nextRedo?'Redo '+nextRedo.label+' (Ctrl+Y)':'Nothing to redo',
      histCount:String(H.list.filter(e=>!e.undone).length),histFilters:filters,histRows:rows,histEmpty:!list.length,histEmptyText:f==='all'?'Nothing changed yet. Every change to the thumbnails and videos shows up here, also the ones an AI agent makes.':'Nothing changed here yet.'}}
  normalizeProject(p){const t=p.thumbs||{},v=p.video||{};const T={out:t.out||{},crops:t.crops||{},contrast:t.contrast||{}};TK.forEach(k=>{if(t[k]!==undefined)T[k]=t[k]});T.adj={...ADJ0,...(T.adj||{})};
    const V={};VK.forEach(k=>{if(v[k]!==undefined)V[k]=v[k]});if(!Array.isArray(V.media))V.media=[];V.media=V.media.map(m=>({...m,url:m.blob?URL.createObjectURL(m.blob):(m.url||null)}));
    // A project without videos gets its first two; existing projects are taken as they are (adding a
    // missing kind on every open made a new, unsaved video each time).
    let synth=false;if(!Array.isArray(V.seqs)||!V.seqs.length){const m0=V.vMode==='gameplay'?'gameplay':'trailer',q={...SEQ0(m0,1)};SK.forEach(k=>{if(V[k]!==undefined)q[k]=V[k]});q.vMode=m0;const o=SEQ0(m0==='trailer'?'gameplay':'trailer',1);V.seqs=m0==='trailer'?[q,o]:[o,q];V.seqCur=q.id;synth=true}
    const q=V.seqs.find(x=>x.id===V.seqCur)||V.seqs[0];V.seqCur=q.id;SK.forEach(k=>{if(q[k]!==undefined)V[k]=q[k]});if(!Array.isArray(V.lanes)||!V.lanes.length)V.lanes=LANES0();if(!Array.isArray(V.clips))V.clips=[];
    return{T,V,policy:p.policy||t.policy||{},vCur:p.vCur||t.vCur||'A',variants:p.variants||t.variants||{},variantKeys:p._variantKeys||[],name:p.name,synth}}
  // Someone else changed the open project: their change comes in, what is on screen stays, and an edit
  // made here that was not saved yet is kept (and saved on top).
  mergeServer(p){if(!p||p.id!==this.state.pid)return;this.commitHistory();const s=this.state,dirty=this.persistSig()!==this.savedSig,N=this.normalizeProject(p);
    let seqs=N.V.seqs,seqCur=seqs.some(q=>q.id===s.seqCur)?s.seqCur:N.V.seqCur;
    if(dirty){const mine=this.seqList().find(q=>q.id===s.seqCur);if(mine){seqs=seqs.some(q=>q.id===mine.id)?seqs.map(q=>q.id===mine.id?mine:q):[...seqs,mine];seqCur=mine.id}}
    const q=seqs.find(x=>x.id===seqCur)||seqs[0];seqCur=q.id;const V={};SK.forEach(k=>{if(q[k]!==undefined)V[k]=q[k]});if(!Array.isArray(V.lanes)||!V.lanes.length)V.lanes=LANES0();if(!Array.isArray(V.clips))V.clips=[];
    const old=new Map((s.media||[]).map(m=>[m.id,m]));let media=N.V.media.map(m=>{const o=old.get(m.id);return o&&o.asset_ref===m.asset_ref&&!m.url&&o.url?{...m,url:o.url,blob:o.blob||m.blob,frames:m.frames||o.frames,wave:m.wave||o.wave}:m});
    if(dirty)for(const m of s.media||[])if(!media.some(x=>x.id===m.id))media.push(m);
    for(const id of Object.keys(this.pool)){const c=V.clips.find(x=>x.id===id),was=(s.clips||[]).find(x=>x.id===id);if(!c||!was||c.mediaId!==was.mediaId){try{this.pool[id].pause()}catch(_){}delete this.pool[id]}}
    const art=dirty?{}:{...N.T,policy:N.policy,vCur:N.vCur,projName:N.name,variants:N.variants,variantKeys:N.variantKeys},artChanged=!dirty&&this.artSig(N.T)!==this.artSig(s);
    this.loading=true;this.setState({...art,media,seqs,seqCur,...V,exports:N.V.exports||s.exports||{},sel:(s.sel||[]).filter(id=>V.clips.some(c=>c.id===id)),submission:null},()=>{this.loading=false;
      if(!dirty){this.savedSig=this.persistSig();this.sigEpoch=(this.sigEpoch|0)+1;this.savedArt=this.artSig()}else this.scheduleSettle();
      this.commitHistory('ai');if(artChanged)this.queue();this.draw?.(this.tNow||0)})}
};
