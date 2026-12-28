// ui/delivery.js: a row per place, one click for every place, a failed one alone again, and warnings that open their frame.
const assert=require('assert'),fs=require('fs'),panel=require('./panel-code.cjs');
const src=fs.readFileSync(__dirname+'/../../ui/delivery.js','utf8');
const place=(id,label,presets,group='social')=>({id,label,presets,group});
const PLACES=[place('tiktok','TikTok',['vertical']),place('youtube_shorts','Shorts',['vertical']),place('youtube','YouTube',['landscape_1080']),place('instagram_feed','Instagram feed',['feed_portrait']),place('x','X',['square']),place('epic_discover','Discover',['epic_discover'],'epic'),place('kick_live','Kick',[],'live')];
const preset=(id,aspect,width,height,kind='mp4')=>({id,aspect,width,height,kind,exportable:true});
const PRESETS=[preset('vertical','9:16',1080,1920),preset('landscape_1080','16:9',1920,1080),preset('feed_portrait','4:5',1080,1350),preset('square','1:1',1080,1080),preset('epic_discover','16:9',1920,1080,'prores')];
const lanes=[{id:'T'},{id:'V1',main:true}],clip=(id,start,len,more={})=>({id,mediaId:'m',track:'V1',start,in:0,out:len,speed:1,...more});
const seq=(id,aspect,clips=[clip(id+'1',0,20)])=>({id,name:id,aspect,clips,lanes,inPt:null,outPt:null,vMode:'trailer'});
const tick=()=>new Promise(r=>setImmediate(r)),settle=async()=>{for(let i=0;i<30;i++)await tick()};

function make({check=()=>({findings:[]}),refuse=null,store={rows:[],texts:{}},items={},rate={fps:'60',chosen:'',mixed:false,epic_ok:true,sources:[{fps:'60'}]},jobFails=false}={}){
  const calls=[],timers=new Map();let n=0;const seqs=[seq('wide','16:9'),seq('tall','9:16'),seq('feed','4:5'),seq('box','1:1')];
  const item={revision:7,video:{seqs,media:[{id:'m',kind:'video',fps:'60/1'}]}},status=()=>({items:JSON.parse(JSON.stringify(items)),folder:'Driving_r007'});
  const c={state:{tab:'submit',pid:'p',projName:'Driving',seqCur:'wide',media:item.video.media,out:{}},seeks:[],saves:0,seqList:()=>seqs,setState(v,then){Object.assign(this.state,typeof v==='function'?v(this.state):v);then?.()},async save(){this.saves++;return true},switchSeq(id){this.state.seqCur=id},pause(){},seek(t){this.seeks.push(t)}};
  const rpc=async(name,p)=>{calls.push([name,p]);
    if(name==='imk_delivery_places')return{places:PLACES};if(name==='imk_delivery_presets')return{presets:PRESETS};
    if(name==='imk_delivery_rows'){if(p.rows)store.rows=p.rows;if(p.texts)store.texts=p.texts;return{...store}}
    if(name==='imk_delivery_check')return check(p.place,p.facts);if(name==='imk_project_get')return{item};
    if(name==='imk_delivery_export'){if(refuse)throw Error(refuse);for(const id of p.places)items[id]={row:store.rows.find(r=>r.place===id),status:'queued',progress:0,stale:false,findings:[]};return status()}
    if(name==='imk_delivery_status')return status();if(name==='imk_delivery_stop'){items[p.place].status='cancelled';return status()}
    if(name==='imk_video_rate')return rate;if(name==='imk_media_probe'){item.revision++;item.video.media[0].has_audio=true;return{item}}
    if(name==='imk_render_create')return{item:{id:'j1',kind:p.kind,status:'queued'}};if(name==='imk_render_background_start'){if(jobFails)throw Error('No encoder is free.');return{item:{id:'j1',status:'running'}}}if(name==='imk_render_cancel')return{};if(name==='imk_export_save')return{path:'out/a.mp4'};
    if(name==='imk_export_reveal')return{};throw Error('unexpected '+name)};
  const window={},IMK={rpc,hidden:false,errorSummary:e=>({message:e.message})};
  Object.assign(IMK,{origin:'panel',jobs:{render:(...a)=>calls.push(['jobs.render',a.slice(1)])}});new Function('window','IMK','IMKRenderContext','setTimeout','clearTimeout',src)(window,IMK,{capture:async q=>({of:q.id})},f=>(timers.set(++n,f),n),id=>timers.delete(id));
  const D=window.IMKDelivery,of=name=>calls.filter(x=>x[0]===name).map(x=>x[1]);
  return{D,c,calls,items,seqs,store,IMK,of,timers,dl:()=>D.vals(c).dl,next:async()=>{const all=[...timers.values()];timers.clear();for(const f of all)f();await settle()}};
}
const add=async(t,...ids)=>{for(const id of ids)t.dl().groups.flatMap(g=>g.places).find(p=>p.label===PLACES.find(q=>q.id===id).label).toggle();t.dl();await settle()};
const begin=async(options,...ids)=>{const t=make(options);t.dl();await settle();await add(t,...ids);return t};

