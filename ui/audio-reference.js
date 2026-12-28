/* Bounded evidence from the mounted panel's actual HTMLMediaElement transport. */
(()=>{
'use strict';
const pause=ms=>new Promise(r=>setTimeout(r,ms));
const fail=message=>{throw Error('audio-reference: '+message)};
const hash=bytes=>new IMKHash.SHA256().update(bytes).finish();
async function state(c,update){await new Promise(resolve=>c.setState(update,resolve))}
async function ready(e){if(e.readyState>=2)return;await new Promise((resolve,reject)=>{const timeout=setTimeout(()=>finish(Error('Actual playback media decode timed out.')),15000);const good=()=>finish(),bad=()=>finish(Error('Actual playback media decode failed.'));function finish(error){clearTimeout(timeout);e.removeEventListener('loadeddata',good);e.removeEventListener('error',bad);error?reject(error):resolve()}e.addEventListener('loadeddata',good);e.addEventListener('error',bad);e.load()})}
function convert(raw,rate){const frames=raw.length/2,n=Math.floor(frames*48000/rate),bytes=new Uint8Array(n*4),view=new DataView(bytes.buffer);let clipped=0;for(let i=0;i<n;i++){const p=i*rate/48000,a=Math.floor(p),b=Math.min(frames-1,a+1),f=p-a;for(let ch=0;ch<2;ch++){const v=raw[a*2+ch]*(1-f)+raw[b*2+ch]*f;if(!Number.isFinite(v))fail('Nonfinite captured PCM.');if(Math.abs(v)>1)clipped++;const x=Math.max(-1,Math.min(1,v));view.setInt16((i*2+ch)*2,Math.round(x*(x<0?32768:32767)),true)}}return {bytes,frames:n,clipped}}
async function capturePlayback(c,input){
if(!c||IMK.hidden||c.loading||c.state.playing||c.state.recording)fail('Visible idle mounted playback is required.');
const [a,b]=input.times||[];if(input.times?.length!==2||!Number.isFinite(a)||!Number.isFinite(b)||a<0||b<=a||b-a>30||b>86400||input.width||input.height)fail('Invalid timeline window.');
const project=await IMK.projects.get(input.project_id),seq=project.video.seqs.find(s=>s.id===input.sequence_id);
if(seq&&(seq.inPt!=null&&a<seq.inPt||seq.outPt!=null&&b>seq.outPt))fail('Requested window exceeds the actual saved playback range.');
if(!seq)fail('Requested saved sequence is unavailable.');
if(['Unsaved','Saving…','Save failed'].includes(c.state.saveState)||c.state.rendering||window.IMKAcceptance?.running)fail('Saved idle panel is required before selecting the capture target.');
if(c.state.pid!==project.id||c.state.seqCur!==seq.id||c.state.tab!=='video'){
 await c.openProject(project);
 for(let n=0;n<300&&c.loading;n++)await pause(50);
 if(c.loading||c.state.pid!==project.id)fail('Requested saved project did not mount.');
 if(c.state.seqCur!==seq.id){c.switchSeq(seq.id);for(let n=0;n<300&&c.state.seqCur!==seq.id;n++)await pause(50);}
 await state(c,{tab:'video'});
 if(IMK.hidden||c.loading||c.state.pid!==project.id||c.state.seqCur!==seq.id||c.state.tab!=='video')fail('Requested saved playback did not mount.');
}
if(JSON.stringify(c.state.clips)!==JSON.stringify(seq.clips)||JSON.stringify(c.state.lanes)!==JSON.stringify(seq.lanes))fail('Mounted playback differs from the saved sequence.');
const candidates=seq.clips.filter(clip=>{const media=project.video.media.find(m=>m.id===clip.mediaId),lane=seq.lanes.find(l=>l.id===clip.track);return media&&['audio','video'].includes(media.kind)&&!clip.muted&&!lane?.mute&&clip.volume>0&&clip.start<b&&clip.start+IMKExt.length(clip)>a});
const pinned=input.audio_reference,mixed=pinned?.schema_version===2;
if(!pinned||![1,2].includes(pinned.schema_version)||pinned.project_id!==project.id||pinned.sequence_id!==seq.id||pinned.project_revision!==project.revision||pinned.range_start_seconds!==a||pinned.range_end_seconds!==b)fail('Pinned capture range or saved revision differs.');
const pins=mixed?pinned.clips:[pinned];
if(!Array.isArray(pins)||pins.length!==candidates.length||!pins.length)fail('Pinned audible clip count differs.');
const entries=[];
for(let i=0;i<candidates.length;i++){
 const clip=candidates[i],media=project.video.media.find(m=>m.id===clip.mediaId),lane=seq.lanes.find(l=>l.id===clip.track),pin=pins[i],end=clip.start+IMKExt.length(clip);
 const lo=Math.max(a,clip.start),hi=Math.min(b,end),sourceA=IMKExt.at(clip,lo-clip.start),sourceB=IMKExt.at(clip,hi-clip.start);
 if(!media.metadata_verified||!media.has_audio||!Number.isFinite(clip.speed)||clip.speed<.25||clip.speed>4||sourceA<clip.in||sourceB>clip.out||sourceB>media.duration)fail('Verified audible source bounds are required.');
 const expected={clip_id:clip.id,media_id:media.id,source_asset_ref:media.asset_ref,source_sha256:media.sha256,range_start_seconds:lo,range_end_seconds:hi,source_start_seconds:sourceA,source_end_seconds:sourceB,saved_speed:clip.speed,saved_volume:clip.volume,saved_fade_in:clip.fadeIn,saved_fade_out:clip.fadeOut,lane_id:lane?.id,lane_hidden:!!lane?.hide};
 for(const [key,value]of Object.entries(expected))if(pin?.[key]!==value)fail('Pinned clip source, intersection or settings differ.');
 const live=c.md(clip.mediaId);if(!live?.url)fail('Actual panel source transport is unavailable.');
 let transport;
 if(media.source_kind==='linked'){const ingest=await IMK.rpc('imk_media_ingest_get',{job_id:media.ingest_job_id});transport=[ingest.proxy_transport,ingest.original_transport].find(t=>t?.ok&&t.playable&&t.url===live.url);if(!transport?.sha256&&transport?.source==='original')transport={...transport,sha256:media.sha256}}
 else{const asset=(await IMK.rpc('imk_asset_get',{asset_id:media.asset_ref})).item;transport={source:'original',asset_ref:asset.id,sha256:asset.sha256}}
 if(!transport?.asset_ref||!transport.sha256||pin.transport_kind!==transport.source||pin.transport_asset_ref!==transport.asset_ref||pin.transport_sha256!==transport.sha256)fail('Pinned transport differs from actual live source.');
 const e=c.el(clip,live);entries.push({clip,media,lane,pin,transport,live,e,oldPitch:e.preservesPitch,oldRate:e.playbackRate});
}
if(mixed&&JSON.stringify(pinned.clip_ids)!==JSON.stringify(entries.map(v=>v.clip.id)))fail('Pinned clip order differs.');
const {clip,media,lane,transport,e,oldPitch,oldRate}=entries[0],target=IMKExt.at(clip,a-clip.start);
const requestedFrameCount=Math.ceil((b-a)*48000);
const current=await IMK.projects.get(project.id);if(current.revision!==pinned.project_revision)fail('Saved project revision changed before capture.');
const saved={t:c.state.t,tNow:c.tNow,playing:c.state.playing};
let tap,node,sink,interval,stopResolve,overrun=false,processorError=false;const blocks=[],events=[];let frames=0,first=null,firstNonzero=null,playClock,stopClock,result;
try{
for(const row of entries){await ready(row.e);row.e.preservesPitch=true;if(row.e.preservesPitch!==true)fail('preservesPitch is unsupported.');}
c.ensureAudio();const ctx=c.actx;if(!ctx||!ctx.audioWorklet||typeof AudioWorkletNode!=='function'||!c.dest||entries.some(row=>!row.e._src))fail('Live WebAudio/AudioWorklet media capture is unavailable.');
await ctx.resume();if(ctx.state!=='running')fail('AudioContext could not run.');
await ctx.audioWorklet.addModule(new URL('pcm-worklet.js',document.baseURI).href);
tap=ctx.createMediaStreamSource(c.dest.stream);node=new AudioWorkletNode(ctx,'imk-pcm-recorder',{numberOfInputs:1,numberOfOutputs:1,outputChannelCount:[2],processorOptions:{maxFrames:Math.ceil(ctx.sampleRate*32)}});sink=ctx.createGain();sink.gain.value=0;tap.connect(node);node.connect(sink);sink.connect(ctx.destination);
node.onprocessorerror=()=>{processorError=true};
node.port.onmessage=({data})=>{if(data.stopped){stopResolve?.();return}if(data.nonfinite){processorError=true;return}if(data.overrun){overrun=true;return}if(!data.data)return;if(!(data.data instanceof Float32Array)||!Number.isInteger(data.count)||data.count<=0||data.data.length!==data.count*2||!Number.isFinite(data.time)||!Number.isInteger(data.frame)||data.data.some(v=>!Number.isFinite(v))){processorError=true;return}if(first===null)first={frame:data.frame,time:data.time};if(firstNonzero===null&&data.data.some(v=>Math.abs(v)>0))firstNonzero={frame:data.frame,time:data.time};blocks.push(data);frames+=data.count};
await state(c,{t:a,playing:false});c.tNow=a;c.sync(a,false);
for(const row of entries){const target=IMKExt.at(row.clip,Math.max(a,row.clip.start)-row.clip.start);if(Math.abs(row.e.currentTime-target)>.02){row.e.currentTime=target;for(let n=0;n<300&&row.e.seeking;n++)await pause(20);if(row.e.seeking)fail('Actual element seek timed out.');}}
if(IMK.hidden||c.state.pid!==project.id||c.state.seqCur!==seq.id||c.state.tab!=='video'||c.state.playing)fail('Mounted playback changed before capture start.');
node.port.postMessage('start');playClock={context:ctx.currentTime,monotonic_ms:performance.now(),timeline:a,media:e.currentTime};c.play();c.sync(a,true);
for(const row of entries.filter(v=>v.clip.start<=a)){await row.e.play();if(row.e.paused||row.e.muted)fail('Actual playback did not start audibly.');}
const observe=()=>{for(const row of entries){if(c.tNow<row.pin.range_start_seconds||c.tNow>=row.pin.range_end_seconds)continue;const e=row.e;events.push({clip_id:row.clip.id,monotonic_ms:performance.now(),context_seconds:ctx.currentTime,timeline_seconds:c.tNow,media_seconds:e.currentTime,playbackRate:e.playbackRate,preservesPitch:e.preservesPitch,volume:e.volume,muted:e.muted,paused:e.paused});}};
observe();interval=setInterval(observe,100);const deadline=performance.now()+(b-a+2)*1000;
while(c.tNow<b-.005&&c.state.playing){if(IMK.hidden||c.state.pid!==project.id||c.state.seqCur!==seq.id)fail('Panel transport interrupted.');if(overrun||processorError)fail('PCM recorder overrun or processor error.');if(performance.now()>deadline)fail('Playback clock exceeded bounded capture window.');await pause(20)}
if(c.tNow<b-.05)fail('Actual playback stopped before the requested timeline end.');
observe();stopClock={context:ctx.currentTime,monotonic_ms:performance.now(),timeline:c.tNow,media:e.currentTime};c.pause();
await new Promise((resolve,reject)=>{stopResolve=resolve;node.port.postMessage('stop');setTimeout(()=>reject(Error('PCM recorder stop acknowledgement timed out.')),2000)});
if(overrun||processorError||!frames||!first||firstNonzero===null)fail('No nonzero live PCM was captured; CORS or source audio may be unavailable.');
const offSpeed=v=>{const q=entries.find(row=>row.clip.id===v.clip_id).clip;return Math.abs(v.playbackRate-IMKExt.rate(q,v.timeline_seconds-q.start))>(q.ramp?.length?.05:.001)};
if(events.some(v=>v.preservesPitch!==true||offSpeed(v)))fail('Observed playback pitch/rate did not match the saved clip.');
for(let i=1;i<blocks.length;i++)if(blocks[i].frame!==blocks[i-1].frame+blocks[i-1].count)fail('Worklet capture contains a frame discontinuity.');
const raw=new Float32Array(frames*2);let offset=0;for(const block of blocks){raw.set(block.data,offset);offset+=block.data.length}
if(raw.some(v=>!Number.isFinite(v)))fail('Nonfinite live PCM sample.');
const rawBytes=new Uint8Array(raw.byteLength),rawView=new DataView(rawBytes.buffer);for(let i=0;i<raw.length;i++)rawView.setFloat32(i*4,raw[i],true);
const converted=convert(raw,ctx.sampleRate);if(converted.bytes.length>6144000)fail('Derived PCM exceeds maximum observed capture extent.');
const rawHash=hash(rawBytes),pcmHash=hash(converted.bytes),rawRef=await IMK.assets.upload(project.id,new Blob([rawBytes],{type:'application/octet-stream'}),'panel-audio-reference.f32le'),pcmRef=await IMK.assets.upload(project.id,new Blob([converted.bytes],{type:'application/octet-stream'}),'panel-audio-reference.s16le');
const after=await IMK.projects.get(project.id);if(after.revision!==project.revision)fail('Saved project revision changed during capture.');
result={ok:true,status:'captured',capture_id:input.id,project_id:project.id,project_revision:project.revision,sequence_id:seq.id,panel_instance:IMK.origin,range_start_seconds:a,range_end_seconds:b,requested_pcm_frame_count:requestedFrameCount,requested_pcm_byte_count:requestedFrameCount*4,source_asset_ref:media.asset_ref,source_sha256:media.sha256,clip_ids:entries.map(row=>row.clip.id),media_id:media.id,source_start_seconds:target,source_end_seconds:IMKExt.at(clip,b-clip.start),method:'live-MediaElementSource/MediaStreamDestination/AudioWorklet',actual_playback:true,preservesPitch:true,playbackRate_events:events,transport_kind:transport.source,transport_asset_ref:transport.asset_ref,transport_sha256:transport.sha256,source_audio_codec:media.audio_codec,source_audio_sample_rate:media.audio_sample_rate,source_audio_channels:media.audio_channels,saved_gain:clip.volume,saved_fade_in:clip.fadeIn,saved_fade_out:clip.fadeOut,lane_hidden:!!lane?.hide,context_sample_rate:ctx.sampleRate,channels_observed:[...new Set(blocks.map(v=>v.channels))],first_recorded_frame:first.frame,recorded_frame_count:frames,timeline_anchor:playClock,playback_stop:stopClock,first_nonzero:firstNonzero,latency_seconds:firstNonzero.time-playClock.context,latency_method:'first-nonzero worklet frame minus play command; includes source onset and scheduling',latency_uncertainty_seconds:128/ctx.sampleRate+Math.max(0,...events.slice(1).map((v,i)=>(v.monotonic_ms-events[i].monotonic_ms)/1000)),output_latency_seconds:ctx.outputLatency??null,base_latency_seconds:ctx.baseLatency??null,raw_asset_ref:rawRef,raw_sha256:rawHash,raw_format:'stereo-f32le',raw_byte_count:rawBytes.length,artifact_ref:pcmRef,pcm_asset_ref:pcmRef,pcm_sha256:pcmHash,pcm_format:'s16le',pcm_sample_rate:48000,pcm_channels:2,pcm_frame_count:converted.frames,pcm_byte_count:converted.bytes.length,resampling_method:ctx.sampleRate===48000?'identity':'linear interpolation at observed context rate',channel_conversion_method:'observed first two stream channels; mono duplicated',clipped_scalar_samples:converted.clipped,padding_frames:0,trimming_frames:0,render_target_sample_count:null,observed_at:Date.now()};
if(mixed){result.schema_version=2;result.clips=entries.map(row=>{const proof={...row.pin,saved_gain:row.clip.volume};delete proof.saved_volume;return proof;});}
}finally{clearInterval(interval);c.pause();tap?.disconnect();node?.disconnect();sink?.disconnect();for(const row of entries){row.e.preservesPitch=row.oldPitch;row.e.playbackRate=row.oldRate;}c.tNow=saved.tNow;await state(c,{t:saved.t,playing:false});c.sync(saved.tNow,false);c.draw(saved.tNow);if(c.state.playing!==false||c.state.t!==saved.t||c.tNow!==saved.tNow||entries.some(row=>row.e.preservesPitch!==row.oldPitch||row.e.playbackRate!==row.oldRate))fail('Transient playback restoration failed.');if(result)result.restored_transient_playback=true}
return result;
}
let running=false;
async function capture(c,input){
 if(running||!c||IMK.hidden||c.loading||['Unsaved','Saving…','Save failed'].includes(c.state.saveState)||c.state.playing||c.state.recording||c.state.rendering)fail('Visible saved idle panel is required.');
 const prior={state:{...c.state},pool:c.pool,imgs:c.imgs,H:c.H,histBase:c.histBase,savedSig:c.savedSig,tNow:c.tNow};
 running=true;c.referenceCapture=true;clearTimeout(c.st);
 let result;
 try{result=await capturePlayback(c,input);return result;}
 finally{
  c.pause();clearTimeout(c.st);
  for(const e of Object.values(c.pool||{}))if(!Object.values(prior.pool).includes(e)){e.pause();e.removeAttribute('src');e.load();}
  c.loading=true;c.pool=prior.pool;c.imgs=prior.imgs;c.H=prior.H;c.histBase=prior.histBase;c.savedSig=prior.savedSig;c.tNow=prior.tNow;
  try{await state(c,{...prior.state,playing:false});c.sync(prior.tNow,false);c.draw(prior.tNow);if(result)result.restored_prior_ui=c.state.pid===prior.state.pid&&c.state.seqCur===prior.state.seqCur&&c.state.tab===prior.state.tab;}
  finally{c.loading=false;c.referenceCapture=false;running=false;}
 }
}
window.IMKAudioReference={capture,get running(){return running}};
})();
