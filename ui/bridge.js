/* Source-state adapters. Transport is scoped RPC; binary payloads are bounded chunks. */
(()=>{
'use strict';
const channel='uefn-plugin-ui',pending=new Map(),origin=IMKBoot.uuid(),revisions=new Map(),assets=new Map(),urls=new Set(),uploads=new Map(),blobUploads=new WeakMap(),uriUploads=new Map();
let app=null,chain=Promise.resolve(),scopeGeneration=0,mutating=false;
// The last project record the server confirmed (by revision): a save at that revision needs no fresh read.
const serverCopies=new Map(),eventRevs=new Map(),pendingPuts=new Map(),hydratedCache=new Map(),previewCache=new Map();
// Ducky's launcher refuses any panel message over 1 MiB, and base64 adds a third: stored bytes cross in 512 KiB parts.
const PART=524288;
function remember(item){if(item&&item.id&&item.revision!=null)serverCopies.set(item.id,item)}
function host(method,params={}){const id=IMKBoot.uuid();return new Promise((resolve,reject)=>{const timer=setTimeout(()=>{pending.delete(id);reject(Error('Ducky bridge did not respond.'))},120000);pending.set(id,{resolve,reject,timer});parent.postMessage({channel,id,method,params},'*')})}
async function rawRpc(method,params={}){try{const r=await host('plugin.call',{method,params});if(r?.ok===false){const e=Error(r.error||r.message||('Could not complete '+method+(r.code?' ('+r.code+')':'')+'.'));e.code=r.code;e.result=r;throw e}return r}catch(e){e.operation=method;throw e}}
async function rpc(method,params={}){
 for(let attempt=0;;attempt++){
  try{return await rawRpc(method,params)}
  catch(e){
   // Another writer (an agent, the ingest worker, another panel) moved the project on: the command
   // is re-applied to the newest revision instead of asking the person to reload. A whole-project
   // save is retried by put(), which rebases its snapshot first.
   const fresh=e?.result?.revision;
   if(e?.code!=='revision_conflict'||attempt>=3||method==='imk_project_save'||!params||typeof params!=='object'||!('expected_revision' in params)||fresh==null)throw e;
   if(params.project_id)revisions.set(params.project_id,fresh);
   params={...params,expected_revision:fresh};
  }
 }
}
function errorSummary(e){return {code:String(e.code||e.name||'save_error').replace(/[^a-zA-Z0-9_-]/g,'').slice(0,64),operation:String(e.operation||'panel-save').replace(/[^a-zA-Z0-9_.-]/g,'').slice(0,80),message:String(e.message||'Save request failed.').replace(/(?:https?:\/\/|file:\/\/)[^\s]+/gi,'[location]').replace(/[a-z]:[\\/][^\s]+/gi,'[location]').replace(/[\r\n\x00-\x1f]/g,' ').slice(0,200)}}
const sha=async bytes=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),n=>n.toString(16).padStart(2,'0')).join('');
const base64=bytes=>{let s='';for(let p=0;p<bytes.length;p+=32768)s+=String.fromCharCode(...bytes.subarray(p,p+32768));return btoa(s)};
const unbase64=s=>{const t=atob(s),b=new Uint8Array(t.length);for(let i=0;i<t.length;i++)b[i]=t.charCodeAt(i);return b};
const blobData=blob=>new Promise((resolve,reject)=>{const r=new FileReader();r.onload=()=>resolve(r.result);r.onerror=reject;r.readAsDataURL(blob)});
function dataBlob(value){const comma=value.indexOf(','),meta=value.slice(5,comma),type=meta.split(';')[0];return new Blob([meta.endsWith(';base64')?unbase64(value.slice(comma+1)):new TextEncoder().encode(decodeURIComponent(value.slice(comma+1)))],{type})}
window.addEventListener('pagehide',cancelUploads);
async function upload(pid,blob,name='artwork'){const previous=blobUploads.get(blob);if(previous?.generation===scopeGeneration)return previous.promise;const promise=uploadNow(pid,blob,name);blobUploads.set(blob,{generation:scopeGeneration,promise});try{return await promise}catch(e){blobUploads.delete(blob);throw e}}
const activeUploads=new Map();let uploadEpoch=0;
function cancelUploads(){stopLinkedWatches();uploadEpoch++;for(const entry of activeUploads.values())entry.cancelled=true;}
async function uploadNow(pid,blob,name='artwork'){
// Local videos enter through pickMedia; this transport remains for generated artifacts.
const gen=scopeGeneration,epoch=uploadEpoch,hash=await IMKHash.blob(blob),mime=blob.type.split(';')[0],purpose='media',key=[pid,mime,blob.size,hash,purpose].join(':');
const check=()=>{if(gen!==scopeGeneration||epoch!==uploadEpoch)throw Error('Panel upload was cancelled.');};check();
if(uploads.has(key))return uploads.get(key);
const task=(async()=>{let entry=null;try{
const listed=await rpc('imk_asset_list',{project_id:pid});check();
const matches=(listed.items||[]).filter(a=>a.project_id===pid&&a.mime===mime&&a.size===blob.size&&a.sha256===hash&&a.purpose===purpose);
const ready=matches.find(a=>a.status==='ready');if(ready)return ready.id;
let a=matches.find(a=>a.status==='uploading'&&a.chunk_bytes<=PART),created=false;
if(!a){a=(await rpc('imk_asset_begin',{project_id:pid,name,mime,size:blob.size,sha256:hash,chunk_bytes:PART})).item;created=true}
entry={id:a.id,cancelled:false,committed:false,created};activeUploads.set(a.id,entry);check();
for(let i=0;i<a.chunk_count;i++){check();const bytes=new Uint8Array(await blob.slice(i*a.chunk_bytes,Math.min(blob.size,(i+1)*a.chunk_bytes)).arrayBuffer());check();const chunkHash=await sha(bytes),existing=(a.chunks||[]).find(chunk=>chunk.index===i);if(existing){if(existing.size!==bytes.byteLength||existing.sha256!==chunkHash)throw Error('Stored upload chunk does not match the selected media.')}else await rpc('imk_asset_putchunk',{asset_id:a.id,index:i,b64:base64(bytes),sha256:chunkHash});check()}
const result=await rpc('imk_asset_commit',{asset_id:a.id});entry.committed=true;check();return result.item.id;
}catch(e){if(entry&&entry.created&&!entry.committed&&(entry.cancelled||gen!==scopeGeneration||epoch!==uploadEpoch))await rpc('imk_asset_remove',{asset_id:entry.id}).catch(()=>{});throw e}
finally{if(entry)activeUploads.delete(entry.id)}})();
uploads.set(key,task);try{return await task}catch(e){uploads.delete(key);throw e}}
/* Direct links: the backend keeps each stored picture and sound as a plain file on this PC and the panel shows it
   by its loopback address, like the videos. Nothing crosses the message bridge and the browser caches and decodes
   it itself. A window that can't reach them (a phone) keeps the old way: linksWork turns false. */
const links=new Map(),linkIds=new Map(),ownUris=new Map();let linksWork=null;
async function reachable(map){const rows=Object.values(map||{}).filter(l=>l?.url);if(!rows.length)return false;
 if(linksWork===null){const probe=rows.reduce((a,b)=>(b.size||0)<(a.size||0)?b:a);linksWork=(async()=>{try{const r=await fetch(probe.url);await r.arrayBuffer();return r.ok===true}catch(e){return false}})()}
 return linksWork}
async function addLinks(map){if(!await reachable(map))return false;for(const[id,l]of Object.entries(map))if(l?.url){links.set(id,l);linkIds.set(l.url,id)}return true}
async function linkUp(ids){const todo=[...new Set(ids)].filter(id=>!links.has(id)&&!assets.has(id));if(!todo.length||await linksWork===false)return;
 for(let i=0;i<todo.length;i+=400){const r=await rpc('imk_asset_links',{asset_ids:todo.slice(i,i+400)});if(!await addLinks(r.links))return}}
const linkOf=id=>links.get(id)?.url||null;
async function linkBlob(id){try{if(!links.has(id))await linkUp([id]);const l=links.get(id);if(!l)return null;const r=await fetch(l.url);if(!r.ok)return null;const b=await r.blob();return b.size===l.size?new Blob([b],{type:l.mime}):null}catch(e){return null}}
async function download(id,cache=true){if(cache&&assets.has(id))return assets.get(id);const task=(async()=>{const direct=await linkBlob(id);if(direct)return direct;const a=(await rpc('imk_asset_get',{asset_id:id})).item,parts=[];for(let i=0;i<a.chunk_count;i++){for(let off=0,end=1;off<end;){const r=await rpc('imk_asset_get',{asset_id:id,index:i,offset:off,length:PART}),b=unbase64(r.b64);if(b.byteLength!==r.size||await sha(b)!==r.sha256)throw Error('Stored media integrity check failed.');parts.push(b);if(!b.byteLength)break;off+=b.byteLength;end=r.chunk_size}}return new Blob(parts,{type:a.mime})})();if(cache)assets.set(id,task);try{return await task}catch(e){assets.delete(id);throw e}}
function url(blob){const u=URL.createObjectURL(blob);urls.add(u);return u}
async function encode(value,pid,key=''){if(value instanceof Blob)return{asset_ref:await upload(pid,value,key||'media')};if(typeof value==='string'&&linkIds.has(value))return{asset_ref:linkIds.get(value)};if(typeof value==='string'&&value.startsWith('data:')){const cacheKey=pid+':'+value;if(!uriUploads.has(cacheKey))uriUploads.set(cacheKey,upload(pid,dataBlob(value),key||'image'));try{const ref=await uriUploads.get(cacheKey);ownUris.set(ref,value);return{asset_ref:ref}}catch(e){uriUploads.delete(cacheKey);throw e}}if(typeof value==='string'&&value.startsWith('blob:'))throw Error('A temporary media URL cannot be saved without its source Blob.');if(Array.isArray(value))return Promise.all(value.map((v,i)=>encode(v,pid,key+'-'+i)));if(value&&typeof value==='object'){const o={};for(const [k,v]of Object.entries(value)){if(k==='url')continue;if(k==='blob'&&v instanceof Blob){o.asset_ref=value.asset_ref||await upload(pid,v,value.name||'media');o.mime=v.type.split(';')[0];continue}if(k==='frames'&&Array.isArray(v)){o.frame_refs=await Promise.all(v.map((f,i)=>typeof f==='string'?upload(pid,dataBlob(f),'frame-'+i):f.asset_ref));continue}if(k==='wave'&&typeof v==='string'&&v.startsWith('data:')){o.wave_ref=await upload(pid,dataBlob(v),'waveform');continue}o[k]=await encode(v,pid,k)}return o}return value}
// A picture made in this window keeps its own data URL, so reading the project back never looks like a change.
async function imageData(id,pid){const mine=ownUris.get(id)||linkOf(id);if(mine)return mine;const uri=await blobData(await download(id));if(pid)uriUploads.set(pid+':'+uri,Promise.resolve(id));return uri}

