// ui/delivery.js: a row per place, one click for every file, a failed one alone again, and warnings that open their frame.
const assert=require('assert'),fs=require('fs'),panel=require('./panel-code.cjs');
const src=fs.readFileSync(__dirname+'/../../ui/delivery.js','utf8');
const place=(id,label,presets,group='social')=>({id,label,presets,group});
const PLACES=[place('tiktok','TikTok',['vertical']),place('youtube_shorts','Shorts',['vertical']),place('youtube','YouTube',['landscape_1080']),place('instagram_feed','Instagram feed',['feed_portrait']),place('x','X',['square']),place('vimeo','Vimeo',['landscape_1080']),place('epic_discover','Discover',['epic_discover'],'epic'),place('kick_live','Kick',[],'live')];
const preset=(id,aspect,width,height,kind='mp4')=>({id,aspect,width,height,kind,exportable:true});
const PRESETS=[preset('vertical','9:16',1080,1920),preset('landscape_1080','16:9',1920,1080),preset('feed_portrait','4:5',1080,1350),preset('square','1:1',1080,1080),preset('epic_discover','16:9',1920,1080,'prores')];
const lanes=[{id:'T'},{id:'V1',main:true}],clip=(id,start,len,more={})=>({id,mediaId:'m',track:'V1',start,in:0,out:len,speed:1,...more});
const seq=(id,aspect,clips=[clip(id+'1',0,20)])=>({id,name:id,aspect,clips,lanes,inPt:null,outPt:null,vMode:'trailer'});
const tick=()=>new Promise(r=>setImmediate(r)),settle=async()=>{for(let i=0;i<30;i++)await tick()};
const nothing=()=>({findings:[]});

function make({check=nothing,refuse=()=>false,kept={rows:[],jobs:{}}}={}){
  const calls=[],jobs=[],timers=[],fits={},store={...kept},seqs=[seq('wide','16:9'),seq('tall','9:16'),seq('feed','4:5'),seq('box','1:1'),seq('wide2','16:9')];
  const item={revision:7,video:{seqs,media:[{id:'m',kind:'video',fps:'60/1'}]}};
  const c={state:{tab:'submit',pid:'p',projName:'Driving',seqCur:'wide',media:item.video.media,out:{}},seeks:[],saves:0,seqList:()=>seqs,setState(v,then){Object.assign(this.state,typeof v==='function'?v(this.state):v);then?.()},async save(){this.saves++;return true},switchSeq(id){this.state.seqCur=id},pause(){},seek(t){this.seeks.push(t)}};
  const rpc=async(name,p)=>{calls.push([name,p]);
    if(name==='imk_delivery_places')return{places:PLACES};if(name==='imk_delivery_presets')return{presets:PRESETS};
    if(name==='imk_delivery_rows'){if(p.rows){store.rows=p.rows;store.jobs=p.jobs}return{rows:store.rows,jobs:store.jobs}}
    if(name==='imk_delivery_check')return check(p.place,p.facts);if(name==='imk_project_get')return{item};
    if(name==='imk_render_create'){if(refuse(p))throw Error('Confirm every rule first.');const j={id:'j'+(jobs.length+1),status:'queued',progress:0,p};jobs.push(j);return{item:{id:j.id}}}
    if(name==='imk_render_background_start')return{background:true};if(name==='imk_render_list')return{items:jobs.map(j=>({...j}))};
    if(name==='imk_render_cancel'){jobs.find(j=>j.id===p.job_id).status='cancelled';return{}}
    if(name==='imk_delivery_fit'){const id=p.job_id+'-'+p.fps+'-'+p.video_bitrate;if(!fits[id]||fits[id].status==='failed')fits[id]={id,status:'queued',progress:0,name:p.filename};return{item:{...fits[id]}}}
    if(name==='imk_delivery_fit_get'){const f=fits[p.fit_id];if(!f)throw Error('This file is not being made.');if(p.cancel)f.status='cancelled';return{item:{...f}}}
    if(name==='imk_export_save')return{path:'out/'+p.filename+'.mp4',size:5000000};if(name==='imk_export_reveal')return{};throw Error('unexpected '+name)};
  const window={},IMK={rpc,hidden:false,errorSummary:e=>({message:e.message})};
  new Function('window','IMK','IMKRenderContext','setTimeout','clearTimeout',src)(window,IMK,{capture:async q=>({of:q.id})},f=>(timers.push(f),timers.length),()=>{});
  const D=window.IMKDelivery;return{D,c,calls,jobs,fits,seqs,store,IMK,dl:()=>D.vals(c).dl,next:async()=>{timers.pop()();await settle()},made:()=>calls.filter(x=>x[0]==='imk_render_create').map(x=>x[1])};
}
const add=async(t,...ids)=>{for(const id of ids){const all=t.dl().groups.flatMap(g=>g.places);all.find(p=>p.label===PLACES.find(q=>q.id===id).label).toggle()}t.dl();await settle()};

