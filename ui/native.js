/* Deterministic lossless source-canvas master. No encoder or readiness simulation. */
(function(){
'use strict';
const CHUNK=524288, SR=48000;  // the launcher refuses panel messages over 1 MiB
let audioObservation=null,frameObservation=null,transportObservation=null;
function measuredProgress(){if(transportObservation)transportObservation.last_progress_at=Date.now()}

const length=c=>IMKExt.length(c);
// A reversed clip starts at its out point: the picture that ends there, never past the end of the file.
const sourceAt=(c,p)=>{const s=IMKExt.at(c,p);return c.rev?Math.min(s,c.out-.001):s};
function waitMedia(e,event){return new Promise((resolve,reject)=>{const timer=setTimeout(()=>end(Error('Source decode timed out.')),30000);function end(error){clearTimeout(timer);e.removeEventListener(event,ok);e.removeEventListener('error',bad);error?reject(error):resolve()}function ok(){end()}function bad(){end(Error('Source media cannot decode.'))}e.addEventListener(event,ok,{once:true});e.addEventListener('error',bad,{once:true})})}
async function seek(e,t){const observation={target:t,initial_duration:String(e.duration),duration:null,current_time:e.currentTime,ready_state:e.readyState,network_state:e.networkState,duration_probe:false};frameObservation=observation;function failure(message){observation.duration=String(e.duration);observation.current_time=e.currentTime;observation.ready_state=e.readyState;observation.network_state=e.networkState;const error=Error(message+' target='+t+' duration='+String(e.duration)+' current='+e.currentTime+' ready='+e.readyState+' network='+e.networkState);error.operation='native-source-seek';return error}try{if(e.readyState<2)await waitMedia(e,'loadeddata');if(!Number.isFinite(e.duration)){observation.duration_probe=true;const done=waitMedia(e,'seeked');e.currentTime=Number.MAX_SAFE_INTEGER;await done}observation.duration=String(e.duration);if(!Number.isFinite(e.duration)||e.duration<=0)throw failure('Source duration remains unavailable after end discovery.');if(!Number.isFinite(t)||t<0||t>=e.duration)throw failure('Requested source frame is outside decoded media.');if(Math.abs(e.currentTime-t)>1e-7){const done=waitMedia(e,'seeked');e.currentTime=t;await done}if(e.readyState<2)throw failure('Requested source frame is unavailable.');observation.current_time=e.currentTime;observation.ready_state=e.readyState;observation.network_state=e.networkState;observation.status='decoded'}catch(error){observation.status='failed';if(error.operation==='native-source-seek')throw error;throw failure(error.message||'Source frame decode failed.')}}
function rational(value){const text=String(value);if(text.includes('/')){const [a,b]=text.split('/');return [BigInt(a),BigInt(b)]}const [mantissa,exponent='0']=text.toLowerCase().split('e'),parts=mantissa.split('.'),digits=(parts[0]+(parts[1]||'')),power=Number(exponent)-(parts[1]||'').length;return power>=0?[BigInt(digits)*10n**BigInt(power),1n]:[BigInt(digits),10n**BigInt(-power)]}
function parameters(request){const [n,d]=rational(request.output.fps),[a,b]=rational(request.range.duration);if(n<=0n||d<=0n||n>240n*d||a<=0n||b<=0n)throw Error('Invalid frozen native FPS/range.');const count=Number((a*n+b*d-1n)/(b*d)),sampleNumerator=BigInt(count*SR)*d,samples=Number((2n*sampleNumerator+n)/(2n*n)),w=request.output.width,h=request.output.height;const bytes=324+count*(w*h*4+16)+samples*4;if(!Number.isInteger(w)||!Number.isInteger(h)||w<1||h<1||w>4096||h>4096||count<1||count>200000||w*h*4>16777216||bytes>4294967303)throw Error('Lossless AVI transport exceeds supported bounds.');return {request_sha256:request.sha256,width:w,height:h,fps:String(request.output.fps),frame_count:count,sample_rate:SR,sample_count:samples}}
async function prepare(request,check,job=null,executor=''){
const original=new Map();
async function decode(m,kind,start=0,duration=0){if(!job)throw Error('Original export attempt is unavailable.');await check();const queued=await IMK.rpc('imk_render_source_decode',{job_id:job.id,executor,attempt_token:job.attempt_token,media_id:m.id,kind,start,duration});const deadline=Date.now()+120000;for(;;){await check();const r=(await IMK.rpc('imk_render_source_get',{source_job_id:queued.item.id})).item;if(r.request_sha256!==request.sha256||r.media_id!==m.id||r.kind!==kind)throw Error('Original decode response does not match the frozen request.');if(r.status==='completed'){measuredProgress();return r}if(r.status==='failed')throw Error(r.error||'Original source decode failed.');if(Date.now()>deadline)throw Error('Original source decode did not complete within its bounded deadline.');await new Promise(resolve=>setTimeout(resolve,250))}}

await IMK.fonts();const p=parameters(request),media=await Promise.all(request.media.map(m=>m.source_kind==='linked'?Promise.resolve({...m,url:null,blob:null}):IMK.assets.hydrate(m))),canvas=document.createElement('canvas');canvas.width=p.width;canvas.height=p.height;
const worker=new IMKComponent({});worker.setState=(update,done)=>{worker.state={...worker.state,...(typeof update==='function'?update(worker.state):update)};done?.()};worker.state={...worker.state,...request.sequence,media};worker.canvasRef.current=canvas;
const clips=worker.state.clips.map(c=>({...request.composition.source_clip_defaults,...c}));worker.state.clips=clips;
for(const m of media.filter(m=>m.source_kind==='linked'&&clips.some(c=>c.mediaId===m.id))){
await decode(m,'prepare');let resolved=null;
try{resolved=await IMK.rpc('imk_render_source_url',{job_id:job.id,executor,attempt_token:job.attempt_token,media_id:m.id})}catch(error){if(error.code!=='next_build_required')throw error}
if(resolved?.playable===true){if(resolved.request_sha256!==request.sha256||resolved.original_asset_ref!==m.asset_ref||resolved.original_sha256!==m.sha256)throw Error('Original stream identity does not match the frozen source.');m.url=resolved.url}
original.set(m.id,{media:m,stream:!!m.url});
}
for(const c of clips){await check();const m=worker.md(c.mediaId);if(!m||m.demo)continue;if(m.kind==='video'){if(original.has(m.id)&&!m.url){const e=document.createElement('canvas');e.width=m.w;e.height=m.h;e.videoWidth=m.w;e.videoHeight=m.h;e.readyState=2;e._originalFrame=true;worker.pool[c.id]=e;continue}const e=document.createElement('video');e.preload='auto';e.muted=true;if(original.has(m.id))e.crossOrigin='anonymous';e.src=m.url;worker.pool[c.id]=e;const done=waitMedia(e,'loadeddata');e.load();await done}else if(m.kind==='image'){if(original.has(m.id)&&!m.url){const result=await decode(m,'frame',0),blob=await IMK.assets.download(result.asset_ref,false),image=new Image(),location=URL.createObjectURL(blob);try{image.src=location;await image.decode();if(image.naturalWidth!==m.w||image.naturalHeight!==m.h)throw Error('Original image dimensions changed.');worker.imgs[m.id]=image}finally{URL.revokeObjectURL(location)}}else {if(original.has(m.id)){const image=new Image();image.crossOrigin='anonymous';image.src=m.url;worker.imgs[m.id]=image}await worker.imgOf(m).decode()}}}
async function* frames(){const fps=Number(String(p.fps).split('/')[0])/Number(String(p.fps).split('/')[1]||1);for(let i=0;i<p.frame_count;i++){await check();const t=request.range.start+i/fps,needed=new Map();for(const lane of worker.state.lanes.filter(l=>!l.hide)){const on=clips.filter(c=>c.track===lane.id).sort((a,b)=>a.start-b.start);for(const c of on){const local=t-c.start;if(local<0||local>=length(c))continue;needed.set(c.id,{c,local});if(c.trans&&c.trans!=='none'&&!['dipBlack','dipWhite'].includes(c.trans)&&local<c.transDur){const prev=on.find(q=>q!==c&&Math.abs(q.start+length(q)-c.start)<.05);if(prev)needed.set(prev.id,{c:prev,local:length(prev)-.001})}}}for(const {c,local} of needed.values()){const e=worker.pool[c.id];if(e?._originalFrame){const m=worker.md(c.mediaId),r=await decode(m,'frame',sourceAt(c,local)),blob=await IMK.assets.download(r.asset_ref,false),bitmap=await createImageBitmap(blob);try{if(bitmap.width!==m.w||bitmap.height!==m.h)throw Error('Original frame dimensions changed.');e.getContext('2d').drawImage(bitmap,0,0)}finally{bitmap.close()}}else if(e)await seek(e,sourceAt(c,local))}worker.draw(t);yield new Uint8Array(canvas.getContext('2d').getImageData(0,0,p.width,p.height).data);await new Promise(r=>setTimeout(r,0))}}
async function audio(){audioObservation={request_sha256:request.sha256,output_samples:p.sample_count,output_sample_rate:SR,sources:[]};const ctx=new OfflineAudioContext(2,p.sample_count,SR),decoded=new Map(),end=request.range.start+p.sample_count/SR;for(const c of clips){await check();const lane=worker.state.lanes.find(l=>l.id===c.track),m=worker.md(c.mediaId);if(!m||!['video','audio'].includes(m.kind)||c.muted||lane?.mute||c.volume===0)continue;const a=Math.max(request.range.start,c.start),b=Math.min(end,c.start+length(c));if(b<=a)continue;if(m.kind==='video'&&m.has_audio===false)continue;if(window.IMKRetime?.retimed(c))throw Error('Sound with a speed ramp, reverse or freeze needs the background export.');if(m.kind==='video'&&m.has_audio!==true)throw Error('Trusted video audio metadata is required for native export.');if(original.has(m.id)){
const sourceStart=c.in+(a-c.start)*c.speed,sourceEnd=Math.min(c.in+(b-c.start)*c.speed,m.duration);
for(let offset=sourceStart;offset<sourceEnd;){
await check();const duration=Math.min(5,sourceEnd-offset),r=await decode(m,'audio',offset,duration),bytes=new Uint8Array(await (await IMK.assets.download(r.asset_ref,false)).arrayBuffer());
if(r.sample_rate!==SR||!Number.isInteger(r.decoded_samples)||r.decoded_samples<1||bytes.length!==r.decoded_samples*4)throw Error('Original PCM sample extent is invalid.');
const buffer=ctx.createBuffer(2,r.decoded_samples,SR),view=new DataView(bytes.buffer,bytes.byteOffset,bytes.byteLength);
for(let ch=0;ch<2;ch++){const data=buffer.getChannelData(ch);for(let k=0;k<data.length;k++){const v=view.getInt16(k*4+ch*2,true);data[k]=v/(v<0?32768:32767)}}
const at=a-request.range.start+(offset-sourceStart)/c.speed,span=duration/c.speed,src=ctx.createBufferSource(),gain=ctx.createGain();src.buffer=buffer;src.playbackRate.value=c.speed;src.connect(gain).connect(ctx.destination);
const curve=new Float32Array(Math.max(2,Math.ceil(span*SR)));for(let k=0;k<curve.length;k++){const t=request.range.start+at+k/(curve.length-1)*span,fi=c.fadeIn?Math.min(1,Math.max(0,(t-c.start)/c.fadeIn)):1,fo=c.fadeOut?Math.min(1,Math.max(0,(c.start+length(c)-t)/c.fadeOut)):1;curve[k]=Math.max(0,Math.min(1,c.volume*fi*fo))}
gain.gain.setValueCurveAtTime(curve,at,span);src.start(at,0,Math.min(duration,r.decoded_samples/SR));
if(audioObservation.sources.length<64)audioObservation.sources.push({media_id:m.id,clip_id:c.id,decoded_samples:r.decoded_samples,decoded_sample_rate:SR,requested_offset:offset,requested_duration:duration,absent_source_tail:Math.max(0,duration-r.decoded_samples/SR)/c.speed});
offset+=duration;
}continue;
}
let buffer=decoded.get(m.id);if(!buffer){if(!(m.blob instanceof Blob))throw Error('Actual source audio bytes are unavailable.');try{buffer=await ctx.decodeAudioData(await m.blob.arrayBuffer())}catch(e){throw Error('Actual source audio could not decode; export stopped.')}decoded.set(m.id,buffer)}const offset=c.in+(a-c.start)*c.speed,duration=(b-a)*c.speed,decodedExtent=buffer.length/buffer.sampleRate;if(!Number.isFinite(offset)||offset<0||!Number.isFinite(duration)||duration<=0||!Number.isInteger(buffer.length)||buffer.length<=0||!Number.isFinite(buffer.sampleRate)||buffer.sampleRate<=0)throw Error('Decoded audio extent or requested trim is invalid.');if(audioObservation.sources.length<64)audioObservation.sources.push({media_id:m.id,clip_id:c.id,decoded_samples:buffer.length,decoded_sample_rate:buffer.sampleRate,decoded_duration:decodedExtent,requested_offset:offset,requested_duration:duration,requested_end:offset+duration,source_audio_end:Math.min(offset+duration,decodedExtent),absent_source_tail:Math.max(0,offset+duration-Math.max(offset,decodedExtent))/c.speed});if(offset>=decodedExtent)continue;const src=ctx.createBufferSource(),gain=ctx.createGain();src.buffer=buffer;src.playbackRate.value=c.speed;src.connect(gain).connect(ctx.destination);const at=a-request.range.start,span=b-a,curve=new Float32Array(Math.max(2,Math.ceil(span*SR)));for(let k=0;k<curve.length;k++){const t=a+k/(curve.length-1)*span,fi=c.fadeIn?Math.min(1,Math.max(0,(t-c.start)/c.fadeIn)):1,fo=c.fadeOut?Math.min(1,Math.max(0,(c.start+length(c)-t)/c.fadeOut)):1;curve[k]=Math.max(0,Math.min(1,c.volume*fi*fo))}gain.gain.setValueCurveAtTime(curve,at,span);src.start(a-request.range.start,offset,duration)}
const out=await ctx.startRendering();await check();return async function*(){const l=out.getChannelData(0),r=out.getChannelData(1);for(let i=0;i<p.sample_count;i+=CHUNK/4){await check();const count=Math.min(CHUNK/4,p.sample_count-i),bytes=new Uint8Array(count*4),view=new DataView(bytes.buffer);for(let j=0;j<count;j++){for(let ch=0;ch<2;ch++){const v=Math.max(-1,Math.min(1,(ch?r:l)[i+j]));view.setInt16(j*4+ch*2,Math.round(v*(v<0?32768:32767)),true)}}yield bytes}}}
return {parameters:p,frames,audio,async finalize(){for(const {media:m} of original.values())await decode(m,'finalize')},dispose(){Object.values(worker.pool).forEach(e=>{if(e._originalFrame){e.width=e.height=0}else{e.pause();e.removeAttribute('src');e.load()}});canvas.width=canvas.height=0}};
}
async function uploadStream(project,name,mime,size,factory,check){
const cancellationEpoch=IMK.assets.cancellationEpoch;
const observation={name,size,phase:'first-pass',started_at:Date.now(),first_pass_bytes:0,second_pass_bytes:0,acknowledged_bytes:0,pending_count:0,max_pending:2};
transportObservation.streams.push(observation);measuredProgress();
const sha=new IMKHash.SHA256();let total=0;
for await(const block of factory()){await check();sha.update(block);total+=block.length;observation.first_pass_bytes=total;measuredProgress()}
if(total!==size)throw Error('Lossless stream size mismatch.');
observation.first_pass_finished_at=Date.now();const firstHash=sha.finish(),second=new IMKHash.SHA256();let secondSize=0;
await check();const manifest=(await IMK.rpc('imk_asset_begin',{project_id:project,name,mime,size,sha256:firstHash,chunk_bytes:CHUNK})).item;
observation.asset_id=manifest.id;observation.phase='upload';observation.upload_started_at=Date.now();measuredProgress();
let pending=new Uint8Array(CHUNK),used=0,index=0,stopped=false,firstError=null;const outstanding=new Set();
async function drain(){await Promise.all([...outstanding])}
async function send(bytes){
while(outstanding.size>=2){await Promise.race([...outstanding]);if(firstError)throw firstError;await check()}
await check();if(stopped||firstError)throw firstError||Error('Native upload stopped.');
let binary='';for(let j=0;j<bytes.length;j+=32768)binary+=String.fromCharCode(...bytes.subarray(j,j+32768));
const params={asset_id:manifest.id,index:index++,b64:btoa(binary),sha256:new IMKHash.SHA256().update(bytes).finish()},byteCount=bytes.length;
await check();if(stopped||firstError)throw firstError||Error('Native upload stopped.');
let task;task=IMK.rpc('imk_asset_putchunk',params).then(()=>{observation.acknowledged_bytes+=byteCount;measuredProgress()},e=>{firstError=firstError||e;stopped=true}).finally(()=>{outstanding.delete(task);observation.pending_count=outstanding.size});
outstanding.add(task);observation.pending_count=outstanding.size;
}
try{
for await(const block of factory()){
await check();if(firstError)throw firstError;second.update(block);secondSize+=block.length;observation.second_pass_bytes=secondSize;measuredProgress();
if(secondSize>size)throw Error('Lossless second pass exceeded its frozen byte count.');
let offset=0;while(offset<block.length){await check();if(firstError)throw firstError;const take=Math.min(CHUNK-used,block.length-offset);pending.set(block.subarray(offset,offset+take),used);offset+=take;used+=take;if(used===CHUNK){await send(pending);pending=new Uint8Array(CHUNK);used=0}}
}
if(secondSize!==size||second.finish()!==firstHash)throw Error('Source composition changed between deterministic passes; export stopped.');
observation.second_pass_finished_at=Date.now();if(used)await send(pending.subarray(0,used));
await drain();if(firstError)throw firstError;await check();observation.upload_finished_at=Date.now();observation.phase='finalize';observation.finalize_started_at=Date.now();measuredProgress();
await IMK.rpc('imk_asset_commit',{asset_id:manifest.id});await check();observation.finalize_finished_at=Date.now();observation.phase='ready';measuredProgress();return manifest.id;
}catch(e){stopped=true;observation.phase='draining';observation.error=IMK.errorSummary(e);await drain();observation.phase='failed';observation.finished_at=Date.now();if(IMK.assets.cancellationEpoch!==cancellationEpoch){try{await IMK.rpc('imk_asset_remove',{asset_id:manifest.id});observation.cancel_cleanup='removed'}catch(cleanupError){observation.cancel_cleanup=IMK.errorSummary(cleanupError)}}throw e}
}
async function execute(job,executor,check){
transportObservation={job_id:job.id,request_sha256:job.request.sha256,started_at:Date.now(),last_progress_at:Date.now(),phase:'prepare',streams:[]};
const master=await prepare(job.request,check,job,executor);transportObservation.prepare_finished_at=Date.now();measuredProgress();
try{
const p=master.parameters,pcm=await master.audio();
p.pcm_asset_ref=await uploadStream(job.project_id,'master.pcm','application/x-imk-pcm-s16le',p.sample_count*4,pcm,check);
p.rgba_asset_ref=await uploadStream(job.project_id,'master.rgba','application/x-imk-rgba',p.width*p.height*4*p.frame_count,master.frames,check);
await check();
await master.finalize();await check();
transportObservation.phase='native-executor';transportObservation.executor_started_at=Date.now();measuredProgress();const result=await IMK.rpc('imk_render_native_execute',{job_id:job.id,executor,attempt_token:job.attempt_token,inputs:p});transportObservation.executor_finished_at=Date.now();transportObservation.phase='completed';measuredProgress();return result;
}finally{transportObservation.finished_at=Date.now();master.dispose()}
}
window.IMKNative={parameters,prepare,uploadStream,execute,get transportObservation(){return transportObservation},get audioObservation(){return audioObservation},get frameObservation(){return frameObservation}};
})();
