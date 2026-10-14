/* Targeted golden evidence uses the panel's real draw implementation. */
(()=>{
'use strict';
let app=null,timer=null,busy=false,lastId=null;
const pause=ms=>new Promise(r=>setTimeout(r,ms));
async function artifactPlayback(job=null,downloadBlob=null){
const assetId=job?job.outputs?.[0]?.asset_ref:'20aeefc350a84130b553a9214d8087f4',jobId=job?job.id:'508031469f9d4e89b22afdbbb91e6f79';
if(!assetId||job&&job.status!=='succeeded')throw Error('Playback requires the completed export artifact.');
const reply=await IMK.rpc('imk_asset_get',{asset_id:assetId}),asset=reply.item;
if(reply.ok!==true||asset?.status!=='ready'||asset.provenance?.job_id!==jobId||asset.size>16777216)throw Error('Playback test artifact differs.');
const blob=downloadBlob||await IMK.assets.download(assetId,false),url=URL.createObjectURL(blob),video=document.createElement('video');video.muted=true;video.preload='auto';video.src=url;document.body.appendChild(video);
try{const ready=mediaReady(video,'loadeddata');video.load();await ready;const start=video.currentTime;let maximum=start,timeupdates=0;const track=()=>{maximum=Math.max(maximum,video.currentTime);timeupdates++};video.addEventListener('timeupdate',track);
const ended=new Promise((resolve,reject)=>{const timer=setTimeout(()=>finish(Error('Artifact playback did not end.')),15000);function finish(error){clearTimeout(timer);video.removeEventListener('ended',done);video.removeEventListener('error',bad);error?reject(error):resolve()}const done=()=>finish(),bad=()=>finish(Error('Artifact playback error.'));video.addEventListener('ended',done,{once:true});video.addEventListener('error',bad,{once:true})});
await video.play();await ended;track();if(!video.ended||maximum-start<1||!timeupdates)throw Error('Artifact playback time did not advance.');
return {ok:true,asset_id:assetId,job_id:asset.provenance.job_id,play_resolved:true,time_advanced:maximum-start,timeupdates,ended:video.ended,duration:video.duration,...mediaObservation(video)};
}finally{video.pause();video.removeAttribute('src');video.load();video.remove();URL.revokeObjectURL(url);}
}
async function downloadArtifact(job){
const asset=(await IMK.rpc('imk_asset_get',{asset_id:job.outputs[0].asset_ref})).item;
const create=document.createElement.bind(document),objectURL=URL.createObjectURL.bind(URL);let observed=null,blob=null;
document.createElement=function(name,...args){const element=create(name,...args);if(name==='a')element.click=function(){observed={filename:element.download,href:element.href}};return element};
URL.createObjectURL=function(value){blob=value;return objectURL(value)};
try{if(await app.downloadMaster()!==true||!observed||!(blob instanceof Blob)||blob.size!==asset.size)throw Error('Actual Download handler artifact differs.');
const hash=await IMKHash.blob(blob);if(hash!==asset.sha256||hash!==job.outputs[0].sha256)throw Error('Download artifact hash differs.');
return {filename:observed.filename,asset_id:asset.id,job_id:job.id,size:blob.size,sha256:hash,actual_handler:true,native_save_intercepted:true,playback:await artifactPlayback(job,blob)};
}finally{document.createElement=create;URL.createObjectURL=objectURL;}
}
async function pickerAcceptance(input,project){
if(!app||IMK.hidden||project.id!=='395882637d364e20')throw Error('Picker acceptance requires visible owned TEST fixture.');
await app.openProject(project);for(let n=0;n<200&&app.loading;n++)await pause(50);
await IMK.projects.idle();clearTimeout(app.st);
const snapshot=()=>JSON.stringify({media:app.state.media.map(m=>({...m,url:null,blob:null})),clips:app.state.clips,seqs:app.state.seqs,saveState:app.state.saveState});
const beforeState=snapshot(),before=(await IMK.rpc('imk_project_get',{project_id:project.id})).item;
const started=performance.now(),row=await IMK.media.pick(app),elapsed=performance.now()-started;
if(input.times[0]===0){const after=(await IMK.rpc('imk_project_get',{project_id:project.id})).item;if(row!==null||snapshot()!==beforeState||JSON.stringify(before)!==JSON.stringify(after))throw Error('Picker cancellation changed project or mounted state.');return {ok:true,project_id:project.id,panel_instance:IMK.origin,picker:{cancelled:true,state_unchanged:true,persisted_unchanged:true,revision:after.revision,elapsed_ms:elapsed}};}
if(!row||row.source_kind!=='linked'||row.blob||!row.url?.startsWith('http'))throw Error('Picker did not link seekable original.');
const transport=await IMK.rpc('imk_media_ingest_get',{job_id:row.ingest_job_id}),original=transport.original_transport;
if(original?.ok!==true||original.playable!==true||!original.url)throw Error('Original streaming transport unavailable.');
const video=document.createElement('video');video.crossOrigin='anonymous';video.preload='metadata';video.muted=true;video.src=original.url;document.body.appendChild(video);
try{const ready=mediaReady(video,'loadeddata');video.load();await ready;const target=Math.max(0,video.duration-.1),seekStart=performance.now(),seek=mediaReady(video,'seeked');video.currentTime=target;await seek;if(Math.abs(video.currentTime-target)>.05)throw Error('Original near-end seek differs.');
return {ok:true,project_id:project.id,panel_instance:IMK.origin,picker:{cancelled:false,linked:true,asset_ref:row.asset_ref,media_id:row.id,ingest_job_id:row.ingest_job_id,source_kind:row.source_kind,source_stat:row.source_stat,blob_absent:!row.blob,original_transport:original.source,original_asset_ref:original.asset_ref,elapsed_ms:elapsed,seek_ms:performance.now()-seekStart,target_seconds:target,current_seconds:video.currentTime,duration_seconds:video.duration,...mediaObservation(video)}};
}finally{video.pause();video.removeAttribute('src');video.load();video.remove();}
}
async function context(input){
if(!app)throw Error('Context capture requires the mounted panel.');
const project=await IMK.projects.get(input.project_id||app.state.pid),sequence=project.video.seqs.find(s=>s.id===(input.sequence_id||project.video.seqCur));if(!sequence)throw Error('Golden sequence unavailable.');
if(project.name==='TEST - Large media responsiveness')return window.IMKLargeMediaAcceptance(app,input,project,{pause,exportFlow,artifactPlayback});
let lifecycle=null;
if(project.id==='395882637d364e20'&&input.times?.length===1&&[0,1].includes(input.times[0]))return pickerAcceptance(input,project);
if(project.id==='395882637d364e20'){
const checkpoint=(await IMK.host('data.get',{key:'qa.golden.export-lifecycle'}))?.value;
if(checkpoint&&checkpoint.project_id===project.id&&checkpoint.sequence_id===sequence.id){
if(!checkpoint.job_id||!checkpoint.request_id)throw Error('Export lifecycle checkpoint identity unavailable.');
await app.openProject(project);for(let n=0;n<1200&&(app.loading||app.state.renderJob?.id!==checkpoint.job_id||['queued','running'].includes(app.state.renderJob?.status)||app.state.rProg!==app.state.renderJob?.progress);n++)await pause(50);
const job=app.state.renderJob;if(job?.id!==checkpoint.job_id||job.project_id!==project.id||job.sequence_id!==sequence.id||job.status!=='succeeded'||app.state.rProg!==job.progress)throw Error('Navigation did not retain the exact successful export job and progress.');
const download=[...document.getElementById('imk-root').querySelectorAll('button,a')].find(el=>/download/i.test(el.textContent||el.title||'')&&!el.disabled&&el.getBoundingClientRect().width>0);if(!download)throw Error('Completed export Download target unavailable.');
lifecycle={download_target:{visible:true,label:(download.textContent||download.title).trim(),asset_id:job.outputs[0].asset_ref},request_id:checkpoint.request_id,job_id:job.id,before_panel_instance:checkpoint.panel_instance,after_panel_instance:IMK.origin,navigation_type:performance.getEntriesByType('navigation')[0]?.type||'unknown',progress_before:checkpoint.progress,progress_after:app.state.rProg,retained_job:true,download_artifact:await downloadArtifact(job),download_observed:true};
}}
return {ok:true,project_id:project.id,sequence_id:sequence.id,revision:project.revision,panel_instance:IMK.origin,render_context:await IMKRenderContext.capture(sequence),...(lifecycle?{export_lifecycle:lifecycle}:{}),...(project.id==='2abb4aa49ae3457e'?{artifact_playback:await artifactPlayback()}:{})};
}
async function exportFlow(input){if(!app||IMK.hidden)throw Error('Export flow requires the visible mounted panel to start.');const c=app,project=await IMK.projects.get(input.project_id||c.state.pid);await c.openProject(project);for(let n=0;n<100&&c.loading;n++)await pause(50);if(c.loading||c.state.pid!==project.id)throw Error('Export project did not mount.');if(input.sequence_id&&c.state.seqCur!==input.sequence_id){if(!c.state.seqs.some(s=>s.id===input.sequence_id))throw Error('Requested export sequence unavailable.');c.switchSeq(input.sequence_id);for(let n=0;n<100&&c.state.seqCur!==input.sequence_id;n++)await pause(50);if(c.state.seqCur!==input.sequence_id)throw Error('Requested export sequence did not mount.');}const identity=rows=>(rows||[]).filter(m=>m.source_kind==='linked').map(m=>({id:m.id,asset_ref:m.asset_ref,sha256:m.sha256,source_stat:m.source_stat}));const before=identity(project.video.media);if(await c.save()!==true)throw Error('Export acceptance save failed.');const saved=await IMK.projects.get(project.id);if(JSON.stringify(before)!==JSON.stringify(identity(saved.video.media)))throw Error('Source identity changed across actual panel save.');if(c.state.rendering)throw Error('An export is already active.');await new Promise(resolve=>c.setState({tab:'video',exportOpen:true,exportKind:'webm'},resolve));await pause(100);const definitions=IMKTemplate.diagnostics().definitions.filter(row=>row.binding.trim()==='{{ renderVid }}').map(row=>row.templateId);const button=[...document.getElementById('imk-root').querySelectorAll('button[data-dc-tpl]')].find(el=>definitions.includes(el.getAttribute('data-dc-tpl'))&&!el.disabled&&el.getBoundingClientRect().width>0);if(!button)throw Error('Live WebM export button unavailable.');const templateId=button.getAttribute('data-dc-tpl'),previousOperation=IMKTemplate.operations().at(-1)?.sequence||0,previousJobId=c.state.renderJob?.id;button.click();for(let n=0;n<1200&&(!c.state.renderJob?.id||c.state.renderJob.id===previousJobId||c.state.renderJob.project_id!==project.id||c.state.renderJob.status==='queued')&&!c.state.renderError;n++)await pause(50);const invocation=IMKTemplate.operations().find(row=>row.sequence>previousOperation&&row.binding===templateId+':onClick');if(!invocation||invocation.status!=='completed')throw Error('Export button handler did not complete.');const job=c.state.renderJob;if(!job?.id||job.id===previousJobId||job.project_id!==project.id||job.sequence_id!==c.state.seqCur||c.state.renderError)throw Error(c.state.renderError||'Fresh export submission for requested project failed.');return {ok:true,project_id:project.id,sequence_id:job.sequence_id,panel_instance:IMK.origin,job_id:job.id,item:job,started_once:true,save_identity:{before,after:identity(saved.video.media),revision:saved.revision,exact_match:true}};}
async function exportRpc(input){
if(!app)throw Error('Export RPC requires mounted panel.');
if(input.project_id!=='395882637d364e20'||input.sequence_id!=='4203752919ef4e87')throw Error('Export RPC requires assigned TEST fixture.');
const project=await IMK.projects.get(input.project_id),sequence=project.video.seqs.find(s=>s.id===input.sequence_id);if(!sequence)throw Error('Test sequence unavailable.');
const context=await IMKRenderContext.capture(sequence),base={project_id:project.id,sequence_id:sequence.id,kind:'webm',expected_revision:project.revision,render_context:context};
const ids=out=>(out.items||[]).map(j=>j.id).sort(),before=ids(await IMK.rpc('imk_render_list',{project_id:project.id})),invalid=[];
const cases=[['revision-bool','imk_render_create',{...base,expected_revision:true}],['revision-leading-zero','imk_render_create',{...base,expected_revision:'01'}],['kind','imk_render_create',{...base,kind:'mp4'}],['project-array','imk_render_create',{...base,project_id:[]}],['context-invalid-fields','imk_render_create',{...base,render_context:{bad:NaN}}],['get-object','imk_render_get',{job_id:{}}],['cancel-bool','imk_render_cancel',{job_id:true}],['start-array','imk_render_background_start',{job_id:[]}]];
for(const [name,method,params] of cases){const out=await IMK.rpc(method,params).catch(e=>{const summary=IMK.errorSummary(e);if(!['invalid_arguments','render_context_invalid'].includes(summary.code))throw e;return {ok:false,code:summary.code}});invalid.push({name,ok:out.ok,code:out.code||out.error_code||null});if(out.ok!==false)throw Error('Invalid export RPC accepted: '+name);}
const after=ids(await IMK.rpc('imk_render_list',{project_id:project.id}));if(JSON.stringify(before)!==JSON.stringify(after))throw Error('Invalid RPC created job.');
let jobId=null,finished=false;
try{const created=await IMK.rpc('imk_render_create',base),job=created.item;if(created.ok!==true||!job?.id)throw Error('RPC create failed.');jobId=job.id;
const same=item=>item?.id===jobId&&item.request?.sha256===job.request?.sha256&&item.source_revision===job.source_revision;
const read=await IMK.rpc('imk_render_get',{job_id:jobId});if(read.ok!==true||!same(read.item))throw Error('RPC get identity differs.');
const cancelled=await IMK.rpc('imk_render_cancel',{job_id:jobId}),final=await IMK.rpc('imk_render_get',{job_id:jobId});if(cancelled.ok!==true||final.ok!==true||!same(final.item)||final.item.status!=='cancelled')throw Error('RPC cancellation differs.');
const repeated=await IMK.rpc('imk_render_cancel',{job_id:jobId});if(repeated.ok!==true||repeated.unchanged!==true)throw Error('Repeated cancel changed job.');
finished=true;return {ok:true,project_id:project.id,sequence_id:sequence.id,panel_instance:IMK.origin,invalid,no_job_created:true,job_id:jobId,request_sha256:job.request?.sha256,revision:project.revision,item:final.item,repeated_cancel_unchanged:true};
}finally{if(jobId&&!finished)await IMK.rpc('imk_render_cancel',{job_id:jobId}).catch(()=>{});}
}
function mediaObservation(e){return {media_error_code:e.error?.code||null,media_error_message:String(e.error?.message||'').replace(/https?:\/\/[^\s]+/gi,'[location]').slice(0,240),source_scheme:(e.currentSrc||e.src||'').split(':')[0],ready_state:e.readyState,network_state:e.networkState,mp4_h264_aac:e.canPlayType('video/mp4; codecs="avc1.42E01E, mp4a.40.2"'),webm_vp9_opus:e.canPlayType('video/webm; codecs="vp9, opus"'),webm_vp8_vorbis:e.canPlayType('video/webm; codecs="vp8, vorbis"')}}
async function mediaReady(e,event){if(e.readyState>=2&&event==='loadeddata')return;await new Promise((resolve,reject)=>{const timer=setTimeout(()=>finish(Error('Golden media decode timed out.')),30000);const ok=()=>finish(),bad=()=>finish(Error('Golden media decode failed.'));function finish(error){if(error)error.media_observation=mediaObservation(e);clearTimeout(timer);e.removeEventListener(event,ok);e.removeEventListener('error',bad);error?reject(error):resolve()}e.addEventListener(event,ok,{once:true});e.addEventListener('error',bad,{once:true})})}
async function capture(input){
if(!app)throw Error('Golden capture requires the mounted panel.');
await IMK.fonts();
const project=await IMK.projects.get(input.project_id||app.state.pid),video=project.video,sequence=video.seqs.find(s=>s.id===(input.sequence_id||video.seqCur));
if(!sequence)throw Error('Golden sequence unavailable.');
const dims={'16:9':[1280,720],'9:16':[720,1280],'1:1':[960,960],'4:5':[864,1080]}[sequence.aspect||'16:9'],W=input.width||dims[0],H=input.height||dims[1];
if(!Number.isInteger(W)||!Number.isInteger(H)||W<1||H<1||W>4096||H>4096)throw Error('Golden dimensions invalid.');
const times=input.times;if(!Array.isArray(times)||times.length<1||times.length>32||new Set(times).size!==times.length||times.some(t=>!Number.isFinite(t)||t<0||t>86400))throw Error('Golden capture needs 1–32 unique finite timestamps in 0–86400 seconds.');
const context=await IMKRenderContext.capture(sequence),canvas=document.createElement('canvas');canvas.width=W;canvas.height=H;
const worker=new IMKComponent({});worker.setState=(update,done)=>{worker.state={...worker.state,...(typeof update==='function'?update(worker.state):update)};done?.()};
worker.state={...worker.state,...sequence,media:video.media};worker.canvasRef.current=canvas;
const frames=[],transport=[],locations=[];
try{
for(const c of sequence.clips){const m=worker.md(c.mediaId);if(!m||m.demo)continue;
if(m.kind==='video'){if(!m.url)throw Error('Panel preview source unavailable.');const e=document.createElement('video');e.crossOrigin='anonymous';e.preload='auto';e.muted=true;e.src=m.url;worker.pool[c.id]=e;let route='stream',streamFailure=null;try{const ready=mediaReady(e,'loadeddata');e.load();await ready}catch(error){streamFailure=error.media_observation;if(m.source_kind!=='linked'||!m.proxy_asset_ref)throw error;const asset=(await IMK.rpc('imk_asset_get',{asset_id:m.proxy_asset_ref})).item;if(asset.status!=='ready'||asset.size>16777216||!asset.mime.startsWith('video/'))throw error;const blob=await IMK.assets.download(asset.id,false),location=URL.createObjectURL(blob);locations.push(location);e.src=location;const ready=mediaReady(e,'loadeddata');e.load();try{await ready}catch(error){error.media_observation={...error.media_observation,route:'verified-proxy-blob',media_id:m.id,asset_ref:asset.id,stream_failure:streamFailure};throw error}route='verified-proxy-blob'}transport.push({media_id:m.id,kind:'panel-preview',source_kind:m.source_kind||'asset',route,stream_failure:streamFailure,asset_ref:m.proxy_asset_ref||m.asset_ref,width:e.videoWidth,height:e.videoHeight})}
else if(m.kind==='image'){if(!m.url)throw Error('Panel image unavailable.');const e=new Image();e.crossOrigin='anonymous';worker.imgs[m.id]=e;e.src=m.url;await e.decode()}}
for(const t of times){
for(const c of sequence.clips){const e=worker.pool[c.id];if(!e)continue;const local=Math.max(0,Math.min((c.out-c.in)/c.speed-.001,t-c.start)),source=c.in+local*c.speed,target=Math.max(0,Math.min(e.duration-.001,source));if(Math.abs(e.currentTime-target)>1e-7){const done=mediaReady(e,'seeked');e.currentTime=target;await done}}
worker.draw(t);
const pixels=canvas.getContext('2d').getImageData(0,0,W,H).data,hash=new IMKHash.SHA256().update(pixels).finish();
const blob=await new Promise((resolve,reject)=>canvas.toBlob(b=>b?resolve(b):reject(Error('Golden PNG encoding failed.')),'image/png'));
const asset_ref=await IMK.assets.upload(project.id,blob,'panel-golden-'+String(t)+'.png');
let encoded=null;if(blob.size<=200000){const bytes=new Uint8Array(await blob.arrayBuffer());let binary='';for(let i=0;i<bytes.length;i+=8192)binary+=String.fromCharCode(...bytes.subarray(i,i+8192));encoded={b64:btoa(binary),size:blob.size,sha256:await IMKHash.blob(blob)}}
frames.push({time:t,width:W,height:H,asset_ref,rgba_sha256:hash,pixel_count:W*H,renderer:'IMKComponent.draw',...(encoded||{})});
}
return {ok:true,project_id:project.id,sequence_id:sequence.id,revision:project.revision,panel_instance:IMK.origin,panel_hidden:IMK.hidden===true,observed_at:Date.now(),render_context:context,frames,transport};
}finally{for(const e of Object.values(worker.pool)){e.pause();e.removeAttribute('src');e.load()}locations.forEach(location=>URL.revokeObjectURL(location));canvas.width=canvas.height=0}
}
async function poll(){
if(!app||busy)return;busy=true;
let input=null,claimed=false;
try{
 const reply=await IMK.host('data.get',{key:'qa.golden.request'});input=reply?.value;
 if(!input?.id||input.id===lastId)return;
 let claim;
 try{claim=await IMK.rpc('imk_golden_claim',{request_id:input.id,panel_instance:IMK.origin})}catch(e){
  // Admission refusals describe this request's lifecycle, not a failed media upload.
  // Only accept the backend's explicit unclaimed response; transport/scope faults still surface.
  const refusal=e.result;
  if(refusal?.ok===false&&refusal.claimed===false&&['terminal','expired','cancelled','not_current'].includes(refusal.code)){lastId=input.id;return}
  throw e;
 }
 if(claim.claimed!==true){if(claim.code==='already_claimed')lastId=input.id;return}
 claimed=true;lastId=input.id;input=claim.item;
 let result;try{const action=input.action||'frames';if(!['frames','context','export-flow','export-rpc','audio-reference'].includes(action))throw Error('Unsupported targeted golden action.');result=await ({frames:capture,context,'export-flow':exportFlow,'export-rpc':exportRpc,'audio-reference':input=>IMKAudioReference.capture(app,input)}[action])(input)}catch(e){result={ok:false,error:IMK.errorSummary(e),media_observation:e.media_observation||null,observed_at:Date.now(),panel_instance:IMK.origin}}
 const key='qa.golden.result.'+input.id,value={...result,request_id:input.id};
 await IMK.host('data.put',{key,value});
 const stored=await IMK.host('data.get',{key});if(stored?.value?.request_id!==input.id||stored.value.ok!==result.ok)throw Error('Golden result readback differs.');
 const finish=await IMK.rpc('imk_golden_finish',{request_id:input.id,panel_instance:IMK.origin,status:result.ok===true?'completed':'failed',code:result.ok===true?'':'panel_capture_failed'});
 if(finish.ok!==true||finish.item?.terminal!==true)throw Error('Golden terminal finish was not acknowledged.');
 const terminal=await IMK.host('data.get',{key:'qa.golden.lifecycle.'+input.id});
 if(terminal?.value?.terminal!==true)throw Error('Golden lifecycle readback differs.');
 if(input.action==='export-flow'&&result.ok===true&&result.project_id==='395882637d364e20'){
 const checkpoint={request_id:input.id,project_id:result.project_id,sequence_id:result.sequence_id,job_id:result.job_id,panel_instance:IMK.origin,progress:result.item.progress,time:Date.now()};
 await IMK.host('data.put',{key:'qa.golden.export-lifecycle',value:checkpoint});
 const saved=(await IMK.host('data.get',{key:'qa.golden.export-lifecycle'}))?.value;if(saved?.job_id!==result.job_id)throw Error('Export lifecycle checkpoint differs.');
 // Keep the mounted panel alive for host-driven away/back acceptance.
 }
}catch(e){if(claimed)await IMK.rpc('imk_golden_finish',{request_id:input.id,panel_instance:IMK.origin,status:'failed',code:'panel_capture_transport_failed'}).catch(()=>{});app?.toast(IMK.errorSummary(e).message)}finally{busy=false}}
function start(){clearInterval(timer);timer=setInterval(poll,3000);poll()}
// Explicit capture requests remain serviced while hidden; UI animation/polling pause elsewhere.
window.addEventListener('message',e=>{if(e.source&&e.source!==parent||e.data?.channel!=='uefn-plugin-ui')return;if(e.data.event?.type==='panel.visibility'&&app)poll()});
window.IMKGolden={capture,context,exportFlow,attach(c){app=c;start()},detach(c){if(app===c){clearInterval(timer);timer=null;app=null}}};
})();
