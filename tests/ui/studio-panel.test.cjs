const fs=require('fs'),vm=require('vm'),path=require('path'),assert=require('assert');
// Studio tabs: Motion makes scenes and places one at the playhead (rendered by the backend through the
// panel's rasterizer), Record starts/stops captures that join Media, Go Live checks the stream limit,
// toggles targets, starts with preset/source/overlay and polls status while the tab is open. The
// rasterizer claims frames until none waits and hands back base64 RGBA. The markup splices in.
const code=require('./panel-code.cjs')();
class RC{constructor(p){this.props=p||{};this.state={}}setState(u,cb){const v=typeof u==='function'?u(this.state):u;this.state={...this.state,...(v||{})};cb&&cb()}}
const calls=[];const answers={
  imk_motion_list:()=>({ok:true,scenes:[],templates:[{id:'title_card',label:'Title card'},{id:'countdown',label:'Countdown'}]}),
  imk_motion_generate:p=>({ok:true,scene:{id:'m1',name:'Title card',template:p.template,duration:5,size:[1920,1080]}}),
  imk_motion_place:()=>({ok:true,placed:true,frames:150}),
  imk_gateway_capabilities:()=>({ok:true,video_gateways:[{id:'higgsfield',label:'Higgsfield',paid:true,available:true}],music_gateways:[]}),
  imk_gateway_generate:p=>{if(!p.confirm){const e=Error('needs confirm');e.code='spend_confirmation_required';e.result={ok:false,needs_confirm:true,cost:'~12 credits'};throw e}return{ok:true,state:'media_added',media_id:'g1'}},
  imk_record_list:()=>({ok:true,records:[{id:'r1',mode:'replay',target:'uefn',running:true,seconds:12,bytes:1048576,audio:true}]}),
  imk_record_start:()=>({ok:true,record:{id:'r1'}}),imk_record_stop:()=>({ok:true,file:'C:/r.mp4',media:{ok:true}}),imk_record_save_replay:()=>({ok:true,file:'C:/x.mp4',media:{ok:true}}),
  imk_stream_targets:()=>({ok:true,targets:[{service:'youtube',label:'YouTube',enabled:false,server:'rtmps://a',has_key:true},{service:'twitch',label:'Twitch',enabled:false,server:'rtmps://b',has_key:false}]}),
  imk_limits_get:()=>({ok:true,limits:{stream:{max_s:43200,max_h:1080,fps:30,mb:0,jobs:1}}}),
  imk_stream_target_set:p=>({ok:true,target:{service:p.service,enabled:p.enabled}}),
  imk_stream_status:()=>({ok:true,state:'live',health:'good',fps:30,bitrate_kbps:6160,dropped_frames:2,reconnects:1,uptime_s:9,targets:[{name:'youtube',state:'live'}]}),
  imk_stream_start:()=>({ok:true,message:'Live to youtube.'}),imk_stream_stop:()=>({ok:true,message:'Stream ended.'})};
let jobs=[],timers=[];
const IMK={attach(){},detach(){},errorSummary:e=>({message:String(e&&e.message||e)}),hue:()=>'#333',alpha:()=>'#333',artwork:{ensureSoon(){}},hidden:false,
  projects:{put:async p=>p,variant:async()=>true,idle:async()=>{calls.push(['idle'])},refresh:async()=>{calls.push(['refresh'])}},
  voice:{voices:async()=>({voices:[],default:''})},host:async()=>{throw Error('unknown method')},
  rpc:async(m,p)=>{calls.push([m,p]);if(m==='imk_motion_frame_claim')return{ok:true,job:jobs.shift()||null};if(m==='imk_motion_frame_put')return{ok:true};
    if(!answers[m])throw Error('unexpected '+m);return answers[m](p||{})}};
const ctx={console,setTimeout:fn=>timers.push(fn),clearTimeout(){},setInterval:()=>7,clearInterval(){},requestAnimationFrame:()=>0,cancelAnimationFrame(){},performance:{now:()=>Date.now()},URL:{createObjectURL:()=>'blob:x'},btoa:s=>Buffer.from(s,'binary').toString('base64'),
  React:{Component:RC,createRef:()=>({current:null}),createElement:()=>null},ReactDOM:{createRoot:()=>({render(){}})},document:{getElementById:()=>({}),body:{getAttribute(){},setAttribute(){}}},IMKTemplate:{render:()=>null},IMK,addEventListener(){},removeEventListener(){}};