(async()=>{
  // Five rows, one click: every place gets its shape and all five start together.
  let t=await begin();assert.ok(t.dl().empty);assert.ok(!t.dl().groups.flatMap(g=>g.places).some(p=>p.label==='Kick'),'a live service is no file');
  await add(t,'tiktok','youtube','instagram_feed','x','epic_discover');let d=t.dl();assert.equal(d.exportLabel,'Export 5 places');
  d.exportAll();d.exportAll();await settle();const runs=t.of('imk_delivery_export');assert.equal(runs.length,1,'one click, one run');assert.equal(t.c.saves,1);
  assert.deepEqual(runs[0].places,['tiktok','youtube','instagram_feed','x','epic_discover']);assert.deepEqual(Object.values(runs[0].render_contexts).map(x=>x.of).sort(),['box','feed','tall','wide']);
  assert.deepEqual(t.store.rows.map(r=>[r.sequence_id,r.kind,r.resolution]),[['tall','mp4',1080],['wide','mp4',1080],['feed','mp4',1080],['box','mp4',1080],['wide','prores',1080]]);
  d=t.dl();assert.ok(d.rows.every(r=>r.state==='Waiting'&&r.canStop&&!r.canExport));assert.equal(d.exportLabel,'5 on the way');
  // It follows the run, and stops asking when all is done. A failed place runs again alone.
  Object.assign(t.items.tiktok,{status:'rendering',progress:40});Object.assign(t.items.x,{status:'checking'});await t.next();assert.equal(t.dl().rows[0].state,'Rendering 40%');assert.equal(t.dl().rows[3].state,'Checking the file');
  for(const[id,i]of Object.entries(t.items))Object.assign(i,id==='instagram_feed'?{status:'failed',error:'Encoder stopped.'}:{status:'succeeded',size:5e6,path:'out/'+id+'.mp4'});await t.next();d=t.dl();
  assert.deepEqual(d.rows.map(r=>r.state),['Done','Done','Failed','Done','Done']);assert.equal(d.rows[2].error,'Encoder stopped.');assert.ok(d.rows[0].meta.includes('5.0 MB'));assert.equal(t.timers.size,0,'nothing left to ask');
  d.rows[0].reveal();await settle();assert.equal(t.of('imk_export_reveal')[0].path,'out/tiktok.mp4');
  assert.equal(d.rows[2].exportLabel,'Try again');d.rows[2].exportOne();await settle();assert.deepEqual(t.of('imk_delivery_export')[1].places,['instagram_feed']);
  t.dl().rows[2].stop();await settle();assert.equal(t.dl().rows[2].state,'Stopped');
  // The checks of the finished file count, at their own time on the timeline.
  t.items.tiktok.findings=[{rule:'black',field:'',severity:'suggestion',message:'Black picture for 1.0 s.',t:3},{rule:'caption_time',field:'',severity:'block',message:'A caption ends before it starts.',t:7.2}];
  t.seqs[1].clips=[clip('new',0,10)];t.dl();assert.equal(t.timers.size,1,'an edit asks again');t.items.tiktok.stale=true;await t.next();t.dl();await settle();assert.equal(t.dl().rows[0].state,'Changed since the export');assert.equal(t.dl().rows[0].exportLabel,'Export again');assert.equal(t.dl().rows[0].loud.length,0,'old checks are gone');
  t.items.tiktok.stale=false;t.seqs[1].clips=[clip('new',0,12)];t.dl();await t.next();let r=t.dl().rows[0];assert.equal(r.state,'Done, needs a fix');assert.deepEqual(r.loud.map(f=>f.time),['0:03','0:07']);
  t.items.x.missing=true;t.seqs[3].clips=[clip('q',0,9)];t.dl();await t.next();t.dl();await settle();assert.equal(t.dl().rows[3].state,'The file is gone');assert.ok(t.dl().rows[3].canExport);
  // Another resolution is another file: the finished one no longer counts for this row.
  t.dl().rows[1].onLines({target:{value:'720'}});t.dl();await settle();assert.equal(t.dl().rows[1].state,'Ready');assert.ok(t.dl().rows[1].sizes.some(o=>o.label==='1280×720'));

  // Frame rate and bitrate: only for an MP4, never more frames than recorded, and checked against the rules.
  t=await begin({},'tiktok');r=t.dl().rows[0];assert.deepEqual(r.rates.map(o=>o.v),['0','24','25','30','50']);r.onFps({target:{value:'30'}});t.dl().rows[0].onBits({target:{value:'8000000'}});t.dl();await settle();
  assert.deepEqual(t.store.rows[0],{place:'tiktok',sequence_id:'tall',kind:'mp4',resolution:1080,fps:30,video_bitrate:8000000});const asked=t.of('imk_delivery_check').pop().facts;assert.deepEqual([asked.fps,asked.video_bitrate],[30,8000000]);
  t.dl().rows[0].onKind({target:{value:'prores'}});t.dl();await settle();assert.deepEqual(t.store.rows[0],{place:'tiktok',sequence_id:'tall',kind:'prores',resolution:1080});assert.equal(t.dl().rows[0].ownRate,false);
  // The words are kept once typing rests, and always before a run.
  t.dl().onTitle({target:{value:'Near'}});t.dl().onTitle({target:{value:'Near miss'}});assert.equal(t.timers.size,1);assert.deepEqual(t.store.texts,{});t.dl();await settle();t.dl().exportAll();await settle();assert.equal(t.store.texts.title,'Near miss');
  const order=t.calls.map(x=>x[0]);assert.ok(order.lastIndexOf('imk_delivery_rows')<order.indexOf('imk_delivery_export'));assert.equal(t.of('imk_delivery_check').pop().facts.post_text,9);

  // Recordings of different rates: the row says what comes out, and Epic's trailer says why it can't be made.
  const MIX={fps:'59.94',chosen:'',mixed:true,epic_ok:false,sources:[{fps:'30'},{fps:'59.94'}]};
  t=await begin({rate:MIX},'youtube','epic_discover');t.dl();await settle();d=t.dl();assert.ok(d.rows[0].meta.includes('59.94 fps from mixed recordings'));assert.equal(d.rows[0].state,'Ready');assert.equal(d.rows[1].state,'Fix first');assert.ok(d.rows[1].loud[0].text.includes('30 and 59.94 fps'));
  assert.equal(t.of('imk_delivery_check').find(f=>f.place==='youtube'&&f.facts.fps===59.94)!==undefined,true);

  // The Export window: one encode with the chosen rate and bitrate, and the old way when nothing is chosen.
  const open=async(options,state)=>{const x=make(options);Object.assign(x.c.state,{tab:'video',exportOpen:true},state);x.c.resDims=()=>[1920,1080];x.c.exportRes=()=>1080;x.c.toast=m=>x.toasts.push(m);x.toasts=[];
    const C=x.D.mixin(class{constructor(){Object.assign(this,x.c)}buildCmd(){return'ffmpeg -i "a" -c:v h264 "out"'}});x.app=new C();x.ew=()=>x.D.vals(x.app);x.ew();await settle();return x};
  t=await open({},{exportKind:'mp4'});let w=t.ew();assert.equal(w.ew.fpsOpts[0].label,'Same as the video');assert.equal(w.ew.rows.find(q=>q.k==='Frame rate').v,'60 fps');assert.ok(!('cantExport' in w)&&!w.ew.hasNote);
  t.app.renderVid();assert.deepEqual(t.of('jobs.render'),[['mp4',1080]]);assert.equal(t.of('imk_render_create').length,0,'nothing chosen exports as before');
  w.ew.fpsOpts.find(o=>o.label==='30').onClick();w.ew.onMbits({target:{value:'8'}});w=t.ew();assert.deepEqual(['Frame rate','Bitrate'].map(k=>w.ew.rows.find(q=>q.k===k).v),['30 fps','8 Mb/s']);assert.equal(t.app.buildCmd(),'ffmpeg -i "a" -r 30 -b:v 8000000 -c:v h264 "out"');
  t.app.renderVid();t.app.renderVid();await settle();const sent=t.of('imk_render_create');assert.equal(sent.length,1,'one encode');assert.deepEqual([sent[0].fps,sent[0].video_bitrate,sent[0].kind,sent[0].resolution,sent[0].expected_revision],[30,8000000,'mp4',1080,8],'measured first, then the new revision');assert.ok(!t.calls.some(x=>/delivery_(fit|export)/.test(x[0])),'no second pass');
  assert.equal(t.app.state.rendering,true);assert.equal(t.app.state.renderJob.id,'j1');t.app.state.renderJob={id:'j1',status:'succeeded'};t.ew();t.ew();await settle();assert.equal(t.of('imk_export_save').length,1,'copied to the folder once');assert.equal(t.app.state.savedPath,'out/a.mp4');
  // Typed values are checked before anything starts; WebM has no bitrate, ProRes neither.
  t.app.state.rendering=false;t.ew().ew.onFps({target:{value:'300'}});w=t.ew();assert.ok(w.cantExport&&/1 to 240/.test(w.blockReason)&&/1 to 240/.test(w.ew.note));t.app.renderVid();await settle();assert.equal(t.of('imk_render_create').length,1);
  t.ew().ew.onFps({target:{value:'29,97'}});assert.equal(t.D.choice(t.app.state).fps,29.97);t.app.state.exportKind='webm';assert.equal(t.D.choice(t.app.state).video_bitrate,0);assert.equal(t.ew().ew.bits,false);t.app.state.exportKind='prores';assert.deepEqual([t.D.choice(t.app.state).fps,t.ew().ew.rate],[0,false]);
  // A mixed video says its rate; the ProRes choice says why it can't be made.
  t=await open({rate:MIX},{exportKind:'mp4'});assert.equal(t.ew().ew.note,'The recordings have 30 and 59.94 fps. This video exports at 59.94 fps.');t.app.state.exportKind='prores';w=t.ew();assert.ok(w.cantExport&&w.exportBlocked);assert.ok(/one frame rate.*30 and 59\.94/.test(w.formatNote));assert.equal(w.blockReason,w.formatNote);
  // An export that cannot start is taken back and says why.
  t=await open({jobFails:true},{exportKind:'mp4',exportFps:'30'});t.app.renderVid();await settle();assert.equal(t.app.state.rendering,false);assert.equal(t.app.state.renderError,'No encoder is free.');assert.equal(t.of('imk_render_cancel').length,1);
  const dialog=panel.template(),shown=t.ew().ew;for(const [,k] of dialog.matchAll(/{{ ew\.(\w+) }}/g))assert.ok(k in shown,'ew.'+k);

  // A refused run says why and can be started again.
  t=await begin({refuse:'No places are chosen yet.'},'x');t.dl().exportAll();await settle();d=t.dl();assert.equal(d.error,'No places are chosen yet.');assert.ok(!d.cantExport);

  // A broken rule keeps the row back; the warning opens the exact frame of the right video.
  const findings=[{rule:'overlays_is',field:'overlays',severity:'block',message:'No words.',confirmed:false,source:'https://example.com/rule'},{rule:'duration_max',field:'duration',value:15,severity:'block',message:'Too long.'},{rule:'timer',field:'',severity:'suggestion',message:'Timer cropped.',t:7.2},{rule:'look',field:'',severity:'review',message:'Look at the cover.'},{rule:'bytes_max',field:'bytes',severity:'review',message:'File size was not measured.'}];
  t=make({check:()=>({findings})});t.seqs[1].clips.push({id:'title',kind:'text',track:'T',text:'Hi',start:2,in:0,out:3,speed:1});t.dl();await settle();await add(t,'tiktok');d=t.dl();r=d.rows[0];
  assert.equal(r.state,'Fix first');assert.ok(d.cantExport&&!r.canExport);assert.equal(d.note,'1 place needs a fix first.');
  assert.deepEqual(r.loud.map(f=>f.time),['0:02','0:15','0:07']);assert.ok(/not confirmed/.test(r.loud[0].text));assert.equal(r.quietLabel,'1 thing to look at','the size is known after the export');assert.ok(!r.quiet[0].jump);
  r.loud[0].go();assert.equal(t.c.state.seqCur,'tall');await t.next();assert.equal(t.c.state.tab,'video');assert.deepEqual(t.c.state.sel,['title']);assert.deepEqual(t.c.seeks,[2]);
  t.c.state.tab='submit';t.dl().rows[0].loud[2].go();assert.equal(t.c.seeks[1],7.2);

  // Rules that cannot be read never count as passed.
  t=await begin({check:()=>{throw Error('No answer.')}},'tiktok');assert.equal(t.dl().rows[0].state,'Not checked');assert.ok(t.dl().cantExport);
  // Reopened in the middle: the run is still there and followed.
  const row={place:'x',sequence_id:'box',kind:'mp4',resolution:1080};t=await begin({store:{rows:[row],texts:{}},items:{x:{row,status:'rendering',progress:12}}});assert.equal(t.dl().rows[0].state,'Rendering 12%');assert.equal(t.timers.size,1);
  // Nothing runs while the tab is closed.
  t=make();t.c.state.tab='video';assert.equal(t.dl().on,false);assert.equal(t.calls.length,0);

  // Measuring: the range, hidden lanes, retimed and extra takes.
  const M=(clips,more={})=>t.D.measure({...seq('q','9:16',clips),...more},[{id:'m',kind:'video',fps:'30000/1001'}],'mp4',720);
  let m=M([clip('a',0,10)],{inPt:2,outPt:8});assert.deepEqual([m.facts.width,m.facts.height,m.facts.duration,m.facts.fps,m.facts.single_take,m.facts.speed],[720,1280,6,29.97,true,1]);
  m=M([clip('a',0,10),clip('b',10,10,{speed:2})]);assert.equal(m.facts.single_take,false);assert.equal(m.facts.speed,2);assert.equal(m.marks.speed.t,10);
  assert.notEqual(M([clip('a',0,10,{rev:true})]).facts.speed,1,'reversed footage is not plain playback');
  m=M([clip('a',0,10),{id:'t',kind:'text',track:'T',text:'This is not sponsored, endorsed, or administered by Epic Games, Inc.',start:0,in:0,out:2,speed:1}]);assert.ok(m.facts.overlays&&m.facts.epic_line);
  assert.equal(M([clip('a',0,10),{id:'t',kind:'text',track:'T',text:'x',start:0,in:0,out:2,speed:1}],{lanes:[{id:'T',hide:true},lanes[1]]}).facts.overlays,false);

  // Every value the markup reads exists, and the page keeps Epic's package and the slot for posting.
  const html=panel.template(),part=html.slice(html.indexOf('{{ dl.on }}')-20,html.indexOf('@@IMK_SLOT_submit@@'));assert.ok(html.includes('Submission package')&&!html.includes('@@IMK_DELIVERIES@@')&&!/border-left/.test(part));
  for(const [,k] of part.matchAll(/{{ dl\.(\w+) }}/g))assert.ok(k in d,'dl.'+k);for(const [,k] of part.matchAll(/{{ r\.(\w+) }}/g))assert.ok(k in d.rows[0],'r.'+k);for(const [,k] of part.matchAll(/{{ f\.(\w+) }}/g))assert.ok(k in d.rows[0].loud[0],'f.'+k);
  console.log('PASS deliveries: five places with one click, a failed one alone again, rate and bitrate in one encode, warnings open their frame');
})().catch(e=>{console.error(e);process.exitCode=1});
