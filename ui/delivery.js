/* Deliveries on the Submission tab: a row per place with its video, format, checks and state, and one button that makes
   every file. The rules come from backend/delivery, the files from the normal background exports. All values live under dl;
   the markup is in template-submit.js. */
(()=>{
'use strict';
const SIZES={'16:9':[1920,1080],'9:16':[1080,1920],'1:1':[1080,1080],'4:5':[1080,1350]};
const KINDS={mp4:{label:'MP4',container:'mp4',video_codec:'h264',audio_codec:'aac'},prores:{label:'MOV · ProRes',container:'mov',video_codec:'prores',audio_codec:'pcm_s16le'},webm:{label:'WebM',container:'webm',video_codec:'vp9',audio_codec:'opus'}};
const RATES=[24,25,30,50,60],MBITS=[4,6,8,12,16,25,40];
const LINES=[480,720,1080,1440,2160],GROUPS=[['social','Social'],['epic','Fortnite'],['store','Stores']];
const EPIC_LINE='not sponsored, endorsed, or administered by epic games';
const said=e=>{try{return IMK.errorSummary(e).message}catch(_){return String(e&&e.message||e||'Something went wrong.')}};
const clock=t=>Math.floor(t/60)+':'+String(Math.floor(t%60)).padStart(2,'0');
const hash=text=>{let h=5381,g=52711;for(let i=0;i<text.length;i++){const n=text.charCodeAt(i);h=h*33^n;g=g*31^n}return(h>>>0).toString(36)+(g>>>0).toString(36)};
const length=c=>window.IMKExt?.length?window.IMKExt.length(c):(c.out-(c.in||0))/(c.speed||1);
const active=j=>!!j&&(j.status==='queued'||j.status==='running');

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

class Panel{
  constructor(c){this.c=c;this.pid=null;this.timer=0;this.saves=Promise.resolve();this.reset();this.places=[];this.presets={};this.loaded=false}
  reset(){this.rows=[];this.jobs={};this.checks={};this.open={};this.adding=false;this.error='';this.working=false;this.ready=false}
  show(){this.c.setState({dlTick:(this.c.state.dlTick||0)+1})}
  fail(e){this.error=said(e);this.show()}
  follow(pid){if(this.pid===pid)return;this.pid=pid;clearTimeout(this.timer);this.reset();if(pid)this.load()}
  async load(){const pid=this.pid;this.error='';
    try{if(!this.loaded){const [a,b]=await Promise.all([IMK.rpc('imk_delivery_places',{}),IMK.rpc('imk_delivery_presets',{})]);this.places=(a.places||[]).filter(p=>p.group!=='live');this.presets=Object.fromEntries((b.presets||[]).map(p=>[p.id,p]));this.loaded=true}
      const kept=await IMK.rpc('imk_delivery_rows',{project_id:pid});if(this.pid!==pid)return;
      this.rows=(kept.rows||[]).filter(r=>this.spot(r.place));this.jobs={};for(const[key,j]of Object.entries(kept.jobs||{}))this.jobs[key]={...j,status:'unknown',kept:true};
      this.ready=true;this.show();if(Object.keys(this.jobs).length)await this.poll()}
    catch(e){if(this.pid===pid)this.fail(e)}}
  spot(id){return this.places.find(p=>p.id===id)}
  // The list is written in order, so an older one never lands on top of a newer one.
  store(){const pid=this.pid,rows=this.rows.map(r=>({...r})),jobs={};for(const[key,j]of Object.entries(this.jobs))if(j.id)jobs[key]={id:j.id,sig:j.sig,size:j.size||0};
    this.saves=this.saves.then(()=>IMK.rpc('imk_delivery_rows',{project_id:pid,rows,jobs})).catch(e=>{if(this.pid===pid)this.fail(e)});return this.saves}
  videos(){return this.c.seqList()}
  video(row){return this.videos().find(q=>q.id===row.sequence_id)}
  fits(p){return p.presets.map(id=>this.presets[id]).filter(Boolean)}
  // The first video in a shape the place wants, and that shape's format.
  suggest(p){const wants=this.fits(p).filter(x=>x.exportable),videos=this.videos(),mode=p.id==='epic_gameplay'?'gameplay':p.id==='epic_discover'?'trailer':'';let seq=null,preset=null;
    for(const x of wants){seq=videos.find(q=>(q.aspect||'16:9')===x.aspect&&(!mode||q.vMode===mode));if(seq){preset=x;break}}
    seq=seq||(mode&&videos.find(q=>q.vMode===mode))||videos.find(q=>q.id===this.c.state.seqCur)||videos[0];preset=preset||wants[0];
    return seq?{place:p.id,sequence_id:seq.id,kind:preset?.kind||'mp4',resolution:preset?Math.min(preset.width,preset.height):1080}:null}
  toggle(id){const had=this.rows.some(r=>r.place===id);if(had)this.rows=this.rows.filter(r=>r.place!==id);else{const row=this.suggest(this.spot(id));if(!row){this.error='Make a video first.';return this.show()}this.rows=[...this.rows,row]}this.error='';this.store();this.show()}
  change(id,patch){this.rows=this.rows.map(r=>{if(r.place!==id)return r;const next={...r,...patch};if(next.kind!=='mp4')next.fps=next.video_bitrate=0;for(const k of ['fps','video_bitrate'])if(!next[k])delete next[k];return next});this.store();this.show()}
  // Rows that need the same picture in the same format share one file. A frame rate or bitrate of its own is a second
  // pass over the same export, so rows that differ only in that share the export.
  key(row){return row.sequence_id+'|'+row.kind+'|'+row.resolution+(row.fps||row.video_bitrate?'|'+(row.fps||0)+'|'+(row.video_bitrate||0):'')}
  own(key){const[,,,fps,bits]=key.split('|');return fps===undefined?null:{fps:+fps,video_bitrate:+bits}}
  shared(key,sig){const base=key.split('|').slice(0,3).join('|');return Object.entries(this.jobs).find(([k,j])=>k.split('|').slice(0,3).join('|')===base&&j.id&&j.sig===sig&&!j.lost&&(j.made||active(j)))?.[1]}
  sig(seq){return hash(JSON.stringify([seq.clips,seq.lanes,seq.inPt,seq.outPt,seq.aspect,seq.audio,seq.captions]))}
  read(row){const seq=this.video(row),p=this.spot(row.place);if(!seq)return{p,seq:null,findings:[{severity:'block',message:'This video is gone. Choose another one.'}],loading:false};
    const m=measure(seq,this.c.state.media||[],row.kind,row.resolution),job=this.jobs[this.key(row)],stale=!!job&&!!job.sig&&job.sig!==this.sig(seq);
    const rate=m.facts.fps;if(row.fps)m.facts.fps=row.fps;if(row.video_bitrate)m.facts.video_bitrate=row.video_bitrate;if(job&&job.size&&!stale)m.facts.bytes=job.size;const own=[];
    if(m.empty)own.push({severity:'block',message:'This video has no clips yet.'});
    const wants=[...new Set(this.fits(p).map(x=>x.aspect))],aspect=seq.aspect||'16:9';
    if(wants.length&&!wants.includes(aspect))own.push({severity:'suggestion',message:'This video is '+aspect+'. '+p.label+' looks best in '+wants.join(' or ')+'.'});
    const ask=row.place+'|'+JSON.stringify(m.facts),known=this.checks[ask];if(!known)this.ask(ask,row.place,m.facts);
    const findings=[...own,...(known?.findings||[]).filter(f=>!(own.length&&!m.empty&&f.field==='aspect'&&f.severity==='suggestion'))];
    return{p,seq,m,rate,job,stale,findings,loading:!known||!!known.loading,failed:known?.error||'',blocked:findings.some(f=>f.severity==='block')}}
  ask(key,id,facts){this.checks[key]={loading:true};const all=this.checks;Promise.resolve().then(()=>IMK.rpc('imk_delivery_check',{place:id,facts})).then(r=>{all[key]={findings:r.findings||[]}}).catch(e=>{all[key]={error:said(e)}}).then(()=>{if(all===this.checks)this.show()})}
  // A warning opens the video at the frame it is about, with the clip selected.
  go(seq,spot){const c=this.c,then=()=>{c.pause?.();c.setState({tab:'video',sel:spot.clip?[spot.clip]:[]},()=>c.seek(spot.t))};if(c.state.seqCur!==seq.id){c.switchSeq(seq.id);setTimeout(then,0)}else then()}
  waiting(rows){const out=new Map();for(const row of rows){const r=this.read(row),key=this.key(row);if(!r.seq||r.blocked||r.loading||r.failed||active(r.job)||r.job&&r.job.status==='succeeded'&&!r.stale)continue;if(!out.has(key))out.set(key,row)}return out}
  async export(rows=this.rows){if(this.working)return;const pid=this.pid,todo=this.waiting(rows);if(!todo.size)return;
    this.working=true;this.error='';this.show();
    try{if(await this.c.save()!==true)throw Error('The project could not be saved. Save it again, then export.');
      // The project as it is stored, with every recording measured: what is exported is exactly what was saved.
      let item=(await IMK.rpc('imk_project_get',{project_id:pid})).item;const ids=new Set([...todo.values()].map(r=>r.sequence_id));
      const used=new Set(item.video.seqs.filter(q=>ids.has(q.id)).flatMap(q=>(q.clips||[]).map(c=>c.mediaId)));
      for(const m of item.video.media||[])if(used.has(m.id)&&(m.kind==='video'&&!m.fps||m.kind==='audio'&&!m.duration))item=(await IMK.rpc('imk_media_probe',{project_id:pid,media_id:m.id,expected_revision:item.revision,origin_id:'delivery'})).item||item;
      item=(await IMK.rpc('imk_project_get',{project_id:pid})).item;
      for(const[key,row]of todo){if(this.pid!==pid)return;const live=this.video(row),sig=live?this.sig(live):'gone';
        // One file that cannot start leaves the others alone.
        const ready=this.shared(key,sig);if(ready){this.jobs[key]={id:ready.id,sig,status:'queued',progress:0,made:ready.made};this.show();continue}
        try{const seq=item.video.seqs.find(q=>q.id===row.sequence_id);if(!seq)throw Error('This video is not saved yet.');
          const render_context=await IMKRenderContext.capture(seq);
          const made=(await IMK.rpc('imk_render_create',{project_id:pid,sequence_id:row.sequence_id,kind:row.kind,expected_revision:item.revision,origin_id:'delivery',render_context,resolution:row.resolution})).item;
          this.jobs[key]={id:made.id,sig,status:'queued',progress:0};
          try{await IMK.rpc('imk_render_background_start',{job_id:made.id})}catch(e){await IMK.rpc('imk_render_cancel',{job_id:made.id}).catch(()=>{});throw e}
        }catch(e){this.jobs[key]={id:this.jobs[key]?.sig===sig?this.jobs[key].id:'',sig,status:'failed',error:said(e)}}
        this.show()}
    }catch(e){if(this.pid===pid)this.error=said(e)}
    finally{this.working=false;if(this.pid===pid){this.store();this.show();this.poll()}}}
  async stop(row){const job=this.jobs[this.key(row)];if(!active(job))return;
    try{if(job.fit)await IMK.rpc('imk_delivery_fit_get',{fit_id:job.fit,cancel:true});
      else if(Object.values(this.jobs).some(j=>j!==job&&j.id===job.id&&active(j))){job.status='cancelled';this.show()}  // another row still waits for this export
      else await IMK.rpc('imk_render_cancel',{job_id:job.id})}catch(e){this.fail(e)}return this.poll()}
  take(j,item){Object.assign(j,{fit:item.id,status:item.status,progress:item.progress||0,error:item.error||'',path:item.path||'',size:item.size||0})}
  // The export is there: write this row's own rate or bitrate from it.
  async fit(j,key){try{this.take(j,(await IMK.rpc('imk_delivery_fit',{job_id:j.id,...this.own(key),filename:this.fileName(key)})).item)}catch(e){j.status='failed';j.error=said(e);j.lost=true}}
  // Looks at the exports only while one is on its way, and copies each finished file to the export folder once.
  async poll(){clearTimeout(this.timer);const pid=this.pid;if(!pid)return;
    if(!IMK.hidden)try{const got=await IMK.rpc('imk_render_list',{project_id:pid,limit:200});if(this.pid!==pid)return;const by=new Map((got.items||[]).map(j=>[j.id,j]));let changed=false;
      for(const[key,j]of Object.entries(this.jobs)){if(!j.id||!(active(j)||j.kept))continue;
        if(j.fit){const was=j.status+j.progress;try{this.take(j,(await IMK.rpc('imk_delivery_fit_get',{fit_id:j.fit})).item)}catch(e){j.status='failed';j.error='Ducky was closed before this file was done.'}if(j.status+j.progress!==was)changed=true;if(!active(j))delete j.fit;continue}
        const now=by.get(j.id);if(!now){delete this.jobs[key];changed=true;continue}
        const before=j.status+j.progress,kept=j.kept;delete j.kept;j.status=now.status==='interrupted'?'failed':now.status;j.progress=now.progress||0;j.error=now.status==='interrupted'?'Ducky was closed before this file was done.':now.error?.message||'';
        if(j.status==='succeeded'){j.made=true;if(!(kept&&j.size))await(this.own(key)?this.fit(j,key):this.copy(j,this.fileName(key)))}if(j.status+j.progress!==before)changed=true}
      if(this.pid!==pid)return;if(changed){if(!Object.values(this.jobs).some(active))this.store();this.show()}}
    catch(e){if(this.pid===pid&&said(e)!==this.error)this.fail(e)}
    clearTimeout(this.timer);if(this.pid===pid&&Object.values(this.jobs).some(active))this.timer=setTimeout(()=>this.poll(),IMK.hidden?4000:1500)}
  // driving_shortA_1080x1920
  fileName(key){const[id,,lines]=key.split('|'),seq=this.videos().find(q=>q.id===id)||{},word=t=>String(t||'').trim().replace(/[^\p{L}\p{N}]+/gu,'-').replace(/^-|-$/g,'');return[word(this.c.state.projName),word(seq.name),dims(seq.aspect,+lines).join('x')].filter(Boolean).join('_').slice(0,120)}
  async copy(j,filename){try{const r=await IMK.rpc('imk_export_save',{job_id:j.id,filename});j.path=r.path;j.size=r.size||0;j.copyError=''}catch(e){j.copyError=said(e)}}
  async reveal(row){const key=this.key(row),j=this.jobs[key];if(!j)return;if(this.own(key)){await this.fit(j,key);if(active(j)){this.show();return this.poll()}if(j.status!=='succeeded')return this.show();delete j.fit}else await this.copy(j,this.fileName(key));if(j.copyError)return this.fail(Error(j.copyError));try{await IMK.rpc('imk_export_reveal',{path:j.path})}catch(e){this.fail(e)}}
  state(r){const j=r.job;if(active(j))return j.status==='running'?[(j.fit?'Finishing ':'Rendering ')+Math.round(j.progress||0)+'%','var(--blue)']:['Waiting','var(--blue)'];
    if(j&&j.status==='failed'&&!r.stale)return['Failed','var(--red)'];if(r.blocked)return['Fix first','var(--red)'];if(r.failed)return['Not checked','var(--amber)'];if(r.loading)return['Checking','var(--muted)'];
    if(j&&j.status==='succeeded')return r.stale?['Changed since the export','var(--amber)']:j.copyError?['Not copied','var(--amber)']:['Done','var(--green)'];if(j&&j.status==='cancelled')return['Stopped','var(--muted)'];return['Ready','var(--fg-dim)']}
  row(row){const r=this.read(row),c=this.c,out=c.state.out||{},[label,color]=this.state(r),tall=r.seq&&['9:16','4:5'].includes(r.seq.aspect),clean=row.place==='epic_discover',cover=out[(tall?'port':'land')+(clean?'Art':'Logo')],id=row.place;
    const line=f=>{const spot=r.m&&place(f,r.m),text=f.message+(f.confirmed===false&&f.severity!=='review'?' Check the source, this limit is not confirmed.':'');return{text,time:spot?clock(spot.t):'',jump:!!spot,still:!spot,color:f.severity==='block'?'var(--red)':f.severity==='suggestion'?'var(--amber)':'var(--fg-dim)',go:spot?()=>this.go(r.seq,spot):undefined,source:f.source||'',linked:!!f.source}};
    const loud=r.findings.filter(f=>f.severity!=='review').map(line),quiet=r.findings.filter(f=>f.severity==='review').map(line),j=r.job,error=j&&j.status==='failed'&&!r.stale?j.error||'The export failed.':j&&j.copyError&&!r.stale?j.copyError:r.failed;
    const alone=this.waiting([row]).size>0&&!this.working;
    return{label:r.p.label,state:label,color,video:row.sequence_id,onVideo:e=>this.change(id,{sequence_id:e.target.value,fps:0}),videos:[...(r.seq?[]:[{v:row.sequence_id,label:'Choose a video'}]),...this.videos().map(q=>({v:q.id,label:(q.name||'Video')+' · '+(q.aspect||'16:9')}))],
      kind:row.kind,onKind:e=>this.change(id,{kind:e.target.value}),kinds:Object.entries(KINDS).map(([v,k])=>({v,label:k.label})),lines:String(row.resolution),onLines:e=>this.change(id,{resolution:Number(e.target.value)}),sizes:LINES.map(v=>({v:String(v),label:r.seq?dims(r.seq.aspect,v).join('×'):v+'p'})),
      own:row.kind==='mp4',fps:String(row.fps||0),onFps:e=>this.change(id,{fps:Number(e.target.value)}),rates:[{v:'0',label:'Recorded frame rate'},...RATES.filter(v=>v===row.fps||!r.rate||v<r.rate-.01).map(v=>({v:String(v),label:v+' fps'}))],
      bits:String(row.video_bitrate||0),onBits:e=>this.change(id,{video_bitrate:Number(e.target.value)}),bitrates:[{v:'0',label:'Best quality'},...[...new Set([...MBITS.map(v=>v*1e6),...(row.video_bitrate?[row.video_bitrate]:[])])].sort((a,b)=>a-b).map(v=>({v:String(v),label:v/1e6+' Mbps'}))],
      meta:r.m?[clock(r.m.length)+' long',r.m.facts.fps?Math.round(r.m.facts.fps*100)/100+' fps':'mixed frame rates',j?.size&&!r.stale?(j.size/1e6).toFixed(1)+' MB':''].filter(Boolean).join(' · '):'',cover:cover?'Cover ready':'Make a cover',onCover:()=>c.setState({tab:'thumbs'}),
      loud,quiet,hasQuiet:!!quiet.length,quietLabel:(this.open[id]?'Hide ':'')+quiet.length+(quiet.length===1?' thing to look at':' things to look at'),quietOpen:!!this.open[id],toggleQuiet:()=>{this.open[id]=!this.open[id];this.show()},
      error,hasError:!!error,canExport:alone,exportLabel:j&&j.status==='failed'?'Try again':j&&r.stale?'Export again':'Export',exportOne:()=>this.export([row]),canStop:active(j),stop:()=>this.stop(row),canShow:!!j&&j.status==='succeeded'&&!r.stale,reveal:()=>this.reveal(row),remove:()=>this.toggle(id),removeTitle:'Remove '+r.p.label}}
  vals(){const rows=this.rows.map(r=>this.row(r)),todo=this.waiting(this.rows).size,running=[...new Set(this.rows.map(r=>this.key(r)))].filter(k=>active(this.jobs[k])).length,stuck=rows.filter(r=>r.state==='Fix first').length;
    return{on:true,error:this.error,hasError:!!this.error,retry:()=>this.load(),canRetry:!!this.error&&!this.ready,ready:this.ready,adding:this.adding,toggleAdd:()=>{this.adding=!this.adding;this.show()},addLabel:this.adding?'Done':'Choose places',
      groups:GROUPS.map(([id,label])=>({label,places:this.places.filter(p=>p.group===id).map(p=>{const on=this.rows.some(r=>r.place===p.id);return{label:p.label,pressed:on?'true':'false',bg:on?'var(--accent)':'var(--bg)',fg:on?'var(--fg-inverse)':'var(--fg)',toggle:()=>this.toggle(p.id)}})})),
      rows,has:!!rows.length,empty:this.ready&&!rows.length,exportAll:()=>this.export(),cantExport:!todo||this.working,exportLabel:this.working?'Starting…':todo?'Export '+todo+(todo===1?' file':' files'):running?running+(running===1?' file':' files')+' on the way':rows.length&&rows.every(r=>r.state==='Done')?'All exported':'Export',
      note:stuck?stuck+(stuck===1?' place needs a fix first.':' places need a fix first.'):'Places that take the same file share it.'}}
}
const panels=new WeakMap(),OFF={dl:{on:false}};
function vals(c,s){s=s||c.state;if(s.tab!=='submit'||!s.pid)return OFF;let p=panels.get(c);if(!p)panels.set(c,p=new Panel(c));p.follow(s.pid);return{dl:p.vals()}}
window.IMKDelivery={Panel,vals,measure,place,dims};
if(window.IMKExt)IMKExt.vals(vals);
})();