const pickedPreviews=new Map();
const linkedWatches=new Map();
// A stored picture or sound whose file isn't on this PC (or is damaged) shows blank; it never keeps the whole
// project shut. Any other failure (no answer, the copy switched) still stops the open.
const lostAssets=new Set();
const unreadable=e=>e?.code==='invalid_or_unavailable'||e?.message==='Stored media integrity check failed.';
async function orLost(id,read,opts){if(opts?.missing?.has(id)){lostAssets.add(id);opts.lost?.push(id);return null}try{const got=await read();lostAssets.delete(id);return got}catch(e){if(!unreadable(e))throw e;lostAssets.add(id);opts?.lost?.push(id);return null}}
function stopLinkedWatches(){for(const watch of linkedWatches.values()){watch.stopped=true;clearTimeout(watch.timer)}linkedWatches.clear()}
function watchLinked(row,pid){
if(!pid||!row.ingest_job_id||row.ingest_status==='ready'||row.ingest_status==='failed')return;
const key=pid+':'+row.id;if(linkedWatches.has(key))return;
const component=app,generation=scopeGeneration,watch={stopped:false,timer:null};linkedWatches.set(key,watch);
const valid=()=>!watch.stopped&&app===component&&generation===scopeGeneration&&component?.state.pid===pid&&component.state.media.some(m=>m.id===row.id&&m.asset_ref===row.asset_ref);
async function tick(){
if(!valid()){linkedWatches.delete(key);return}
if(IMK.hidden){watch.timer=setTimeout(tick,1000);return}
try{
const ingest=await rpc('imk_media_ingest_get',{job_id:row.ingest_job_id});if(!valid())return;
if(ingest.item?.status==='failed'){
component.setState(s=>({media:s.media.map(m=>m.id===row.id?{...m,ingest_status:'failed',ingest_error:ingest.item.error||'Media ingest failed.'}:m)}));
component.toast(errorSummary(Error(ingest.item.error||'Media ingest failed.')).message);linkedWatches.delete(key);return;
}
if(ingest.item?.status==='completed'){
await chain;if(!valid())return;
const response=await rpc('imk_media_get',{project_id:pid,media_id:row.id});if(!valid())return;
if(response.item.asset_ref!==row.asset_ref||response.item.source_kind!=='linked')throw Error('Linked media identity changed during ingest.');
const ready=await hydrate(response.item,pid);if(!valid())return;
revisions.set(pid,Math.max(revisions.get(pid)||0,response.revision));
component.setState(s=>({media:s.media.map(m=>m.id===row.id?{...ready,name:m.name,hue:m.hue,scenes:m.scenes??ready.scenes}:m)}));
linkedWatches.delete(key);return;
}
component.setState(s=>({media:s.media.map(m=>m.id===row.id?{...m,ingest_stage:ingest.item?.stage||'queued',ingest_progress:ingest.item?.progress||0}:m)}));
}catch(error){if(valid()){const message=errorSummary(error).message;component.setState(s=>({media:s.media.map(m=>m.id===row.id?{...m,ingest_status:'failed',ingest_error:message}:m)}));component.toast(message)}linkedWatches.delete(key);return}
if(valid())watch.timer=setTimeout(tick,1000);
}
watch.timer=setTimeout(tick,1000);
}

/* Files dropped from Explorer: the host saw the native drop and knows their real paths. */
async function droppedMedia(c,names){
 if(!names.length)return[];
 try{const r=await host('files.dropped',{names});return Array.isArray(r?.files)?r.files.filter(f=>f.kind==='video'&&typeof f.path==='string'&&f.path):[]}
 catch(e){return[]}
}
async function linkMedia(c,file){
 const pid=c.state.pid,generation=scopeGeneration;
 if(!pid)throw Error('Open a project before importing media.');
 if(await c.save()!==true)throw Error('Save the project before importing media.');
 if(c!==app||c.state.pid!==pid||generation!==scopeGeneration)throw Error('Media scope changed.');
 const result=await rpc('imk_media_link',{project_id:pid,path:file.path});
 if(c.state.pid!==pid||generation!==scopeGeneration)throw Error('Media scope changed.');
 revisions.set(pid,result.revision);
 if(typeof file.url==='string'&&file.url)pickedPreviews.set(result.item.asset_ref,file.url);
 return hydrate(result.item,pid);
}
let refreshTimer=null,lastTheme='';
function scheduleRefresh(e){clearTimeout(refreshTimer);refreshTimer=setTimeout(()=>refresh(e),250)}
async function trailerModels(){try{const r=await host('models.list',{});return {models:Array.isArray(r?.models)?r.models:[],default_model:r?.default_model||''}}catch(e){return {models:[],default_model:''}}}
async function trailerPlan(c,brief,target,seed,media_ids,draft){
 const pid=c.state.pid,generation=scopeGeneration;
 if(!pid)throw Error('Open a project before planning a trailer.');
 if(await c.save()!==true)throw Error('Project save failed. Retry save before planning.');
 if(c!==app||c.state.pid!==pid||generation!==scopeGeneration)throw Error('Project changed while planning.');
 const r=await rpc('imk_trailer_plan',{project_id:pid,sequence_id:c.state.seqCur,brief,target,seed,media_ids,draft:draft||null});
 if(r.revision!=null)revisions.set(pid,r.revision);
 return r.item;
}
async function trailerBuild(c,plan,opts={}){
 const pid=c.state.pid,generation=scopeGeneration;
 if(!pid)throw Error('Open a project before building a trailer.');
 if(await c.save()!==true)throw Error('Project save failed. Retry save before building.');
 if(c!==app||c.state.pid!==pid||generation!==scopeGeneration)throw Error('Project changed while building.');
 const r=await rpc('imk_trailer_build',{project_id:pid,sequence_id:c.state.seqCur,plan,expected_revision:revisions.get(pid),origin_id:origin,new_sequence:!!opts.newSequence,name:opts.name||''});
 if(r.revision!=null)revisions.set(pid,r.revision);
 // The timeline now lives on the server: reopen it so the panel shows the built cut.
 const rows=await all();const p=rows.find(x=>x.id===pid);
 if(p&&c===app&&generation===scopeGeneration){c.setState({projects:rows});await c.openProject(p)}
 return r;
}
async function trailerDraft(c,brief,target,media_ids,model){
 if(brief.video_type==='gameplay_video'){
  const media=c.state.media.filter(m=>media_ids.includes(m.id)).map(m=>({id:m.id,name:m.name,duration:+(m.duration||0).toFixed(1)}));
  const system='You choose the take for a Fortnite Discover gameplay video: one unedited take of real gameplay with in-game UI, opening at the start of the capture (the lobby) unless the brief says otherwise. Reply with JSON only: {"take":{"media_id":string,"in":seconds}}. The take lasts the target length from "in".';
  const r=await host('llm.complete',{system,user:JSON.stringify({brief,target,media}),model:model||''});
  if(!r?.ok||!r.text)throw Error(r?.error||'The model returned nothing.');
  const text=String(r.text),start=text.indexOf('{'),end=text.lastIndexOf('}');if(start<0||end<=start)throw Error('The model did not return a JSON plan.');
  const draft=JSON.parse(text.slice(start,end+1));draft.planner='ai:'+(r.model||model||'default');return draft}
 const media=c.state.media.filter(m=>media_ids.includes(m.id)).map(m=>({id:m.id,name:m.name,duration:+(m.duration||0).toFixed(1),
  scenes:(m.scenes||[]).filter(sc=>!sc.flag).slice(0,400).map(sc=>({start:+(+sc.start).toFixed(1),end:+(+sc.end).toFixed(1),energy:+((sc.score>1?sc.score/100:sc.score)||0).toFixed(2),tag:sc.tag||'Scene'}))}));
 const system='You plan short Fortnite island trailers for UEFN creators. Reply with JSON only, no prose: {"sections":[{"id":"hook|f1|f2|f3|montage|end","name":string,"length":seconds,"cut_every":seconds,"energy":0..1,"transition":"none|cross|dipBlack|dipWhite|wipe|wipeDown|iris|slide|push|zoom","text":string,"shots":[{"media_id":string,"in":seconds,"out":seconds}]}]}. Every shot must lie inside one of the given scenes of that media; never reuse a scene; the end card has no shots; section lengths must sum to the target. energy is how intense the shot should feel (scene energy values are given). Text lines are punchy: hook = the island title, features = two to four word benefits, montage = empty, end = the island code.';
 const clean=brief.style?.type==='discover';
 const user=JSON.stringify({brief,target,structure:['hook','f1','f2','f3','montage',...(clean?[]:['end'])],media});
 const r=await host('llm.complete',{system:system+(clean?' This trailer is for Epic\'s Discover upload: every text is empty and there is no end section.':''),user,model:model||''});
 if(!r?.ok||!r.text)throw Error(r?.error||'The model returned nothing.');
 const text=String(r.text),start=text.indexOf('{'),end=text.lastIndexOf('}');
 if(start<0||end<=start)throw Error('The model did not return a JSON plan.');
 const draft=JSON.parse(text.slice(start,end+1));
 draft.planner='ai:'+(r.model||model||'default');
 return draft;
}
/* Voice-over lines: spoken by a Ducky voice or recorded from the microphone, stored as audio media
   rows that keep their words (vo = {text, voice, source}). The panel places them itself, so a new
   line and its clip are one undo step. */
