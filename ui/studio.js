/* Studio tabs (left rail): Motion scenes, Record and Go Live, plus the motion rasterizer.
   The rasterizer draws the frames a backend motion render asks for, a batch per claim: each scene
   runs in a sandboxed iframe (no same-origin, CSP allows nothing from outside), render(t, ctx, w, h)
   draws one frame and the iframe posts it back as PNG bytes. Mixed into the panel component like voiceover.js. */
(()=>{
'use strict';
const CSP="default-src 'none'; img-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'";
const HARNESS='<script>addEventListener("message",e=>{const q=e.data||{};if(q.imkDraw==null)return;try{let c=document.getElementById("stage");if(!c){c=document.createElement("canvas");document.body.appendChild(c)}c.width=q.w;c.height=q.h;const x=c.getContext("2d");x.clearRect(0,0,q.w,q.h);render(q.t,x,q.w,q.h);c.toBlob(b=>{if(!b){parent.postMessage({imkFrame:q.imkDraw,error:"The frame could not be encoded."},"*");return}b.arrayBuffer().then(buf=>parent.postMessage({imkFrame:q.imkDraw,buf},"*",[buf]))},"image/png")}catch(err){parent.postMessage({imkFrame:q.imkDraw,error:String(err&&err.message||err)},"*")}})<\/script>';
const said=e=>{try{return IMK.errorSummary(e).message}catch(_){return String(e&&e.message||e||'Something went wrong.')}};
const at=t=>{t=Math.max(0,t||0);const m=Math.floor(t/60),s=t-m*60;return m+':'+(s<10?'0':'')+s.toFixed(1)};
const PRESETS=['720p30','1080p30','1080p60'];
const TARGETS=[['screen','Whole screen'],['uefn','UEFN window'],['fortnite','Fortnite'],['window','One window']];
const GAME_EXE={uefn:'unrealeditorfortnite-win64-shipping.exe',fortnite:'fortniteclient-win64-shipping.exe'};
// Shown until imk_record_settings has answered; the same values as DEFAULTS in backend/capture/library.py.
const REC_DEFAULTS={fps:30,max_seconds:3600,replay_seconds:30,audio:'auto',countdown:0,folder:'',height:0,encoder:'auto',quality:'standard',cursor:true,split_minutes:0,split_mb:0,keep_days:30,keep_gb:50};
const ENCODER_NAMES={auto:'Automatic',h264_nvenc:'NVIDIA',h264_amf:'AMD',h264_qsv:'Intel',h264_videotoolbox:'Apple',h264_mf:'Windows',libx264:'x264 (processor)',libopenh264:'OpenH264 (processor)'};
const NEEDS_WINDOW='App sound needs a window. Turn on Desktop for a whole screen.';
const busyTake=r=>!!r.running||['countdown','starting','recording','recorded','finalizing'].includes(r.state);
const size=b=>{b=(b||0)/1048576;return b>=1024?(b/1024).toFixed(1)+' GB':b.toFixed(b<10?1:0)+' MB'};
const LENGTHS=[[300,'5 minutes'],[900,'15 minutes'],[1800,'30 minutes'],[3600,'1 hour'],[7200,'2 hours'],[14400,'4 hours']];
const REPLAYS=[15,30,60,90,120,300,600];
// What each preset sends (PRESETS and AUDIO_KBPS in backend/stream/engine.py) and the highest video rate a service takes.
const KBPS={'720p30':4500,'1080p30':6000,'1080p60':9000},SOUND_KBPS=160,MOST_KBPS={kick:8000,twitch:6000};
const num=n=>String(Math.round(n)).replace(/\B(?=(\d{3})+$)/g,',');
const clock=s=>{s=Math.max(0,Math.round(s||0));const m=Math.floor(s/60);return m+':'+String(s%60).padStart(2,'0')};
const keyed=t=>!!(t.has_key||t.key_saved);

// One iframe per scene html; frames are drawn in order, one at a time.
let frame=null,frameHtml='',drawing=null;
function sceneFrame(html){
  if(frame&&frameHtml===html)return Promise.resolve(frame);
  if(frame)frame.remove();
  frame=document.createElement('iframe');frameHtml=html;
  frame.setAttribute('sandbox','allow-scripts');frame.setAttribute('aria-hidden','true');frame.tabIndex=-1;
  frame.style.cssText='position:fixed;left:-10000px;top:0;width:16px;height:16px;border:0;opacity:0;pointer-events:none';
  frame.srcdoc='<!doctype html><meta http-equiv="Content-Security-Policy" content="'+CSP+'"><body style="margin:0">'+html+HARNESS;
  const el=frame;
  return new Promise((ok,bad)=>{el.onload=()=>ok(el);el.onerror=()=>bad(Error('The motion scene could not load.'));document.body.appendChild(el)})}
async function draw(job){
  const el=await sceneFrame(job.html);
  return new Promise((ok,bad)=>{
    const timer=setTimeout(()=>{removeEventListener('message',hear);bad(Error('The motion scene did not draw a frame.'))},10000);
    function hear(ev){if(ev.source!==el.contentWindow||!ev.data||ev.data.imkFrame!==job.id)return;clearTimeout(timer);removeEventListener('message',hear);
      ev.data.error?bad(Error(ev.data.error)):ok(ev.data.buf)}
    addEventListener('message',hear);
    el.contentWindow.postMessage({imkDraw:job.id,t:job.t,w:job.w,h:job.h},'*')})}
function b64(buf){const u=new Uint8Array(buf);let s='';for(let i=0;i<u.length;i+=0x8000)s+=String.fromCharCode.apply(null,u.subarray(i,i+0x8000));return btoa(s)}
// A push wakes the loop; it claims frames until none is waiting. A push during a run runs it once more.
let again=false;
async function drain(){
  if(drawing){again=true;return}
  drawing=(async()=>{do{again=false;
    for(;;){const job=(await IMK.rpc('imk_motion_frame_claim',{}).catch(()=>({}))).job;if(!job)break;
      // A batch of frames; each is a PNG put under its own frame id while the next one draws.
      const frames=job.frames||[{id:job.id,index:job.index,t:job.t}];let sent=Promise.resolve(),failed=false;
      for(const f of frames){let png;try{png=await window.IMKStudio.draw({...job,id:f.id,index:f.index,t:f.t})}catch(e){window.IMKStudio.lastError=said(e);failed=true;break}
        await sent;sent=IMK.rpc('imk_motion_frame_put',{job_id:f.id,rgba_b64:b64(png)}).catch(()=>{})}
      await sent;if(failed)break}}while(again)})();
  try{await drawing}finally{drawing=null}}
if(typeof addEventListener==='function')addEventListener('message',ev=>{if(ev.source!==parent)return;const e=ev.data&&ev.data.event;if(e&&e.type==='imk_motion_frames')drain()});
window.IMKStudio={drain,draw,b64,lastError:''};

window.IMKStudioMixin=Base=>class extends Base{
  stCall(busyKey,method,params,then){if(this.state[busyKey])return;this.setState({[busyKey]:true,stError:''});
    return IMK.rpc(method,params).then(r=>{if(then)then(r);return r}).catch(e=>{if(!e||e.code!=='cancelled')this.setState({stError:said(e)})}).finally(()=>this.setState({[busyKey]:false}))}
  // Runs when a studio tab is opened (and Motion again when the project changes); polls stop on their own.
  stLoad(kind){const s=this.state;
    if(kind==='motion'&&s.pid&&this.stMotionFor!==s.pid){this.stMotionFor=s.pid;this.stCall('stMotionBusy','imk_motion_list',{project_id:s.pid},r=>this.setState({stScenes:r.scenes||[],stTemplates:r.templates||[]}));
      IMK.rpc('imk_gateway_capabilities',{}).then(r=>this.setState({stGateways:{video:r.video_gateways||[],music:r.music_gateways||[]}})).catch(()=>{})}
    if(this.stOpened===kind)return;this.stOpened=kind;
    if(kind==='record'){this.stRecSig=null;this.stRecPoll();this.stSetLoad();this.stLevelPoll();if((s.stRecTarget||'screen')!=='screen')this.stWinLoad()}
    if(kind==='live'){
      IMK.rpc('imk_stream_targets',{}).then(r=>this.setState({stTargets:r.targets||[]})).catch(e=>this.setState({stError:said(e)}));
      IMK.rpc('imk_limits_get',{}).then(r=>this.setState({stLimits:r.limits||{}})).catch(()=>{});
      this.stLivePoll()}}
  // ── Motion ─────────────────────────────────────────────
  stMotionGenerate=()=>{const s=this.state;if(!s.pid)return;const template=s.stTemplate||'title_card',title=(s.stMotionTitle||'').trim();
    return this.stCall('stMotionBusy','imk_motion_generate',{project_id:s.pid,template,params:title?{title}:{}},r=>this.setState(st=>({stScenes:[...(st.stScenes||[]),r.scene],stMotionTitle:''})))};
  stMotionPlace=async sc=>{const s=this.state;if(!s.pid||s.stPlacing)return;const t=this.tNow||0;this.setState({stPlacing:sc.id,stError:''});
    try{await IMK.projects.idle();const r=await IMK.rpc('imk_motion_place',{project_id:s.pid,scene_id:sc.id,sequence_id:s.seqCur||'',at:t,fps:30});
      await IMK.projects.refresh();this.toast(r.placed?'Motion clip placed at '+at(t):(r.place_error||'Added to Media'))}
    catch(e){this.setState({stError:said(e)})}finally{this.setState({stPlacing:null})}};
  // A connected provider's video or music. A paid maker answers its cost first; Generate again confirms.
  stProviders(s){const g=s.stGateways||{};return(g[s.stGenKind||'video']||[]).filter(x=>x&&x.available!==false)}
  stProviderGenerate=async confirm=>{const s=this.state,kind=s.stGenKind||'video',list=this.stProviders(s),prompt=(s.stGenPrompt||'').trim();
    const g=list.find(x=>x.id===s.stGenProvider)||list[0];if(!s.pid||!g||!prompt||s.stGenBusy)return;const pid=s.pid;
    this.setState({stGenBusy:true,stError:'',...(confirm?{}:{stGenCost:null})});
    try{const r=await IMK.rpc('imk_gateway_generate',{kind,prompt,gateway_id:g.id,project_id:pid,confirm:!!confirm,...(kind==='video'?{duration:+(s.stGenSeconds||5)}:{})});
      if(this.state.pid!==pid)return;this.setState({stGenCost:null,stGenPrompt:''});await IMK.projects.refresh();this.toast((kind==='video'?'Video':'Music')+' added to Media')}
    catch(e){if(e&&e.code==='spend_confirmation_required')this.setState({stGenCost:String((e.result||{}).cost||'unknown cost')});else this.setState({stError:said(e)})}
    finally{this.setState({stGenBusy:false})}};
  // ── Record ─────────────────────────────────────────────
  // While the panel is hidden the polls wait and look again, so they are still running when the panel comes back.
  stRecPoll(){clearTimeout(this.stRecTimer);if(this.state.lTab!=='record')return;
    const later=ms=>{clearTimeout(this.stRecTimer);this.stRecTimer=setTimeout(()=>this.stRecPoll(),ms)};
    if(IMK.hidden){later(1000);return}
    return IMK.rpc('imk_record_list',{}).then(r=>{const recs=r.records||[],sig=recs.map(x=>x.id+x.state+x.running).join();this.setState({stRecs:recs});
      // A take that ended by itself was added by the backend: Media has to show it.
      const seen=this.stSeen||(this.stSeen={});let fresh=false;
      for(const x of recs){if(x.state==='imported'&&seen[x.id]&&seen[x.id]!=='imported'&&x.project_id===this.state.pid)fresh=true;seen[x.id]=x.state||'recording'}
      if(fresh){IMK.projects.refresh();this.toast('Recording added to Media')}
      if(sig!==this.stRecSig){this.stRecSig=sig;this.stLibLoad()}
      if(recs.some(busyTake)||this.state.stRecBusy)later(1000)}).catch(()=>later(3000))}
  stLibLoad(){return IMK.rpc('imk_record_library',{action:'list'}).then(r=>this.setState({stLib:r})).catch(e=>this.setState({stError:said(e)}))}
  stSetLoad(){return IMK.rpc('imk_record_settings',{}).then(r=>this.setState({stRecSet:r})).catch(e=>this.setState({stError:said(e)}))}
  stRecSave(patch,then){return IMK.rpc('imk_record_settings',patch).then(r=>{this.setState({stRecSet:r,stError:''});if(then)then()}).catch(e=>this.setState({stError:said(e)}))}
  stWinLoad=()=>this.stCall('stWinBusy','imk_capture_windows',{},r=>this.setState(st=>{const list=r.windows||[],gone=st.stRecWin&&!list.some(w=>w.id===st.stRecWin.id);
    return{stWindows:list,stWinNote:r.note||(gone?'The chosen window was closed. Pick a window again.':''),...(gone?{stRecWin:null}:{})}}));
  // The window whose app is listened to: the picked one, or the game's.
  stRecWindow(s){const target=s.stRecTarget||'screen';if(target==='window')return s.stRecWin?s.stRecWin.id:'';
    const game=GAME_EXE[target]&&(s.stWindows||[]).find(w=>String(w.app||'').toLowerCase()===GAME_EXE[target]);return game?game.id:''}
  // A value changed for the next take, else the saved one.
  stRecValue(s,name){const own=(s.stRecOwn||{})[name];return own!=null?own:((s.stRecSet||{}).settings||REC_DEFAULTS)[name]}
  // The sources that will be heard: ids, with "auto" resolved the way the recorder does it.
  stRecSounds(s){const v=this.stRecValue(s,'audio');return v==='none'?[]:v==='auto'?[(s.stRecTarget||'screen')==='screen'?'desktop':'app']:v.split('+').filter(Boolean)}
  stSoundToggle(id){const s=this.state;let on=this.stRecSounds(s);
    // Desktop sound holds the app's sound, and the default microphone is one of the listed ones: never both.
    if(on.includes(id))on=on.filter(x=>x!==id);
    else on=[...on.filter(x=>id==='desktop'?x!=='app':id==='app'?x!=='desktop':id==='mic'?!x.startsWith('mic:'):x!=='mic'),id];
    this.stRecPick('audio',on.join('+')||'none')}
  stRecPick(name,value){this.setState(st=>({stRecOwn:{...(st.stRecOwn||{}),[name]:value}}))}
  stLevelPoll(){clearTimeout(this.stLevelTimer);if(this.stOpened!=='record'||this.state.lTab!=='record')return;
    const later=ms=>{clearTimeout(this.stLevelTimer);this.stLevelTimer=setTimeout(()=>this.stLevelPoll(),ms)};
    if(IMK.hidden){later(1000);return}const s=this.state;
    return IMK.rpc('imk_capture_levels',{window:this.stRecWindow(s),sound:this.stRecSounds(s).join('+')}).then(r=>{this.setState({stLevels:r.sources||[]});later(300)}).catch(()=>later(3000))}
  // Only what was changed for this take is sent; null means the saved setting.
  stRecStart=()=>{const s=this.state,mode=s.stRecMode||'record',target=s.stRecTarget||'screen',own=s.stRecOwn||{},win=target==='window'?s.stRecWin:null;
    if(target==='window'&&!win){this.setState({stError:'Pick the window to record.'});return}
    if(target==='screen'&&this.stRecSounds(s).includes('app')){this.setState({stError:NEEDS_WINDOW});return}
    const given=name=>own[name]!=null?own[name]:null;
    const started=this.stCall('stRecBusy','imk_record_start',{mode,target,title:win?win.id:'',fps:given('fps'),audio:given('audio'),max_seconds:given('max_seconds'),replay_seconds:given('replay_seconds'),label:'',project_id:s.pid||''},
      r=>{if(r.record)this.setState(st=>({stRecOwn:{},stRecMeta:{...(st.stRecMeta||{}),[r.record.id]:{title:win?win.title:'',replay:r.replay_seconds||null}}}))});
    // The start answers only after the countdown; the list shows it meanwhile.
    clearTimeout(this.stRecTimer);this.stRecTimer=setTimeout(()=>this.stRecPoll(),300);
    return Promise.resolve(started).then(()=>this.stRecPoll())};
  // Ends a running take and adds it, and adds one that ended by itself, was cut off or belongs to another project.
  stRecStop=(rec,pid=this.state.pid||'')=>this.stCall('stStopBusy','imk_record_stop',{record_id:rec.id,project_id:pid},r=>{
    if(this.stSeen)this.stSeen[rec.id]='imported';this.stRecPoll();this.stLibLoad();
    if(r.cancelled){this.toast('Recording cancelled');return}
    this.stKept(r,'Recording')});
  stKept(r,what){if(r.media&&r.media.ok!==false){if(!r.project_id||r.project_id===this.state.pid){IMK.projects.refresh();this.toast(what+' added to Media')}else this.toast(what+' added to its project')}
    else if(r.media)this.setState({stError:(r.media.error||'It could not be added.')+' It is saved in '+r.file});
    else this.toast('Saved to '+r.file)}
  stRecReplay=rec=>{const seconds=((this.state.stRecMeta||{})[rec.id]||{}).replay||null;
    return this.stCall('stStopBusy','imk_record_save_replay',{record_id:rec.id,seconds,project_id:rec.project_id||this.state.pid||''},r=>{this.stLibLoad();this.stKept(r,seconds?'Last '+seconds+' s':'Replay');if(r.short&&r.message)this.toast(r.message)})};
  stRecRecover=()=>this.stCall('stStopBusy','imk_record_recover',{record_id:'',project_id:this.state.pid||''},r=>{this.stLibLoad();if(r.imported)IMK.projects.refresh();
    const left=(r.takes||[]).length-(r.imported||0);this.toast(r.imported+' recovered and added'+(left>0?', '+left+' could not be added':''))});
  stRecPin(t){return this.stCall('stStopBusy','imk_record_library',{action:t.pinned?'unpin':'pin',record_ids:[t.id]},r=>this.setState({stLib:r}))}
  // Clean up first shows what goes; the same question with confirm removes it.
  stClean=confirm=>this.stCall('stStopBusy','imk_record_library',{action:'cleanup',confirm},r=>{if(!confirm){this.setState({stCleanup:r});return}
    this.setState({stCleanup:null});this.stLibLoad();const bad=(r.failed||[]).length;this.toast(size(r.bytes)+' freed'+(bad?'. '+bad+' files are open elsewhere and stay':''))});
  // A window whose title is not known is left empty: Go Live then asks for it and never falls back to the desktop.
  stStreamThis(rec){const known=((this.state.stRecMeta||{})[rec.id]||{}).title||'';
    this.setState({lTab:'live',stReview:false,stSourceKind:rec.target==='screen'?'screen':'window',stSourceWindow:rec.target==='uefn'?'Unreal Editor for Fortnite':rec.target==='fortnite'?'Fortnite':known})}
  stRecordVals(s,chip){const target=s.stRecTarget||'screen',windowed=target!=='screen',mode=s.stRecMode||'record',set=s.stRecSet||{},saved=set.settings||REC_DEFAULTS,choices=set.choices||{},own=s.stRecOwn||{},pid=s.pid||'';
    const opts=(rows,now,name)=>(rows.some(r=>r[0]===now)?rows:[...rows,[now,name(now)]]).map(([v,label])=>({v:String(v),label}));
    const pick=name=>({value:String(this.stRecValue(s,name)),on:e=>this.stRecPick(name,+e.target.value)});
    const len=pick('max_seconds'),rep=pick('replay_seconds'),fps=pick('fps');
    // ---- sound
    const chosen=this.stRecSounds(s),auto=this.stRecValue(s,'audio')==='auto',levels=(s.stLevels||[]).filter(x=>windowed||x.id!=='app');
    const missing=chosen.filter(id=>id!=='app'&&s.stLevels&&!levels.some(x=>x.id===id)).map(id=>({id,label:id.replace(/^mic:/,''),available:false,reason:'Not connected.'}));
    const closed=GAME_EXE[target]&&!this.stRecWindow(s);
    const sounds=[...levels,...missing].map(x=>{const on=chosen.includes(x.id),app=x.id==='app',no=app&&closed?'The game is not open.':app&&target==='window'&&!s.stRecWin?'Pick a window first.':x.available?'':x.reason||'Not available.',db=x.peak_db;
      return{label:app&&GAME_EXE[target]?'Game':x.label,on,...chip(on),toggle:()=>this.stSoundToggle(x.id),cant:!!no&&!on,
        note:no||(db==null?(on?'Listening\u2026':'Turn it on to see its level'):db>-1?'Too loud':db<-60?'Silent now':Math.round(db)+' dB'),noteColor:no?(on?'var(--red)':'var(--muted)'):on&&db>-1?'var(--red)':on&&db!=null&&db<-60?'var(--amber)':'var(--muted)',
        hasBar:!no&&db!=null,width:(db==null?0:Math.max(0,Math.min(100,Math.round((db+60)/60*100))))+'%',barColor:db>-1?'var(--red)':db>-6?'var(--amber)':'var(--green)',dim:on?'1':'.45'}});
    // ---- windows
    const wins=(s.stWindows||[]).map(w=>{const on=!!s.stRecWin&&s.stRecWin.id===w.id;return{title:w.title,meta:w.note||w.w+'\u00d7'+w.h,has:!!w.thumb,none:!w.thumb,thumb:w.thumb||'',cant:!!w.minimized,on,ring:on?'0 0 0 2px var(--accent)':'none',onPick:()=>this.setState({stRecWin:{id:w.id,title:w.title},stWinNote:'',stError:''})}});
    // ---- settings that stay
    const row=(label,name,rows,say)=>({label,value:String(saved[name]),opts:opts(rows,saved[name],say||String),onChange:e=>{const v=e.target.value;this.stRecSave({[name]:typeof saved[name]==='number'?+v:typeof saved[name]==='boolean'?v==='true':v})}});
    const more=[row('Quality','quality',(choices.quality||[saved.quality]).map(q=>[q,q[0].toUpperCase()+q.slice(1)])),
      row('Size','height',[[0,'As captured'],[720,'720p'],[1080,'1080p'],[1440,'1440p'],[2160,'2160p']],v=>v+'p'),
      row('Encoder','encoder',(choices.encoder||[saved.encoder]).map(q=>[q,ENCODER_NAMES[q]||q])),
      row('Mouse pointer','cursor',[[true,'Shown'],[false,'Hidden']]),
      row('Countdown','countdown',[[0,'Off'],[3,'3 s'],[5,'5 s'],[10,'10 s']],v=>v+' s'),
      row('New file every','split_minutes',[[0,'Never'],[5,'5 minutes'],[10,'10 minutes'],[15,'15 minutes'],[30,'30 minutes'],[60,'1 hour']],v=>v+' minutes'),
      row('New file at','split_mb',[[0,'Any size'],[500,'500 MB'],[1000,'1 GB'],[2000,'2 GB'],[4000,'4 GB']],v=>v+' MB'),
      row('Clean up after','keep_days',[[0,'Never'],[7,'7 days'],[30,'30 days'],[90,'90 days']],v=>v+' days'),
      row('Clean up over','keep_gb',[[0,'Any size'],[20,'20 GB'],[50,'50 GB'],[100,'100 GB'],[200,'200 GB']],v=>v+' GB')];
    // ---- takes
    const lib=s.stLib||{},rows=(lib.takes||[]).slice().sort((a,b)=>(a.started||0)-(b.started||0)),active=(s.stRecs||[]).filter(busyTake),busy=new Set(active.map(r=>r.id)),numbers={};
    let n=0;for(const t of rows)if(t.mode!=='replay'&&t.ended_by!=='replay_saved')numbers[t.id]=++n;
    const what=t=>((s.stRecMeta||{})[t.id]||{}).title||(TARGETS.find(x=>x[0]===t.target&&x[0]!=='window')||[])[1]||(t.target==='window'?'Window':'');
    const name=(t,first)=>[t.label||first,what(t)].filter(Boolean).join(' \u00b7 '),media=new Set((s.media||[]).map(m=>m.name)),base=f=>String(f).split(/[\\/]/).pop();
    const running=active.map(r=>{const replay=r.mode==='replay',m=(s.stRecMeta||{})[r.id]||{},wait=r.state==='countdown',on=!!r.running;
      return{label:name(r,replay?'Replay buffer':'Take '+(numbers[r.id]||n+1)),meta:[wait?'Starts in '+Math.ceil(r.starts_in||0)+' s':on?(replay?'Buffering ':'Recording ')+clock(r.seconds):'Finishing\u2026',...(on&&!replay?[size(r.bytes)]:[]),...(on&&!r.audio?['no sound']:[])].join(' \u00b7 '),
        metaColor:on||wait?'var(--red)':'var(--muted)',active:on||wait,stopLabel:wait?'Cancel':'Stop',isReplay:replay&&on,replayLabel:m.replay?'Save last '+m.replay+' s':'Save replay',cant:!!s.stStopBusy,
        onStop:()=>this.stRecStop(r,r.project_id||pid),onReplay:()=>this.stRecReplay(r),onStream:()=>this.stStreamThis(r)}}).reverse();
    const takes=rows.filter(t=>!busy.has(t.id)).map(t=>{const files=t.files||[],lost=t.missing>0,cut=t.state==='recoverable',ready=t.state==='ready',done=t.state==='imported',here=done&&t.project_id===pid&&!!pid||files.some(f=>media.has(base(f)));
      const state=t.state==='failed'?'Nothing was recorded':lost?'The file is gone':cut?'Cut off':here?'In Media':ready?'Not in a project yet':done?'In another project':'In use by another Ducky window';
      return{label:name(t,numbers[t.id]?'Take '+numbers[t.id]:'Replay'),meta:[...(t.seconds?[clock(t.seconds)]:[]),size(t.bytes),...(files.length>1?[files.length+' files']:[]),state].join(' \u00b7 '),metaColor:here?'var(--green)':cut||lost?'var(--amber)':'var(--muted)',
        hasError:!!t.error,error:t.error||'',canAdd:!here&&!lost&&(cut||ready||done),addLabel:cut?'Recover and add':'Add to project',cant:!pid||!!s.stStopBusy,onAdd:()=>this.stRecStop(t),
        pinLabel:t.pinned?'Unpin':'Pin',pinned:!!t.pinned,cantPin:!!s.stStopBusy,onPin:()=>this.stRecPin(t)}}).reverse();
    const plan=s.stCleanup,named=id=>{const t=rows.find(x=>x.id===id);return t?name(t,numbers[id]?'Take '+numbers[id]:'Replay'):'Recording'},low=lib.disk_free!=null&&lib.disk_free<5*1024**3;
    return{stIsReplay:mode==='replay',stIsTake:mode!=='replay',
      stLenOpts:opts([[0,'Record until I stop'],...LENGTHS.map(([v,l])=>[v,'Stop after '+l])],+len.value,v=>'Stop after '+clock(v)),stRecLen:len.value,stOnRecLen:len.on,
      stReplayOpts:opts(REPLAYS.map(v=>[v,'Keep the last '+v+' s']),+rep.value,v=>'Keep the last '+v+' s'),stReplayLen:rep.value,stOnReplayLen:rep.on,
      stFpsOpts:opts([24,25,30,50,60].map(v=>[v,v+' fps']),+fps.value,v=>v+' fps'),stRecFps:fps.value,stOnRecFps:fps.on,
      stTargetOpts:TARGETS.map(([v,label])=>({v,label})),stRecTarget:target,stOnRecTarget:e=>{const v=e.target.value;this.setState({stRecTarget:v,stError:''});if(v!=='screen')this.stWinLoad()},
      stPickWindow:target==='window',stWins:wins,stWinNote:s.stWinNote||(s.stWinBusy&&!wins.length?'Looking for windows\u2026':!wins.length&&s.stWindows?'No open window was found.':''),stWinLoad:this.stWinLoad,stWinBusy:!!s.stWinBusy,stWinLabel:s.stWinBusy?'Looking\u2026':'Refresh',
      stSounds:sounds,stSoundModes:[['auto','Automatic',auto],['none','No sound',!chosen.length]].map(([v,label,on])=>({label,...chip(on),onClick:()=>this.stRecPick('audio',v)})),stSoundWarn:!windowed&&chosen.includes('app'),stSoundWarnText:NEEDS_WINDOW,
      stModes:[['record','Record'],['replay','Replay buffer']].map(([v,l])=>({label:l,...chip(mode===v),onClick:()=>this.setState({stRecMode:v})})),
      stHasOwn:Object.keys(own).length>0,stKeepOwn:()=>this.stRecSave(own,()=>this.setState({stRecOwn:{}})),stDropOwn:()=>this.setState({stRecOwn:{}}),
      stMoreOpen:!!s.stRecMore,stMoreLabel:s.stRecMore?'Fewer settings':'More settings',stMoreToggle:()=>this.setState({stRecMore:!s.stRecMore}),stMore:more,
      stFolder:s.stRecFolder!=null?s.stRecFolder:saved.folder,stOnFolder:e=>this.setState({stRecFolder:e.target.value}),stFolderDone:()=>{const v=this.state.stRecFolder;if(v!=null)this.stRecSave({folder:v.trim()},()=>this.setState({stRecFolder:null}))},
      stRecStart:this.stRecStart,stCantRec:!!s.stRecBusy,stRecLabel:s.stRecBusy?'Starting\u2026':mode==='replay'?'Start replay buffer':'Start recording',stRecHint:pid?'Every take is added to this project\'s Media, however it ends.':'Open a project so recordings land in its Media.',
      stRecs:running,stTakes:takes,stNoRecs:!running.length&&!takes.length,stTakesMeta:rows.length?(lib.count||rows.length)+' takes, '+size(lib.bytes):'',
      stLowDisk:low,stLowDiskText:low?'Only '+size(lib.disk_free)+' free. A recording stops by itself when the disk is nearly full.':'',
      stHasCut:lib.recoverable>0,stCutText:lib.recoverable===1?'1 recording was cut off. Its video can be saved.':lib.recoverable+' recordings were cut off. Their video can be saved.',stRecover:this.stRecRecover,stStopBusy:!!s.stStopBusy,
      stHasTakes:!!takes.length,stCleanAsk:()=>this.stClean(false),stCleanOpen:!!plan,stCleanNone:!!plan&&!plan.remove.length,stCleanSome:!!plan&&!!plan.remove.length,stCleanTitle:plan&&plan.remove.length?'This removes '+size(plan.bytes)+' for good':'Nothing to clean up',
      stCleanRows:plan?plan.remove.map(r=>({text:named(r.id)+' \u00b7 '+size(r.bytes)+' \u00b7 '+r.reason})):[],stCleanGo:()=>this.stClean(true),stCleanCancel:()=>this.setState({stCleanup:null})}}
  // ── Go Live ────────────────────────────────────────────
  stLivePoll(){clearTimeout(this.stLiveTimer);if(this.state.lTab!=='live')return;
    const later=ms=>{clearTimeout(this.stLiveTimer);this.stLiveTimer=setTimeout(()=>this.stLivePoll(),ms)};
    if(IMK.hidden){later(1000);return}
    IMK.rpc('imk_stream_status',{}).then(r=>{this.setState({stLive:r});later(1000)}).catch(()=>later(3000))}
  stTargetSet(t,patch){IMK.rpc('imk_stream_target_set',{service:t.service||t.id,...patch}).then(r=>this.setState(st=>({stTargets:(st.stTargets||[]).map(x=>(x.service||x.id)===(t.service||t.id)?{...x,...r.target}:x)}))).catch(e=>this.setState({stError:said(e)}))}
  stLiveCheck(preset){const lim=(this.state.stLimits||{}).stream;if(!lim)return'';const m=/^(\d+)p(\d+)$/.exec(preset)||[];
    if(+m[1]>lim.max_h)return preset+' is over the stream limit of '+lim.max_h+'p. Raise it in Settings → Island Media Kit → Limits.';
    if(+m[2]>lim.fps)return preset+' is over the stream limit of '+lim.fps+' fps. Raise it in Settings → Island Media Kit → Limits.';return''}
  // Exactly what Start sends, the lines that say so, and what is in the way. The review and Start both read this.
  stLivePlan(s){const preset=s.stPreset||'1080p30',kind=s.stSourceKind||'screen',path=(s.stSourcePath||'').trim(),win=(s.stSourceWindow||'').trim(),over=(s.stOverlayPath||'').trim(),kbps=KBPS[preset];
    const on=(s.stTargets||[]).filter(t=>t.enabled),ready=on.filter(keyed),id=t=>t.service||t.id,stop=[];
    const limit=this.stLiveCheck(preset);if(limit)stop.push(limit);
    if(kind==='window'&&!win)stop.push('Type the title of the window to stream.');
    if(kind==='file'&&!path)stop.push('Type the path of the video to stream.');
    if(!on.length)stop.push('Turn on a service below.');
    for(const t of on){if(!keyed(t))stop.push((t.label||id(t))+' has no stream key. Add it in Settings → Island Media Kit, or turn it off.');
      const most=MOST_KBPS[id(t)];if(most&&kbps>most)stop.push((t.label||id(t))+' takes at most '+num(most)+' kbps and '+preset+' sends '+num(kbps)+'. Pick a lower quality.')}
    return{stop,call:{preset,source:kind==='file'?{kind,path}:kind==='window'?{kind:'screen',window:win}:{kind},overlay:over?{path:over,x:+(s.stOverlayX||0),y:+(s.stOverlayY||0)}:null,services:ready.map(id)},
      lines:[['Picture',kind==='screen'?'The whole screen, with everything on it':kind==='window'?'Only the window “'+win+'”':kind==='file'?path:'Test pattern'],
        ['Sound',kind==='file'?'The sound of the video':kind==='test'?'A test tone':(kind==='window'?'The sound of that app':'Everything this computer plays')+', and a microphone if one is set for streaming'],
        ['Overlay',over||'None'],['Quality',preset+', '+num(kbps)+' kbps'],['Sent to',ready.map(t=>t.label||id(t)).join(', ')||'Nobody yet'],
        ['Upload',((kbps+SOUND_KBPS)*ready.length/1000).toFixed(1)+' Mbps']]}}
  stGoLive=()=>this.setState({stReview:true,stError:''});
  stStartLive=()=>{const plan=this.stLivePlan(this.state);if(!this.state.stReview||plan.stop.length)return;
    return this.stCall('stLiveBusy','imk_stream_start',plan.call,r=>{this.setState({stReview:false});this.toast(r.message||'Live');this.stLivePoll()})};
  stStopLive=()=>this.stCall('stLiveBusy','imk_stream_stop',{},r=>{this.toast(r.message||'Stream ended');this.stLivePoll()});
  stOverlayRender=sc=>{const s=this.state;if(!s.pid)return;this.stCall('stOverlayBusy','imk_motion_render',{project_id:s.pid,scene_id:sc,fps:30,out_path:''},r=>this.toast('Rendered '+r.frames+' frames'))};
  stProviderVals(s,chip){const list=this.stProviders(s),g=list.find(x=>x.id===s.stGenProvider)||list[0],kind=s.stGenKind||'video',ready=!!s.pid&&!!g&&!!(s.stGenPrompt||'').trim()&&!s.stGenBusy;
    return{stGenKinds:[['video','Video'],['music','Music']].map(([v,l])=>({label:l,...chip(kind===v),onClick:()=>this.setState({stGenKind:v,stGenProvider:'',stGenCost:null})})),
      stHasProviders:!!list.length,stNoProviders:!list.length,stProviderOpts:list.map(x=>({v:x.id,label:x.label+(x.paid?' · paid':'')})),stGenProvider:g?g.id:'',
      stOnGenProvider:e=>this.setState({stGenProvider:e.target.value,stGenCost:null}),stGenPrompt:s.stGenPrompt||'',stOnGenPrompt:e=>this.setState({stGenPrompt:e.target.value,stGenCost:null}),
      stGenIsVideo:kind==='video',stGenSeconds:String(s.stGenSeconds||5),stOnGenSeconds:e=>this.setState({stGenSeconds:e.target.value}),
      stProviderGo:()=>this.stProviderGenerate(false),stCantProvider:!ready,stProviderLabel:s.stGenBusy?'Generating…':'Generate',
      stHasCost:!!s.stGenCost,stCostNote:s.stGenCost?s.stGenCost+'. Generate?':'',stConfirmCost:()=>this.stProviderGenerate(true),stCancelCost:()=>this.setState({stGenCost:null}),
      stProviderNote:'Connect a video or music provider (for example Higgsfield or ElevenLabs) in the Store to generate clips here.'}}
  stPanel(s,kind){
    if(s.lTab===kind&&s.lOpen)Promise.resolve().then(()=>this.stLoad(kind));
    else if(this.stOpened===kind)this.stOpened=null;
    const chip=on=>({bg:on?'var(--accent)':'var(--card)',fg:on?'var(--fg-inverse)':'var(--fg)'});
    const base={stIsMotion:kind==='motion',stIsRecord:kind==='record',stIsLive:kind==='live',stHasError:!!s.stError,stError:s.stError||'',stNoProject:!s.pid};
    if(kind==='motion'){const tpls=(s.stTemplates||[]).map(t=>({v:t.name||t.id,label:t.label||t.name||t.id}));
      const scenes=(s.stScenes||[]).map(sc=>({name:sc.name,meta:(+sc.duration||0).toFixed(1)+' s · '+(sc.size||[]).join('×')+(sc.template?' · '+sc.template.replace(/_/g,' '):''),
        placeLabel:s.stPlacing===sc.id?'Rendering…':'Place at playhead',cantPlace:!!s.stPlacing||!s.pid,onPlace:()=>this.stMotionPlace(sc)}));
      return{...base,stTemplateOpts:tpls.length?tpls:[{v:'title_card',label:'Title card'}],stTemplate:s.stTemplate||'title_card',stOnTemplate:e=>this.setState({stTemplate:e.target.value}),
        stMotionTitle:s.stMotionTitle||'',stOnMotionTitle:e=>this.setState({stMotionTitle:e.target.value}),stMotionGenerate:this.stMotionGenerate,stCantGen:!s.pid||!!s.stMotionBusy,
        stGenLabel:s.stMotionBusy?'Working…':'Make scene',stScenes:scenes,stNoScenes:!scenes.length,stAtLabel:'Playhead '+at(s.t),...this.stProviderVals(s,chip)}}
    if(kind==='record')return{...base,...this.stRecordVals(s,chip)};
    const st=s.stLive||{},live=['starting','live','reconnecting'].includes(st.state),targets=(s.stTargets||[]).map(t=>{const id=t.service||t.id;
      return{label:t.label||id,on:!!t.enabled,onLabel:t.enabled?'On':'Off',...chip(!!t.enabled),toggle:()=>this.stTargetSet(t,{enabled:!t.enabled}),keyNote:keyed(t)?'Key saved':'No key yet: add it in Settings → Island Media Kit',
        keyColor:keyed(t)?'var(--green)':'var(--amber)',server:t.server||'',onServer:e=>{const v=e.target.value;this.setState(x=>({stTargets:(x.stTargets||[]).map(y=>(y.service||y.id)===id?{...y,server:v}:y)}))},onServerDone:e=>this.stTargetSet(t,{server:e.target.value})}});
    const health=st.state==='offline'||!st.state?'Offline':(st.health||st.state)+' · '+Math.round(st.fps||0)+' fps · '+Math.round(st.bitrate_kbps||0)+' kbps';
    const plan=this.stLivePlan(s),review=!live&&!!s.stReview;
    return{...base,stReview:review,stAsk:!live&&!review,stPlanLines:plan.lines.map(([k,v])=>({k,v})),stPlanStops:plan.stop.map(text=>({text})),
      stStartLive:this.stStartLive,stCantStart:!!plan.stop.length||!!s.stLiveBusy,stStartLabel:s.stLiveBusy?'Connecting…':'Start streaming',stCancelReview:()=>this.setState({stReview:false}),
      stTargets:targets,stNoTargets:!targets.length,stPresets:PRESETS.map(p=>({label:p,...chip((s.stPreset||'1080p30')===p),onClick:()=>this.setState({stPreset:p})})),
      stSources:[['screen','Screen'],['window','Window'],['file','File'],['test','Test pattern']].map(([v,l])=>({label:l,...chip((s.stSourceKind||'screen')===v),onClick:()=>this.setState({stSourceKind:v})})),
      stIsFile:s.stSourceKind==='file',stSourcePath:s.stSourcePath||'',stOnSourcePath:e=>this.setState({stSourcePath:e.target.value}),
      stIsWindow:s.stSourceKind==='window',stSourceWindow:s.stSourceWindow||'',stOnSourceWindow:e=>this.setState({stSourceWindow:e.target.value}),
      stOverlayPath:s.stOverlayPath||'',stOnOverlayPath:e=>this.setState({stOverlayPath:e.target.value}),
      stLive:live,stOffline:!live,stGoLive:this.stGoLive,stStopLive:this.stStopLive,stCantLive:!!s.stLiveBusy,stHealth:health,stHealthColor:st.health==='good'?'var(--green)':live?'var(--amber)':'var(--muted)',
      stStats:live?[['Dropped',st.dropped_frames||0],['Reconnects',st.reconnects||0],['Uptime',Math.round(st.uptime_s||0)+' s']].map(([k,v])=>({k,v:String(v)})):[],
      stTargetStates:(st.targets||[]).map(t=>({name:t.name,state:t.state,color:t.state==='live'?'var(--green)':t.state==='dropped'||t.state==='failed'?'var(--red)':t.state==='reconnecting'||t.state==='starting'?'var(--amber)':'var(--muted)'}))}}
};
})();