ctx.window=ctx;vm.createContext(ctx);vm.runInContext(code,ctx);
const tick=async()=>{for(let i=0;i<6;i++)await new Promise(r=>setImmediate(r))};
const c=new ctx.window.IMKComponent({});c.draw=()=>{};c.queue=()=>{};c.zoomFit=()=>{};c.toast=m=>{c.toasted=m};
c.state={...c.state,pid:'p',projName:'Duck',lTab:'motion',lOpen:true,t:0,seqCur:'s1',media:[],lanes:[{id:'V1',main:true}],clips:[],markers:[]};
const panel=k=>c.stPanel(c.state,k);
const did=m=>calls.filter(x=>x[0]===m);
(async()=>{
  // Left rail has the three studio tabs, each rendered by the studio block.
  const vals=c.renderVals();assert.equal(vals.leftBlocks[0].isStudio,true);assert.equal(vals.leftTitle,'Motion');
  // 1. Motion: opening lists scenes once; Make scene adds one; Place renders at the playhead and refreshes the project.
  await tick();panel('motion');await tick();assert.equal(did('imk_motion_list').length,1,'scenes load once');
  let bk=panel('motion');assert.deepEqual(bk.stTemplateOpts.map(o=>o.v),['title_card','countdown']);assert.equal(bk.stNoScenes,true);
  bk.stOnTemplate({target:{value:'countdown'}});bk.stOnMotionTitle({target:{value:'Season 2'}});await panel('motion').stMotionGenerate();
  assert.deepEqual(did('imk_motion_generate')[0][1],{project_id:'p',template:'countdown',params:{title:'Season 2'}});
  bk=panel('motion');assert.equal(bk.stScenes.length,1);assert.equal(bk.stScenes[0].meta,'5.0 s · 1920×1080 · countdown');
  c.tNow=3.5;await bk.stScenes[0].onPlace();
  assert.deepEqual(did('imk_motion_place')[0][1],{project_id:'p',scene_id:'m1',sequence_id:'s1',at:3.5,fps:30});
  assert.ok(calls.findIndex(x=>x[0]==='idle')<calls.findIndex(x=>x[0]==='imk_motion_place'),'pending saves flush before the backend edits');
  assert.equal(did('refresh').length,1);assert.match(c.toasted,/0:03\.5/);
  // 1b. Provider video: a paid maker answers its cost first; Generate again sends confirm=true and refreshes Media.
  bk=panel('motion');assert.equal(bk.stHasProviders,true);assert.deepEqual(bk.stProviderOpts,[{v:'higgsfield',label:'Higgsfield · paid'}]);
  bk.stOnGenPrompt({target:{value:'duck surfing'}});await panel('motion').stProviderGo();
  assert.deepEqual(did('imk_gateway_generate')[0][1],{kind:'video',prompt:'duck surfing',gateway_id:'higgsfield',project_id:'p',confirm:false,duration:5});
  bk=panel('motion');assert.equal(bk.stHasCost,true);assert.equal(bk.stCostNote,'~12 credits. Generate?');
  await bk.stConfirmCost();assert.equal(did('imk_gateway_generate')[1][1].confirm,true);assert.equal(c.toasted,'Video added to Media');assert.equal(panel('motion').stHasCost,false);
  panel('motion').stGenKinds[1].onClick();assert.equal(panel('motion').stNoProviders,true,'no music provider connected');
  // 2. Rasterizer: claims jobs until none waits; a batch job's frames are each put under their own id.
  jobs=[{id:'j1',html:'<canvas>',t:0,index:0,w:2,h:1},
    {id:'j2',html:'<canvas>',t:1/30,index:1,w:2,h:1,frames:[{id:'j2:1',index:1,t:1/30},{id:'j2:2',index:2,t:2/30},{id:'j2:3',index:3,t:3/30}]}];
  ctx.IMKStudio.draw=async job=>new Uint8Array([137,80,78,71,job.index]).buffer;
  await ctx.IMKStudio.drain();const puts=did('imk_motion_frame_put');
  assert.deepEqual(puts.map(p=>p[1].job_id),['j1','j2:1','j2:2','j2:3']);
  assert.deepEqual([...Buffer.from(puts[3][1].rgba_b64,'base64')],[137,80,78,71,3]);
  // 3. Record: opening polls the list; Start passes the choices; Stop and Save last 30 s add to Media.
  c.setState({lTab:'record'});panel('record');await tick();assert.equal(did('imk_record_list').length,1);
  bk=panel('record');assert.equal(bk.stRecs[0].label,'Replay buffer · UEFN window');assert.equal(bk.stRecs[0].isReplay,true);
  bk.stOnRecTarget({target:{value:'window'}});assert.equal(panel('record').stNeedsTitle,true);panel('record').stOnRecTitle({target:{value:'Notepad'}});
  panel('record').stModes[1].onClick();await panel('record').stRecStart();
  assert.deepEqual(did('imk_record_start')[0][1],{mode:'replay',target:'window',title:'Notepad',fps:30,audio:'auto',max_seconds:3600,replay_seconds:30,label:''});
  await panel('record').stRecs[0].onReplay();assert.deepEqual(did('imk_record_save_replay')[0][1],{record_id:'r1',seconds:30,project_id:'p'});assert.match(c.toasted,/30 s added/);
  await panel('record').stRecs[0].onStop();assert.deepEqual(did('imk_record_stop')[0][1],{record_id:'r1',project_id:'p'});
  panel('record').stRecs[0].onStream();assert.equal(c.state.lTab,'live');assert.equal(c.state.stSourceWindow,'Unreal Editor for Fortnite');
  // 3b. Every setting is sent; a window without a title never starts; Stream this keeps a custom window's title.
  c.setState({lTab:'record'});bk=panel('record');bk.stModes[1].onClick();bk.stOnReplayLen({target:{value:'90'}});bk.stOnRecLen({target:{value:'900'}});bk.stOnRecAudio({target:{value:'none'}});bk.stOnRecFps({target:{value:'24'}});
  bk.stOnRecTitle({target:{value:' '}});await panel('record').stRecStart();assert.equal(did('imk_record_start').length,1,'no title, no recording');assert.match(c.state.stError,/title/);
  panel('record').stOnRecTitle({target:{value:'Demo'}});await panel('record').stRecStart();
  assert.deepEqual(did('imk_record_start')[1][1],{mode:'replay',target:'window',title:'Demo',fps:24,audio:'none',max_seconds:900,replay_seconds:90,label:''});
  assert.equal(panel('record').stRecs[0].replayLabel,'Save last 90 s');
  c.stStreamThis({id:'r1',target:'window'});assert.equal(c.state.stSourceWindow,'Demo');
  c.stStreamThis({id:'other',target:'window'});assert.equal(c.state.stSourceKind,'window');assert.equal(c.state.stSourceWindow,'','an unknown title stays empty');
  // 3c. A take that ended by itself can be added, once per project; an empty one can't; a refused import says why.
  const oldList=answers.imk_record_list,oldStop=answers.imk_record_stop;c.setState({lTab:'record'});
  answers.imk_record_list=()=>({ok:true,records:[{id:'a',mode:'record',target:'screen',running:false,seconds:9999,bytes:2097152,audio:false},{id:'b',mode:'record',target:'screen',running:false,seconds:3,bytes:0,audio:true},{id:'d',mode:'record',target:'screen',running:true,seconds:134,bytes:1048576,audio:true}]});
  c.stRecPoll();await tick();bk=panel('record');assert.deepEqual(bk.stRecs.map(x=>x.canAdd),[false,false,true]);
  assert.equal(bk.stRecs[0].meta,'Recording 2:14 · 1.0 MB');assert.equal(bk.stRecs[2].label,'Take 1 · Whole screen');assert.equal(bk.stRecs[2].meta,'Finished · 2.0 MB · no sound');
  answers.imk_record_stop=()=>({ok:true,file:'C:/r.mp4',media:{ok:false,error:'The disk is full.'}});await bk.stRecs[2].onAdd();
  assert.match(c.state.stError,/disk is full.*C:\/r\.mp4/);assert.equal(panel('record').stRecs[2].canAdd,true);
  answers.imk_record_stop=oldStop;await panel('record').stRecs[2].onAdd();assert.deepEqual(did('imk_record_stop').pop()[1],{record_id:'a',project_id:'p'});
  assert.equal(panel('record').stRecs[2].canAdd,false);assert.equal(panel('record').stRecs[2].added,true);
  // 3d. A hidden panel only pauses the polls: they go on when it is seen again.
  for(const [tab,poll,rpc] of [['record','stRecPoll','imk_record_list'],['live','stLivePoll','imk_stream_status']]){
    c.setState({lTab:tab});await tick();IMK.hidden=true;timers=[];let n=did(rpc).length;c[poll]();await tick();assert.equal(did(rpc).length,n,'nothing is asked while hidden');assert.equal(timers.length,1);
    IMK.hidden=false;timers.pop()();await tick();assert.equal(did(rpc).length,n+1,tab+' polls again')}
  answers.imk_record_list=oldList;c.stStreamThis({id:'x',target:'uefn'});
  // 4. Go Live: targets + limits load, key notes, toggle, the limit stops 1080p60, then live with source and overlay.
  panel('live');await tick();bk=panel('live');
  assert.equal(bk.stTargets.length,2);assert.equal(bk.stTargets[0].keyNote,'Key saved');assert.match(bk.stTargets[1].keyNote,/Settings/);
  bk.stTargets[0].toggle();await tick();assert.deepEqual(did('imk_stream_target_set')[0][1],{service:'youtube',enabled:true});assert.equal(panel('live').stTargets[0].onLabel,'On');
  assert.equal(panel('live').stHealth,'good · 30 fps · 6160 kbps');assert.deepEqual(panel('live').stStats.map(x=>x.v),['2','1','9 s']);
  const stops=()=>panel('live').stPlanStops.map(x=>x.text).join(' | '),started=()=>did('imk_stream_start').length;
  answers.imk_stream_status=()=>({ok:true,state:'offline'});c.stLivePoll();await tick();
  panel('live').stPresets[2].onClick();panel('live').stGoLive();assert.match(stops(),/30 fps/);await panel('live').stStartLive();assert.equal(started(),0,'over the limit never starts');
  panel('live').stCancelReview();panel('live').stPresets[1].onClick();panel('live').stOnOverlayPath({target:{value:'C:/o.webm'}});
  await panel('live').stStartLive();assert.equal(started(),0,'nothing starts without the review');
  // 4b. Go live only shows what will be sent; Start sends exactly that.
  panel('live').stGoLive();assert.equal(started(),0);bk=panel('live');assert.equal(bk.stReview,true);assert.equal(bk.stAsk,false);
  assert.deepEqual(Object.fromEntries(bk.stPlanLines.map(x=>[x.k,x.v])),{Picture:'Only the window “Unreal Editor for Fortnite”',Sound:'None: screen and window streams are silent',Overlay:'C:/o.webm',Quality:'1080p30, 6,000 kbps','Sent to':'YouTube',Upload:'6.2 Mbps'});
  bk.stOnSourceWindow({target:{value:''}});assert.match(stops(),/title of the window/);assert.equal(panel('live').stCantStart,true);await panel('live').stStartLive();assert.equal(started(),0,'an empty window never becomes the desktop');
  panel('live').stOnSourceWindow({target:{value:'Unreal Editor for Fortnite'}});
  c.setState(st=>({stTargets:[...st.stTargets,{service:'kick',label:'Kick',enabled:true,has_key:true}],stLimits:{},stPreset:'1080p60'}));assert.match(stops(),/Kick takes at most 8,000 kbps/);
  c.setState({stPreset:'1080p30'});assert.equal(stops(),'');c.setState(st=>({stTargets:st.stTargets.map(t=>t.service==='twitch'?{...t,enabled:true}:t)}));assert.match(stops(),/Twitch has no stream key/);
  c.setState(st=>({stTargets:st.stTargets.map(t=>t.service==='twitch'?{...t,enabled:false}:t)}));await panel('live').stStartLive();
  assert.deepEqual(did('imk_stream_start')[0][1],{preset:'1080p30',source:{kind:'screen',window:'Unreal Editor for Fortnite'},overlay:{path:'C:/o.webm',x:0,y:0},services:['youtube','kick']});assert.equal(panel('live').stReview,false);
  // 5. The markup splices into the template.
  const t={};vm.createContext(t);t.window=t;t.window.IMK_TEMPLATE='<sc-if value="{{ bk.isStudio }}">@@IMK_PART_STUDIO@@</sc-if>';
  vm.runInContext(fs.readFileSync(path.join(__dirname,'..','..','ui','template-studio.js'),'utf8'),t);
  assert.ok(!t.window.IMK_TEMPLATE.includes('@@IMK_PART_STUDIO@@'));assert.ok(t.window.IMK_TEMPLATE.includes('{{ bk.stGoLive }}'));
  assert.ok(!/\{\{[^}]*[?:][^}]*\}\}/.test(t.window.IMK_TEMPLATE),'bindings are plain paths');
  const real=fs.readFileSync(path.join(__dirname,'..','..','ui','template-library.js'),'utf8');assert.ok(real.includes('@@IMK_PART_STUDIO@@'));
  console.log('studio-panel: ok');
})().catch(e=>{console.error(e);process.exit(1)});
