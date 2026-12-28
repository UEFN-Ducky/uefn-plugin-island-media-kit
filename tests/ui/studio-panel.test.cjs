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
  imk_record_start:p=>({ok:true,record:{id:'r1'},replay_seconds:p.replay_seconds||45}),imk_record_stop:()=>({ok:true,file:'C:/r.mp4',media:{ok:true}}),imk_record_save_replay:()=>({ok:true,file:'C:/x.mp4',media:{ok:true}}),
  imk_record_library:()=>({ok:true,takes:[],count:0,bytes:0,recoverable:0,disk_free:1e12}),imk_record_recover:()=>({ok:true,takes:[{}],recovered:1,imported:1}),
  imk_record_settings:()=>({ok:true,settings:{fps:60,max_seconds:0,replay_seconds:45,audio:'auto',countdown:0,folder:'',height:0,encoder:'auto',quality:'standard',cursor:true,split_minutes:7,split_mb:0,keep_days:30,keep_gb:50},choices:{encoder:['auto','h264_nvenc'],quality:['low','standard','high','max']}}),
  imk_capture_windows:()=>({ok:true,note:'',windows:[{id:'win:1',title:'Demo',app:'demo.exe',w:800,h:600,minimized:false,thumb:'data:image/jpeg;base64,AA',note:''},{id:'win:2',title:'Demo',app:'demo.exe',w:640,h:480,minimized:false,thumb:'',note:''},{id:'win:3',title:'Notes',app:'notes.exe',w:0,h:0,minimized:true,thumb:'',note:'Minimized. Open it to capture it.'}]}),
  imk_capture_levels:()=>({ok:true,sources:[{id:'app',kind:'app',label:'App',available:true,reason:'',peak_db:-12.2,rms_db:-20},{id:'desktop',kind:'desktop',label:'Desktop',available:true,reason:'',peak_db:-90,rms_db:-90},{id:'mic',kind:'mic',label:'Default microphone',available:true,reason:'',peak_db:null,rms_db:null},{id:'mic:h1',kind:'mic',label:'Headset',available:true,reason:'',peak_db:null,rms_db:null}]}),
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
  // 3. Record: opening loads takes and saved settings and listens; a running buffer can be saved and stopped.
  const pick=v=>({target:{value:v}}),last=m=>did(m).pop()[1],R=()=>panel('record');
  c.setState({lTab:'record'});R();await tick();assert.equal(did('imk_record_list').length,1);assert.equal(did('imk_record_settings').length,1);assert.equal(did('imk_record_library').length,1);
  assert.deepEqual(did('imk_capture_levels')[0][1],{window:'',sound:'desktop'},'a whole screen hears the desktop, no microphone is opened');
  bk=R();assert.equal(bk.stRecs[0].label,'Replay buffer · UEFN window');assert.equal(bk.stRecs[0].isReplay,true);
  assert.equal(bk.stRecFps,'60','the saved settings are shown');assert.equal(bk.stRecLen,'0');assert.equal(bk.stLenOpts[0].label,'Record until I stop');
  // 3a. Nothing changed: every setting is sent as null, so the saved one counts.
  await bk.stRecStart();assert.deepEqual(did('imk_record_start')[0][1],{mode:'record',target:'screen',title:'',fps:null,audio:null,max_seconds:null,replay_seconds:null,label:'',project_id:'p'});
  // 3b. The window picker: nothing starts without a pick; the id is sent, so two windows with one title stay apart.
  R().stOnRecTarget(pick('window'));await tick();bk=R();assert.deepEqual(bk.stWins.map(w=>[w.title,w.meta,w.has,w.cant]),[['Demo','800×600',true,false],['Demo','640×480',false,false],['Notes','Minimized. Open it to capture it.',false,true]]);
  await R().stRecStart();assert.equal(did('imk_record_start').length,1);assert.match(c.state.stError,/Pick the window/);
  R().stWins[1].onPick();assert.equal(R().stWins[1].on,true);R().stModes[1].onClick();
  bk=R();bk.stOnReplayLen(pick('90'));bk.stOnRecFps(pick('24'));bk.stSoundModes[1].onClick();assert.equal(R().stHasOwn,true);await R().stRecStart();
  assert.deepEqual(did('imk_record_start')[1][1],{mode:'replay',target:'window',title:'win:2',fps:24,audio:'none',max_seconds:null,replay_seconds:90,label:'',project_id:'p'});
  assert.equal(R().stHasOwn,false,'changes were for that take only');assert.equal(R().stRecs[0].replayLabel,'Save last 90 s');
  await R().stRecs[0].onReplay();assert.deepEqual(last('imk_record_save_replay'),{record_id:'r1',seconds:90,project_id:'p'});assert.match(c.toasted,/90 s added/);
  await R().stRecs[0].onStop();assert.deepEqual(last('imk_record_stop'),{record_id:'r1',project_id:'p'});
  c.stStreamThis({id:'r1',target:'window'});assert.equal(c.state.stSourceWindow,'Demo');
  c.stStreamThis({id:'other',target:'window'});assert.equal(c.state.stSourceKind,'window');assert.equal(c.state.stSourceWindow,'','an unknown title stays empty');c.setState({lTab:'record'});
  const wins=answers.imk_capture_windows;answers.imk_capture_windows=()=>({ok:true,windows:[],note:''});await c.stWinLoad();assert.equal(c.state.stRecWin,null);assert.match(R().stWinNote,/was closed/);answers.imk_capture_windows=wins;
  // 3c. Sound: a level per source; app and desktop never together; a screen has no app sound; a lost microphone is said.
  await c.stWinLoad();R().stWins[0].onPick();c.stOpened='record';await c.stLevelPoll();assert.deepEqual(last('imk_capture_levels'),{window:'win:1',sound:'app'});
  bk=R();assert.deepEqual(bk.stSounds.map(x=>[x.label,x.on,x.note,x.hasBar]),[['App',true,'-12 dB',true],['Desktop',false,'Silent now',true],['Default microphone',false,'Turn it on to see its level',false],['Headset',false,'Turn it on to see its level',false]]);
  bk.stSounds[2].toggle();assert.equal(c.state.stRecOwn.audio,'app+mic');R().stSounds[3].toggle();assert.equal(c.state.stRecOwn.audio,'app+mic:h1','the same microphone is not heard twice');
  R().stSounds[1].toggle();assert.equal(c.state.stRecOwn.audio,'mic:h1+desktop');R().stSounds[0].toggle();assert.equal(c.state.stRecOwn.audio,'mic:h1+app');
  const before=did('imk_record_start').length;R().stOnRecTarget(pick('screen'));assert.equal(R().stSoundWarn,true);await R().stRecStart();assert.equal(did('imk_record_start').length,before,'app sound of a screen never starts');
  c.setState({stRecOwn:{audio:'mic:gone'}});assert.equal(R().stSounds.pop().note,'Not connected.');
  // 3d. Saved settings: each control saves only itself; "Always use" keeps the changes of this take.
  bk=R();const set=l=>bk.stMore.find(f=>f.label===l);set('Quality').onChange(pick('high'));await tick();assert.deepEqual(last('imk_record_settings'),{quality:'high'});
  set('Mouse pointer').onChange(pick('false'));await tick();assert.deepEqual(last('imk_record_settings'),{cursor:false});set('Countdown').onChange(pick('5'));await tick();assert.deepEqual(last('imk_record_settings'),{countdown:5});
  assert.equal(set('New file every').value,'7');assert.ok(set('New file every').opts.some(o=>o.label==='7 minutes'),'a value set elsewhere stays visible');
  R().stOnFolder(pick('D:/Takes '));R().stFolderDone();await tick();assert.deepEqual(last('imk_record_settings'),{folder:'D:/Takes'});
  c.setState({stRecOwn:{fps:24}});await R().stKeepOwn();assert.deepEqual(last('imk_record_settings'),{fps:24});assert.equal(R().stHasOwn,false);
  // 3e. Takes: one that ended by itself can be added, also one of an earlier run, a cut-off one and another project's.
  const oldList=answers.imk_record_list,oldStop=answers.imk_record_stop;answers.imk_record_list=()=>({ok:true,records:[]});
  answers.imk_record_library=p=>p.action==='cleanup'?{ok:true,remove:[{id:'t1',files:['a'],bytes:3145728,reason:'older than 30 days'}],keep:{},bytes:3145728,removed:!!p.confirm,failed:[]}:{ok:true,count:6,bytes:4402341478,recoverable:1,disk_free:1e12,takes:[
    {id:'t3',mode:'record',target:'screen',state:'ready',started:3,seconds:134,bytes:2097152,files:['C:/x/Recording t3.mp4'],missing:0,project_id:'',pinned:false,error:'The disk is full.'},
    {id:'t1',mode:'record',target:'window',state:'imported',started:1,seconds:9,bytes:3145728,files:['C:/x/Recording t1.mp4'],missing:0,project_id:'p',pinned:true},
    {id:'t2',mode:'record',target:'uefn',state:'recoverable',started:2,seconds:0,bytes:1048576,files:[],missing:0,project_id:'p'},
    {id:'t4',mode:'replay',target:'fortnite',state:'imported',started:4,seconds:30,bytes:1048576,files:['C:/x/Replay t4.mp4'],missing:0,project_id:'q',ended_by:'replay_saved'},
    {id:'t5',mode:'record',target:'screen',state:'failed',started:5,seconds:0,bytes:0,files:[],missing:0},{id:'t6',mode:'record',target:'screen',state:'imported',started:6,seconds:5,bytes:0,files:['C:/x/g.mp4'],missing:1,project_id:'q'}]};
  c.stRecPoll();await tick();bk=R();assert.equal(bk.stTakesMeta,'6 takes, 4.1 GB');
  assert.deepEqual(bk.stTakes.map(x=>[x.label,x.canAdd,x.canAdd?x.addLabel:'']),[['Take 5 · Whole screen',false,''],['Take 4 · Whole screen',false,''],['Replay · Fortnite',true,'Add to project'],['Take 3 · Whole screen',true,'Add to project'],['Take 2 · UEFN window',true,'Recover and add'],['Take 1 · Window',false,'']]);
  assert.equal(bk.stTakes[3].meta,'2:14 · 2.0 MB · Not in a project yet');assert.equal(bk.stTakes[3].error,'The disk is full.');assert.match(bk.stTakes[0].meta,/file is gone/);assert.match(bk.stTakes[5].meta,/In Media/);
  answers.imk_record_stop=()=>({ok:true,file:'C:/r.mp4',media:{ok:false,error:'The disk is full.'}});await bk.stTakes[3].onAdd();assert.match(c.state.stError,/disk is full.*C:\/r\.mp4/);
  answers.imk_record_stop=oldStop;await R().stTakes[3].onAdd();assert.deepEqual(last('imk_record_stop'),{record_id:'t3',project_id:'p'});assert.equal(c.toasted,'Recording added to Media');
  c.setState({media:[{id:'m',name:'Replay t4.mp4'}]});assert.equal(R().stTakes[2].canAdd,false,'its file is in this project');c.setState({media:[]});
  assert.equal(R().stHasCut,true);await R().stRecover();assert.deepEqual(last('imk_record_recover'),{record_id:'',project_id:'p'});assert.equal(c.toasted,'1 recovered and added');
  await R().stTakes[5].onPin();assert.deepEqual(last('imk_record_library'),{action:'unpin',record_ids:['t1']});
  // 3f. Clean up shows what goes and removes it only after Remove.
  await R().stCleanAsk();assert.deepEqual(last('imk_record_library'),{action:'cleanup',confirm:false});bk=R();assert.equal(bk.stCleanTitle,'This removes 3.0 MB for good');assert.deepEqual(bk.stCleanRows,[{text:'Take 1 · Window · 3.0 MB · older than 30 days'}]);
  bk.stCleanCancel();assert.equal(R().stCleanOpen,false);await R().stCleanAsk();await R().stCleanGo();assert.ok(did('imk_record_library').some(x=>x[1].confirm===true));assert.equal(R().stCleanOpen,false);
  // 3g. The countdown shows and can be cancelled while Start still waits; a take that ends by itself refreshes Media once.
  let go;const oldStart=answers.imk_record_start;answers.imk_record_start=()=>new Promise((_,bad)=>{go=()=>{const e=Error('stopped before it began');e.code='cancelled';bad(e)}});
  answers.imk_record_list=()=>({ok:true,records:[{id:'d',mode:'record',target:'screen',running:false,state:'countdown',starts_in:2.4}]});
  c.setState({stError:'',stRecOwn:{}});R().stModes[0].onClick();const waiting=R().stRecStart();timers.pop()();await tick();bk=R();assert.equal(bk.stRecs[0].meta,'Starts in 3 s');assert.equal(bk.stRecs[0].stopLabel,'Cancel');
  answers.imk_record_stop=()=>({ok:true,cancelled:true});await bk.stRecs[0].onStop();assert.equal(c.toasted,'Recording cancelled');go();await waiting;assert.equal(c.state.stError,'');answers.imk_record_start=oldStart;answers.imk_record_stop=oldStop;
  const auto=state=>{answers.imk_record_list=()=>({ok:true,records:[{id:'e',mode:'record',target:'screen',running:state==='recording',state,seconds:134,bytes:1048576,audio:false,project_id:'p'}]});return c.stRecPoll()};
  await auto('recording');assert.equal(R().stRecs[0].meta,'Recording 2:14 · 1.0 MB · no sound');let refreshed=did('refresh').length;await auto('finalizing');assert.match(R().stRecs[0].meta,/Finishing/);
  await auto('imported');assert.equal(did('refresh').length,refreshed+1);await auto('imported');assert.equal(did('refresh').length,refreshed+1);
  // 3h. Everything the Record markup reads exists.
  const src=fs.readFileSync(path.join(__dirname,'..','..','ui','template-studio.js'),'utf8'),part=src.slice(src.indexOf('bk.stIsRecord'),src.indexOf('bk.stIsLive')),now=R();
  for(const [,k] of part.matchAll(/\{\{ bk\.(\w+) \}\}/g))assert.ok(k in now,'missing value '+k);
  for(const [list,as] of [['stTakes','it'],['stSounds','x'],['stWins','w'],['stMore','f']]){const body=part.split('bk.'+list+' }}')[1].split('bk.')[0];for(const [,k] of body.matchAll(new RegExp('\\{\\{ '+as+'\\.(\\w+) \\}\\}','g')))assert.ok(k in now[list][0],list+' misses '+k)}
  // 3i. A hidden panel only pauses the polls: they go on when it is seen again.
  c.stOpened='record';for(const [tab,poll,rpc] of [['record','stRecPoll','imk_record_list'],['record','stLevelPoll','imk_capture_levels'],['live','stLivePoll','imk_stream_status']]){
    c.setState({lTab:tab});await tick();IMK.hidden=true;timers=[];let n=did(rpc).length;c[poll]();await tick();assert.equal(did(rpc).length,n,'nothing is asked while hidden');assert.equal(timers.length,1);
    IMK.hidden=false;timers.pop()();await tick();assert.equal(did(rpc).length,n+1,tab+' polls again')}
  c.setState({lTab:'live'});timers=[];let heard=did('imk_capture_levels').length;c.stLevelPoll();await tick();assert.equal(did('imk_capture_levels').length,heard,'nobody listens after the tab was left');assert.equal(timers.length,0);
  answers.imk_record_list=oldList;c.stOpened=null;c.stStreamThis({id:'x',target:'uefn'});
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
  assert.deepEqual(Object.fromEntries(bk.stPlanLines.map(x=>[x.k,x.v])),{Picture:'Only the window “Unreal Editor for Fortnite”',Sound:'The sound of that app, and a microphone if one is set for streaming',Overlay:'C:/o.webm',Quality:'1080p30, 6,000 kbps','Sent to':'YouTube',Upload:'6.2 Mbps'});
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