(async()=>{
  // Five rows, one click: every place gets its shape, and all five are queued.
  let t=make();t.dl();await settle();assert.ok(t.dl().empty);assert.ok(!t.dl().groups.flatMap(g=>g.places).some(p=>p.label==='Kick'),'a live service is no file');
  await add(t,'tiktok','youtube','instagram_feed','x','epic_discover');let d=t.dl();assert.equal(d.rows.length,5);assert.equal(d.exportLabel,'Export 5 files');
  d.exportAll();d.exportAll();await settle();const made=t.made();assert.equal(made.length,5,'one click, five files');assert.equal(t.c.saves,1);
  assert.deepEqual(made.map(m=>[m.sequence_id,m.kind,m.resolution]),[['tall','mp4',1080],['wide','mp4',1080],['feed','mp4',1080],['box','mp4',1080],['wide','prores',1080]]);
  assert.ok(made.every(m=>m.expected_revision===7&&m.render_context.of===m.sequence_id));assert.ok(t.dl().rows.every(r=>r.state==='Waiting'&&r.canStop));
  // Progress, the finished file with its name, and one failure that is tried again alone.
  t.jobs[0].status='running';t.jobs[0].progress=40;await t.next();assert.equal(t.dl().rows[0].state,'Rendering 40%');
  t.jobs.forEach((j,i)=>{j.status=i===2?'failed':'succeeded';if(i===2)j.error={message:'Encoder stopped.'}});await t.next();t.dl();await settle();d=t.dl();
  assert.deepEqual(d.rows.map(r=>r.state),['Done','Done','Failed','Done','Done']);assert.equal(d.rows[2].error,'Encoder stopped.');assert.ok(d.rows[0].meta.includes('5.0 MB'));
  assert.equal(t.calls.find(x=>x[0]==='imk_export_save')[1].filename,'Driving_tall_1080x1920');
  assert.equal(d.exportLabel,'Export 1 file');assert.equal(d.rows[2].exportLabel,'Try again');d.rows[2].exportOne();await settle();assert.equal(t.made().length,6);assert.equal(t.made()[5].sequence_id,'feed');
  // An edit after the export says so and can be exported again.
  t.seqs[1].clips=[clip('new',0,10)];t.dl();await settle();assert.equal(t.dl().rows[0].state,'Changed since the export');assert.equal(t.dl().rows[0].exportLabel,'Export again');

  // Places that take the same file share one export; a changed resolution makes its own.
  t=make();t.dl();await settle();await add(t,'tiktok','youtube_shorts');assert.equal(t.dl().exportLabel,'Export 1 file');
  t.dl().rows[1].onLines({target:{value:'720'}});t.dl();await settle();assert.equal(t.dl().exportLabel,'Export 2 files');assert.equal(t.store.rows[1].resolution,720);assert.ok(t.dl().rows[1].sizes.some(o=>o.label==='720×1280'));

  // A frame rate and bitrate of its own: one export for both rows, then a second pass for the row that asks for it.
  t=make();t.dl();await settle();await add(t,'tiktok','youtube_shorts');let own=t.dl().rows[1];assert.deepEqual(own.rates.map(o=>o.v),['0','24','25','30','50'],'never more than the recording has');
  own.onFps({target:{value:'30'}});t.dl().rows[1].onBits({target:{value:'8000000'}});t.dl();await settle();assert.deepEqual(t.store.rows[1],{place:'youtube_shorts',sequence_id:'tall',kind:'mp4',resolution:1080,fps:30,video_bitrate:8000000});
  const asked=t.calls.filter(x=>x[0]==='imk_delivery_check').pop()[1].facts;assert.deepEqual([asked.fps,asked.video_bitrate],[30,8000000]);
  assert.equal(t.dl().exportLabel,'Export 2 files');t.dl().exportAll();await settle();assert.equal(t.made().length,1,'one export serves both');
  t.jobs[0].status='succeeded';await t.next();t.dl();await settle();assert.equal(t.dl().rows[0].state,'Done');assert.equal(t.dl().rows[1].state,'Waiting');
  const fit=t.fits['j1-30-8000000'];assert.equal(fit.name,'Driving_tall_1080x1920');fit.status='running';fit.progress=50;await t.next();assert.equal(t.dl().rows[1].state,'Finishing 50%');
  Object.assign(fit,{status:'failed',error:'Disk is full.'});await t.next();t.dl();await settle();assert.equal(t.dl().rows[1].error,'Disk is full.');assert.equal(t.dl().rows[0].state,'Done');
  t.dl().rows[1].exportOne();await settle();assert.equal(t.made().length,1,'only the second pass runs again');Object.assign(t.fits['j1-30-8000000'],{status:'succeeded',path:'out/a.mp4',size:3000000});await t.next();t.dl();await settle();
  assert.equal(t.dl().rows[1].state,'Done');assert.ok(t.dl().rows[1].meta.includes('3.0 MB'));assert.equal(t.dl().exportLabel,'All exported');
  t.dl().rows[1].reveal();await settle();assert.equal(t.calls.filter(x=>x[0]==='imk_export_reveal').pop()[1].path,'out/a.mp4');
  t.dl().rows[1].onKind({target:{value:'prores'}});t.dl();await settle();assert.deepEqual(t.store.rows[1],{place:'youtube_shorts',sequence_id:'tall',kind:'prores',resolution:1080});assert.equal(t.dl().rows[1].own,false);
  // Stopping one of two rows that wait for the same export does not take it from the other.
  t=make();t.dl();await settle();await add(t,'tiktok','youtube_shorts');t.dl().rows[1].onFps({target:{value:'30'}});t.dl();await settle();t.dl().exportAll();await settle();t.dl().rows[1].stop();await settle();
  assert.deepEqual(t.dl().rows.map(r=>r.state),['Waiting','Stopped']);assert.equal(t.jobs[0].status,'queued');

  // One file that cannot start leaves the others alone.
  t=make({refuse:p=>p.kind==='prores'});t.dl();await settle();await add(t,'epic_discover','x');t.dl().exportAll();await settle();d=t.dl();assert.equal(d.rows[0].state,'Failed');assert.equal(d.rows[0].error,'Confirm every rule first.');assert.equal(d.rows[1].state,'Waiting');
  d.rows[1].stop();await settle();t.dl();assert.equal(t.dl().rows[1].state,'Stopped');

  // A broken rule keeps the row back; the warning opens the exact frame of the right video.
  const findings=[{rule:'overlays_is',field:'overlays',severity:'block',message:'No words.',confirmed:false,source:'https://example.com/rule'},{rule:'duration_max',field:'duration',value:15,severity:'block',message:'Too long.'},{rule:'timer',field:'',severity:'suggestion',message:'Timer cropped.',t:7.2},{rule:'look',field:'',severity:'review',message:'Look at the cover.'}];
  t=make({check:()=>({findings})});t.seqs[1].clips.push({id:'title',kind:'text',track:'T',text:'Hi',start:2,in:0,out:3,speed:1});t.dl();await settle();await add(t,'tiktok');d=t.dl();const r=d.rows[0];
  assert.equal(r.state,'Fix first');assert.ok(d.cantExport&&!r.canExport);assert.equal(d.note,'1 place needs a fix first.');
  assert.deepEqual(r.loud.map(f=>f.time),['0:02','0:15','0:07']);assert.ok(/not confirmed/.test(r.loud[0].text));assert.equal(r.quietLabel,'1 thing to look at');assert.ok(!r.quiet[0].jump);
  assert.equal(t.c.state.seqCur,'wide');r.loud[0].go();await new Promise(f=>f());assert.equal(t.c.state.seqCur,'tall');await t.next();assert.equal(t.c.state.tab,'video');assert.deepEqual(t.c.state.sel,['title']);assert.deepEqual(t.c.seeks,[2]);
  t.c.state.tab='submit';t.dl().rows[0].loud[2].go();assert.equal(t.c.seeks[1],7.2);

  // Rules that cannot be read never count as passed.
  t=make({check:()=>{throw Error('No answer.')}});t.dl();await settle();await add(t,'tiktok');assert.equal(t.dl().rows[0].state,'Not checked');assert.ok(t.dl().cantExport);

  // Reopened: the list and its exports come back. What was already copied is not copied again; what finished meanwhile is.
  const first=make();first.dl();await settle();await add(first,'x');first.dl().exportAll();await settle();
  t=make({kept:{rows:first.store.rows,jobs:first.store.jobs}});t.jobs.push({id:'j1',status:'succeeded',progress:100});t.dl();await settle();t.dl();await settle();assert.equal(t.calls.filter(x=>x[0]==='imk_export_save').length,1);
  t=make({kept:{rows:t.store.rows,jobs:t.store.jobs}});t.jobs.push({id:'j1',status:'succeeded',progress:100});t.dl();await settle();t.dl();await settle();
  assert.equal(t.dl().rows[0].state,'Done');assert.ok(!t.calls.some(x=>x[0]==='imk_export_save'));assert.equal(t.dl().exportLabel,'All exported');
  // Nothing runs while the tab is closed.
  t=make();t.c.state.tab='video';assert.equal(t.dl().on,false);assert.equal(t.calls.length,0);

  // Measuring: the range, hidden lanes, retimed and extra takes.
  const M=(clips,more={})=>t.D.measure({...seq('q','9:16',clips),...more},[{id:'m',kind:'video',fps:'30000/1001'}],'mp4',720);
  let m=M([clip('a',0,10)],{inPt:2,outPt:8});assert.deepEqual([m.facts.width,m.facts.height,m.facts.duration,m.facts.fps,m.facts.single_take,m.facts.speed],[720,1280,6,29.97,true,1]);
  m=M([clip('a',0,10),clip('b',10,10,{speed:2})]);assert.equal(m.facts.single_take,false);assert.equal(m.facts.speed,2);assert.equal(m.marks.speed.t,10);
  assert.notEqual(M([clip('a',0,10,{rev:true})]).facts.speed,1,'reversed footage is not plain playback');
  m=M([clip('a',0,10),{id:'t',kind:'text',track:'T',text:'This is not sponsored, endorsed, or administered by Epic Games, Inc.',start:0,in:0,out:2,speed:1}]);assert.ok(m.facts.overlays&&m.facts.epic_line);
  assert.equal(M([clip('a',0,10),{id:'t',kind:'text',track:'T',text:'x',start:0,in:0,out:2,speed:1}],{lanes:[{id:'T',hide:true},lanes[1]]}).facts.overlays,false);

  // Every dl value the markup reads exists, and the page keeps Epic's package and the slot for posting.
  const html=panel.template(),part=html.slice(html.indexOf('{{ dl.on }}')-20,html.indexOf('@@IMK_SLOT_submit@@'));assert.ok(html.includes('Submission package')&&!html.includes('@@IMK_DELIVERIES@@')&&!/border-left/.test(part));
  t=make({check:()=>({findings})});t.dl();await settle();await add(t,'tiktok');d=t.dl();
  for(const [,k] of part.matchAll(/{{ dl\.(\w+) }}/g))assert.ok(k in d,'dl.'+k);for(const [,k] of part.matchAll(/{{ r\.(\w+) }}/g))assert.ok(k in d.rows[0],'r.'+k);for(const [,k] of part.matchAll(/{{ f\.(\w+) }}/g))assert.ok(k in d.rows[0].loud[0],'f.'+k);
  console.log('PASS deliveries: five files with one click, shared files, a failed one alone again, warnings open their frame');
})().catch(e=>{console.error(e);process.exitCode=1});
