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
const TARGETS=[['screen','Whole screen'],['uefn','UEFN window'],['fortnite','Fortnite'],['window','A window by title']];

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
    return IMK.rpc(method,params).then(r=>{if(then)then(r);return r}).catch(e=>{this.setState({stError:said(e)})}).finally(()=>this.setState({[busyKey]:false}))}
  // Runs when a studio tab is opened (and Motion again when the project changes); polls stop on their own.
  stLoad(kind){const s=this.state;
    if(kind==='motion'&&s.pid&&this.stMotionFor!==s.pid){this.stMotionFor=s.pid;this.stCall('stMotionBusy','imk_motion_list',{project_id:s.pid},r=>this.setState({stScenes:r.scenes||[],stTemplates:r.templates||[]}));
      IMK.rpc('imk_gateway_capabilities',{}).then(r=>this.setState({stGateways:{video:r.video_gateways||[],music:r.music_gateways||[]}})).catch(()=>{})}
    if(this.stOpened===kind)return;this.stOpened=kind;
    if(kind==='record')this.stRecPoll();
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
  stRecPoll(){clearTimeout(this.stRecTimer);if(IMK.hidden)return;
    IMK.rpc('imk_record_list',{}).then(r=>{const recs=r.records||[];this.setState({stRecs:recs});
      if(recs.some(x=>x.running)&&this.state.lTab==='record')this.stRecTimer=setTimeout(()=>this.stRecPoll(),1000)}).catch(()=>{})}
  stRecStart=()=>{const s=this.state;return this.stCall('stRecBusy','imk_record_start',{mode:s.stRecMode||'record',target:s.stRecTarget||'screen',title:s.stRecTitle||'',fps:+(s.stRecFps||30),audio:'auto',label:''},()=>this.stRecPoll())};
  stRecStop=rec=>this.stCall('stRecBusy','imk_record_stop',{record_id:rec.id,project_id:this.state.pid||''},r=>{this.stRecPoll();if(r.media){IMK.projects.refresh();this.toast('Recording added to Media')}else this.toast('Saved to '+r.file)});
  stRecReplay=rec=>this.stCall('stRecBusy','imk_record_save_replay',{record_id:rec.id,seconds:30,project_id:this.state.pid||''},r=>{if(r.media){IMK.projects.refresh();this.toast('Last 30 s added to Media')}else this.toast('Saved to '+r.file)});
  // ── Go Live ────────────────────────────────────────────
  stLivePoll(){clearTimeout(this.stLiveTimer);if(IMK.hidden||this.state.lTab!=='live')return;
    IMK.rpc('imk_stream_status',{}).then(r=>{this.setState({stLive:r});this.stLiveTimer=setTimeout(()=>this.stLivePoll(),1000)}).catch(()=>{this.stLiveTimer=setTimeout(()=>this.stLivePoll(),3000)})}
  stTargetSet(t,patch){IMK.rpc('imk_stream_target_set',{service:t.service||t.id,...patch}).then(r=>this.setState(st=>({stTargets:(st.stTargets||[]).map(x=>(x.service||x.id)===(t.service||t.id)?{...x,...r.target}:x)}))).catch(e=>this.setState({stError:said(e)}))}
  stLiveCheck(preset){const lim=(this.state.stLimits||{}).stream;if(!lim)return'';const m=/^(\d+)p(\d+)$/.exec(preset)||[];
    if(+m[1]>lim.max_h)return preset+' is over the stream limit of '+lim.max_h+'p. Raise it in Settings → Island Media Kit → Limits.';
    if(+m[2]>lim.fps)return preset+' is over the stream limit of '+lim.fps+' fps. Raise it in Settings → Island Media Kit → Limits.';return''}
  stGoLive=()=>{const s=this.state,preset=s.stPreset||'1080p30',over=this.stLiveCheck(preset);if(over){this.setState({stError:over});return}
    const kind=s.stSourceKind||'screen',source=kind==='file'?{kind,path:s.stSourcePath||''}:kind==='window'?{kind:'screen',window:s.stSourceWindow||''}:{kind};
    const overlay=(s.stOverlayPath||'').trim()?{path:s.stOverlayPath.trim(),x:+(s.stOverlayX||0),y:+(s.stOverlayY||0)}:null;
    return this.stCall('stLiveBusy','imk_stream_start',{preset,source,overlay},r=>{this.toast(r.message||'Live');this.stLivePoll()})};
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
    if(kind==='record'){const recs=(s.stRecs||[]).slice().reverse().map(r=>({label:(r.mode==='replay'?'Replay buffer':'Recording')+' · '+(TARGETS.find(x=>x[0]===r.target)||[0,r.target])[1],
        meta:(r.running?'● ':'')+Math.round(r.seconds||0)+' s · '+((r.bytes||0)/1048576).toFixed(1)+' MB'+(r.audio?'':' · no sound'),running:!!r.running,isReplay:r.mode==='replay'&&!!r.running,
        onStop:()=>this.stRecStop(r),onReplay:()=>this.stRecReplay(r),onStream:()=>this.setState({lTab:'live',stSourceKind:r.target==='window'||r.target==='uefn'||r.target==='fortnite'?'window':'screen',stSourceWindow:r.target==='uefn'?'Unreal Editor for Fortnite':r.target==='fortnite'?'Fortnite':''})}));
      return{...base,stTargetOpts:TARGETS.map(([v,label])=>({v,label})),stRecTarget:s.stRecTarget||'screen',stOnRecTarget:e=>this.setState({stRecTarget:e.target.value}),
        stNeedsTitle:(s.stRecTarget||'screen')==='window',stRecTitle:s.stRecTitle||'',stOnRecTitle:e=>this.setState({stRecTitle:e.target.value}),
        stModes:[['record','Record'],['replay','Replay buffer']].map(([v,l])=>({label:l,...chip((s.stRecMode||'record')===v),onClick:()=>this.setState({stRecMode:v})})),
        stFpsOpts:[{v:'30',label:'30 fps'},{v:'60',label:'60 fps'}],stRecFps:String(s.stRecFps||30),stOnRecFps:e=>this.setState({stRecFps:e.target.value}),
        stRecStart:this.stRecStart,stCantRec:!!s.stRecBusy,stRecLabel:(s.stRecMode||'record')==='replay'?'Start replay buffer':'Start recording',
        stRecs:recs,stNoRecs:!recs.length,stRecHint:s.pid?'Stop adds the file to this project\'s Media.':'Open a project so recordings land in its Media.'}}
    const st=s.stLive||{},live=['starting','live','reconnecting'].includes(st.state),targets=(s.stTargets||[]).map(t=>{const id=t.service||t.id;
      return{label:t.label||id,on:!!t.enabled,onLabel:t.enabled?'On':'Off',...chip(!!t.enabled),toggle:()=>this.stTargetSet(t,{enabled:!t.enabled}),keyNote:t.has_key||t.key_saved?'Key saved':'No key yet: add it in Settings → Island Media Kit',
        keyColor:t.has_key||t.key_saved?'var(--green)':'var(--amber)',server:t.server||'',onServer:e=>{const v=e.target.value;this.setState(x=>({stTargets:(x.stTargets||[]).map(y=>(y.service||y.id)===id?{...y,server:v}:y)}))},onServerDone:e=>this.stTargetSet(t,{server:e.target.value})}});
    const health=st.state==='offline'||!st.state?'Offline':(st.health||st.state)+' · '+Math.round(st.fps||0)+' fps · '+Math.round(st.bitrate_kbps||0)+' kbps';
    return{...base,stTargets:targets,stNoTargets:!targets.length,stPresets:PRESETS.map(p=>({label:p,...chip((s.stPreset||'1080p30')===p),onClick:()=>this.setState({stPreset:p})})),
      stSources:[['screen','Screen'],['window','Window'],['file','File'],['test','Test pattern']].map(([v,l])=>({label:l,...chip((s.stSourceKind||'screen')===v),onClick:()=>this.setState({stSourceKind:v})})),
      stIsFile:s.stSourceKind==='file',stSourcePath:s.stSourcePath||'',stOnSourcePath:e=>this.setState({stSourcePath:e.target.value}),
      stIsWindow:s.stSourceKind==='window',stSourceWindow:s.stSourceWindow||'',stOnSourceWindow:e=>this.setState({stSourceWindow:e.target.value}),
      stOverlayPath:s.stOverlayPath||'',stOnOverlayPath:e=>this.setState({stOverlayPath:e.target.value}),
      stLive:live,stOffline:!live,stGoLive:this.stGoLive,stStopLive:this.stStopLive,stCantLive:!!s.stLiveBusy,stHealth:health,stHealthColor:st.health==='good'?'var(--green)':live?'var(--amber)':'var(--muted)',
      stStats:live?[['Dropped',st.dropped_frames||0],['Reconnects',st.reconnects||0],['Uptime',Math.round(st.uptime_s||0)+' s']].map(([k,v])=>({k,v:String(v)})):[],
      stTargetStates:(st.targets||[]).map(t=>({name:t.name,state:t.state,color:t.state==='live'?'var(--green)':t.state==='dropped'?'var(--red)':'var(--muted)'}))}}
};
})();
