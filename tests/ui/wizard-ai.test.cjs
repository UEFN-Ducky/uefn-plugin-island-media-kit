const assert=require('assert');
// Generate video wizard, AI team: each role uses Ducky's model picker, and an in-panel list (search,
// models grouped by provider, built-in choices) when this Ducky has none. The choices travel on the
// brief as brief.models; AI voice-over lines come from IMK.voice.writeLines and are editable before
// Create; the end-card picture is made only after the person confirms the spend.
const {boot,tick,MEDIA}=require('./wizard-harness.cjs');
const MODELS=vision=>({default_model:'openai:gpt-6',models:[
  {id:'gpt-6',name:'GPT-6',provider:'OpenAI',provider_key:'openai',supports_vision:vision},{id:'gpt-6-mini',name:'GPT-6 mini',provider:'OpenAI',provider_key:'openai',supports_vision:false},
  {id:'claude-x',name:'Claude X',provider:'Anthropic',provider_key:'anthropic',supports_vision:vision},{id:'llama:8b',name:'Llama 8B',provider:'Ollama',provider_key:'ollama',is_local:true,supports_vision:false}]});
const btn={currentTarget:{getBoundingClientRect:()=>({left:600,right:900,top:300,bottom:338}),closest:()=>({scrollTop:40})}};
(async()=>{
  // 1. this Ducky has no picker and every model says it cannot read pictures: the list shows them all
  let {c,calls}=boot({host:async(m,p)=>{calls.push(['host',m,p]);if(m==='models.list')return MODELS(false);throw Error('unknown method: '+m)}});
  c.state.media=MEDIA();await c.openAutoTrailer({kind:'trailer'});c.setState({atStep:'overview'});
  let v=c.atView();assert.deepEqual(v.atRoles.map(r=>r.key),['plan','images'],'roles: plans the cut, makes pictures (voice-over only when it is on)');
  assert.equal(v.atRoles[0].value,'Built-in planner (no AI)');assert.equal(v.atRoles[1].value,'GPT Image','an available image model is ready to use');
  await v.atRoles[0].onChoose(btn);
  assert.ok(calls.some(x=>x[1]==='ui.pickModel'&&x[2].purpose==='agent'),"Ducky's own picker is tried first, offering models and coding agents");
  v=c.atView();assert.equal(v.atPickOpen,true,'then the in-panel list opens');assert.equal(v.atPickTitle,'Who makes it');assert.match(v.atPickPos,/^left:\d+px;top:\d+px;max-height:\d+px$/);
  assert.deepEqual(v.atPickTop.map(o=>o.name),['Built-in planner','AI agent · Ducky’s default model']);assert.equal(v.atPickTop[0].mark,'✓');
  assert.deepEqual(v.atPickGroups.map(g=>g.name+' '+g.count),['OpenAI 2','Anthropic 1','Ollama 1'],'every model, grouped by provider');
  assert.deepEqual(v.atPickGroups[2].items[0].tags,['Local']);
  v.atPickQuery({target:{value:'claude'}});v=c.atView();assert.deepEqual(v.atPickGroups.map(g=>g.name),['Anthropic']);assert.equal(v.atPickTop.length,0);
  v.atPickKey({key:'Enter',preventDefault(){}});assert.equal(c.state.atPlanner,'anthropic:claude-x','Enter picks the first match, as the backend:model id llm.complete takes');
  assert.equal(c.state.atPick,null);v=c.atView();assert.equal(v.atRoles[0].value,'Claude X');assert.equal(v.atRoles[0].hasAlt,true);
  // scrolling the step away closes the list; a scroll that does not move it does not
  await v.atRoles[1].onChoose(btn);assert.equal(c.state.atPick.role,'images');c.atOnScroll({currentTarget:{scrollTop:44}});assert.ok(c.state.atPick,'a few pixels keep it open');
  v=c.atView();assert.deepEqual(v.atPickGroups.map(g=>g.items.map(o=>o.name).join()),['GPT Image'],'only image models that are available');assert.match(v.atPickNote,/only when you ask/);
  c.atOnScroll({currentTarget:{scrollTop:200}});assert.equal(c.state.atPick,null);
  await v.atRoles[1].onChoose(btn);c.atKey({key:'Escape',preventDefault(){},stopPropagation(){}});assert.equal(c.state.atPick,null,'Escape closes the list');
  v=c.atView();v.atRoles[0].onAlt();assert.equal(c.state.atPlanner,'','Use built-in');
  // AI voice-over adds the script role, and every choice travels on the brief
  c.setState({atAiVo:true});v=c.atView();assert.deepEqual(v.atRoles.map(r=>r.key),['plan','script','images']);assert.equal(v.atScriptRole[0].value,'Ducky’s default model');
  await v.atScriptRole[0].onChoose(btn);v=c.atView();assert.equal(v.atPickTitle,'Writes the voice-over');assert.equal(v.atPickTop[0].name,'Ducky’s default model');
  v.atPickGroups[0].items[1].onClick();assert.equal(c.state.atScriptModel,'openai:gpt-6-mini');
  v=c.atView();await v.atChooseVoice(btn);v=c.atView();assert.deepEqual(v.atPickGroups.map(g=>g.name),['Windows','ElevenLabs']);v.atPickGroups[1].items[0].onClick();assert.equal(c.state.atVoiceId,'eleven:rachel');
  c.setState({atPlanner:'default'});
  assert.deepEqual(c.atBrief().models,{plan:'default',script:'openai:gpt-6-mini',images:'openai.image'});assert.equal(c.atBrief().ai_voiceover,true);assert.equal(c.atBrief().voice,'eleven:rachel');

  // 2. models carry supports_vision: the planner list keeps the ones that read pictures
  ({c}=boot({host:async m=>{if(m==='models.list')return MODELS(true);throw Error('unknown method: '+m)}}));await c.openAutoTrailer({kind:'trailer'});
  await c.atChoose('plan')(btn);v=c.atView();assert.deepEqual(v.atPickGroups.map(g=>g.items.map(o=>o.name).join()),['GPT-6','Claude X']);assert.match(v.atPickNote,/read pictures/);
  c.setState({atPick:null});await c.atChoose('script')(btn);v=c.atView();assert.equal(v.atPickGroups.reduce((n,g)=>n+g.items.length,0),4,'the voice-over writer may be any model');

  // 3. Ducky's picker is there: it decides, nothing else opens
  ({c}=boot({host:async(m,p)=>{if(m==='ui.pickModel')return{model:'openai:gpt-6',name:'GPT-6'};if(m==='models.list')return MODELS(false);throw Error('unknown method: '+m)}}));await c.openAutoTrailer({kind:'trailer'});
  await c.atChoose('plan')(btn);assert.equal(c.state.atPlanner,'openai:gpt-6');assert.equal(c.state.atPick,null);
  // 4. no model list on this Ducky: built-in choices and a note, never an empty dead end
  ({c}=boot());await c.openAutoTrailer({kind:'trailer'});await c.atChoose('plan')(btn);v=c.atView();
  assert.equal(v.atPickTop.length,2);assert.equal(v.atPickGroups.length,0);assert.match(v.atPickNote,/Update Ducky/);

  // 5. plan with AI voice-over: writeLines gets the brief, the plan and the script model; the lines are editable and go to build unchanged
  let got=null;({c,calls}=boot({voice:{writeLines:async(cc,args)=>{got=args;return{...args.plan,voiceover:[{id:'l1',section_id:'hook',text:'Drop in.',at:.4,voice:'windows:David'},{id:'l2',section_id:'end',text:'Play now.',at:5.2,voice:'windows:David'}]}}}}));
  c.state.media=MEDIA();await c.openAutoTrailer({kind:'trailer',newSeq:true});c.setState({atMedia:['v1'],atAiVo:true,atScriptModel:'anthropic:claude-x',atPlanner:'openai:gpt-6'});
  await c.atPlanRun();assert.equal(c.state.atStep,'plan',c.state.atError);
  assert.equal(calls.find(x=>x[0]==='draft')[1],'openai:gpt-6','the plan model still drafts through IMK.trailer.draft');
  assert.equal(got.model,'anthropic:claude-x');assert.equal(got.brief.ai_voiceover,true);assert.ok(Array.isArray(got.plan.sections));
  v=c.atView();assert.equal(v.atHasVo,true);assert.deepEqual(v.atVoLines.map(l=>l.time+' '+l.section+' '+l.text),['0:00.4 Hook Drop in.','0:05.2 End card Play now.']);
  v.atVoLines[0].onText({target:{value:'Dive in!'}});v=c.atView();v.atVoLines[1].onRemove();
  await c.atBuild();const built=calls.find(x=>x[0]==='build');assert.deepEqual(built[1].voiceover.map(l=>l.text),['Dive in!']);assert.equal(built[2].newSequence,true);
  // the model could not write the lines: the built-in lines come back with the reason, and the Plan step says so
  ({c}=boot({voice:{writeLines:async(cc,{plan})=>({...plan,voiceover:[{id:'vo-hook',section_id:'hook',text:'Duck.',at:.3,voice:''}],voiceover_writer:'built-in',voiceover_error:'The model returned nothing.'})}}));
  c.state.media=MEDIA();await c.openAutoTrailer({kind:'trailer'});c.setState({atMedia:['v1'],atAiVo:true});await c.atPlanRun();v=c.atView();
  assert.equal(v.atHasVo,true);assert.match(v.atVoNote,/could not write the voice-over \(The model returned nothing\), so simple built-in lines/);assert.match(v.atVoVoice,/^Built-in lines · spoken by Microsoft David$/);
  // 6. without IMK.voice the video is still planned, with a short note
  ({c}=boot());c.state.media=MEDIA();await c.openAutoTrailer({kind:'trailer'});c.setState({atMedia:['v1'],atAiVo:true});await c.atPlanRun();
  assert.equal(c.state.atStep,'plan');v=c.atView();assert.equal(v.atHasVo,false);assert.equal(v.atHasVoNote,true);assert.match(v.atVoNote,/without it/);
  // 7. a gameplay video never asks for voice-over or pictures
  ({c}=boot());c.state.media=MEDIA();await c.openAutoTrailer({kind:'gameplay_video'});c.setState({atAiVo:true,atImgModel:'openai.image'});
  assert.equal(c.atBrief().ai_voiceover,false);assert.equal(c.atBrief().models.images,'none');assert.deepEqual(c.atView().atRoles.map(r=>r.key),['plan']);

  // 8. end-card picture: nothing is spent until the person confirms; the picture becomes the end-card image
  ({c,calls}=boot({assets:{hydrate:async()=>'data:image/png;base64,P'}}));c.state.media=MEDIA();await c.openAutoTrailer({kind:'trailer'});c.setState({atStep:'artwork',atIdea:'Sky races.'});
  c.importFiles=async fs=>{for(const f of fs)c.setState(s=>({media:[...s.media,{id:'pic',kind:'image',name:f.name}]}))};
  v=c.atView();assert.equal(v.atCantPicture,false);v.atMakePicture();assert.equal(c.atView().atImgAsk,true);assert.ok(!calls.some(x=>x[1]==='imk_gateway_generate'),'asking spends nothing');
  v=c.atView();v.atPictureCancel();assert.equal(c.state.atImgAsk,false);
  v.atMakePicture();await c.atView().atPictureGo();
  const gen=calls.find(x=>x[1]==='imk_gateway_generate');assert.equal(gen[2].confirm_spend,true);assert.equal(gen[2].gateway_id,'openai.image');assert.equal(gen[2].project_id,'p');
  assert.match(gen[2].prompt,/Duck/);assert.match(gen[2].prompt,/Sky races\. Style/,'one full stop after the idea');assert.match(gen[2].prompt,/No text/);
  assert.equal(c.state.atLogo,'pic');assert.equal(c.state.atBusy,'');assert.equal(c.atView().atHasEndImg,false,'the new image row has no picture url in this stub');
  // no image model connected: the button is off and says why
  ({c}=boot({rpc:async m=>m==='imk_gateway_capabilities'?{ok:false,code:'host_gateway_facade_unavailable'}:{}}));await c.openAutoTrailer({kind:'trailer'});v=c.atView();
  assert.equal(v.atCantPicture,true);assert.match(v.atPictureHint,/Connect an image plugin/);assert.equal(v.atImageRole[0].value,'No image model connected');
  console.log('PASS Wizard AI team: Ducky picker first, searchable grouped fallback, brief.models, AI voice-over lines editable before Create, paid picture only after confirm');
})().catch(e=>{console.error('FAIL',e.message);process.exitCode=1});