let voiceList=null;
function voiceVoices(force=false){if(!voiceList||force){voiceList=rpc('imk_voices',{}).then(r=>({voices:Array.isArray(r?.voices)?r.voices:[],default:r?.default||''}));voiceList.catch(()=>{voiceList=null})}return voiceList}
async function voiceStore(c,method,params){
 const pid=c.state.pid,generation=scopeGeneration;
 if(!pid)throw Error('Open a project before adding a voice-over.');
 if(await c.save()!==true)throw Error('Save the project before adding a voice-over.');
 if(c!==app||c.state.pid!==pid||generation!==scopeGeneration)throw Error('The project changed while the line was being made.');
 const r=await rpc(method,{project_id:pid,...params});
 if(c.state.pid!==pid||generation!==scopeGeneration)throw Error('The project changed while the line was being made.');
 if(r.revision!=null)revisions.set(pid,Math.max(revisions.get(pid)||0,r.revision));
 return hydrate(r.item,pid);
}
const voiceGenerate=(c,{text,voice='',name=''}={})=>voiceStore(c,'imk_voiceover_generate',{text,voice,name});
const voiceSave=(c,{b64,mime,text='',name=''}={})=>voiceStore(c,'imk_voiceover_save',{b64,mime,text,name});
// The planner's lines in JavaScript: used when the text model cannot write them.
const VO_WPS=2.6,voSeconds=t=>{t=String(t||'');return (t.match(/[^\W\d_]+(?:'[^\W\d_]+)?/gu)||[]).length/VO_WPS+(t.match(/\d/g)||[]).length*.32+.3};
const voSentence=t=>{t=String(t||'').trim();if(!t)return'';t=t[0].toUpperCase()+t.slice(1);return /[.!?]$/.test(t)?t:t+'.'};
const VO_DANGLING=new Set(['a','an','and','the','or','but','of','to','with','across','into','onto','on','in','at','for','from','over','through','your','our','its','their','my','by','as']);
function voFit(text,seconds){let words=String(text||'').split(/\s+/).filter(Boolean);if(voSeconds(words.join(' '))<=seconds)return words.join(' ');while(words.length>3&&voSeconds(words.join(' '))>seconds)words.pop();while(words.length>2&&VO_DANGLING.has(words[words.length-1].replace(/[,;:-]+$/,'').toLowerCase()))words.pop();const out=words.join(' ').replace(/[,;:-]+$/,'');return /[.!?]$/.test(out)?out:out+'.'}
function voPoints(b){if(Array.isArray(b.features)&&b.features.some(f=>String(f||'').trim()))return b.features.map(f=>String(f||'').trim()).filter(Boolean);return String(b.idea||'').split(/[.!?;\n]+|,\s*(?:and\s+)?|\s+-\s+|\s+and\s+/).map(p=>p.trim().replace(/^[.!?,]+|[.!?,]+$/g,'')).filter(p=>p.split(/\s+/).length>=2)}
function voSections(plan){let t=0;return (plan.sections||[]).map(s=>{const row={id:String(s.id),name:String(s.name||s.id),role:String(s.role||''),start:+t.toFixed(2),length:+(+s.length||0).toFixed(2),on_screen_text:String(s.text||'')};t+=+s.length||0;return row})}
function builtinLines(b,plan){const sections=voSections(plan),total=sections.reduce((a,s)=>a+s.length,0),title=String(b.title||'').trim(),code=String(b.island_code||'').trim(),points=voPoints(b),lines=[];let used=0;
 for(const s of sections){let text='',at=s.start+.25,whole=false;
  // A name is never cut short: a hook too short for "Welcome to ..." says the title alone.
  if(s.role==='hook'){if(title){text='Welcome to '+title+'.';whole=true;if(voSeconds(text)>Math.max(1.2,s.length-.45))text=voSentence(title)}else if(points.length){text=voSentence(points[0]);used=1}at=s.start+.3}
  else if(s.role==='feature'&&used<points.length)text=voSentence(points[used++]);
  else if(s.role==='end'){text=((title?'Play '+title+' now. ':'')+(code?'Island code '+code+'.':'')).trim()||(title?'':'Play now.');if(code&&voSeconds(text)>s.length+1.5)text='Island code '+code+'.';at=Math.min(s.start+.2,Math.max(Math.max(0,s.start-2),total-voSeconds(text)-.3))}
  if(!text)continue;if(s.role!=='end'&&!whole)text=voFit(text,Math.max(1.2,s.length));
  lines.push({id:'vo-'+s.id,section_id:s.id,text,at:+at.toFixed(2),voice:b.voice||''})}
 return lines}
// One line per section at most, inside its section, with the brief's voice.
function fitLines(rows,sections,voice){const out=[],seen=new Set();for(const r of Array.isArray(rows)?rows:[]){if(!r||typeof r!=='object')continue;const text=String(r.text||'').replace(/\s+/g,' ').trim().slice(0,400);if(!text)continue;
  let s=sections.find(x=>x.id===String(r.section_id||''));const at0=Number(r.at);if(!s&&Number.isFinite(at0))s=[...sections].reverse().find(x=>x.start<=at0+1e-6);if(!s||seen.has(s.id))continue;seen.add(s.id);
  const hi=s.start+Math.max(0,s.length-.5),at=Number.isFinite(at0)?Math.min(hi,Math.max(s.start,at0)):s.start+Math.min(.3,s.length/4);
  out.push({id:'vo-'+s.id,section_id:s.id,text,at:+at.toFixed(2),voice})}
 return out.sort((a,b)=>a.at-b.at)}
/* Voice-over lines written by the chosen text model for the plan's sections and their lengths;
   the built-in lines when the model is unavailable or answers badly. The returned plan keeps the
   brief's ai_voiceover and voice so imk_trailer_build speaks and places every line. */
async function writeLines(c,{brief,plan,model}={}){
 if(!plan||typeof plan!=='object'||plan.kind==='gameplay_video'||!Array.isArray(plan.sections)||!plan.sections.length)return plan;
 const b={...(plan.brief||{}),...(brief||{})},voice=String(b.voice||''),sections=voSections(plan),total=+sections.reduce((a,s)=>a+s.length,0).toFixed(2);
 const keep={...plan,brief:{...(plan.brief||{}),ai_voiceover:true,voice}};
 const fallback=()=>(Array.isArray(plan.voiceover)&&plan.voiceover.length?plan.voiceover:builtinLines(b,plan)).map(l=>({...l,voice:l.voice||voice}));
 const system='You write the voice-over for a short Fortnite island trailer made in UEFN. Reply with JSON only, no prose: {"lines":[{"section_id":string,"text":string,"at":seconds}]}. '+
  'At most one line per section; a section may stay silent, and the action montage should. "at" is seconds from the start of the video, inside its section, about 0.3 s after the section starts. '+
  'Each line must be said before its section ends: about 2.5 words per second of the section length, minus half a second. The hook names the island; each feature line sells one thing from the brief; '+
  'the end card line gives the island title and the island code (read digit by digit, so keep it short). Talk to players, energetic and friendly, General Audience safe, no violent words, and claim nothing the brief does not say.';
 const user=JSON.stringify({brief:{title:b.title||'',idea:b.idea||'',island_code:b.island_code||'',features:Array.isArray(b.features)?b.features:[],style:b.style||{}},total_seconds:total,sections});
 try{
  const r=await host('llm.complete',{system,user,model:model||''});
  if(!r?.ok||!r.text)throw Error(r?.error||'The model returned nothing.');
  const text=String(r.text),a=text.indexOf('{'),z=text.lastIndexOf('}');if(a<0||z<=a)throw Error('The model did not return voice-over lines.');
  const lines=fitLines(JSON.parse(text.slice(a,z+1)).lines,sections,voice);
  if(!lines.length)throw Error('The model wrote no usable voice-over lines.');
  return {...keep,voiceover:lines,voiceover_writer:'ai:'+(r.model||model||'default')};
 }catch(e){return {...keep,voiceover:fallback(),voiceover_writer:'built-in',voiceover_error:errorSummary(e).message}}
}
async function demoMedia(c){
 const pid=c.state.pid,generation=scopeGeneration;
 if(!pid)throw Error('Open a project before adding demo footage.');
 if(await c.save()!==true)throw Error('Save the project before adding demo footage.');
 if(c!==app||c.state.pid!==pid||generation!==scopeGeneration)throw Error('Media scope changed.');
 const result=await rpc('imk_media_demo',{project_id:pid});
 if(c.state.pid!==pid||generation!==scopeGeneration)throw Error('Media scope changed.');
 if(result.revision!=null)revisions.set(pid,result.revision);
 return hydrate(result.items||[],pid);
}
async function pickMedia(c,accept='video'){
const pid=c.state.pid,generation=scopeGeneration;accept=accept==='audio'?'audio':'video';
const picked=await host('files.pick',{accept,multiple:false});
if(!Array.isArray(picked?.files))throw Error('File picker returned an invalid response.');
if(!picked.files.length)return null;
const file=picked.files[0];
if(file.kind!==accept||typeof file.path!=='string'||!file.path)throw Error('File picker did not return '+(accept==='audio'?'an audio':'a video')+' file.');
if(c!==app||c.state.pid!==pid||generation!==scopeGeneration)throw Error('Media scope changed while the picker was open.');
if(!pid)throw Error('Open a project before importing media.');
if(await c.save()!==true)throw Error('Save the project before importing media.');
if(c.state.pid!==pid||generation!==scopeGeneration)throw Error('Media scope changed.');
const result=await rpc('imk_media_link',{project_id:pid,path:file.path});
if(c.state.pid!==pid||generation!==scopeGeneration)throw Error('Media scope changed.');
revisions.set(pid,result.revision);
if(typeof file.url==='string'&&file.url)pickedPreviews.set(result.item.asset_ref,file.url);
return hydrate(result.item,pid);
}

async function hydrate(value,pid='',opts=null){if(Array.isArray(value))return Promise.all(value.map(v=>hydrate(v,pid,opts)));if(value&&typeof value==='object'){if(value.asset_ref&&!value.kind&&(Object.keys(value).length===1||value.mime?.startsWith('image/')))return orLost(value.asset_ref,()=>imageData(value.asset_ref,pid),opts);const o={};for(const[k,v]of Object.entries(value))o[k]=await hydrate(v,pid,opts);if(value.asset_ref&&value.kind){if(value.source_kind==='linked'){const known=opts?.ingest?.[value.ingest_job_id],ingest=known?.item?known:await rpc('imk_media_ingest_get',{job_id:value.ingest_job_id});if(ingest.item?.status==='completed'&&value.ingest_status!=='ready'){const fresh=await rpc('imk_media_get',{project_id:pid,media_id:value.id});if(fresh.item.asset_ref!==value.asset_ref)throw Error('Linked media identity changed during ingest.');if(fresh.item.ingest_status!=='ready')throw Error('Completed ingest metadata is unavailable.');return hydrate(fresh.item,pid,opts)}const proxy=ingest.proxy_transport,original=ingest.original_transport;if((proxy?.code==='proxy_building'||proxy?.slow)&&opts?.proxies)opts.proxies.push(value);o.url=proxy?.ok===true&&proxy.playable===true&&typeof proxy.url==='string'&&proxy.url?proxy.url:(pickedPreviews.get(value.asset_ref)||(original?.ok&&original.url?original.url:null));o.blob=null;o.ingest_status=ingest.item?.status==='failed'?'failed':value.ingest_status;o.ingest_stage=ingest.item?.stage||'queued';o.ingest_progress=ingest.item?.progress||0;o.ingest_error=ingest.item?.status==='failed'?(ingest.item.error||'Media ingest failed.'):null;}else if(linkOf(value.asset_ref)){o.blob=null;o.url=linkOf(value.asset_ref)}else if(opts?.later&&!assets.has(value.asset_ref)){o.blob=null;o.url=null;opts.later.push(value.asset_ref)}else{o.blob=await orLost(value.asset_ref,()=>download(value.asset_ref),opts);o.url=o.blob?url(o.blob):null;}if(value.frame_refs)o.frames=(await Promise.all(value.frame_refs.map(id=>orLost(id,async()=>linkOf(id)||blobData(await download(id)),opts)))).filter(Boolean);if(value.wave_ref)o.wave=await orLost(value.wave_ref,async()=>linkOf(value.wave_ref)||blobData(await download(value.wave_ref)),opts);if(value.source_kind==='linked')watchLinked(o,pid)}return o}return value}
// Every stored image a project shows (artwork, logos, frame samples, waveforms) comes down in a few
// batched calls before hydration, instead of two round trips per image.
function storedRefs(value,out=new Set()){if(Array.isArray(value)){for(const v of value)storedRefs(v,out);return out}if(value&&typeof value==='object'){if(typeof value.asset_ref==='string'&&value.source_kind!=='linked'&&value.kind!=='video'&&value.kind!=='audio')out.add(value.asset_ref);for(const[k,v]of Object.entries(value)){if(k==='frame_refs'&&Array.isArray(v)){for(const id of v)if(typeof id==='string')out.add(id)}else if(k==='wave_ref'&&typeof v==='string')out.add(v);else if(v&&typeof v==='object')storedRefs(v,out)}}return out}
async function prefetch(ids,missing){let todo=[...ids].filter(id=>!assets.has(id)&&!links.has(id)&&!missing?.has(id));while(todo.length){const batch=todo.slice(0,400),r=await rpc('imk_asset_bundle',{asset_ids:batch,max_bytes:PART});for(const it of r.items||[]){const b=unbase64(it.b64);if(b.byteLength!==it.size||await sha(b)!==it.sha256)continue;assets.set(it.id,Promise.resolve(new Blob([b],{type:it.mime})))}const rest=r.remaining||[];if(rest.length>=batch.length)break;todo=[...rest,...todo.slice(400)]}}
// One call brings the project, links to its pictures and where its videos play from; without it, the parts one by one.
async function opened(pid){let r=null;try{r=await rpc('imk_project_open',{project_id:pid})}catch(e){}
 if(!r?.item)return{item:(await rpc('imk_project_get',{project_id:pid})).item};
 const linked=await addLinks(r.links);return{item:r.item,missing:linked?new Set(r.missing||[]):null,ingest:r.ingest||{}}}
async function get(pid,lazy=false){const {item:p,missing,ingest}=await opened(pid);revisions.set(pid,p.revision);remember(p);
 if(!lazy){try{await prefetch(storedRefs(p),missing)}catch(e){/* older backend: hydrate downloads one by one */}return hydrate(p,pid,{missing,ingest})}
 // Reopening a project the panel already built at this revision is instant.
 const hit=hydratedCache.get(pid);if(hit&&hit.revision===p.revision&&hit.generation===scopeGeneration)return hit.h;
 // Project open: the other artwork variant and uploaded video/audio bytes load after the project is on screen.
 const deferred={variants:p.thumbs?.variants||null,top:p.variants||null,media:[],lost:[],proxies:[]};
 const shown={...p,variants:{},thumbs:p.thumbs?{...p.thumbs,variants:{}}:p.thumbs};
 const pictures=new Set((p.video?.media||[]).filter(m=>m.kind==='image').map(m=>m.asset_ref));
 try{await prefetch([...storedRefs(shown)].filter(id=>!pictures.has(id)),missing)}catch(e){}
 const opts={later:deferred.media,lost:deferred.lost,proxies:deferred.proxies,missing,ingest},h=await hydrate(shown,pid,opts);
 Object.defineProperty(h,'_deferred',{value:deferred,enumerable:false});h._variantKeys=Object.keys((deferred.variants&&Object.keys(deferred.variants).length?deferred.variants:deferred.top)||{});
 // One with blanks is built again at the next open: its files may be back by then.
 hydratedCache.delete(pid);if(!deferred.lost.length)hydratedCache.set(pid,{revision:p.revision,generation:scopeGeneration,h});while(hydratedCache.size>6)hydratedCache.delete(hydratedCache.keys().next().value);
 return h}
async function later(c,p){const d=p&&p._deferred;if(!d)return;const pid=p.id,generation=scopeGeneration,live=()=>app===c&&c.state.pid===pid&&generation===scopeGeneration;
 const startVariant=p.thumbs?.vCur||p.vCur||'A',raw=d.variants&&Object.keys(d.variants).length?d.variants:d.top;
 // A click on the other variant before it has loaded waits for this same download instead of starting another.
 const task=(async()=>{if(!raw||!Object.keys(raw).length)return null;const refs=storedRefs(raw);try{await linkUp(refs);await prefetch(refs)}catch(e){}return hydrate(raw,pid,{lost:d.lost})})();
 c.variantsReady={pid,promise:task.catch(()=>null)};
 try{const vars=await task;
  if(vars&&live()&&(c.state.vCur||'A')===startVariant){c.loading=true;c.setState(s=>({variants:{...vars,...(s.variants||{})},variantKeys:[]}),()=>{c.loading=false})}else if(live())c.setState({variantKeys:[]});
  await linkUp(d.media).catch(()=>{});
  for(const ref of d.media){if(!live())return;const direct=linkOf(ref),blob=direct?null:await orLost(ref,()=>download(ref),{lost:d.lost});if(!live())return;if(!blob&&!direct)continue;const u=direct||url(blob);
   c.loading=true;c.setState(s=>({media:s.media.map(m=>m.asset_ref===ref&&!m.url?{...m,blob,url:u}:m)}),()=>{c.loading=false;for(const cl of c.state.clips||[]){const m=c.md(cl.mediaId);if(m&&m.asset_ref===ref&&c.pool[cl.id]&&!c.pool[cl.id].src){try{c.pool[cl.id].pause()}catch(_){}delete c.pool[cl.id]}}c.draw?.(c.tNow||0)})}
  // Pictures get a small copy for their tiles; the full one is only read when it is on screen.
  const bare=(c.state.media||[]).filter(m=>m.kind==='image'&&m.asset_ref&&!m.frames?.length&&links.has(m.asset_ref)).map(m=>m.asset_ref);
  if(bare.length&&live()){const r=await rpc('imk_asset_links',{asset_ids:bare,thumbs:true}).catch(()=>null);
   if(r?.thumbs&&live()){c.loading=true;c.setState(s=>({media:s.media.map(m=>r.thumbs[m.asset_ref]&&!m.frames?.length?{...m,frames:[r.thumbs[m.asset_ref]]}:m)}),()=>{c.loading=false})}}
  // A teammate's video whose playback copy still has to be put together here, or a copy that jumps slowly and is
  // written again (quick_copies.py): one at a time, after everything else, what is on the timeline first.
  const on=new Set((c.state.clips||[]).map(q=>q.mediaId)),nap=ms=>new Promise(res=>setTimeout(res,ms));
  for(const row of d.proxies.slice().sort((a,b)=>on.has(b.id)-on.has(a.id)))for(let wait=400;live();wait=Math.min(4000,wait*1.5)){
   const t=(await rpc('imk_media_ingest_get',{job_id:row.ingest_job_id}).catch(()=>null))?.proxy_transport,u=t?.ok&&t.url;if(!u)break;
   // Another file means another player: never in the middle of playing.
   while(live()&&c.state.playing)await nap(300);if(!live())return;
   if(c.md(row.id)?.url!==u){const mine=p.video?.media?.find(m=>m.id===row.id);if(mine)mine.url=u;
    c.loading=true;c.setState(s=>({media:s.media.map(m=>m.id===row.id&&m.asset_ref===row.asset_ref?{...m,url:u}:m)}),()=>{c.loading=false})}
   if(!t.slow)break;await nap(wait)}
  const lost=new Set(d.lost).size;if(lost&&live())c.toast(lost+(lost===1?' stored picture or sound isn\'t':' stored pictures or sounds aren\'t')+' on this PC and shows blank. Nothing was removed from the project.');
 }catch(e){if(live())c.toast(errorSummary(e).message)}
 if(live())warmSoon(c)}
// The panel stays open in a hidden tab, so the images of the other recent projects download while it
// is idle: switching to them later only reads memory.
let warmTimer=null;
function warmSoon(c){clearTimeout(warmTimer);warmTimer=setTimeout(()=>warm(c).catch(()=>{}),2500)}
async function warm(c){const generation=scopeGeneration,rows=(c.state.projects||[]).filter(p=>p.id!==c.state.pid).sort((a,b)=>(b.updated||0)-(a.updated||0)).slice(0,3);
 for(const r of rows){if(app!==c||generation!==scopeGeneration||IMK.hidden)return;if(mutating||c.inflight){warmSoon(c);return}
  // With links there is nothing to download ahead: the call itself makes sure the files are ready on this PC.
  try{const {item:p,missing}=await opened(r.id);remember(p);if(await linksWork===false)await prefetch(storedRefs({...p,video:{...p.video,media:(p.video?.media||[]).filter(m=>m.kind!=='image')},variants:{},thumbs:p.thumbs?{...p.thumbs,variants:{}}:p.thumbs}),missing)}catch(e){}
  await new Promise(res=>setTimeout(res,400))}}
async function previewOf(p){const ref=p.preview&&typeof p.preview==='object'?p.preview.asset_ref:null;if(!ref)return typeof p.preview==='string'?p.preview:null;if(linkOf(ref))return linkOf(ref);if(previewCache.has(ref))return previewCache.get(ref);const v=await hydrate(p.preview,p.id);if(v)previewCache.set(ref,v);return v}
async function all(){const rows=(await rpc('imk_project_list')).items;await linkUp(rows.map(p=>p.preview?.asset_ref).filter(Boolean)).catch(()=>{});return Promise.all(rows.map(async p=>({...p,preview:await previewOf(p).catch(()=>null),_summary:true})))}
const artworkKeys=['src','srcName','srcW','srcH','box','keyBg','threshold','ownLogo','ownArt','logoPos','logoScaleL','logoScaleP','focalL','focalP','focalLB','lobbyLogo','adj'];
// The server stores objects with sorted keys: compare content, not key order (a plain JSON compare
// made every save rewrite the artwork adjustments, which also threw away the six rendered exports).
const canon=v=>JSON.stringify(v??null,(k,x)=>x&&typeof x==='object'&&!Array.isArray(x)?Object.fromEntries(Object.keys(x).sort().map(key=>[key,x[key]])):x);
const same=(a,b)=>canon(a)===canon(b);
// File identity is opaque transport data. Never recover an unsafe JSON number by
// stringifying it: precision was already lost before this adapter received it.
function sourceIdentity(row){
 if(row?.source_kind!=='linked')return null;
 const stat=row.source_stat;
 if(!stat||typeof stat!=='object')throw Error('Linked source identity is unavailable; verified relink is required.');
 const result={};
 for(const key of ['size','mtime_ns','device','inode']){
  const value=stat[key];
  if(typeof value==='string'&&/^(0|[1-9][0-9]*)$/.test(value))result[key]=value;
  else if(Number.isSafeInteger(value)&&value>=0)result[key]=String(value);
  else throw Error('Linked source identity is not lossless; verified relink is required.');
 }
 return {asset_ref:row.asset_ref,source_kind:row.source_kind,sha256:row.sha256,source_stat:result};
}
function sourceIdentities(media){return (media||[]).filter(row=>row.source_kind==='linked').map(row=>({id:row.id,...sourceIdentity(row)}));}

const subset=(o,keys)=>Object.fromEntries(keys.filter(k=>o?.[k]!==undefined).map(k=>[k,o[k]]));
async function putNow(p){
 const generation=scopeGeneration;
 let revision=revisions.get(p.id);
 if(revision===undefined){const created=await rpc('imk_project_create',{name:p.name,fields:{id:p.id}});revision=created.revision;revisions.set(p.id,revision)}
 const cached=serverCopies.get(p.id);
 let current=cached&&cached.revision===revision&&!((eventRevs.get(p.id)||0)>revision)?cached:(await rpc('imk_project_get',{project_id:p.id})).item,rebased=false;remember(current);
 if(current.revision!==revision){
  // Ducky's tools edited this project while the panel was open (new sequence, trimmed clips, linked media).
  // The sequence being edited here wins; every other sequence and media row comes from the server.
  const mine=p.video||{},theirs=current.video||{},seqCur=mine.seqCur||theirs.seqCur;
  const mineSeq=(mine.seqs||[]).find(q=>q.id===seqCur);
  const seqs=(theirs.seqs||[]).map(q=>mineSeq&&q.id===mineSeq.id?mineSeq:q);
  if(mineSeq&&!seqs.some(q=>q.id===mineSeq.id))seqs.push(mineSeq);
  const mediaRows=[...(theirs.media||[])];for(const m of mine.media||[])if(!mediaRows.some(x=>x.id===m.id))mediaRows.push(m);
  p.video={...theirs,...mine,seqs,media:mediaRows,seqCur};
  revision=current.revision;revisions.set(p.id,revision);rebased=true;
 }
 async function change(method,params){
  if(generation!==scopeGeneration)throw Error('Data scope changed during save.');
  const result=await rpc(method,{project_id:p.id,...params,expected_revision:revision,origin_id:origin});
  revision=result.revision??result.item?.revision??revision;revisions.set(p.id,revision);
  if(result.item?.id===p.id){current=result.item;remember(current)}
  return result;
 }
 const raw=p.thumbs||{},target=await encode(subset(raw,artworkKeys),p.id);
 if(p.name!==current.name)await change('imk_project_rename',{name:p.name});
 const variant=raw.vCur||p.vCur||'A';
 if(variant!==(current.thumbs?.vCur||current.vCur||'A'))await change('imk_variant_switch',{variant});
 // The outgoing variant has already been saved by the preceding queued snapshot.
 const sourceId=target.src?.asset_ref,oldId=current.thumbs?.src?.asset_ref;
 // Blank only because its file couldn't be read here: the stored artwork stays, a save never clears it.
 const blank=(mine,stored)=>!mine&&!!stored&&lostAssets.has(stored);
 if(sourceId!==oldId&&!blank(sourceId,oldId)){
  if(sourceId)await change('imk_artwork_source',{asset_id:sourceId,name:target.srcName||'Source artwork'});
  else if(oldId)await change('imk_artwork_clear',{});
 }
 for(const [key,kind]of [['ownArt','art'],['ownLogo','logo']])
  if(target[key]?.asset_ref!==current.thumbs?.[key]?.asset_ref&&!blank(target[key]?.asset_ref,current.thumbs?.[key]?.asset_ref))await change('imk_artwork_override',{kind,asset_id:target[key]?.asset_ref||''});
 if(target.box&&!same(target.box,current.thumbs?.box))await change('imk_artwork_box',{box:target.box});
 if(target.adj&&!same(target.adj,current.thumbs?.adj))await change('imk_artwork_adjust',{adjustments:target.adj});
 const layout=subset(target,['keyBg','threshold','logoPos','logoScaleL','logoScaleP','focalL','focalP','focalLB','lobbyLogo']);
 const changedLayout=Object.fromEntries(Object.entries(layout).filter(([k,v])=>!same(v,current.thumbs?.[k])));
 if(Object.keys(changedLayout).length)await change('imk_artwork_layout',{fields:changedLayout});
 for(let index=0;index<5;index++){
  const confirmed=raw.policy?.[index]===true,previous=current.policy?.[index]===true;
  if(confirmed!==previous)await change('imk_policy_attest',{index,confirmed});
 }
 // A row whose bytes are already stored keeps its asset references; only new local media is uploaded.
 const sourceVideo=p.video||{},saveMedia=(sourceVideo.media||[]).map(row=>{if(row.source_kind!=='linked'&&!row.asset_ref)return row;const clean={...row};delete clean.frames;delete clean.wave;delete clean.blob;delete clean.url;return clean;});
 const video=await encode({...sourceVideo,media:saveMedia},p.id),wanted=video.media||[];
 for(const row of wanted){
  if(row.demo)continue;
  const prior=current.video?.media?.find(m=>m.id===row.id);
  const keys=row.source_kind==='linked'?['name','asset_ref','hue','scenes']:['name','kind','asset_ref','w','h','duration','hue','scenes','frame_refs','wave_ref','vo'];
  const fields=subset(row,keys);
  if(!prior||!same(fields,subset(prior,keys)))await change('imk_media_put',{media_id:row.id,fields});
 }
 for(const row of [...(current.video?.media||[])])if(!wanted.some(m=>m.id===row.id))await change('imk_media_remove',{media_id:row.id});
 // Domain-validated inputs and verified outputs stay authoritative; source video editing state
 // still uses the frozen source-shaped project contract, retaining native probe metadata.
 video.media=wanted.map(row=>row.demo?row:current.video?.media?.find(m=>m.id===row.id)||row);
 const identities=sourceIdentities(video.media);
 video.media=video.media.map(row=>row.source_kind==='linked'?{...row,source_stat:sourceIdentity(row).source_stat}:row);
 const thumbs={...current.thumbs,policy:{...(current.policy||{})},vCur:variant,variants:current.thumbs?.variants||current.variants||{}};
 const savedResult=await change('imk_project_save',{fields:{video,thumbs}});
 const saved=savedResult.item?.id===p.id?savedResult.item:(await rpc('imk_project_get',{project_id:p.id})).item;remember(saved);
 if(saved.revision!==revision||!same(identities,sourceIdentities(saved.video?.media)))throw Error('Saved linked source identity changed; reopen and verify the original before exporting.');
 p.revision=revision;
 // Artwork outputs (the six export images) are rendered in the background after artwork edits
 // (ensureArtwork), never inside a save: a save is a few small writes.
 if(generation!==scopeGeneration)throw Error('Data scope changed during save.');
 // Another writer changed other parts meanwhile: their part comes into the open panel without a reload.
 if(rebased){const id=p.id;setTimeout(()=>{if(app?.state.pid===id)refreshCurrent(true)},0)}
 return p;
}
let artworkEnsure=null,ensureTimer=null;
async function ensureArtwork(c){const pid=c.state.pid;if(!pid||!(c.state.src||(c.state.ownArt&&c.state.ownLogo)))return true;
 if(artworkEnsure?.pid===pid)return artworkEnsure.promise;
 const promise=(async()=>{await chain;if(app!==c||c.state.pid!==pid)return false;
  const variant=c.state.vCur||'A',exports=await rpc('imk_artwork_exports',{project_id:pid,variant});if(exports.count===6)return true;
  const request=await rpc('imk_artwork_render',{project_id:pid,expected_revision:revisions.get(pid),origin_id:origin});
  await artwork(request.executor_event,true);return true})();
 artworkEnsure={pid,promise};try{return await promise}finally{if(artworkEnsure?.promise===promise)artworkEnsure=null}}
function ensureArtworkSoon(c){clearTimeout(ensureTimer);ensureTimer=setTimeout(()=>{if(app!==c||IMK.hidden||!c.state.pid)return;if(c.inflight||c.persistSig?.()!==c.savedSig){ensureArtworkSoon(c);return}ensureArtwork(c).catch(e=>{if(app===c)c.toast('Artwork exports: '+errorSummary(e).message)})},2500)}
async function exportArtwork(c,variant,key){
 if(await c.save()!==true)throw Error('Save the project before downloading.');
 await ensureArtwork(c);
 const result=await rpc('imk_artwork_exports',{project_id:c.state.pid,variant:variant||c.state.vCur||'A'});
 if(result.count!==6)throw Error('Current artwork exports are unavailable; generate and verify all six assets first.');
 const rows=key?result.items.filter(row=>row.key===key):result.items;if(!rows.length)throw Error('Verified artwork asset is unavailable.');
 for(const row of rows){const blob=await download(row.asset_ref),link=document.createElement('a');link.href=url(blob);link.download=row.filename;document.body.appendChild(link);link.click();link.remove();await new Promise(resolve=>setTimeout(resolve,250))}
}
async function variantAction(c,variant,remove=false,quiet=false){
 if(quiet){
  // The panel already shows the variant from its own copy; only the server record follows,
  // queued behind any save so the two never interleave.
  const pid=c.state.pid;
  const next=chain.then(async()=>{mutating=true;try{const result=await rpc('imk_variant_switch',{project_id:pid,variant,expected_revision:revisions.get(pid),origin_id:origin});revisions.set(pid,result.revision);remember(result.item);return true}finally{mutating=false}});
  chain=next.catch(()=>{});return next;
 }
 if(await c.save()!==true)return false;
 await chain;mutating=true;
 try{
  const pid=c.state.pid,result=await rpc(remove?'imk_variant_remove_b':'imk_variant_switch',{project_id:pid,variant,expected_revision:revisions.get(pid),origin_id:origin});
  revisions.set(pid,result.revision);remember(result.item);await linkUp(storedRefs(result.item.thumbs||{})).catch(()=>{});const thumbs=await hydrate(result.item.thumbs||{},pid);
  if(c.state.pid!==pid)return false;
  // Rendered previews come back with the variant: only re-render when it has none yet.
  const rendered=Object.values(thumbs.out||{}).some(Boolean);
  c.loading=true;c.setState({...thumbs,vCur:result.item.vCur||'A',variants:thumbs.variants||result.item.variants||{},policy:result.item.policy||{},submission:null},()=>{c.loading=false;c.serverSynced?.();if(!rendered)c.queue()});
  return true;
 }finally{mutating=false}
}
async function readiness(c){
 const pid=c.state.pid;if(!pid)return null;
 const result=await rpc('imk_submission_readiness',{project_id:pid});
 if(c.state.pid===pid)c.setState({submission:result});
 return result;
}

function put(p){pendingPuts.set(p.id,(pendingPuts.get(p.id)||0)+1);const next=chain.then(async()=>{mutating=true;try{for(let attempt=0;;attempt++){try{return await putNow(p)}catch(e){if(e?.code!=='revision_conflict'||attempt>=3)throw e;if(e.result?.revision!=null)revisions.set(p.id,e.result.revision)}}}finally{mutating=false}});chain=next.catch(()=>{});
 next.catch(()=>{}).finally(()=>{const n=(pendingPuts.get(p.id)||1)-1;if(n>0)pendingPuts.set(p.id,n);else pendingPuts.delete(p.id)});return next}
async function del(id){await chain;const revision=revisions.get(id)??(await rpc('imk_project_get',{project_id:id})).item.revision;await rpc('imk_project_delete',{project_id:id,expected_revision:revision});revisions.delete(id)}
// imk-film (style.css): what is drawn into a video keeps its white and black in every theme.
const colorProbe=document.createElement('span');colorProbe.style.display='none';colorProbe.className='imk-film';document.body.append(colorProbe);
// Asking the page for a colour restyles it, and the preview asks many times per frame: each answer is kept until the theme changes.
const colorCache=new Map();
if(typeof MutationObserver==='function'&&document.documentElement)new MutationObserver(()=>colorCache.clear()).observe(document.documentElement,{attributes:true,attributeFilter:['style','class','data-theme']});
function color(value){if(typeof value!=='string'||(!value.includes('var(')&&!value.includes('color-mix(')))return value;const known=colorCache.get(value);if(known)return known;colorProbe.style.color='';colorProbe.style.color=value;const found=getComputedStyle(colorProbe).color;if(found){if(colorCache.size>400)colorCache.clear();colorCache.set(value,found)}return found}
for(const property of ['fillStyle','strokeStyle','shadowColor']){const d=Object.getOwnPropertyDescriptor(CanvasRenderingContext2D.prototype,property);if(d?.set)Object.defineProperty(CanvasRenderingContext2D.prototype,property,{...d,set(v){d.set.call(this,color(v))}})}
const stop=CanvasGradient.prototype.addColorStop;CanvasGradient.prototype.addColorStop=function(offset,c){return stop.call(this,offset,color(c))};
const tokens=['amber','blue','purple','green','red','yellow'];
function alpha(token,a){return color('color-mix(in srgb, var(--'+token+') '+Math.max(0,Math.min(100,a*100))+'%, transparent)')}
function hue(h,dark=false){const v='var(--'+tokens[Math.round((Number(h)||0)/60)%tokens.length]+')';return dark?color('color-mix(in srgb, '+v+' 24%, var(--bg))'):color(v)}
const renderTasks=new WeakMap();
function render(c,kind='prores',resolution=0){if(c.state.rendering||renderTasks.has(c))return {started:false};const task=renderWork(c,kind,resolution);renderTasks.set(c,task);task.finally(()=>renderTasks.delete(c)).catch(()=>{});return {started:true,completion:task};}
const backgroundActive=job=>['queued','running'].includes(job?.status);
let renderPoll=null,renderPollBusy=false,restoredRenderKey=null,renderPollFailure=null;
function stopRenderPoll(){clearTimeout(renderPoll);renderPoll=null;restoredRenderKey=null}
window.addEventListener('pagehide',stopRenderPoll);
const RENDER_KINDS=['prores','webm','mp4'];
const startedHere=new Set();
function autoSave(c,job){startedHere.delete(job.id);rpc('imk_export_save',{job_id:job.id}).then(r=>{if(app===c){c.setState({savedPath:r.path,savedJob:job.id});c.toast('Saved to '+r.path)}}).catch(e=>{if(app===c){const m=errorSummary(e).message;c.setState({renderError:'Rendered, but not copied to your folder: '+m});c.toast(m)}})}
function applyRenderJob(c,job){if(app!==c||job?.project_id!==c.state.pid||job.sequence_id!==c.state.seqCur||!RENDER_KINDS.includes(job.kind))return;c.setState({renderJob:job,rendering:backgroundActive(job),rProg:job.progress||0,renderError:job.error?.message||(job.status==='failed'?'The export failed. Check the clips and try again.':''),renderFailure:job.error||null});if(job.status==='succeeded'&&startedHere.has(job.id))autoSave(c,job)}
async function pollRender(){
renderPoll=null;if(!app||IMK.hidden)return;
if(renderPollBusy){renderPoll=setTimeout(pollRender,1000);return}
renderPollBusy=true;const c=app,generation=scopeGeneration,pid=c.state.pid,sequence=c.state.seqCur,key=pid+':'+sequence;
try{
if(!pid||!sequence||c.loading||renderTasks.has(c))return;
let job=c.state.renderJob;
if(restoredRenderKey!==key){
const rows=await rpc('imk_render_list',{project_id:pid,limit:200});
const found=(rows.items||[]).find(row=>RENDER_KINDS.includes(row.kind)&&row.sequence_id===sequence);
job=found?(await rpc('imk_render_get',{job_id:found.id})).item:null;
if(app!==c||generation!==scopeGeneration||c.state.pid!==pid||c.state.seqCur!==sequence)return;
restoredRenderKey=key;if(!job)c.setState({renderJob:null,rendering:false,rProg:0,renderError:'',renderFailure:null});
}else if(backgroundActive(job))job=(await rpc('imk_render_get',{job_id:job.id})).item;
if(app===c&&generation===scopeGeneration&&!IMK.hidden)applyRenderJob(c,job);
renderPollFailure=null;
}catch(e){if(app===c&&generation===scopeGeneration&&c.state.pid===pid&&c.state.seqCur===sequence&&!IMK.hidden){const failure=errorSummary(e),signature=key+':'+failure.code+':'+failure.message;if(renderPollFailure!==signature){renderPollFailure=signature;c.setState({renderError:failure.message,renderFailure:failure});c.toast(failure.message)}}}
finally{renderPollBusy=false;if(app&&!IMK.hidden)renderPoll=setTimeout(pollRender,1500)}
}
async function cancelRender(c){const job=c.state.renderJob;if(!backgroundActive(job))return false;try{const result=await rpc('imk_render_cancel',{job_id:job.id});applyRenderJob(c,result.item||(await rpc('imk_render_get',{job_id:job.id})).item);resumeRenderPoll();return true}catch(e){c.toast(errorSummary(e).message);return false}}
function resumeRenderPoll(){clearTimeout(renderPoll);renderPoll=setTimeout(pollRender,0)}
async function renderWork(c,kind='prores',resolution=0){
if(!RENDER_KINDS.includes(kind))throw Error('Unsupported background export format.');
let job=null,operation='native-preflight';const generation=scopeGeneration,pid=c.state.pid,sequence=c.state.seqCur;
const current=()=>app===c&&generation===scopeGeneration&&c.state.pid===pid&&c.state.seqCur===sequence;
c.setState({rendering:true,rProg:0,renderError:'',renderFailure:null,renderJob:null});
// The button never stays on "Rendering 0%": if no persisted job exists after the preflight budget, the attempt is over.
const preflight=setTimeout(()=>{if(current()&&!job){const message='Export did not start within 90 s (save, probe or render context). Try again.';c.setState({rendering:false,renderError:message});c.toast(message)}},90000);
try{
operation='native-save';if(await c.save()!==true){const e=Error('Project save failed. Retry save before exporting.');Object.assign(e,c.lastSaveError||c.state.saveError||{});throw e}
// Persisted export creation/start owns runtime readiness; do not gate it on a separate probe.
if(!current())throw Error('Export project changed before submission.');
mutating=true;
try{
for(const m of c.state.media.filter(m=>['video','audio'].includes(m.kind)&&c.state.clips.some(clip=>clip.mediaId===m.id))){
const r=await rpc('imk_media_probe',{project_id:pid,media_id:m.id,expected_revision:revisions.get(pid),origin_id:origin});
revisions.set(pid,r.revision);const row=r.item.video.media.find(row=>row.id===m.id);if(!row)throw Error('Probed source media is unavailable.');Object.assign(m,row);
}
}finally{mutating=false}
if(!current())throw Error('Export project changed before submission.');
operation='render-context';const frozenProject=(await rpc('imk_project_get',{project_id:pid})).item,frozenSequence=frozenProject.video.seqs.find(s=>s.id===sequence);if(!frozenSequence)throw Error('Saved export sequence is unavailable.');
const savedMedia=frozenProject.video.media||[],exportable=(frozenSequence.clips||[]).filter(clip=>clip.kind==='text'||savedMedia.some(m=>m.id===clip.mediaId&&m.asset_ref));
if(!exportable.length)throw Error('Nothing on this sequence can be exported yet. Drop a recording or add demo footage, wait for processing, then export.');
const render_context=await IMKRenderContext.capture(frozenSequence);
if(!current())throw Error('Export project changed before submission.');
operation='imk_render_create';job=(await rpc(operation,{project_id:pid,sequence_id:sequence,kind,expected_revision:revisions.get(pid),origin_id:origin,render_context,resolution:Number(resolution)||0})).item;clearTimeout(preflight);
if(current())c.setState({renderJob:job});
startedHere.add(job.id);operation='imk_render_background_start';const result=await rpc(operation,{job_id:job.id});
job=result.item;if(result.background!==true||!job?.id)throw Error('Background export did not return a persisted job.');
if(current()){applyRenderJob(c,job);restoredRenderKey=pid+':'+sequence;resumeRenderPoll();c.toast(backgroundActive(job)?(kind==='webm'?'WebM':kind==='mp4'?'MP4':'MOV')+' export started in the background.':job.status==='succeeded'?'Export rendered and verified.':'Export '+job.status+'.')}
return job;
}catch(e){clearTimeout(preflight);if(!e.operation)e.operation=operation;
 // A job the renderer refused must not sit in the queue as "Rendering 0%".
 if(job&&operation==='imk_render_background_start'&&['queued','interrupted'].includes(job.status)){startedHere.delete(job.id);try{job=(await rpc('imk_render_cancel',{job_id:job.id})).item||job}catch(_){}}
 const failure=errorSummary(e);if(current()){c.setState({rendering:backgroundActive(job),renderError:failure.message,renderFailure:failure,renderJob:job});c.toast(failure.message);resumeRenderPoll()}throw e}
}

async function record(c){
if(c.state.recording)return;
let job=null,worker=null,rec=null,heartbeat=null,frame=null,cancelled=false,parts=[];
const executor='panel-'+origin.replaceAll('-','').slice(0,24);
try{
if(!window.MediaRecorder||!HTMLCanvasElement.prototype.captureStream)throw Error('This browser cannot record WebM.');
await fonts();if(await c.save()!==true)throw Error('Project save failed. Retry save before exporting.');
job=(await rpc('imk_render_create',{project_id:c.state.pid,sequence_id:c.state.seqCur,kind:'webm',expected_revision:revisions.get(c.state.pid),origin_id:origin})).item;
job=(await rpc('imk_render_claim',{job_id:job.id,executor,request_sha256:job.request.sha256})).item;
c.setState({recording:true,recProg:0,renderJob:job,exportOpen:false});
const request=job.request,media=await hydrate(request.media),canvas=document.createElement('canvas');canvas.width=request.output.width;canvas.height=request.output.height;
worker=new IMKComponent({});worker.setState=(update,done)=>{worker.state={...worker.state,...(typeof update==='function'?update(worker.state):update)};done?.()};
worker.state={...worker.state,...request.sequence,media,t:request.range.start,playing:false};worker.canvasRef.current=canvas;worker.tNow=request.range.start;
worker.ensureAudio();for(const clip of worker.state.clips){const m=worker.md(clip.mediaId);if(m?.url&&['audio','video'].includes(m.kind)){const e=worker.el(clip,m);if(e.readyState<2)await new Promise((resolve,reject)=>{const timer=setTimeout(()=>reject(Error('Source media did not decode.')),15000);e.addEventListener('loadeddata',()=>{clearTimeout(timer);resolve()},{once:true});e.addEventListener('error',()=>{clearTimeout(timer);reject(Error('Source media cannot be decoded.'))},{once:true})})}}
worker.sync(request.range.start,false);await new Promise(resolve=>setTimeout(resolve,100));worker.draw(request.range.start);if(worker.actx)await worker.actx.resume();
const stream=canvas.captureStream(30),tracks=[...stream.getVideoTracks(),...(worker.dest?worker.dest.stream.getAudioTracks():[])],mime=request.output.mime_candidates.find(m=>MediaRecorder.isTypeSupported(m));if(!mime)throw Error('No supported WebM codec is available.');
rec=new MediaRecorder(new MediaStream(tracks),{mimeType:mime,videoBitsPerSecond:request.output.video_bitrate});
const stopped=new Promise((resolve,reject)=>{rec.onstop=resolve;rec.onerror=()=>reject(Error('WebM encoding failed.'))});rec.ondataavailable=e=>{if(e.data.size)parts.push(e.data)};
let elapsed=0,last=performance.now(),finished=false;
const draw=now=>{if(cancelled||IMK.hidden){cancelled=true;if(rec.state!=='inactive')rec.stop();return}elapsed+=Math.min(.2,(now-last)/1000);last=now;const t=Math.min(request.range.end,request.range.start+elapsed);worker.sync(t,true);worker.draw(t);c.setState({recProg:Math.min(99,elapsed/request.range.duration*100)});if(t>=request.range.end){finished=true;if(rec.state!=='inactive')rec.stop();return}frame=requestAnimationFrame(draw)};
rec.start(request.output.chunk_ms);frame=requestAnimationFrame(draw);
heartbeat=setInterval(async()=>{try{const state=(await rpc('imk_render_get',{job_id:job.id})).item;if(state.cancel_requested||state.status!=='running'){cancelled=true;rec.state!=='inactive'&&rec.stop();return}await rpc('imk_render_progress',{job_id:job.id,executor,attempt_token:job.attempt_token,progress:Math.min(95,elapsed/request.range.duration*95),phase:'rendering'})}catch(e){cancelled=true;rec.state!=='inactive'&&rec.stop()}},10000);
await stopped;clearInterval(heartbeat);heartbeat=null;cancelAnimationFrame(frame);
if(cancelled||!finished)throw Error('WebM recording was interrupted; partial bytes were discarded.');
const blob=new Blob(parts,{type:'video/webm'});parts=[];await rpc('imk_render_progress',{job_id:job.id,executor,attempt_token:job.attempt_token,progress:96,phase:'uploading'});
const aid=await upload(job.project_id,blob,'sequence.webm');
await rpc('imk_render_progress',{job_id:job.id,executor,attempt_token:job.attempt_token,progress:99,phase:'verifying'});
const preview=url(blob);c.setState({recUrl:preview,recAsset:aid,recording:false,recProg:100});
try{job=(await rpc('imk_render_complete',{job_id:job.id,executor,attempt_token:job.attempt_token,asset_id:aid})).item;c.setState({renderJob:job});c.toast('WebM rendered and verified.')}catch(e){await rpc('imk_render_fail',{job_id:job.id,executor,attempt_token:job.attempt_token,code:'artifact_invalid'}).catch(()=>{});c.setState({renderError:e.message});c.toast('WebM bytes saved; verification unavailable. This is a review copy, not a verified export.')}
}catch(e){if(job?.attempt_token)await rpc('imk_render_fail',{job_id:job.id,executor,attempt_token:job.attempt_token,code:cancelled?'interrupted':'render_failed'}).catch(()=>{});c.setState({recording:false,recProg:0,renderError:e.message});c.toast(e.message)}
finally{clearInterval(heartbeat);cancelAnimationFrame(frame);if(rec?.state!=='inactive')try{rec?.stop()}catch(e){}Object.values(worker?.pool||{}).forEach(e=>{e.pause();e.removeAttribute('src');e.load()});worker?.actx?.close();parts=[]}
}

const artworkRunning=new Set();
const stable=v=>JSON.stringify(v,(k,x)=>x&&typeof x==='object'&&!Array.isArray(x)?(typeof x.asset_ref==='string'?x.asset_ref:Object.fromEntries(Object.keys(x).sort().map(key=>[key,x[key]]))):x);
async function artwork(event,background=false){
if(artworkRunning.has(event.job_id))return;
artworkRunning.add(event.job_id);const generation=scopeGeneration;
try{
await fonts();
const worker=new IMKComponent({});worker.setState=(update,done)=>{worker.state={...worker.state,...(typeof update==='function'?update(worker.state):update)};done?.()};
await linkUp(storedRefs(event.request.thumbs||{})).catch(()=>{});worker.state={...worker.state,...await hydrate(event.request.thumbs,event.project_id)};
if(worker.state.overlays?.length)throw Error('Artwork overlays require the registered overlay compositor; outputs were not committed.');
let out=null,crops=null,contrast=null;
// The panel's own previews are the same canvas code: when they were rendered from exactly this
// artwork, upload them instead of rendering all six images again.
const local=app&&app.state.pid===event.project_id&&app.outFor&&app.outFor===app.artSig?.(app.state)?app.state:null;
if(local&&['landLogo','landArt','portLogo','portArt','logo','lobby','preview'].every(k=>typeof local.out?.[k]==='string'&&local.out[k].startsWith('data:image/'))){try{const mine=await encode(subset(local,artworkKeys),event.project_id);if(stable(mine)===stable(subset(event.request.thumbs,artworkKeys))){out=local.out;crops=local.crops;contrast=local.contrast}}catch(_){}}
if(!out){await worker.renderAll();if(worker.state.artworkError)throw Error(worker.state.artworkError);out=worker.state.out;crops=worker.state.crops;contrast=worker.state.contrast}
const outputs={};
for(const key of ['landLogo','landArt','portLogo','portArt','logo','lobby','preview']){
if(generation!==scopeGeneration)throw Error('Data scope changed during artwork rendering.');
if(typeof out?.[key]!=='string'||!out[key].startsWith('data:image/'))throw Error('Source artwork canvas did not produce '+key+'.');
outputs[key]=await upload(event.project_id,dataBlob(out[key]),key);
}
const known=revisions.get(event.project_id)??(await rpc('imk_project_get',{project_id:event.project_id})).item.revision;
const result=await rpc('imk_artwork_complete',{job_id:event.job_id,outputs,crops,contrast,expected_revision:known,origin_id:origin});
revisions.set(event.project_id,result.revision);remember(result.item);
// The images are already in memory: nothing is downloaded again.
if(app?.state.pid===event.project_id&&same(subset(app.state,artworkKeys),subset(worker.state,artworkKeys))){app.loading=true;app.setState({out,crops,contrast,policy:result.item.policy||app.state.policy},()=>{app.loading=false});if(!background)app.toast('Artwork outputs saved and checked.')}
}catch(e){if(!background)app?.toast(e.message);throw e}
finally{artworkRunning.delete(event.job_id)}
}
/* Visual cut detection on the linked originals this sequence uses. ffmpeg's scene filter
   finds frame changes; it never judges content, so GA safety stays a manual attestation. */
async function analyze(c,mediaIds=null){
 const pid=c.state.pid,generation=scopeGeneration;
 if(!pid||c.state.analyzing)return false;
 if(await c.save()!==true){c.toast('Save the project before analysing.');return false}
 const current=()=>app===c&&generation===scopeGeneration&&c.state.pid===pid;
 const ready=c.state.media.filter(m=>m.kind==='video'&&m.source_kind==='linked'&&m.ingest_status==='ready'&&Number.isFinite(m.duration)&&m.duration>0);
 const used=ready.filter(m=>c.state.clips.some(cl=>cl.mediaId===m.id));
 // A long recording with nothing on the timeline yet is sampled in twelve 90 s windows
 // spread across its length; the strongest cuts become the shot pool for the AI cut.
 const longUnused=ready.filter(m=>!used.includes(m)&&m.duration>1200);
 const targets=Array.isArray(mediaIds)?ready.filter(m=>mediaIds.includes(m.id)):used.length?used:longUnused.length?longUnused:ready.filter(m=>m.duration<=1200);
 if(!targets.length){c.toast('Add a processed video first.');return false}
 c.setState({analyzing:true,aProg:0,aStage:'Analyzing footage'});
 const analyse=async(m,start,end,label,base,weight)=>{
   const span=(end||m.duration)-start;
   const started=await rpc('imk_shots_start',{project_id:pid,media_id:m.id,threshold:.3,start,end});
   let job=started.item;
   while(current()&&['queued','running'].includes(job?.status)){
    await new Promise(resolve=>setTimeout(resolve,1000));
    if(!current())break;
    job=(await rpc('imk_shots_get',{job_id:job.id})).item;
    const done=Math.max(0,(job?.processed_seconds||0)-start);
    c.setState({aStage:label,aProg:Math.min(99,Math.round(base+weight*done/Math.max(.001,span)))});
   }
   if(!current())return null;
   if(job?.status!=='completed')throw Error(job?.error||'Scene analysis did not complete.');
   return job.result?.cuts||[];
 };
 const toScenes=(lo,hi,cuts,idBase)=>{const inside=cuts.filter(q=>q.seconds>lo+.25&&q.seconds<hi-.25),edges=[lo,...inside.map(q=>q.seconds),hi],scenes=[];
  for(let i=0;i<edges.length-1;i++){const a=edges[i],b=edges[i+1];if(b-a<.25)continue;const score=i===0?.5:Math.min(1,inside[i-1].score);scenes.push({id:idBase+scenes.length,start:a,end:b,tag:'Scene',score:Math.round(score*100),flag:null})}
  return scenes};
 try{
  for(const m of targets){
   let scenes=[];
   if(longUnused.includes(m)){
    const windows=12,len=90,step=(m.duration-len)/(windows-1);
    for(let w=0;w<windows;w++){
     const start=Math.max(0,Math.round(w*step)),end=Math.min(m.duration,start+len);
     const cuts=await analyse(m,start,end,'Sampling '+m.name+' · window '+(w+1)+'/'+windows,w*100/windows,100/windows);
     if(cuts===null)return false;
     scenes=scenes.concat(toScenes(start,end,cuts,scenes.length));
    }
   }else{
    const mine=c.state.clips.filter(cl=>cl.mediaId===m.id);
    let start=mine.length?Math.max(0,Math.min(...mine.map(cl=>cl.in||0))):0,end=mine.length?Math.min(m.duration,Math.max(...mine.map(cl=>cl.out||0))):0;
    if(m.duration<=600){start=0;end=0}
    else if(mine.length){start=Math.max(0,start-5);end=Math.min(m.duration,end+5)}
    const cuts=await analyse(m,start,end,'Analyzing '+m.name,0,100);
    if(cuts===null)return false;
    scenes=toScenes(start,end||m.duration,cuts,0);
   }
   c.setState(s=>({media:s.media.map(x=>x.id===m.id?{...x,scenes}:x)}));
  }
  if(await c.save()!==true)throw Error('Scene rows could not be saved.');
  c.toast('Scene analysis done: visual cuts only, no content judgement.');
  return true;
 }catch(e){if(current())c.toast(errorSummary(e).message);return false}
 finally{if(current())c.setState({analyzing:false,aProg:0,aStage:''})}
}
function watchLinkedRow(row,pid){watchLinked(row,pid)}
async function duplicate(p){const r=await rpc('imk_project_duplicate',{project_id:p.id,name:p.name+' copy'});revisions.set(r.item.id,r.revision);return hydrate(r.item,r.item.id)}
let listTimer=null,currentTimer=null,currentRunning=false,currentAgain=false;
function scheduleList(){clearTimeout(listTimer);listTimer=setTimeout(()=>refreshList().catch(e=>app?.toast(errorSummary(e).message)),400)}
function scheduleCurrent(force=false,ms=300){clearTimeout(currentTimer);currentTimer=setTimeout(()=>refreshCurrent(force),ms)}
async function refreshList(){const c=app;if(!c)return;const rows=await all();if(app!==c)return;c.setState({projects:rows});if(c.state.pid&&!rows.some(p=>p.id===c.state.pid)){c.loading=true;c.setState({pid:null,tab:'home'},()=>{c.loading=false})}}
// Someone else (an AI agent, another window, the ingest worker) changed the open project: the change
// is merged into what is on screen, the panel keeps its tab, playhead and history, and nothing is saved back.
async function refreshCurrent(force=false){const c=app;if(!c||!c.state.pid||(window.IMKAcceptance?.running||window.IMKAudioReference?.running))return;
 if(currentRunning){currentAgain=true;return}
 if(mutating||c.loading||c.inflight){scheduleCurrent(force,500);return}
 const pid=c.state.pid,generation=scopeGeneration;
 if(!force&&!((eventRevs.get(pid)||0)>(revisions.get(pid)||0)))return;
 currentRunning=true;
 try{const p=await get(pid,true);if(app!==c||c.state.pid!==pid||generation!==scopeGeneration)return;if(c.inflight||mutating){currentAgain=true;return}c.mergeServer(p);later(c,p)}
 catch(e){if(app===c)c.toast(errorSummary(e).message)}
 finally{currentRunning=false;if(currentAgain){currentAgain=false;scheduleCurrent(true,400)}}}
function onProjectChanged(e){if(!app||(window.IMKAcceptance?.running||window.IMKAudioReference?.running))return;
 const pid=e.project_id;if(pid&&e.revision!=null)eventRevs.set(pid,Math.max(eventRevs.get(pid)||0,e.revision));
 if(e.origin_id&&e.origin_id===origin)return;
 scheduleList();
 if(!pid||e.deleted||pid!==app.state.pid)return;
 if(e.revision!=null&&e.revision<=(revisions.get(pid)||0))return;
 scheduleCurrent()}
async function refresh(event){if(!app)return;await refreshList();if(app?.state.pid)await refreshCurrent(true)}
/* A teammate's changes synced into the same copy (UEFN Ducky team sync, reason "synced"): merge them into the
 open project and the list, never close it. Only a real switch (reason "switched", or an older Ducky with no
 reason) starts over. keys: what changed; this PC's own qa.* items never sync. The app's own push of that name
 (it lists "plugins": every sync round, lock and mode change, other plugins' too) is not for panels: ignored. */
function teamSynced(e){if(!app)return;const keys=Array.isArray(e.keys)?e.keys:null;if(keys&&!keys.some(k=>!String(k).startsWith('qa.')))return;refresh(e).catch(err=>app?.toast(errorSummary(err).message))}
window.addEventListener('message',async ev=>{if(ev.source&&ev.source!==parent||ev.data?.channel!==channel)return;const d=ev.data;if(pending.has(d.id)){const p=pending.get(d.id);clearTimeout(p.timer);pending.delete(d.id);d.ok?p.resolve(d.result):p.reject(Error(d.error||'Ducky bridge error'));return}const e=d.event;if(!e)return;if(e.type==='live.state'){IMK.live=!!e.on;if(IMK.live)app?.liveCatchUp?.()}if(e.type==='live.shared')app?.liveShared?.(e);if(e.type==='panel.visibility'){if(typeof e.visible!=='boolean')return;IMK.hidden=!e.visible;if(IMK.hidden){stopRenderPoll();app?.pause('quiet');cancelAnimationFrame(app?.raf)}else if(app){app.last=performance.now();app.loop();resumeRenderPoll()}}if(e.type==='plugin_scope_changed'&&e.reason==='synced')teamSynced(e);else if(e.type==='plugin_scope_changed'&&!Array.isArray(e.plugins)){cancelUploads();stopRenderPoll();scopeGeneration++;app?.pause('quiet');if(app){app.loading=true;app.setState({pid:null,tab:'home',projects:[],saveState:''});clearTimeout(app.st);app.loading=false}pickedPreviews.clear();revisions.clear();assets.clear();links.clear();linkIds.clear();ownUris.clear();previewCache.clear();hydratedCache.clear();uploads.clear();uriUploads.clear();urls.forEach(u=>URL.revokeObjectURL(u));urls.clear();refresh({})}if(e.type==='appearance_theme'){const vars=JSON.stringify(e.vars||{});colorCache.clear();if(vars!==lastTheme){const first=!lastTheme;lastTheme=vars;if(!first&&app){app.queue();app.draw(app.tNow||0)}}}if(e.type==='imk_project_changed')onProjectChanged(e);if(e.type==='imk_job_changed'&&app&&!IMK.hidden){resumeRenderPoll()}if(e.type==='imk_action'&&(e.action||e.payload?.action)==='artwork.render'){const action=e.action?e:e.payload;const job=await rpc('imk_artwork_job_get',{job_id:action.job_id}).catch(()=>null);if(job?.item?.origin_id!==origin)await artwork(action).catch(error=>app?.toast(error.message));return}if(e.type==='imk_action'&&app){await refresh(e);if(e.payload?.tab)app.setState({tab:e.payload.tab})}});
/* AI jobs run as a Ducky agent chat the person watches (imk_agent_start opens and shows it). The panel
   keeps a small status: working, then finished, and merges what the agent changed. */
let agentTimer=null;
async function agentStart(c,opts={}){const pid=c.state.pid;if(!pid)throw Error('Open a project first.');
 if(await c.save()!==true)throw Error('Save the project first.');
 const r=await rpc('imk_agent_start',{project_id:pid,job:opts.job||'',brief:opts.brief||null,sequence_id:opts.sequence_id||'',model:opts.model||'',checks:opts.checks||null,name:opts.name||'',gateway_id:opts.gateway_id||''});
 const run={...r.item,running:true};if(app===c&&c.state.pid===pid){c.setState({agentRun:run});agentWatch(c,run)}return run}
function agentWatch(c,run){clearTimeout(agentTimer);
 const tick=async()=>{if(app!==c||c.state.agentRun?.chat_id!==run.chat_id)return;if(IMK.hidden){agentTimer=setTimeout(tick,4000);return}
  try{const st=await rpc('imk_agent_status',{chat_id:run.chat_id});
   if(app===c&&c.state.agentRun?.chat_id===run.chat_id&&!st.running){c.setState(s=>({agentRun:{...s.agentRun,running:false,finished:Date.now()}}));refreshCurrent(true).then(()=>c.agentFinished?.(run)).catch(()=>c.agentFinished?.(run));return}}
  catch(e){}
  agentTimer=setTimeout(tick,3000)};
 agentTimer=setTimeout(tick,3000)}
const agentOpen=c=>{const id=c.state.agentRun?.chat_id;return id?rpc('imk_agent_open',{chat_id:id}):null};
async function agentStop(c){const id=c.state.agentRun?.chat_id;if(!id)return;await rpc('imk_agent_stop',{chat_id:id}).catch(()=>null);c.setState(s=>({agentRun:s.agentRun?{...s.agentRun,running:false,stopped:true,finished:Date.now()}:null}))}
async function fonts(){if(!window.IMKFontsReady)throw Error('Bundled content fonts are unavailable.');await window.IMKFontsReady;if(window.IMKFontError)throw Error(window.IMKFontError);IMK.fontsReady=true;return true}
window.IMK={errorSummary,fonts,fontsReady:false,host,rpc,origin,hidden:false,live:false,projects:{all,get,later,put,del,duplicate,variant:variantAction,idle:()=>chain,pending:pid=>pendingPuts.has(pid),refresh:refreshCurrent,warm:warmSoon},assets:{upload,download,hydrate,encode,get cancellationEpoch(){return uploadEpoch}},trailer:{plan:trailerPlan,build:trailerBuild,models:trailerModels,draft:trailerDraft},agent:{start:agentStart,open:agentOpen,stop:agentStop},voice:{voices:voiceVoices,generate:voiceGenerate,save:voiceSave,writeLines,builtinLines},media:{demo:demoMedia,pick:pickMedia,watch:watchLinkedRow,dropped:droppedMedia,link:linkMedia},artwork:{download:exportArtwork,ensure:ensureArtwork,ensureSoon:ensureArtworkSoon},readiness,jobs:{render,cancel:cancelRender,analyze,record},color,alpha,hue,attach(c){app=c;resumeRenderPoll();window.IMKBoot?.mark('react-mounted');window.IMKDiagnostics?.attach(c);window.IMKGolden?.attach(c);fonts().then(()=>{if(app===c){c.forceUpdate();c.queue();c.draw(c.tNow||0)}}).catch(e=>c.toast(e.message));host('plugin.subscribe',{types:['imk_project_changed','imk_job_changed','imk_action','imk_qa_request','panel.visibility','imk_motion_frames']}).catch(e=>c.toast(e.message))},detach(c){stopRenderPoll();cancelUploads();window.IMKDiagnostics?.detach(c);window.IMKGolden?.detach(c);if(app===c)app=null;urls.forEach(u=>URL.revokeObjectURL(u));urls.clear()}};
})();
