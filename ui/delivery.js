/* Deliveries on the Submission tab: a row per place with its video, format, checks and state, and one button that makes
   every file. backend/delivery holds the rules and does the work (export, checks, a folder per place); this starts it and
   shows it. All values live under dl; the markup is in template-submit.js. */
(()=>{
'use strict';
const SIZES={'16:9':[1920,1080],'9:16':[1080,1920],'1:1':[1080,1080],'4:5':[1080,1350]};
const KINDS={mp4:{label:'MP4',container:'mp4',video_codec:'h264',audio_codec:'aac'},prores:{label:'MOV · ProRes',container:'mov',video_codec:'prores',audio_codec:'pcm_s16le'},webm:{label:'WebM',container:'webm',video_codec:'vp9',audio_codec:'opus'}};
const RATES=[24,25,30,50,60],MBITS=[4,6,8,12,16,25,40];
const LINES=[480,720,1080,1440,2160],GROUPS=[['social','Social'],['epic','Fortnite'],['store','Stores']];
const STATES={queued:'Waiting',rendering:'Rendering',finishing:'Finishing',checking:'Checking the file'};
// Known only once the file is there; before that they are not worth a line.
const LATER=new Set(['bytes','video_bitrate','audio_bitrate','caption_bytes','caption_format','post_text','alt_text']);
const EPIC_LINE='not sponsored, endorsed, or administered by epic games';
const said=e=>{try{return IMK.errorSummary(e).message}catch(_){return String(e&&e.message||e||'Something went wrong.')}};
const clock=t=>Math.floor(t/60)+':'+String(Math.floor(t%60)).padStart(2,'0');
const length=c=>window.IMKExt?.length?window.IMKExt.length(c):(c.out-(c.in||0))/(c.speed||1);
const active=j=>!!j&&j.status in STATES;
const same=(a,b)=>['sequence_id','kind','resolution','fps','video_bitrate'].every(k=>(a[k]||0)===(b[k]||0));

function dims(aspect,lines){const b=SIZES[aspect||'16:9']||SIZES['16:9'],f=lines/Math.min(...b),even=v=>Math.max(2,Math.round(v*f/2)*2);return[even(b[0]),even(b[1])]}
// What the sequence is, measured from the timeline, and where each thing is to be found on it.
function measure(seq,media,kind,lines){
  const clips=seq.clips||[],lanes=new Map((seq.lanes||[]).map(l=>[l.id,l])),main=(seq.lanes||[]).find(l=>l.main)?.id||'V1',find=id=>media.find(m=>m.id===id);
  const kindOf=c=>c.kind||find(c.mediaId)?.kind||'video',end=clips.reduce((a,c)=>Math.max(a,c.start+length(c)),0),from=seq.inPt??0,to=seq.outPt??end;
  const used=clips.filter(c=>c.start<to-.001&&c.start+length(c)>from+.001).sort((a,b)=>a.start-b.start),shown=used.filter(c=>!lanes.get(c.track)?.hide);
  const over=shown.filter(c=>kindOf(c)==='text'||kindOf(c)==='image'),footage=shown.filter(c=>kindOf(c)==='video'),sound=used.filter(c=>kindOf(c)==='audio'&&!c.muted&&!lanes.get(c.track)?.mute);
  const plain=c=>(c.speed??1)===1&&!c.rev&&!(c.ramp||[]).length&&!c.hold,retimed=footage.find(c=>!plain(c)),takes=footage.filter(c=>c.track===main);
  const rates=[...new Set(footage.map(c=>find(c.mediaId)?.fps).filter(Boolean).map(String))],[n,d]=(rates[0]||'').split('/'),fps=kind==='webm'?30:rates.length===1?Number(n)/Number(d||1):footage.length?undefined:30;
  const [width,height]=dims(seq.aspect,lines),k=KINDS[kind],second=footage.find(c=>c!==takes[0]);
  const at=c=>c?Math.max(from,c.start):undefined;
  return{empty:!used.length,length:Math.max(0,to-from),from,
    facts:{width,height,duration:Math.round(Math.max(0,to-from)*1000)/1000,container:k.container,video_codec:k.video_codec,audio_codec:k.audio_codec,audio_rate:48000,channels:2,...(Number.isFinite(fps)&&fps>0?{fps:Math.round(fps*1000)/1000}:{}),
      overlays:over.length>0,single_take:footage.length===1&&takes.length===1,speed:retimed?((retimed.speed??1)!==1?retimed.speed:0):1,extra_audio:sound.length>0,
      epic_line:shown.some(c=>kindOf(c)==='text'&&String(c.text||'').replace(/\s+/g,' ').toLowerCase().includes(EPIC_LINE)),final:false},
    marks:{overlays:{t:at(over[0]),clip:over[0]?.id},single_take:{t:at(second),clip:second?.id},speed:{t:at(retimed),clip:retimed?.id},extra_audio:{t:at(sound[0]),clip:sound[0]?.id}}};
}
// A finding points at the frame it is about: its own time (checks of a finished file), or the clip that causes it.
function place(finding,m){let t=finding.t,clip=null;if(!Number.isFinite(t)){const mark=m.marks[finding.field];if(mark){t=mark.t;clip=mark.clip||null}if(finding.rule==='duration_max'&&m.length>finding.value)t=m.from+finding.value}
  return Number.isFinite(t)?{t,clip}:null}

const joined=list=>list.length<2?list.join(''):list.slice(0,-1).join(', ')+' and '+list[list.length-1];
const rounded=v=>String(Math.round(v*1000)/1000);
// What a video exports at when nothing is chosen, from the backend; asked again when its recordings change (once that is saved).
class Rates{
  constructor(c){this.c=c;this.known={}}
  of(seq){const s=this.c.state,id=s.pid+'|'+seq.id,row=this.known[id],key=JSON.stringify([(seq.clips||[]).map(q=>q.mediaId||q.seqId||0),seq.fps||'',(s.media||[]).map(m=>m.fps||0)]);
    if(!row||row.key!==key){const now=this.known[id]={key,report:row?.report},ask=()=>IMK.rpc('imk_video_rate',{project_id:s.pid,sequence_id:seq.id}).then(r=>{if(this.known[id]===now){now.report=r;this.c.setState({dlTick:(this.c.state.dlTick||0)+1})}}).catch(()=>{});
      if(row)setTimeout(ask,2500);else Promise.resolve().then(ask)}
    return this.known[id].report}
}
const rates=new WeakMap(),ratesOf=c=>{if(!rates.has(c))rates.set(c,new Rates(c));return rates.get(c)};
const recorded=report=>[...new Set((report.sources||[]).map(q=>q.fps))];
// Why Epic's trailer file can't be made from this video, or ''.
const notForEpic=report=>!report||report.epic_ok?'':report.mixed?"Epic's trailer needs one frame rate, and these recordings have "+joined(recorded(report))+' fps. Use recordings with one rate, or export an MP4.'
  :"Epic's trailer keeps the recorded "+joined(recorded(report))+" fps. Set this video's frame rate back to automatic, or export an MP4.";

class Panel{
  constructor(c){this.c=c;this.pid=null;this.saves=Promise.resolve();this.reset();this.places=[];this.presets={};this.loaded=false}
  reset(){clearTimeout(this.timer);clearTimeout(this.later);clearTimeout(this.typing);this.rows=[];this.texts={};this.items={};this.checks={};this.open={};this.adding=false;this.error='';this.working=false;this.ready=false;this.seen=null}
  show(){this.c.setState({dlTick:(this.c.state.dlTick||0)+1})}
  fail(e){this.error=said(e);this.show()}
  follow(pid){if(this.pid===pid)return;this.pid=pid;this.reset();if(pid)this.load()}
  async load(){const pid=this.pid;this.error='';
    try{if(!this.loaded){const [a,b]=await Promise.all([IMK.rpc('imk_delivery_places',{}),IMK.rpc('imk_delivery_presets',{})]);this.places=(a.places||[]).filter(p=>p.group!=='live');this.presets=Object.fromEntries((b.presets||[]).map(p=>[p.id,p]));this.loaded=true}
      const [kept,run]=await Promise.all([IMK.rpc('imk_delivery_rows',{project_id:pid}),IMK.rpc('imk_delivery_status',{project_id:pid})]);if(this.pid!==pid)return;
      this.rows=(kept.rows||[]).filter(r=>this.spot(r.place));this.texts=kept.texts||{};this.ready=true;this.seen=null;this.take(run)}
    catch(e){if(this.pid===pid)this.fail(e)}}
  spot(id){return this.places.find(p=>p.id===id)}
  // The list is written in order, so an older one never lands on top of a newer one.
  store(){clearTimeout(this.typing);const pid=this.pid,rows=this.rows.map(r=>({...r})),texts={...this.texts};
    return this.saves=this.saves.then(()=>IMK.rpc('imk_delivery_rows',{project_id:pid,rows,texts})).then(()=>true).catch(e=>{if(this.pid===pid)this.fail(e);return false})}
  write(key,value){this.texts={...this.texts,[key]:value};clearTimeout(this.typing);this.typing=setTimeout(()=>this.store(),600);this.show()}
  videos(){return this.c.seqList()}
  video(row){return this.videos().find(q=>q.id===row.sequence_id)}
  fits(p){return p.presets.map(id=>this.presets[id]).filter(Boolean)}
  // The first video in a shape the place wants, and that shape's format.
  suggest(p){const wants=this.fits(p).filter(x=>x.exportable),videos=this.videos(),mode=p.id==='epic_gameplay'?'gameplay':p.id==='epic_discover'?'trailer':'';let seq=null,preset=null;
    for(const x of wants){seq=videos.find(q=>(q.aspect||'16:9')===x.aspect&&(!mode||q.vMode===mode));if(seq){preset=x;break}}
    seq=seq||(mode&&videos.find(q=>q.vMode===mode))||videos.find(q=>q.id===this.c.state.seqCur)||videos[0];preset=preset||wants[0];
    return seq?{place:p.id,sequence_id:seq.id,kind:preset?.kind||'mp4',resolution:preset?Math.min(preset.width,preset.height):1080}:null}
  toggle(id){const had=this.rows.some(r=>r.place===id);if(had)this.rows=this.rows.filter(r=>r.place!==id);else{const row=this.suggest(this.spot(id));if(!row){this.error='Make a video first.';return this.show()}this.rows=[...this.rows,row]}this.error='';this.store();this.show()}
  change(id,patch){this.rows=this.rows.map(r=>{if(r.place!==id)return r;const next={...r,...patch};if(next.kind!=='mp4')next.video_bitrate=0;if(next.kind==='prores')next.fps=0;for(const k of ['fps','video_bitrate'])if(!next[k])delete next[k];return next});this.store();this.show()}
  read(row){const seq=this.video(row),p=this.spot(row.place),found=this.items[row.place],job=found&&(active(found)||same(found.row||{},row))?found:null,stale=!!job&&!!job.stale&&!active(job),done=!!job&&job.status==='succeeded'&&!stale&&!job.missing;
    if(!seq)return{p,seq:null,job,findings:[{severity:'block',message:'This video is gone. Choose another one.'}],loading:false,blocked:true};
    const m=measure(seq,this.c.state.media||[],row.kind,row.resolution),report=ratesOf(this.c).of(seq);if(report&&(row.kind!=='webm'||report.chosen))m.facts.fps=Number(report.fps);
    const rate=m.facts.fps,mixed=!!report?.mixed&&!row.fps&&row.kind!=='webm',own=[],text=[this.texts.title,this.texts.description,this.texts.tags].map(t=>(t||'').trim()).filter(Boolean).join('\n\n');
    if(row.fps)m.facts.fps=row.fps;if(row.video_bitrate)m.facts.video_bitrate=row.video_bitrate;if(text)m.facts.post_text=text.length;
    if(m.empty)own.push({severity:'block',message:'This video has no clips yet.'});
    if(row.kind==='prores'&&notForEpic(report))own.push({severity:'block',field:'fps',message:notForEpic(report)});
    const wants=[...new Set(this.fits(p).map(x=>x.aspect))],aspect=seq.aspect||'16:9',shape=wants.length>0&&!wants.includes(aspect);
    if(shape)own.push({severity:'suggestion',message:'This video is '+aspect+'. '+p.label+' looks best in '+wants.join(' or ')+'.'});
    const keep=f=>!(shape&&f.field==='aspect'&&f.severity==='suggestion');
    // A finished file was measured itself: that counts, not what the timeline promised.
    if(done)return{p,seq,m,rate,mixed,job,stale,done,findings:[...own,...(job.findings||[]).filter(keep)],loading:false,failed:'',blocked:false};
    const ask=row.place+'|'+JSON.stringify(m.facts),known=this.checks[ask];if(!known)this.ask(ask,row.place,m.facts);
    const findings=[...own,...(known?.findings||[]).filter(f=>keep(f)&&!(f.severity==='review'&&LATER.has(f.field)))];
    return{p,seq,m,rate,mixed,job,stale,done,findings,loading:!known||!!known.loading,failed:known?.error||'',blocked:findings.some(f=>f.severity==='block')}}
  ask(key,id,facts){this.checks[key]={loading:true};const all=this.checks;Promise.resolve().then(()=>IMK.rpc('imk_delivery_check',{place:id,facts})).then(r=>{all[key]={findings:r.findings||[]}}).catch(e=>{all[key]={error:said(e)}}).then(()=>{if(all===this.checks)this.show()})}
  // A warning opens the video at the frame it is about, with the clip selected.
  go(seq,spot){const c=this.c,then=()=>{c.pause?.();c.setState({tab:'video',sel:spot.clip?[spot.clip]:[]},()=>c.seek(spot.t))};if(c.state.seqCur!==seq.id){c.switchSeq(seq.id);setTimeout(then,0)}else then()}
  waiting(rows){return rows.filter(row=>{const r=this.read(row);return r.seq&&!r.blocked&&!r.loading&&!r.failed&&!active(r.job)&&!r.done})}
  async export(rows=this.rows){if(this.working)return;const pid=this.pid,todo=this.waiting(rows);if(!todo.length)return;
    this.working=true;this.error='';this.show();
    try{if(await this.c.save()!==true)throw Error('The project could not be saved. Save it again, then export.');
      if(!await this.store())return;
      // Text is drawn with this window's colours and fonts, so they go along with every video.
      const item=(await IMK.rpc('imk_project_get',{project_id:pid})).item,render_contexts={};
      for(const id of new Set(todo.map(r=>r.sequence_id))){const seq=item.video.seqs.find(q=>q.id===id);if(!seq)throw Error('This video is not saved yet. Try again.');render_contexts[id]=await IMKRenderContext.capture(seq)}
      const run=await IMK.rpc('imk_delivery_export',{project_id:pid,places:todo.map(r=>r.place),render_contexts});if(this.pid===pid)this.take(run)
    }catch(e){if(this.pid===pid)this.error=said(e)}
    finally{if(this.pid===pid){this.working=false;this.show()}}}
  async stop(id){const pid=this.pid;try{const run=await IMK.rpc('imk_delivery_stop',{project_id:pid,place:id});if(this.pid===pid)this.take(run)}catch(e){this.fail(e)}}
  // Looks again only while something is on its way.
  take(run){this.items=run.items||{};this.folder=run.folder||'';clearTimeout(this.timer);if(Object.values(this.items).some(active))this.timer=setTimeout(()=>this.poll(),IMK.hidden?4000:1200);this.show()}
  async poll(){clearTimeout(this.timer);const pid=this.pid;if(!pid)return;if(IMK.hidden){this.timer=setTimeout(()=>this.poll(),4000);return}
    try{const run=await IMK.rpc('imk_delivery_status',{project_id:pid});if(this.pid===pid)this.take(run)}
    catch(e){if(this.pid!==pid)return;if(said(e)!==this.error)this.fail(e);if(Object.values(this.items).some(active))this.timer=setTimeout(()=>this.poll(),4000)}}
  // An edit makes a finished file old: ask again once the edit is saved.
  watch(){const now=JSON.stringify(this.rows.map(r=>{const q=this.video(r);return q&&[q.clips,q.lanes,q.inPt,q.outPt,q.aspect,q.audio,q.captions]}));if(this.seen!==null&&this.seen!==now&&Object.keys(this.items).length){clearTimeout(this.later);this.later=setTimeout(()=>this.poll(),2500)}this.seen=now}
  async reveal(j){try{await IMK.rpc('imk_export_reveal',{path:j.path})}catch(e){this.fail(e);this.poll()}}
  state(r){const j=r.job;if(active(j))return[STATES[j.status]+(j.status==='rendering'||j.status==='finishing'?' '+Math.round(j.progress||0)+'%':''),'var(--blue)'];
    if(j&&j.status==='failed'&&!r.stale)return['Failed','var(--red)'];if(r.blocked)return['Fix first','var(--red)'];if(r.failed)return['Not checked','var(--amber)'];if(r.loading)return['Checking','var(--muted)'];
    if(r.done)return r.findings.some(f=>f.severity==='block')?['Done, needs a fix','var(--red)']:['Done','var(--green)'];
    if(j&&j.status==='succeeded')return j.missing&&!r.stale?['The file is gone','var(--amber)']:['Changed since the export','var(--amber)'];if(j&&j.status==='cancelled')return['Stopped','var(--muted)'];return['Ready','var(--fg-dim)']}
  row(row){const r=this.read(row),c=this.c,out=c.state.out||{},[label,color]=this.state(r),tall=r.seq&&['9:16','4:5'].includes(r.seq.aspect),clean=row.place==='epic_discover',cover=out[(tall?'port':'land')+(clean?'Art':'Logo')],id=row.place,j=r.job;
    const line=f=>{const spot=r.m&&place(f,r.m),text=f.message+(f.confirmed===false&&f.severity!=='review'?' Check the source, this limit is not confirmed.':'');return{text,time:spot?clock(spot.t):'',jump:!!spot,still:!spot,color:f.severity==='block'?'var(--red)':f.severity==='suggestion'?'var(--amber)':'var(--fg-dim)',go:spot?()=>this.go(r.seq,spot):undefined,source:f.source||'',linked:!!f.source}};
    const loud=r.findings.filter(f=>f.severity!=='review').map(line),quiet=r.findings.filter(f=>f.severity==='review').map(line),error=j&&j.status==='failed'&&!r.stale?j.error||'The export failed.':r.failed;
    return{label:r.p.label,state:label,color,video:row.sequence_id,onVideo:e=>this.change(id,{sequence_id:e.target.value,fps:0}),videos:[...(r.seq?[]:[{v:row.sequence_id,label:'Choose a video'}]),...this.videos().map(q=>({v:q.id,label:(q.name||'Video')+' · '+(q.aspect||'16:9')}))],
      kind:row.kind,onKind:e=>this.change(id,{kind:e.target.value}),kinds:Object.entries(KINDS).map(([v,k])=>({v,label:k.label})),lines:String(row.resolution),onLines:e=>this.change(id,{resolution:Number(e.target.value)}),sizes:LINES.map(v=>({v:String(v),label:r.seq?dims(r.seq.aspect,v).join('×'):v+'p'})),
      ownRate:row.kind!=='prores',ownBits:row.kind==='mp4',fps:String(row.fps||0),onFps:e=>this.change(id,{fps:Number(e.target.value)}),rates:[{v:'0',label:'Same as the video'},...[...new Set([...RATES.filter(v=>!r.rate||v<r.rate-.01),...(row.fps?[row.fps]:[])])].sort((a,b)=>a-b).map(v=>({v:String(v),label:v+' fps'}))],
      bits:String(row.video_bitrate||0),onBits:e=>this.change(id,{video_bitrate:Number(e.target.value)}),bitrates:[{v:'0',label:'Best quality'},...[...new Set([...MBITS.map(v=>v*1e6),...(row.video_bitrate?[row.video_bitrate]:[])])].sort((a,b)=>a-b).map(v=>({v:String(v),label:v/1e6+' Mbps'}))],
      meta:r.m?[clock(r.m.length)+' long',r.m.facts.fps?rounded(r.m.facts.fps)+' fps'+(r.mixed?' from mixed recordings':''):'mixed frame rates',r.done&&j.size?(j.size/1e6).toFixed(1)+' MB':''].filter(Boolean).join(' · '):'',cover:cover?'Cover ready':'Make a cover',onCover:()=>c.setState({tab:'thumbs'}),
      loud,quiet,hasQuiet:!!quiet.length,quietLabel:(this.open[id]?'Hide ':'')+quiet.length+(quiet.length===1?' thing to look at':' things to look at'),quietOpen:!!this.open[id],toggleQuiet:()=>{this.open[id]=!this.open[id];this.show()},
      error,hasError:!!error,canExport:!this.working&&this.waiting([row]).length>0,exportLabel:j&&j.status==='failed'?'Try again':j&&r.stale?'Export again':'Export',exportOne:()=>this.export([row]),canStop:active(j),stop:()=>this.stop(id),canShow:!!r.done,reveal:()=>this.reveal(j),remove:()=>this.toggle(id),removeTitle:'Remove '+r.p.label}}
  vals(){this.watch();const rows=this.rows.map(r=>this.row(r)),todo=this.waiting(this.rows).length,running=this.rows.filter(r=>active(this.items[r.place])).length,stuck=rows.filter(r=>r.state==='Fix first').length,typed=k=>e=>this.write(k,e.target.value);
    return{on:true,error:this.error,hasError:!!this.error,retry:()=>this.load(),canRetry:!!this.error&&!this.ready,ready:this.ready,adding:this.adding,toggleAdd:()=>{this.adding=!this.adding;this.show()},addLabel:this.adding?'Done':'Choose places',
      groups:GROUPS.map(([id,label])=>({label,places:this.places.filter(p=>p.group===id).map(p=>{const on=this.rows.some(r=>r.place===p.id);return{label:p.label,pressed:on?'true':'false',bg:on?'var(--accent)':'var(--bg)',fg:on?'var(--fg-inverse)':'var(--fg)',toggle:()=>this.toggle(p.id)}})})),
      title:this.texts.title||'',onTitle:typed('title'),words:this.texts.description||'',onWords:typed('description'),tags:this.texts.tags||'',onTags:typed('tags'),
      rows,has:!!rows.length,empty:this.ready&&!rows.length,exportAll:()=>this.export(),cantExport:!todo||this.working,exportLabel:this.working?'Starting…':todo?'Export '+todo+(todo===1?' place':' places'):running?running+' on the way':rows.length&&rows.every(r=>r.state.startsWith('Done'))?'All exported':'Export',
      note:stuck?stuck+(stuck===1?' place needs a fix first.':' places need a fix first.'):'Each place gets a folder with the video, a cover, captions, your text and a checklist.'}}
}

// ---- the Export window: frame rate and bitrate beside the resolution ----
const typed=(text,low,high)=>{const t=String(text??'').trim().replace(',','.');if(!t)return{value:0,bad:false};const v=Number(t);return Number.isFinite(v)&&v>=low&&v<=high?{value:v,bad:false}:{value:0,bad:true}};
function choice(s){const kind=s.exportKind||'prores',fps=kind==='prores'?{value:0}:typed(s.exportFps,1,240),bits=kind==='mp4'?typed(s.exportMbits,.1,400):{value:0};
  return{kind,fps:fps.value,video_bitrate:Math.round(bits.value*1e6),bad:fps.bad?'The frame rate goes from 1 to 240.':bits.bad?'The bitrate goes from 0.1 to 400 Mb/s.':''}}
// The same background export as IMK.jobs.render, with the two choices; the panel's own poll follows it from there.
async function exportChosen(c,pick){if(c.state.rendering)return;const pid=c.state.pid,id=c.state.seqCur,here=()=>c.state.pid===pid&&c.state.seqCur===id;
  c.setState({rendering:true,rProg:0,renderError:'',renderFailure:null,renderJob:null});
  try{if(await c.save()!==true)throw Error('Project save failed. Retry save before exporting.');
    const get=async()=>(await IMK.rpc('imk_project_get',{project_id:pid})).item;let item=await get();const find=()=>item.video.seqs.find(q=>q.id===id);if(!find())throw Error('Saved export sequence is unavailable.');
    const used=new Set((find().clips||[]).map(q=>q.mediaId));
    for(const m of item.video.media||[])if(used.has(m.id)&&(['video','audio'].includes(m.kind)&&typeof m.has_audio!=='boolean'||m.kind==='video'&&!m.fps)){await IMK.rpc('imk_media_probe',{project_id:pid,media_id:m.id,expected_revision:item.revision,origin_id:'delivery'});item=await get()}
    const render_context=await IMKRenderContext.capture(find());if(!here())throw Error('Export project changed before submission.');
    let job=(await IMK.rpc('imk_render_create',{project_id:pid,sequence_id:id,kind:pick.kind,expected_revision:item.revision,origin_id:IMK.origin,render_context,resolution:pick.resolution,fps:pick.fps,video_bitrate:pick.video_bitrate})).item;
    try{job=(await IMK.rpc('imk_render_background_start',{job_id:job.id})).item||job}catch(e){await IMK.rpc('imk_render_cancel',{job_id:job.id}).catch(()=>{});throw e}
    toCopy.set(c,job.id);if(here()){c.setState({renderJob:job,rendering:active(job)||job.status==='running'});c.toast((pick.kind==='mp4'?'MP4':'WebM')+' export started in the background.')}
  }catch(e){const text=said(e);if(here())c.setState({rendering:false,renderError:text});c.toast(text)}}
// Like every other export, the finished file is copied to the export folder once.
const toCopy=new WeakMap();
function copyDone(c,s){const id=toCopy.get(c),job=s.renderJob;if(!id||job?.id!==id||['queued','running'].includes(job.status))return;toCopy.delete(c);if(job.status!=='succeeded')return;
  Promise.resolve().then(()=>IMK.rpc('imk_export_save',{job_id:id})).then(r=>{c.setState({savedPath:r.path,savedJob:id});c.toast('Saved to '+r.path)}).catch(e=>{c.setState({renderError:'Rendered, but not copied to your folder: '+said(e)});c.toast(said(e))})}
function exportWindow(c,s,k){copyDone(c,s);if(!s.exportOpen||!s.pid)return{ew:{rows:[]}};
  const pick=choice(s),{kind}=pick,seq=c.seqList().find(q=>q.id===s.seqCur),report=seq&&ratesOf(c).of(seq),epic=kind==='prores'?notForEpic(report):'',own=kind==='webm'?(report?.chosen||'30'):report?.fps||'',set=patch=>()=>{if(!c.state.rendering)c.setState(patch)};
  const chips=(list,now,key)=>list.map(([v,label])=>({label,onClick:set({[key]:v}),bg:String(now??'')===v?'var(--accent)':'transparent',color:String(now??'')===v?'var(--fg-inverse)':'var(--fg-dim)'}));
  const mixed=report?.mixed&&kind!=='webm'?'The recordings have '+joined(recorded(report))+' fps. ':'',fps=pick.fps||own;
  const rate=kind==='prores'?(epic?'':'Same as recorded'+(own?', '+own+' fps':'')):pick.fps?rounded(pick.fps)+' fps':own?own+' fps':'Same as the video';
  const out={ew:{rate:kind!=='prores',bits:kind==='mp4',fpsOpts:chips([['','Same as the video'],...RATES.map(v=>[String(v),String(v)])],s.exportFps,'exportFps'),fps:s.exportFps??'',onFps:e=>set({exportFps:e.target.value})(),
    bitsOpts:chips([['','Best quality'],...[4,8,12,16,25].map(v=>[String(v),String(v)])],s.exportMbits,'exportMbits'),mbits:s.exportMbits??'',onMbits:e=>set({exportMbits:e.target.value})(),
    note:pick.bad||(kind==='prores'?'':mixed+(mixed&&fps?'This video exports at '+rounded(Number(fps))+' fps.':'')),noteColor:pick.bad?'var(--red)':'var(--muted)',hasNote:!!(pick.bad||mixed&&kind!=='prores'),
    rows:[['File type',{mp4:'MP4',webm:'WebM',prores:'MOV'}[kind]],['Codec',{mp4:'H.264 + AAC',webm:'VP9 + Opus',prores:'ProRes 422 HQ'}[kind]],['Resolution',c.resDims(c.exportRes()).join('×')],['Frame rate',rate||'Not possible'],
      ...(kind==='mp4'?[['Bitrate',pick.video_bitrate?rounded(pick.video_bitrate/1e6)+' Mb/s':'Best quality']]:[]),['Audio',{mp4:'AAC stereo · −14 LUFS',webm:'Opus stereo',prores:'Uncompressed stereo'}[kind]],...(kind==='prores'?[['Length','15–30 s']]:[])].map(([a,v])=>({k:a,v}))}};
  // Said before the button is pressed, not after.
  const why=epic||pick.bad;if(epic)out.formatNote=epic;if(why&&!s.rendering)Object.assign(out,{cantExport:true,exportBg:'var(--border-light)',exportFg:'var(--fg-dim)',exportBlocked:true,blockReason:why});
  return out}
const mixin=Base=>class extends Base{
  renderVid=()=>{const pick=choice(this.state);if(pick.bad)return;return pick.fps||pick.video_bitrate?exportChosen(this,{...pick,resolution:this.exportRes()}):IMK.jobs.render(this,pick.kind,this.exportRes())};
  buildCmd(){const pick=choice(this.state),cmd=super.buildCmd();return cmd.replace(' -c:v ',(pick.fps?' -r '+pick.fps:'')+(pick.video_bitrate?' -b:v '+pick.video_bitrate:'')+' -c:v ')}
};

const panels=new WeakMap(),OFF={dl:{on:false}};
function deliveries(c,s){if(s.tab!=='submit'||!s.pid)return OFF;let p=panels.get(c);if(!p)panels.set(c,p=new Panel(c));p.follow(s.pid);return{dl:p.vals()}}
function vals(c,s,k){s=s||c.state;return{...deliveries(c,s),...exportWindow(c,s,k)}}
window.IMKDelivery={Panel,vals,measure,place,dims,choice,mixin};
if(window.IMKExt){IMKExt.vals(vals);IMKExt.mixin(mixin)}
})();
