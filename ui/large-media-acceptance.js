/* Live owned-fixture responsiveness proof; no original bytes enter a Blob. */
window.IMKLargeMediaAcceptance=async function(c,input,project,helpers){
if(project.name!=='TEST - Large media responsiveness'||IMK.hidden)throw Error('Visible owned large-media fixture required.');
const {pause,exportFlow,artifactPlayback}=helpers, phases=[];
const wait=async(fn,label,ms=180000)=>{const end=performance.now()+ms;while(performance.now()<end){if(fn())return;await pause(50)}throw Error(label+' timed out')};
async function phase(name,fn){
 const gaps=[],start=performance.now();let last=start,visible=true;
 const timer=setInterval(()=>{const now=performance.now();gaps.push(now-last);last=now;visible=visible&&!IMK.hidden},50);
 let result;try{result=await fn()}finally{gaps.push(performance.now()-last);clearInterval(timer);phases.push({name,elapsed_ms:performance.now()-start,ticks:gaps.length,max_gap_ms:Math.max(...gaps),visible,result})}
 return result;
}
try{
await c.openProject(project);await wait(()=>!c.loading,'open');await new Promise(r=>c.setState({tab:'video',lOpen:true,lTab:'media',rOpen:false},r));
let media;
await phase('picker-and-ingest',async()=>{
 const before=new Set(c.state.media.map(m=>m.id)),defs=IMKTemplate.diagnostics().definitions.filter(d=>d.binding.trim()==='{{ bk.onPick }}').map(d=>d.templateId);
 const button=[...document.getElementById('imk-root').querySelectorAll('[data-dc-tpl]')].find(el=>defs.includes(el.getAttribute('data-dc-tpl'))&&el.getBoundingClientRect().width>0);
 if(!button){const error=Error('Actual picker control unavailable.');error.debug={state:{tab:c.state.tab,lOpen:c.state.lOpen,lTab:c.state.lTab,rOpen:c.state.rOpen,width:window.innerWidth,pid:c.state.pid},definitions:IMKTemplate.diagnostics().definitions.filter(d=>d.binding.includes('onPick')),controls:[...document.getElementById('imk-root').querySelectorAll('[data-dc-tpl]')].filter(el=>defs.includes(el.getAttribute('data-dc-tpl'))).map(el=>({tag:el.tagName,id:el.getAttribute('data-dc-tpl'),width:el.getBoundingClientRect().width,text:el.textContent.slice(0,100)}))};throw error;}button.click();
 await wait(()=>c.state.media.some(m=>!before.has(m.id)),'picker');
 media=c.state.media.find(m=>!before.has(m.id));
 await wait(()=>{media=c.state.media.find(m=>m.id===media.id);return media?.metadata_verified&&media.ingest_status==='ready'&&media.proxy_asset_ref},'ingest',300000);
 if(media.source_kind!=='linked'||media.blob||Number(media.source_stat?.size)<=2147483648)throw Error('Large original was not linked.');
 return {media_id:media.id,asset_ref:media.asset_ref,ingest_job_id:media.ingest_job_id,size:Number(media.source_stat.size),sha256:media.sha256,blob_absent:!media.blob,proxy_asset_ref:media.proxy_asset_ref};
});
c.placeMedia(media,c.mainId(),0);await wait(()=>c.state.clips.some(x=>x.mediaId===media.id),'placement');
const clip=c.state.clips.find(x=>x.mediaId===media.id);
await phase('mounted-preview-scrub',async()=>{
 const observations=[];
 for(const target of [.1,15,29.9]){
 const start=performance.now();c.seek(target);
 await wait(()=>{const e=c.pool[clip.id];return e?.readyState>=2&&!e.seeking&&Math.abs(e.currentTime-target)<=.05},'actual preview seek');
 c.draw(target);const e=c.pool[clip.id];observations.push({target,current:e.currentTime,elapsed_ms:performance.now()-start,width:e.videoWidth,height:e.videoHeight,actual_preview:true});
 }
 return observations;
});
c.setClip(clip.id,{in:28,out:30,start:0});await wait(()=>c.state.clips.find(x=>x.id===clip.id)?.in===28,'trim');
if(await c.save()!==true)throw Error('Near-end trim save failed.');await IMK.projects.idle();
const exported=await phase('segment-export',async()=>{
 const start=await exportFlow(input);let job;
 const end=performance.now()+300000;
 while(performance.now()<end){job=(await IMK.rpc('imk_render_get',{job_id:start.job_id})).item;if(['succeeded','failed','cancelled','interrupted'].includes(job.status))break;await pause(100)}
 if(job?.status!=='succeeded'||job.request.range.duration!==2)throw Error('Near-end segment export failed.');
 return {job_id:job.id,output:job.outputs[0],range:job.request.range};
});
const job=(await IMK.rpc('imk_render_get',{job_id:exported.job_id})).item;
const playback=await artifactPlayback(job);
return {ok:phases.every(p=>p.max_gap_ms<500&&p.visible)&&playback.ok,project_id:project.id,panel_instance:IMK.origin,phases,playback,threshold_ms:500};
}catch(error){return {ok:false,error:error.message,debug:error.debug||null,phases,project_id:project.id,panel_instance:IMK.origin};}
};
