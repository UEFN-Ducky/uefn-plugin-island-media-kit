const assert=require('assert');
// AI work runs as a Ducky agent chat the person watches: the wizard hands the whole brief to an agent
// when a model is picked, the end-card picture is an agent job too, the Export checks offer Fix with AI
// agent, a pill shows the running agent with Watch and Stop, and Regenerate reopens a made video's brief.
const {boot,tick,MEDIA}=require('./wizard-harness.cjs');
(async()=>{
  const started=[],agent={start:async(c,o)=>{started.push(o);const run={chat_id:'chat1',job:o.job,title:'Island Media Kit · job',running:true};c.setState({agentRun:run});return run},open:c=>{started.push({open:c.state.agentRun.chat_id})},stop:async c=>{c.setState(s=>({agentRun:{...s.agentRun,running:false,stopped:true}}))}};
  let {c,calls,toasts}=boot({agent});c.state.media=MEDIA();
  // 1. Built-in planner: the main button plans here, as before.
  await c.openAutoTrailer({kind:'trailer',newSeq:true});c.setState({atStep:'overview',atTitle:'Sky Ducks',atIdea:'race the sky',atMedia:['v1','v2']});
  let v=c.atView();assert.equal(v.atPlanCta,'Plan my video ›');assert.equal(v.atOverviewGo,c.atNext);assert.match(v.atPlanNote,/review the plan/);
  // 2. A model picked: the main button starts the AI agent with the whole brief and closes the wizard.
  c.setState({atPlanner:'codex:gpt-6.1-sol',atPlannerName:'GPT-6.1 Sol',atAiVo:true,atVoiceId:'windows:David',atTarget:22});
  v=c.atView();assert.equal(v.atPlanCta,'✦ Start the AI agent ›');assert.equal(v.atRoles[0].title,'AI agent');assert.ok(!v.atRoles.some(r=>r.key==='script'),'the agent writes its own lines');
  await v.atOverviewGo();
  assert.equal(started[0].job,'make_video');assert.equal(started[0].model,'codex:gpt-6.1-sol');assert.equal(started[0].name,'Sky Ducks · trailer');
  assert.deepEqual(started[0].brief.media_ids,['v1','v2']);assert.equal(started[0].brief.target,22);assert.equal(started[0].brief.ai_voiceover,true);assert.equal(started[0].brief.voice,'windows:David');
  assert.equal(started[0].gateway_id,'','the agent draws the picture with its own image generation by default');assert.equal(started[0].brief.models.images,'agent');
  assert.equal(c.state.atOpen,false);assert.ok(!calls.some(x=>x[0]==='plan'||x[0]==='build'),'nothing is planned or built in the panel');
  // 3. The pill: working, Watch, Stop, then finished.
  let p=c.agentVals(c.state,[]);assert.equal(p.agentShown,true);assert.equal(p.agentRunning,true);assert.equal(p.agentLabel,'AI agent is making the video…');
  p.agentWatch();assert.deepEqual(started[1],{open:'chat1'});await p.agentStop();p=c.agentVals(c.state,[]);assert.equal(p.agentRunning,false);assert.equal(p.agentLabel,'AI agent stopped');p.agentDismiss();assert.equal(c.agentVals(c.state,[]).agentShown,false);
  // 4. Export checks: Fix with AI agent sends the failing checks for this video.
  const checks=[{bg:'var(--red)',label:'Length 15–30 seconds',detail:'0.0s'},{bg:'var(--green)',label:'Project size 16:9',detail:'16:9'},{bg:'var(--red)',label:'16:9 sources',detail:'none'}];
  p=c.agentVals(c.state,checks);assert.equal(p.canFixWithAgent,true);await p.fixWithAgent();
  const fix=started[started.length-1];assert.equal(fix.job,'fix_issues');assert.equal(fix.sequence_id,'s1');assert.deepEqual(fix.checks,[{label:'Length 15–30 seconds',detail:'0.0s'},{label:'16:9 sources',detail:'none'}]);
  assert.equal(c.agentVals(c.state,checks).canFixWithAgent,false,'not while an agent works');
  // 5. The end-card picture is an agent job; when it finishes the picture goes on the end card.
  c.setState({agentRun:null,atOpen:true,atStep:'artwork',atImgModel:'openai.image'});await c.atImgGateways;await tick();
  if(!c.state.atImgGateways)c.setState({atImgGateways:[{id:'openai.image',label:'GPT Image',available:true}]});
  c.atMakePicture();assert.equal(c.state.atImgAsk,true,'asks before anything is spent');await c.atPictureGo();
  const pic=started[started.length-1];assert.equal(pic.job,'end_card_picture');assert.equal(pic.gateway_id,'openai.image');assert.ok(!calls.some(x=>x[1]==='imk_gateway_generate'),'the panel does not call the paid model itself');
  c.setState(s=>({media:[...s.media,{id:'pic9',kind:'image',name:'End card picture',url:'blob:p'}]}));c.agentFinished({job:'end_card_picture'});assert.equal(c.state.atLogo,'pic9');
  // ...or the agent draws it itself: no paid model, still asked first
  c.setState({atImgModel:'agent',atPicAgent:false});v=c.atView();assert.equal(v.atImageRole[0].value,'The AI agent draws it');assert.equal(v.atCantPicture,false);
  c.atMakePicture();assert.match(c.atView().atImgAskText,/looks at your footage/);await c.atPictureGo();
  const own=started[started.length-1];assert.equal(own.job,'end_card_picture');assert.equal(own.gateway_id,'');
  assert.equal(c.atView().atPicLabel,'↻ Make another picture','the same button makes another');
  // 6. Regenerate reopens the wizard with the brief the video was made from.
  ({c,calls}=boot({agent,rpc:async(m,p)=>{calls.push(['rpc',m,p]);if(m==='imk_trailer_get')return{item:{target:26,brief:{video_type:'trailer',title:'Old Title',idea:'old idea',island_code:'1111-2222-3333',style:{type:'cinematic',mood:'epic',look:'neon'},ai_voiceover:true,voice:'windows:David'}}};if(m==='imk_voices')return{voices:[],default:''};return{}}}));
  c.state.media=MEDIA();await c.regenerateVideo();
  assert.equal(c.state.atOpen,true);assert.equal(c.state.atStep,'overview');assert.equal(c.state.atTitle,'Old Title');assert.equal(c.state.atTarget,26);assert.equal(c.state.atType,'cinematic');assert.equal(c.state.atAiVo,true);assert.equal(c.state.atNewSeq,true);
  // 7. A Discover (Epic) trailer: no end card, no picture role, no text hint asking for words.
  c.setState({atType:'discover',atLogo:'pic9',media:[...MEDIA(),{id:'pic9',kind:'image',name:'Logo',url:'blob:p'}]});v=c.atView();
  assert.ok(!v.atRoles.some(r=>r.key==='images'));assert.equal(v.atHasLogo,false);assert.match(v.atLogoStatus,/No end card/);assert.match(v.atSumLogo,/No text, logo or end card/);
  assert.equal(v.atHeroChips[0].label,'Discover (Epic)');c.setState({atType:'gameplay'});assert.equal(c.atView().atHasLogo,true,'the other types keep their end card');
  console.log('PASS AI jobs run as a watchable agent chat: wizard hands over the brief, picture job, Fix with AI agent, pill with Watch / Stop, Regenerate');
})().catch(e=>{console.error('FAIL',e.stack||e.message);process.exitCode=1});
