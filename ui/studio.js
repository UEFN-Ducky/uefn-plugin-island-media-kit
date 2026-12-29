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
const ON_AIR=['starting','live','reconnecting'];
const HEALTH={good:'Good',degraded:'A service is down',slow:'This PC is too slow',congested:'The upload is too slow'};
const STATES={connecting:'Connecting…',reconnecting:'Reconnecting…',held:'Waiting',failed:'Failed',stopped:'Ended'};
const SOURCE_NAMES={window:'Window',screen:'Screen',camera:'Camera',picture:'Picture',video:'Video',text:'Text',browser:'Web page'};
const PLACES={full:{x:0,y:0,w:1,h:1},tl:{x:.02,y:.02,w:.3,h:.3},tr:{x:.68,y:.02,w:.3,h:.3},bl:{x:.02,y:.68,w:.3,h:.3},br:{x:.68,y:.68,w:.3,h:.3}},TEXT_PLACES={top:.1,middle:.5,bottom:.9};
const sid=t=>t.service||t.id;
// Choices of a select; a value set somewhere else stays visible.
const options=(rows,now,name)=>(rows.some(r=>r[0]===now)?rows:[...rows,[now,name(now)]]).map(([v,label])=>({v:String(v),label}));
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
// Ctrl+Shift+H hides the stream. Its own listener: it has to work while typing, in a dialog and on every tab.
let mounted=null;
if(typeof addEventListener==='function')addEventListener('keydown',e=>{if(!mounted||!(e.ctrlKey||e.metaKey)||!e.shiftKey||e.altKey||e.repeat||String(e.key).toLowerCase()!=='h')return;
  e.preventDefault();e.stopPropagation();mounted.stPrivacy(true)},true);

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
      IMK.rpc('imk_stream_targets',{}).then(r=>this.setState({stTargets:r.targets||[]},()=>this.stProfLoad())).catch(e=>this.setState({stError:said(e)}));
      IMK.rpc('imk_limits_get',{}).then(r=>this.setState({stLimits:r.limits||{}})).catch(()=>{});
      this.stOptLoad();this.stSceneLoad();if(s.stSourceKind==='window')this.stWinLoad();this.stPrevPoll();this.stLivePoll()}}
  // ── Motion ─────────────────────────────────────────────
  stMotionGenerate=()=>{const s=this.state;if(!s.pid)return;const template=s.stTemplate||'title_card',title=(s.stMotionTitle||'').trim();
    return this.stCall('stMotionBusy','imk_motion_generate',{project_id:s.pid,template,params:title?{title}:{}},r=>this.setState(st=>({stScenes:[...(st.stScenes||[]),r.scene],stMotionTitle:''})))};
  stMotionPlace=async sc=>{const s=this.state;if(!s.pid||s.stPlacing)return;const t=this.tNow||0;this.setState({stPlacing:sc.id,stError:''});
    try{await IMK.projects.idle();let r=await IMK.rpc('imk_motion_place',{project_id:s.pid,scene_id:sc.id,sequence_id:s.seqCur||'',at:t,fps:30});
      while(r.status==='running')r=await IMK.rpc('imk_motion_place',{job_id:r.job_id});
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
  stWinLoad=()=>this.stCall('stWinBusy','imk_capture_windows',{},r=>this.setState(st=>{const list=r.windows||[],lost=w=>!!w&&!list.some(x=>x.id===w.id),rec=lost(st.stRecWin),live=lost(st.stLiveWin);
    return{stWindows:list,stWinNote:r.note||(rec||live?'The chosen window was closed. Pick a window again.':''),...(rec?{stRecWin:null}:{}),...(live?{stLiveWin:null}:{})}}));
  stWinText(s){const none=!(s.stWindows||[]).length;return s.stWinNote||(s.stWinBusy&&none?'Looking for windows…':none&&s.stWindows?'No open window was found.':'')}
  stWinVals(s,chosen,pick){return(s.stWindows||[]).map(w=>{const on=!!chosen&&chosen.id===w.id;return{title:w.title,meta:w.note||w.w+'×'+w.h,has:!!w.thumb,none:!w.thumb,thumb:w.thumb||'',cant:!!w.minimized,on,ring:on?'0 0 0 2px var(--accent)':'none',onPick:()=>pick({id:w.id,title:w.title})}})}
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
      r=>{if(r.record)this.setState(st=>({stRecOwn:{},stRecMeta:{...(st.stRecMeta||{}),[r.record.id]:{title:win?win.title:'',win,replay:r.replay_seconds||null}}}))});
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
  // A window that is not known is left open: Go Live then asks for it and never falls back to the desktop.
  stStreamThis(rec){this.setState({lTab:'live',stReview:false,stSourceKind:['screen','uefn','fortnite'].includes(rec.target)?rec.target:'window',stLiveWin:((this.state.stRecMeta||{})[rec.id]||{}).win||null});this.stWinLoad()}
  stRecordVals(s,chip){const target=s.stRecTarget||'screen',windowed=target!=='screen',mode=s.stRecMode||'record',set=s.stRecSet||{},saved=set.settings||REC_DEFAULTS,choices=set.choices||{},own=s.stRecOwn||{},pid=s.pid||'';
    const opts=options;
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
    const wins=this.stWinVals(s,s.stRecWin,w=>this.setState({stRecWin:w,stWinNote:'',stError:''}));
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
      stPickWindow:target==='window',stWins:wins,stWinNote:this.stWinText(s),stWinLoad:this.stWinLoad,stWinBusy:!!s.stWinBusy,stWinLabel:s.stWinBusy?'Looking\u2026':'Refresh',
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
  stOnAir(s){return ON_AIR.includes((s.stLive||{}).state)}
  stLivePoll(){clearTimeout(this.stLiveTimer);if(this.state.lTab!=='live')return;
    const later=ms=>{clearTimeout(this.stLiveTimer);this.stLiveTimer=setTimeout(()=>this.stLivePoll(),ms)};
    if(IMK.hidden){later(1000);return}
    return IMK.rpc('imk_stream_status',{}).then(r=>{this.setState({stLive:r});this.stProfLoad();later(1000)}).catch(()=>later(3000))}
  // The outgoing picture: before going live only while the review is open, during a stream the frame that was sent.
  stPrevPoll(){clearTimeout(this.stPrevTimer);const run=this.stPrevRun=(this.stPrevRun||0)+1;if(this.state.lTab!=='live')return;
    const later=ms=>{if(run!==this.stPrevRun)return;clearTimeout(this.stPrevTimer);this.stPrevTimer=setTimeout(()=>this.stPrevPoll(),ms)};
    const s=this.state,live=this.stOnAir(s),plan=this.stLivePlan(s);
    if(IMK.hidden||!live&&(!s.stReview||!plan.sourceOk)){later(1000);return}
    const {preset,source,overlay}=plan.call;
    return IMK.rpc('imk_stream_preview',live?{}:{preset,source,overlay}).then(r=>{if(run!==this.stPrevRun)return;
      this.setState({stPrev:{key:plan.key,live:!!r.live,picture:r.picture||'',program:r.program||null}});later(1000)})
      .catch(e=>{if(run!==this.stPrevRun)return;this.setState({stPrev:{key:plan.key,error:said(e)}});later(3000)})}
  stPrevEnd(){this.stPrevRun=(this.stPrevRun||0)+1;clearTimeout(this.stPrevTimer);this.setState({stPrev:null});return IMK.rpc('imk_stream_preview',{on:false}).catch(()=>{}).then(()=>this.stPrevPoll())}
  stTargetSet(t,patch){return IMK.rpc('imk_stream_target_set',{service:sid(t),...patch}).then(r=>this.setState(st=>({stTargets:(st.stTargets||[]).map(x=>sid(x)===sid(t)?{...x,...r.target}:x)}),()=>this.stProfLoad())).catch(e=>this.setState({stError:said(e)}))}
  stLiveCheck(preset){const lim=(this.state.stLimits||{}).stream;if(!lim)return'';const m=/^(\d+)p(\d+)$/.exec(preset)||[];
    if(+m[1]>lim.max_h)return preset+' is over the stream limit of '+lim.max_h+'p. Raise it in Settings → Island Media Kit → Limits.';
    if(+m[2]>lim.fps)return preset+' is over the stream limit of '+lim.fps+' fps. Raise it in Settings → Island Media Kit → Limits.';return''}
  // What each service gets, asked again only when the quality, the services or the sending options changed.
  stProfKey(s){return JSON.stringify([s.stPreset||'1080p30',(s.stTargets||[]).filter(t=>t.enabled).map(sid),(s.stLiveOpt||{}).share,(s.stLiveOpt||{}).max_kbps])}
  stProfLoad(){const s=this.state,key=this.stProfKey(s),services=(s.stTargets||[]).filter(t=>t.enabled).map(sid);if(!s.stLiveOpt||!services.length||this.stProfAsked===key)return;this.stProfAsked=key;
    return IMK.rpc('imk_stream_profiles',{preset:s.stPreset||'1080p30',services}).then(r=>{if(this.stProfAsked===key)this.setState({stProf:{...r,key}})}).catch(e=>{this.stProfAsked=null;this.setState({stError:said(e)})})}
  stOptLoad(patch={}){return IMK.rpc('imk_stream_options',patch).then(r=>this.setState({stLiveOpt:r.options||{},stSoundHas:r.sound_choices||{}},()=>this.stProfLoad())).catch(e=>this.setState({stError:said(e)}))}
  stAudioSet(patch){return IMK.rpc('imk_stream_audio',patch).then(r=>{this.setState(st=>({stLiveOpt:{...(st.stLiveOpt||{}),game_gain_db:r.game_gain_db,mic:{on:!!r.mic,device:r.mic==='default'?'':r.mic,muted:r.muted,gain_db:r.mic_gain_db}}}));return Promise.all([this.stPrevPoll(),this.stLivePoll()])}).catch(e=>this.setState({stError:said(e)}))}
  // Typed or dragged: the number shows at once, the sound follows when it rests.
  stDelaySet(id,text){this.setState(st=>({stDelayDraft:{...(st.stDelayDraft||{}),[id]:text}}));const timers=this.stDelayTimers||(this.stDelayTimers={});clearTimeout(timers[id]);
    timers[id]=setTimeout(()=>{const ms=Math.max(0,Math.min(2000,Math.round(+text||0)));
      return IMK.rpc('imk_stream_level',{id,delay_ms:ms}).then(()=>Promise.all([this.stPrevPoll(),this.stLivePoll()])).catch(e=>this.setState({stError:said(e)}))
        .then(()=>this.setState(st=>(st.stDelayDraft||{})[id]===text?{stDelayDraft:{...st.stDelayDraft,[id]:null}}:{}))},300)}
  // OBS is asked only from here, by a press. Every question is its own short talk, so disconnecting is forgetting it.
  stObsConnect=()=>this.stObsTry('status');
  stObsTry(action,scene=''){if(this.state.stObsBusy)return;this.setState({stObsBusy:true,stObsError:''});
    return IMK.rpc('imk_scene_obs',{action,scene,port:Math.round(+this.state.stObsPort)||4455}).then(r=>this.setState({stObs:r})).catch(e=>this.setState({stObs:null,stObsError:said(e)})).finally(()=>this.setState({stObsBusy:false}))}
  stLevelSet(id,mute){return IMK.rpc('imk_stream_level',{id,mute}).then(()=>Promise.all([this.stPrevPoll(),this.stLivePoll()])).catch(e=>this.setState({stError:said(e)}))}
  // Exactly what Start sends, the lines that say so, what is in the way (stop) and what is not ready yet (wait).
  // The review and Start both read this. The source is always sent in full: without one the backend takes the screen.
  stLivePlan(s){const preset=s.stPreset||'1080p30',kind=s.stSourceKind||'screen',path=(s.stSourcePath||'').trim(),win=s.stLiveWin,scene=(s.stScenesLive||[]).find(x=>x.id===s.stSourceScene),over=(s.stOverlayPath||'').trim();
    const on=(s.stTargets||[]).filter(t=>t.enabled),stop=[],name=t=>t.label||sid(t);
    if(kind==='window'&&!win)stop.push('Pick the window to stream.');
    if(kind==='file'&&!path)stop.push('Type the path of the video to stream.');
    if(kind==='scene'&&!scene)stop.push('Pick a scene.');
    const sourceOk=!stop.length,limit=this.stLiveCheck(preset);if(limit)stop.push(limit);
    if(!on.length)stop.push('Turn on a service below.');
    for(const t of on)if(!keyed(t))stop.push(name(t)+' has no stream key. Add it in Settings → Island Media Kit, or turn it off.');
    const source=kind==='file'?{kind,path}:kind==='window'?{kind,window:win?win.id:''}:kind==='scene'?{kind,id:scene?scene.id:''}:{kind},overlay=over?{path:over,x:+(s.stOverlayX||0),y:+(s.stOverlayY||0)}:null;
    const call={preset,source,overlay,services:on.filter(keyed).map(sid)},key=JSON.stringify([preset,source,overlay]);
    const prof=s.stProf&&s.stProf.key===this.stProfKey(s)?s.stProf:null,rows=prof?prof.services||[]:[];for(const r of rows)stop.push(...(r.problems||[]));
    const opt=s.stLiveOpt,mic=(opt||{}).mic,extra=(opt||{}).audio,seen=s.stPrev&&s.stPrev.key===key?s.stPrev:null,program=seen&&seen.program||{};
    if(seen&&seen.error)stop.push(seen.error);if(program.privacy)stop.push('The picture is hidden: '+program.privacy+' Show it again first.');else if(program.problem)stop.push(program.problem);
    const wait=stop.length?'':!opt?'Reading the sound settings…':!prof?'Checking what each service takes…':!seen||!seen.picture?'Making the picture…':'';
    const own=kind==='file'?'The sound of the video':kind==='test'?'A test tone':kind==='window'?'The sound of that app':kind==='scene'?'The sound of what the scene shows':kind==='screen'?'Everything this computer plays':'The sound of the game';
    const sound=[extra?(extra.length?extra.map(a=>a.label||a.kind).join(', '):'Only the sound of videos in the picture'):own,mic?(mic.on?'your microphone'+(mic.muted?' (muted)':''):'no microphone'):extra?'':'no microphone'].filter(Boolean).join(', ');
    return{stop,wait,sourceOk,call,key,seen,lines:[['Picture',kind==='screen'?'The whole screen, with everything on it':kind==='window'?'Only the window “'+(win?win.title:'')+'”':kind==='file'?path:kind==='scene'?'The scene “'+(scene?scene.name:'')+'”':kind==='uefn'?'Only the UEFN window':kind==='fortnite'?'Only the Fortnite window':'Test pattern'],
      ['Sound',sound],['Overlay',over||'None'],...rows.map(r=>[name(on.find(t=>sid(t)===r.service)||{label:r.service}),preset+', '+num(r.video_kbps)+' kbps'+(r.limit_known?'':', its limit is not known')]),
      ['Seen by','Set at each service: check there who can watch'],...(prof?[['Upload',(prof.upload_kbps/1000).toFixed(1)+' Mbps. Have '+(prof.upload_needed_kbps/1000).toFixed(1)+' Mbps free']]:[])]}}
  stGoLive=()=>{this.setState({stReview:true,stError:''},()=>this.stPrevPoll());return this.stProfLoad()};
  stCloseReview=()=>{this.setState({stReview:false});return this.stPrevEnd()};
  stStartLive=()=>{const plan=this.stLivePlan(this.state);if(!this.state.stReview||plan.stop.length||plan.wait||this.state.stLiveBusy)return;this.stEnded=false;
    const started=this.stCall('stLiveBusy','imk_stream_start',plan.call,r=>{this.setState({stReview:false});this.toast(r.message||'Live')});
    // Start answers only when the services took the stream; the state shows meanwhile, and End works.
    this.stLivePoll();return Promise.resolve(started).then(()=>{if(this.stEnded)this.setState({stError:''});this.stPrevPoll();return this.stLivePoll()})};
  stStopLive=()=>{this.stEnded=true;return this.stCall('stEndBusy','imk_stream_stop',{},r=>{this.setState({stReview:false,stPrev:null});this.toast(r.message||'Stream ended');this.stLivePoll()})};
  // Hides at once, whatever else is going on; also from the key, on any tab.
  stPrivacy(on){return IMK.rpc('imk_stream_privacy',{on}).then(r=>{this.toast(on?'Hidden. Viewers see and hear nothing':'Viewers see the picture again');
      this.setState(st=>({stLive:{...(st.stLive||{}),program:r.program},...(st.stPrev?{stPrev:{...st.stPrev,program:r.program}}:{})}));this.stPrevPoll();return this.stLivePoll()})
    .catch(e=>{if(e&&e.code==='not_running')this.toast('Nothing is being shown');else{this.setState({stError:said(e)});this.toast(said(e))}})}
  // ── Scenes
  stSceneLoad(){return IMK.rpc('imk_scene_list',{}).then(r=>this.setState({stScenesLive:r.scenes||[]})).catch(e=>this.setState({stError:said(e)}))}
  stDevLoad=()=>this.stCall('stDevBusy','imk_scene_devices',{},r=>this.setState({stDevices:r}));
  stSceneGo(sc){const s=this.state;if(!this.stOnAir(s)){this.setState({stSourceKind:'scene',stSourceScene:sc.id},()=>this.stPrevPoll());return}
    if(sc.kind==='privacy')return this.stPrivacy(true);
    return this.stCall('stSceneBusy','imk_scene_switch',{name:sc.id,transition:s.stFade?'fade':'cut',seconds:.5},r=>{this.toast(r.message||sc.name);this.stPrevPoll();this.stLivePoll()})}
  stSceneOpen(sc){this.setState({stSceneDraft:sc?JSON.parse(JSON.stringify(sc)):{name:'',kind:'live',sources:[]},stScenePart:0,stSceneSure:false});if(!this.state.stDevices)this.stDevLoad()}
  stScenePatch(patch){this.setState(st=>({stSceneDraft:{...st.stSceneDraft,...patch}}))}
  stSourcePatch(i,patch){this.setState(st=>({stSceneDraft:{...st.stSceneDraft,sources:st.stSceneDraft.sources.map((x,n)=>n===i?{...x,...patch}:x)}}))}
  stSourceAdd(kind){const cam=((this.state.stDevices||{}).cameras||[])[0],place=kind==='camera'?PLACES.br:kind==='text'?{x:.5,y:.9,align:'center'}:PLACES.full;
    const row={kind,on:true,...place,...(kind==='camera'?{device:cam?cam.device:''}:kind==='window'?{window:'fortnite'}:kind==='text'?{text:'',size:.06,color:'#ffffff'}:kind==='browser'?{url:'',network:false}:{})};
    this.setState(st=>({stSceneDraft:{...st.stSceneDraft,sources:[...st.stSceneDraft.sources,row]},stScenePart:st.stSceneDraft.sources.length}))}
  stSceneSave=()=>this.stCall('stSceneBusy','imk_scene_save',{scene:this.state.stSceneDraft},r=>{const live=this.stOnAir(this.state),now=(((this.state.stLive||{}).program)||{}).scene;this.setState({stScenesLive:r.scenes||[],stSceneDraft:null});
    this.toast(live&&r.scene&&r.scene.name===now?'Saved. Pick the scene again to show the change':'Scene saved');
    // The review must show the scene as it is now, not as it was.
    if(!live&&this.state.stReview)return this.stPrevEnd()});
  stSceneDelete=()=>{if(!this.state.stSceneSure){this.setState({stSceneSure:true});return}
    return this.stCall('stSceneBusy','imk_scene_delete',{name:this.state.stSceneDraft.id},r=>this.setState({stScenesLive:r.scenes||[],stSceneDraft:null,stSceneSure:false}))};
  stLiveVals(s,chip){const st=s.stLive||{},live=this.stOnAir(s),plan=this.stLivePlan(s),review=!live&&!!s.stReview,kind=s.stSourceKind||'screen',prof=s.stProf&&s.stProf.key===this.stProfKey(s)?s.stProf:null,opt=s.stLiveOpt||{},mic=opt.mic||{},rows=st.services||[];
    const name=id=>{const t=(s.stTargets||[]).find(x=>sid(x)===id);return t&&t.label||id},shown=live?s.stPrev&&s.stPrev.live?s.stPrev:null:review?plan.seen:null,program=(live?st.program:shown&&shown.program)||null,hidden=program&&program.privacy||'';
    const set=patch=>this.setState(patch,()=>{this.stProfLoad();if(this.state.stReview)this.stPrevPoll()});
    const targets=(s.stTargets||[]).map(t=>{const id=sid(t),row=prof&&(prof.services||[]).find(r=>r.service===id),draft=(s.stMaxDraft||{})[id],own=(opt.max_kbps||{})[id];
      return{label:t.label||id,on:!!t.enabled,onLabel:t.enabled?'On':'Off',...chip(!!t.enabled),toggle:()=>this.stTargetSet(t,{enabled:!t.enabled}),keyNote:keyed(t)?'Key saved':'No key yet: add it in Settings → Island Media Kit',keyColor:keyed(t)?'var(--green)':'var(--amber)',
        gets:row?'Gets '+row.width+'×'+row.height+', '+row.fps+' fps, '+num(row.video_kbps)+' kbps'+(row.limit_kbps?' (limit '+num(row.limit_kbps)+')':''):'',hasGets:!!row,hasNote:!!(row&&row.note),note:row&&row.note||'',
        server:t.server||'',onServer:e=>{const v=e.target.value;this.setState(x=>({stTargets:(x.stTargets||[]).map(y=>sid(y)===id?{...y,server:v}:y)}))},onServerDone:e=>this.stTargetSet(t,{server:e.target.value}),
        max:draft!=null?draft:own?String(own):'',onMax:e=>{const v=e.target.value;this.setState(x=>({stMaxDraft:{...(x.stMaxDraft||{}),[id]:v}}))},
        onMaxDone:()=>{if(draft==null)return;this.setState(x=>({stMaxDraft:{...(x.stMaxDraft||{}),[id]:null}}));return this.stOptLoad({max_kbps:{[id]:Math.max(0,Math.round(+draft||0))}})}}});
    const sounds=program?[...(program.sounds||[]),...(program.master?[{...program.master,id:'master',label:'Everything'}]:[])].map(x=>{const db=x.peak_db,isMic=x.kind==='mic';
      return{label:x.label,note:x.error||(x.mute?'Muted':x.clipping?'Too loud':x.silent?'Silent now':Math.round(db)+' dB'),noteColor:x.error||x.clipping?'var(--red)':x.mute||x.silent?'var(--amber)':'var(--muted)',muteLabel:x.mute?'Unmute':'Mute',muted:!!x.mute,
        width:(x.mute?0:Math.max(0,Math.min(100,Math.round((db+60)/60*100))))+'%',barColor:db>-1?'var(--red)':db>-6?'var(--amber)':'var(--green)',onMute:()=>isMic?this.stAudioSet({muted:!x.mute}):this.stLevelSet(x.id,!x.mute),
        canDelay:x.id!=='master',delay:(s.stDelayDraft||{})[x.id]!=null?s.stDelayDraft[x.id]:String(x.delay_ms||0),onDelay:e=>this.stDelaySet(x.id,e.target.value)}}):[];
    const gains=(now,on)=>({value:String(now||0),opts:options([[-20,'-20 dB'],[-12,'-12 dB'],[-6,'-6 dB'],[-3,'-3 dB'],[0,'Normal'],[3,'+3 dB'],[6,'+6 dB'],[12,'+12 dB']],now||0,v=>(v>0?'+':'')+v+' dB'),onChange:e=>on(+e.target.value)});
    const micNow=mic.on?mic.device||'default':'',micGain=gains(mic.gain_db,v=>this.stAudioSet({mic_gain_db:v})),game=gains(opt.game_gain_db,v=>this.stAudioSet({game_gain_db:v}));
    const scenes=(s.stScenesLive||[]).filter(x=>live||x.kind!=='privacy').map(sc=>{const on=live?!!program&&(sc.kind==='privacy'?!!hidden:!hidden&&program.scene===sc.name):kind==='scene'&&s.stSourceScene===sc.id;return{label:sc.name,on,...chip(on),cant:!!s.stSceneBusy&&sc.kind!=='privacy',onClick:()=>this.stSceneGo(sc)}});
    // ---- the scene that is being changed
    const d=s.stSceneDraft,dev=s.stDevices||{},wins=[['fortnite','Fortnite'],['uefn','UEFN'],...(dev.windows||[]).map(w=>[w.id,w.title])];
    const parts=d?d.sources.map((x,i)=>{const place=x.kind==='text'?Object.keys(TEXT_PLACES).find(k=>TEXT_PLACES[k]===x.y)||'own':Object.keys(PLACES).find(k=>['x','y','w','h'].every(q=>(x[q]==null?PLACES.full[q]:x[q])===PLACES[k][q]))||'own',field={picture:'path',video:'path',text:'text',browser:'url'}[x.kind],pick={window:'window',camera:'device'}[x.kind];
      return{label:SOURCE_NAMES[x.kind]||x.kind,on:x.on!==false,onLabel:x.on!==false?'Shown':'Hidden',...chip(x.on!==false),toggle:()=>this.stSourcePatch(i,{on:x.on===false}),
        isText:!!field,value:field?x[field]||'':'',hint:{path:'File path',text:'Words on screen. {countdown} counts down',url:'https://… or an HTML file'}[field]||'',onValue:e=>this.stSourcePatch(i,{[field]:e.target.value}),
        isPick:!!pick,pick:pick?String(x[pick]||''):'',picks:pick?options(x.kind==='window'?wins:[['',s.stDevBusy?'Looking for cameras…':'Pick a camera'],...(dev.cameras||[]).map(c=>[c.device,c.label])],x[pick]||'',v=>x.kind==='window'?'A window that is closed':v):[],onPick:e=>this.stSourcePatch(i,{[pick]:e.target.value}),
        isWeb:x.kind==='browser',net:!!x.network,netLabel:x.network?'May use the internet':'No internet',onNet:()=>this.stSourcePatch(i,{network:!x.network}),
        place,places:options(x.kind==='text'?[['top','Top'],['middle','Middle'],['bottom','Bottom']]:[['full','Whole picture'],['tl','Top left'],['tr','Top right'],['bl','Bottom left'],['br','Bottom right']],place,()=>'Own place'),
        onPlace:e=>{const v=e.target.value;if(v!=='own')this.stSourcePatch(i,x.kind==='text'?{x:.5,y:TEXT_PLACES[v],align:'center'}:PLACES[v])},
        picked:(s.stScenePart||0)===i,onPicked:()=>this.setState({stScenePart:i}),opacity:String(Math.round((x.opacity==null?1:x.opacity)*100)),onOpacity:e=>this.stSourcePatch(i,{opacity:Math.max(0,Math.min(100,+e.target.value||0))/100}),
        hasFit:x.kind!=='text',fit:x.fit||'contain',fits:[{v:'contain',label:'Show all of it'},{v:'cover',label:'Fill, cut the edges'},{v:'stretch',label:'Stretch'}],onFit:e=>this.stSourcePatch(i,{fit:e.target.value}),
        mirror:!!x.mirror,mirrorLabel:x.mirror?'Mirrored':'Not mirrored',onMirror:()=>this.stSourcePatch(i,{mirror:!x.mirror}),
        first:i===0,onDown:()=>this.setState(q=>{const list=[...q.stSceneDraft.sources];[list[i-1],list[i]]=[list[i],list[i-1]];return{stScenePart:i-1,stSceneDraft:{...q.stSceneDraft,sources:list}}}),onRemove:()=>{this.stScenePatch({sources:d.sources.filter((_,n)=>n!==i)});this.setState({stScenePart:Math.max(0,i-1)})}}}):[];
    const obs=s.stObs,key=st.hide_key;
    const health=!live?(st.state==='failed'?'Ended':'Offline'):st.state==='live'?(HEALTH[st.health]||'Live')+' · '+Math.round(st.fps||0)+' fps · '+num(st.upload_kbps||0)+' kbps':st.state==='starting'?'Connecting…':'Reconnecting…';
    const pick=(value,label)=>({label,...chip((s.stLiveOpt||{}).share===value),onClick:()=>this.stOptLoad({share:value})});
    return{stReview:review,stAsk:!live&&!review,stLive:live,stPlanLines:plan.lines.map(([k,v])=>({k,v})),stPlanStops:plan.stop.map(text=>({text})),stPlanWait:s.stLiveBusy?'':plan.wait,stStartLive:this.stStartLive,stCantStart:!!plan.stop.length||!!plan.wait||!!s.stLiveBusy,stStartLabel:s.stLiveBusy?'Connecting…':'Start streaming',stCancelReview:this.stCloseReview,
      stShowPic:live||review,stHasPic:!!(shown&&shown.picture),stNoPic:!(shown&&shown.picture),stPic:shown&&shown.picture||'',stPicNote:live?'What viewers get now':'What viewers will get',stPicWait:shown&&shown.error?'No picture':plan.sourceOk||live?'Making the picture…':'Pick what to stream',
      stHasKeyNote:!!key,stKeyNote:key?key.active?(key.key||'The key')+' also works from inside the game.':(key.key||'The key')+' doesn\'t work from inside the game. '+(key.reason||''):'',
      stObsOn:!!obs,stObsOff:!obs,stObsBusy:!!s.stObsBusy,stObsConnect:this.stObsConnect,stObsLabel:s.stObsBusy?'Connecting…':'Connect',stObsPort:s.stObsPort!=null?s.stObsPort:'4455',stOnObsPort:e=>this.setState({stObsPort:e.target.value}),
      stHasObsError:!!s.stObsError,stObsError:s.stObsError||'',stObsNote:obs?['OBS '+(obs.version||''),...(obs.streaming?['streaming']:[]),...(obs.recording?['recording']:[])].join(' · '):'',
      stObsScenes:obs?(obs.scenes||[]).map(n=>({label:n,on:n===obs.scene,...chip(n===obs.scene),onClick:()=>this.stObsTry('switch',n)})):[],stObsOffNow:()=>this.setState({stObs:null,stObsError:''}),
      stCanHide:(live||review)&&!hidden,stHidden:!!hidden,stHiddenText:hidden,stHide:()=>this.stPrivacy(true),stShow:()=>this.stPrivacy(false),stProblem:program&&!hidden&&program.problem||'',stHasProblem:!!(program&&!hidden&&program.problem),
      stSceneBtns:scenes,stHasScenes:!!scenes.length,stFades:[[false,'Cut'],[true,'Fade']].map(([v,label])=>({label,...chip(!!s.stFade===v),onClick:()=>this.setState({stFade:v})})),stIsScene:kind==='scene'||live,
      stSceneNew:()=>this.stSceneOpen(null),stSceneChange:()=>{const now=(s.stScenesLive||[]).find(x=>live?program&&x.name===program.scene:x.id===s.stSourceScene);if(now)this.stSceneOpen(now);else this.setState({stError:'Pick a scene first.'})},
      stEditing:!!d,stDraftName:d?d.name:'',stOnDraftName:e=>this.stScenePatch({name:e.target.value}),stDraftParts:parts,stAdds:Object.keys(SOURCE_NAMES).filter(k=>!d||d.kind!=='privacy'||['picture','video','text'].includes(k)).map(k=>({label:'+ '+SOURCE_NAMES[k],onClick:()=>this.stSourceAdd(k)})),
      stSceneSave:this.stSceneSave,stSceneBusy:!!s.stSceneBusy,stSceneCancel:()=>this.setState({stSceneDraft:null}),stSceneDelete:this.stSceneDelete,stCanDelete:!!(d&&d.id),stDeleteLabel:s.stSceneSure?'Really delete?':'Delete',
      stTargets:targets,stNoTargets:!targets.length,stShares:[pick('auto','Automatic'),pick('separate','One per service'),pick('common','One for all')],stPresets:PRESETS.map(p=>({label:p,...chip((s.stPreset||'1080p30')===p),onClick:()=>set({stPreset:p})})),
      stSources:[['screen','Screen'],['fortnite','Fortnite'],['uefn','UEFN'],['window','Window'],['scene','Scene'],['file','File'],['test','Test pattern']].map(([v,l])=>({label:l,...chip(kind===v),onClick:()=>{set({stSourceKind:v,stError:''});if(v==='window')this.stWinLoad()}})),
      stIsFile:kind==='file',stSourcePath:s.stSourcePath||'',stOnSourcePath:e=>this.setState({stSourcePath:e.target.value}),stIsWindow:kind==='window',stLiveWins:this.stWinVals(s,s.stLiveWin,w=>set({stLiveWin:w,stWinNote:'',stError:''})),stWinNote:this.stWinText(s),stWinLoad:this.stWinLoad,stWinBusy:!!s.stWinBusy,stWinLabel:s.stWinBusy?'Looking…':'Refresh',
      stOverlayPath:s.stOverlayPath||'',stOnOverlayPath:e=>this.setState({stOverlayPath:e.target.value}),stOffline:!live,
      stMic:micNow,stMicOpts:options([['','No microphone'],['default','Default microphone'],...((s.stSoundHas||{}).mics||[]).map(m=>[m.id,m.name])],micNow,v=>v+' (not connected)'),stOnMic:e=>{const v=e.target.value;return this.stAudioSet({mic:v===''?false:v==='default'?true:v})},stMicOn:!!mic.on,stMicMuteLabel:mic.muted?'Unmute microphone':'Mute microphone',stMicMuted:!!mic.muted,stMicMute:()=>this.stAudioSet({muted:!mic.muted}),
      stMicGain:micGain.value,stMicGains:micGain.opts,stOnMicGain:micGain.onChange,stGameGain:game.value,stGameGains:game.opts,stOnGameGain:game.onChange,stLiveSounds:sounds,
      stGoLive:this.stGoLive,stStopLive:this.stStopLive,stCantEnd:!!s.stEndBusy,stEndLabel:s.stEndBusy?'Ending…':'End stream',stHealth:health,stHealthColor:!live?'var(--muted)':st.health==='good'?'var(--green)':'var(--amber)',
      stFailed:st.state==='failed',stFailedText:'The stream ended. '+(((st.recent_errors||[]).slice(-1)[0])||''),
      stStats:live?[['Live',clock(st.uptime_s)],['Left out',st.dropped_frames||0],['Reconnects',st.reconnects||0],['Upload needed',((st.upload_needed_kbps||0)/1000).toFixed(1)+' Mbps']].map(([k,v])=>({k,v:String(v)})):[],
      stServices:live||st.state==='failed'?rows.map(t=>({name:name(t.name),text:t.state==='live'?num(t.bitrate_kbps)+' kbps, '+t.health:STATES[t.state]||t.state,reason:t.reason||'',hasReason:!!t.reason,more:[...(t.dropped?[t.dropped+' pictures left out']:[]),...(t.reconnects?[t.reconnects+' reconnects']:[])].join(' · '),color:t.health==='good'?'var(--green)':t.health==='bad'?'var(--red)':'var(--amber)'})):[]}}
  stOverlayRender=sc=>{const s=this.state;if(!s.pid)return;this.stCall('stOverlayBusy','imk_motion_render',{project_id:s.pid,scene_id:sc,fps:30,out_path:''},r=>this.toast('Rendered '+r.frames+' frames'))};
  stProviderVals(s,chip){const list=this.stProviders(s),g=list.find(x=>x.id===s.stGenProvider)||list[0],kind=s.stGenKind||'video',ready=!!s.pid&&!!g&&!!(s.stGenPrompt||'').trim()&&!s.stGenBusy;
    return{stGenKinds:[['video','Video'],['music','Music']].map(([v,l])=>({label:l,...chip(kind===v),onClick:()=>this.setState({stGenKind:v,stGenProvider:'',stGenCost:null})})),
      stHasProviders:!!list.length,stNoProviders:!list.length,stProviderOpts:list.map(x=>({v:x.id,label:x.label+(x.paid?' · paid':'')})),stGenProvider:g?g.id:'',
      stOnGenProvider:e=>this.setState({stGenProvider:e.target.value,stGenCost:null}),stGenPrompt:s.stGenPrompt||'',stOnGenPrompt:e=>this.setState({stGenPrompt:e.target.value,stGenCost:null}),
      stGenIsVideo:kind==='video',stGenSeconds:String(s.stGenSeconds||5),stOnGenSeconds:e=>this.setState({stGenSeconds:e.target.value}),
      stProviderGo:()=>this.stProviderGenerate(false),stCantProvider:!ready,stProviderLabel:s.stGenBusy?'Generating…':'Generate',
      stHasCost:!!s.stGenCost,stCostNote:s.stGenCost?s.stGenCost+'. Generate?':'',stConfirmCost:()=>this.stProviderGenerate(true),stCancelCost:()=>this.setState({stGenCost:null}),
      stProviderNote:'Connect a video or music provider (for example Higgsfield or ElevenLabs) in the Store to generate clips here.'}}
  stPanel(s,kind){mounted=this;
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
    return{...base,...this.stLiveVals(s,chip)}}
};
})();
