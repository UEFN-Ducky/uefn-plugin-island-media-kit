/* Generate video wizard (trailers and gameplay videos): its steps, footage, audio, overview, plan
   and Create. Mixed into the panel component (see logic.js: class Component extends ...). */
window.IMKWizardMixin=Base=>class extends Base{
  // ---- Generate video: one wizard for trailers and gameplay videos. Steps: Video, Artwork, Footage,
  // Audio, Overview, Plan. Nothing is created until Create video on the last step.
  openAutoTrailer=async opts=>{const s=this.state;if(!s.pid){this.toast('Open a project first');return}
    const o=opts&&typeof opts==='object'&&!opts.nativeEvent&&!opts.target?opts:{};const kind=o.kind||(s.vMode==='gameplay'?'gameplay_video':'trailer');
    const vids=s.media.filter(m=>m.kind==='video'&&!m.demo);const cur=(s.clips||[]).filter(c=>c.track===this.mainId());
    this.setState({atOpen:true,atStep:'video',atVisited:{video:true},atBusy:'',atError:'',atKind:kind,atNewSeq:o.newSeq===true||cur.length>0,
      atTitle:s.atTitle??(s.projName||''),atIdea:s.atIdea??'',atCode:s.atCode??'',atType:s.atType||'gameplay',atMood:s.atMood||'hype',atLook:s.atLook||'vibrant',atTarget:s.atTarget||24,
      atGpMedia:s.atGpMedia&&vids.some(m=>m.id===s.atGpMedia)?s.atGpMedia:((vids.slice().sort((a,b)=>(b.duration||0)-(a.duration||0))[0])||{}).id||'',atGpStart:s.atGpStart||0,atGpLen:s.atGpLen||30,
      atMusic:s.atMusic??'',atVoice:s.atVoice??'',atLogo:s.atLogo??((s.media.find(m=>m.kind==='image'&&/logo/i.test(m.name||''))||{}).id||''),atMedia:s.atMedia&&s.atMedia.length?s.atMedia.filter(id=>vids.some(m=>m.id===id)):vids.map(m=>m.id),
      atPlanner:s.atPlanner||'',atPlannerName:s.atPlannerName||'',atPlan:null});
    if(!s.atVoices){IMK.rpc('imk_voices',{}).then(r=>this.setState({atVoices:r.voices||[],atVoiceId:this.state.atVoiceId||r.default||''})).catch(()=>this.setState({atVoices:[]}))}
    if(!s.atModels){try{const r=await IMK.trailer.models();this.setState({atModels:r.models||[]})}catch(e){this.setState({atModels:[]})}}};
  AT_STEPS=[['video','Video'],['artwork','Artwork'],['footage','Footage'],['audio','Audio'],['overview','Overview'],['plan','Plan']];
  atGo=step=>this.setState(s=>({atStep:step,atError:'',atVisited:{...(s.atVisited||{}),[step]:true}}));
  atNext=()=>{const order=this.AT_STEPS.map(x=>x[0]),i=order.indexOf(this.state.atStep);const err=this.atStepError(this.state.atStep);if(err){this.setState({atError:err});return}if(order[i+1]==='plan'){this.atPlanRun();return}this.atGo(order[Math.min(order.length-1,i+1)])};
  atBack=()=>{const order=this.AT_STEPS.map(x=>x[0]),i=order.indexOf(this.state.atStep);this.atGo(order[Math.max(0,i-1)])};
  atStepError(step){const s=this.state,gp=s.atKind==='gameplay_video';
    if(step==='footage'){const vids=s.media.filter(m=>m.kind==='video'&&!m.demo);if(!vids.length)return 'Add a recording first: "Add your own footage".';if(gp&&!s.atGpMedia)return 'Pick the recording for the gameplay video.';if(!gp&&!(s.atMedia||[]).length)return 'Pick at least one recording.'}
    return ''}
  atField=k=>e=>this.setState({[k]:e.target.type==='range'?+e.target.value:e.target.value});
  atToggleMedia=id=>()=>this.setState(s=>({atMedia:(s.atMedia||[]).includes(id)?s.atMedia.filter(x=>x!==id):[...(s.atMedia||[]),id]}));
  atAddedImage=async files=>{const before=new Set(this.state.media.map(m=>m.id));await this.importFiles(files);await new Promise(r=>setTimeout(r,80));const added=this.state.media.find(m=>m.kind==='image'&&!before.has(m.id));if(added)this.setState({atLogo:added.id});return added};
  atUseProjectLogo=async()=>{const url=this.state.out?.logo;if(!url)return;try{const blob=await (await fetch(url)).blob();await this.atAddedImage([new File([blob],'island-logo.png',{type:blob.type||'image/png'})])}catch(e){this.toast(IMK.errorSummary(e).message)}};
  atUploadLogo=async e=>{const files=[...(e.target.files||[])];e.target.value='';if(files.length)await this.atAddedImage(files)};
  atAddFootage=async()=>{try{this.setState({atBusy:'Opening the file picker…',atError:''});const m=await IMK.media.pick(this,'video');this.setState({atBusy:''});if(!m)return;
    this.setState(s=>({media:s.media.some(x=>x.id===m.id)?s.media:[...s.media,m],atMedia:[...new Set([...(s.atMedia||[]),m.id])],atGpMedia:s.atKind==='gameplay_video'?m.id:s.atGpMedia}));this.toast(m.name+' added · it is processed in the background')}
    catch(e){this.setState({atBusy:'',atError:IMK.errorSummary(e).message})}};
  atAddMusic=async()=>{try{this.setState({atBusy:'Opening the file picker…',atError:''});const m=await IMK.media.pick(this,'audio');this.setState({atBusy:''});if(!m)return;
    this.setState(s=>({media:s.media.some(x=>x.id===m.id)?s.media:[...s.media,m],atMusic:m.id}))}catch(e){this.setState({atBusy:'',atError:IMK.errorSummary(e).message})}};
  atAddVoice=async(row,label)=>{const pid=this.state.pid;const hydrated=await IMK.assets.hydrate(row,pid);this.setState(s=>({media:s.media.some(x=>x.id===hydrated.id)?s.media:[...s.media,hydrated],atVoice:hydrated.id,atBusy:''}));this.toast(label)};
  atGenerateVoice=async()=>{const s=this.state;if(!(s.atScript||'').trim()){this.setState({atError:'Write the voice-over script first.'});return}
    this.setState({atBusy:'Speaking the voice-over…',atError:''});
    try{if(await this.save()!==true)throw Error('Save the project first.');const r=await IMK.rpc('imk_voiceover_generate',{project_id:s.pid,text:s.atScript,voice:s.atVoiceId||''});await this.atAddVoice(r.item,'Voice-over ready')}
    catch(e){this.setState({atBusy:'',atError:IMK.errorSummary(e).message})}};
  atRecord=async()=>{const s=this.state;
    if(s.atRecording){this.setState({atBusy:'Saving the recording…'});try{const take=await IMK.host('audio.recordStop',{id:s.atRecording.id});this.setState({atRecording:null});if(await this.save()!==true)throw Error('Save the project first.');
        const r=await IMK.rpc('imk_voiceover_save',{project_id:s.pid,b64:take.b64,mime:take.mime,name:'Voice-over recording'});await this.atAddVoice(r.item,'Recording added ('+take.seconds+' s)')}
      catch(e){this.setState({atRecording:null,atBusy:'',atError:IMK.errorSummary(e).message})}return}
    try{const r=await IMK.host('audio.recordStart',{});this.setState({atRecording:{id:r.id,started:Date.now()},atError:''})}
    catch(e){const m=String(e?.message||'');this.setState({atError:/unknown method/i.test(m)?'Recording from the microphone arrives with the next Ducky update. Generate the voice-over from the script for now.':IMK.errorSummary(e).message})}};
  atPickModel=async()=>{try{const r=await IMK.host('ui.pickModel',{purpose:'video',current:this.state.atPlanner||'',title:'Pick the model that plans your video'});if(r&&r.model)this.setState({atPlanner:r.model,atPlannerName:r.name||r.model,atModelSelect:false})}
    catch(e){if(/unknown method/i.test(String(e?.message||'')))this.setState({atModelSelect:true});else this.toast(IMK.errorSummary(e).message)}};
  atPlannerSelect=e=>{const v=e.target.value;const m=(this.state.atModels||[]).find(x=>x.id===v);this.setState({atPlanner:v==='builtin'?'':v,atPlannerName:v==='builtin'?'':v==='default'?'Default model':(m?.name||v)})};
  atBrief(){const s=this.state;return{video_type:s.atKind,title:s.atTitle||'',idea:s.atIdea||'',island_code:s.atCode||'',style:{type:s.atType||'gameplay',mood:s.atMood||'hype',look:s.atLook||'vibrant'},
    music_media_id:s.atKind==='trailer'?(s.atMusic||null):null,voice_media_id:s.atKind==='trailer'?(s.atVoice||null):null,logo_media_id:s.atLogo||null,gameplay_media_id:s.atGpMedia||null,gameplay_start:+s.atGpStart||0}}
  atPlanRun=async seed=>{const s=this.state;if(s.atBusy)return;const gp=s.atKind==='gameplay_video';
    const chosen=s.media.filter(m=>m.kind==='video'&&!m.demo&&(gp?m.id===s.atGpMedia:(s.atMedia||[]).includes(m.id)));if(!chosen.length){this.setState({atError:'Pick footage first.',atStep:'footage'});return}
    const notReady=chosen.filter(m=>m.source_kind==='linked'&&m.ingest_status!=='ready');if(notReady.length){this.setState({atError:notReady.map(m=>m.name).join(', ')+' '+(notReady.length>1?'are':'is')+' still processing. Wait for it to finish (the tile shows its progress), then plan.'});return}
    this.setState({atBusy:'Preparing footage…',atError:''});
    try{const missing=gp?[]:chosen.filter(m=>!m.scenes||!m.scenes.length);
      if(missing.length){this.setState({atBusy:'Analysing '+missing.length+' clip'+(missing.length>1?'s':'')+' for its best moments…'});const ok=await IMK.jobs.analyze(this,missing.map(m=>m.id));if(!ok)throw Error('Scene analysis did not complete.')}
      const brief=this.atBrief(),ids=chosen.map(m=>m.id),target=gp?(+s.atGpLen||30):(s.atTarget||24),useSeed=seed??(s.atSeed||1);let draft=null;
      if(s.atPlanner){this.setState({atBusy:'Asking '+(s.atPlannerName||'the model')+' for a plan…'});draft=await IMK.trailer.draft(this,brief,target,ids,s.atPlanner==='default'?'':s.atPlanner)}
      this.setState({atBusy:gp?'Placing the take…':'Picking shots…'});const plan=await IMK.trailer.plan(this,brief,target,useSeed,ids,draft);
      this.setState(st=>({atPlan:plan,atStep:'plan',atVisited:{...(st.atVisited||{}),plan:true},atSeed:useSeed,atBusy:''}))}
    catch(e){this.setState({atBusy:'',atError:IMK.errorSummary(e).message})}};
  atRepick=()=>this.atPlanRun((this.state.atSeed||1)+1);
  atSection=(id,key)=>e=>{const v=['length','cut_every','energy'].includes(key)?+e.target.value:e.target.value;this.setState(s=>({atPlan:{...s.atPlan,sections:s.atPlan.sections.map(q=>q.id===id?{...q,[key]:v}:q)}}))};
  atTake=key=>e=>{const v=+e.target.value;this.setState(s=>({atPlan:{...s.atPlan,sections:s.atPlan.sections.map(q=>{if(q.role!=='take')return q;const shots=q.shots.map(x=>{const m=this.md(x.media_id)||{},dur=m.duration||1e9;let a=x.in,b=x.out;if(key==='in'){const len=b-a;a=Math.max(0,Math.min(v,dur-1));b=Math.min(dur,a+len)}else b=Math.min(dur,a+Math.max(5,v));return{...x,in:+a.toFixed(3),out:+b.toFixed(3)}});return{...q,shots:shots,length:+(shots[0]?shots[0].out-shots[0].in:0).toFixed(1)}})}}))};
  atUse=(id,i)=>()=>this.setState(s=>({atPlan:{...s.atPlan,sections:s.atPlan.sections.map(q=>q.id===id?{...q,shots:q.shots.map((x,j)=>j===i?{...x,use:!x.use}:x)}:q)}}));
  atSwap=(id,i)=>()=>{const s=this.state,plan=s.atPlan,sec=plan.sections.find(q=>q.id===id),shot=sec.shots[i],want=shot.out-shot.in;const usedKeys=new Set(plan.sections.flatMap(q=>q.shots.map(x=>x.media_id+':'+x.in)));const pool=[];
    for(const m of s.media.filter(x=>x.kind==='video'&&(s.atMedia||[]).includes(x.id)&&x.scenes))for(const sc of m.scenes){if(sc.flag||sc.tag==='Lobby'||sc.tag==='Idle / menus')continue;const span=sc.end-sc.start,n=Math.max(1,Math.ceil(span/2));
      for(let k=0;k<n;k++){const a0=sc.start+k*span/n,b0=sc.start+(k+1)*span/n,len=Math.min(want,b0-a0);if(len<.4)continue;const a=+Math.max(a0,Math.min((a0+b0)/2-len/2,b0-len)).toFixed(3);if(usedKeys.has(m.id+':'+a))continue;const energy=(sc.score>1?sc.score/100:sc.score)||0;
        pool.push({media_id:m.id,in:a,out:+(a+len).toFixed(3),score:energy,tag:sc.tag||'Scene',use:true,d:Math.abs(energy-sec.energy)+(m.id===shot.media_id&&Math.abs(a-shot.in)<20?.35:0)+Math.random()*.05})}}
    if(!pool.length){this.toast('No other shot to swap in');return}pool.sort((a,b)=>a.d-b.d);const next=pool[0];delete next.d;
    this.setState(st=>({atPlan:{...st.atPlan,sections:st.atPlan.sections.map(q=>q.id===id?{...q,shots:q.shots.map((x,j)=>j===i?next:x)}:q)}}))};
  atBuild=async()=>{const s=this.state;if(s.atBusy||!s.atPlan)return;const gp=s.atKind==='gameplay_video';this.setState({atBusy:'Creating the video…',atError:''});
    try{const name=(s.atTitle||'').trim()?(s.atTitle.trim()+(gp?' · gameplay':' · trailer')):'';const r=await IMK.trailer.build(this,s.atPlan,{newSequence:!!s.atNewSeq,name});
      this.setState({atOpen:false,atBusy:'',atPlan:null,tab:'video'});this.toast((gp?'Gameplay video':'Trailer')+' created · '+(r.clips||0)+' clip'+(r.clips===1?'':'s')+' · '+(+(r.duration||0)).toFixed(1)+' s. Everything stays editable.');this.tNow=0;this.setState({t:0},()=>this.zoomFit())}
    catch(e){this.setState({atBusy:'',atError:IMK.errorSummary(e).message})}};
  atView(){const s=this.state;if(!s.atOpen)return{atOpen:false};const gp=s.atKind==='gameplay_video',step=s.atStep||'video';
    const inp='border:1px solid var(--border);background:var(--input-bg);color:var(--fg);font:inherit;font-size:12px;padding:6px 8px;border-radius:3px;outline:none;min-width:0';
    const btn='border:1px solid var(--border);background:transparent;color:var(--fg);font:inherit;font-size:12px;padding:6px 10px;border-radius:3px;cursor:pointer;white-space:nowrap';
    const primary='border:0;background:var(--accent);color:var(--fg-inverse);font:inherit;font-size:12px;font-weight:700;padding:8px 14px;border-radius:3px;cursor:pointer;white-space:nowrap';
    const chip=(group,id,label)=>{const on=s[group]===id;return{label,onClick:()=>this.setState({[group]:id}),bg:on?ACC:'transparent',color:on?INK:'var(--fg-dim)',border:on?ACC:'var(--border)'}};
    const chips=[['atType','gameplay','Gameplay'],['atType','cinematic','Cinematic'],['atType','short','Short'],['atMood','hype','mood: hype'],['atMood','chill','mood: chill'],['atMood','epic','mood: epic'],['atMood','funny','mood: funny'],['atLook','vibrant','look: vibrant'],['atLook','cinema','look: cinema'],['atLook','warm','look: warm'],['atLook','night','look: night'],['atLook','noir','look: noir'],['atLook','dream','look: dream'],['atLook','original','look: original']].map(([g,i,l])=>chip(g,i,l));
    const kinds=[['trailer','Trailer','15–30 s · cuts, text, music and voice-over · for the Hero carousel and Epic’s Picks'],['gameplay_video','Gameplay video','One unedited take of real gameplay with the game’s own sound']].map(([id,label,sub])=>{const on=s.atKind===id;return{label,sub,onClick:()=>this.setState({atKind:id}),bg:on?'var(--blue-dim)':'transparent',border:on?ACC:'var(--border)',mark:on?'●':'○'}});
    const vids=s.media.filter(m=>m.kind==='video'&&!m.demo),audio=s.media.filter(m=>m.kind==='audio'&&!m.demo);
    const status=m=>m.source_kind==='linked'&&m.ingest_status!=='ready'?(m.ingest_status==='failed'?'failed · click its tile to retry':'processing '+Math.round((m.ingest_progress||0)*100)+'%'):m.scenes&&m.scenes.length?m.scenes.length+' scenes found':gp?'ready':'ready · analysed when you plan';
    const footage=vids.map(m=>{const on=gp?s.atGpMedia===m.id:(s.atMedia||[]).includes(m.id);const f=(m.frames||[])[0];return{name:m.name,dur:tc(m.duration||0),sub:status(m),thumb:f?'url("'+f+'")':'none',mark:on?'✓':'',onClick:gp?()=>this.setState({atGpMedia:m.id}):this.atToggleMedia(m.id),border:on?ACC:'var(--border)',bg:on?'var(--blue-dim)':'transparent'}});
    const o=s.out||{},asset=(label,img,has,hint)=>({label,img:img?'url("'+img+'")':'none',has,mark:has?'':'—',sub:has?'Ready':hint,border:has?'var(--border)':'var(--border-light)',opacity:has?'1':'.55'});
    const logoMedia=s.media.find(m=>m.id===s.atLogo);
    const assets=[asset('Key art',s.src,!!s.src,'Add in Thumbnails'),asset('Island logo',o.logo,!!o.logo,'Made from key art'),asset('Landscape',o.landLogo,!!o.landLogo,'Rendered in Thumbnails'),asset('Portrait',o.portLogo,!!o.portLogo,'Rendered in Thumbnails'),asset('Lobby background',o.lobby,!!o.lobby,'Optional')];
    const voices=(s.atVoices||[]).map(v=>({id:v.id,label:(v.provider==='Windows'?'Windows':v.provider)+' · '+v.label+(v.lang?' ('+v.lang+')':'')}));
    const voiceMedia=s.media.find(m=>m.id===s.atVoice),musicMedia=s.media.find(m=>m.id===s.atMusic);
    const plan=s.atPlan||{sections:[]},total=plan.sections.reduce((n,q)=>n+(+q.length||0),0)||1;
    const colors={hook:'var(--blue-dim)',feature:'color-mix(in srgb, var(--blue-dim) 70%, var(--card))',montage:'var(--blue-dim)',end:'var(--green-dim)',take:'var(--blue-dim)'};
    const sections=plan.sections.filter(q=>q.role!=='take').map(q=>{const role=q.role||'feature';return{name:q.name,length:String(q.length),cut:String(q.cut_every),energy:String(q.energy),transition:q.transition,text:q.text||'',textHint:role==='montage'?'No text (leave empty)':role==='end'?'Island code or call to action':'A few punchy words',hasShots:role!=='end',
      onName:this.atSection(q.id,'name'),onLength:this.atSection(q.id,'length'),onCut:this.atSection(q.id,'cut_every'),onEnergy:this.atSection(q.id,'energy'),onTransition:this.atSection(q.id,'transition'),onText:this.atSection(q.id,'text'),
      shots:(q.shots||[]).map((x,i)=>{const m=this.md(x.media_id)||{};const frames=m.frames||[],fi=frames.length?Math.min(frames.length-1,Math.floor((x.in/(m.duration||1))*frames.length)):-1;return{thumb:fi>=0?'url("'+frames[fi]+'")':'none',label:(m.name||'?')+' · '+tc(x.in),opacity:x.use?'1':'.45',useLabel:x.use?'✓ use':'skip',useBg:x.use?ACC:'transparent',useColor:x.use?INK:'var(--fg-dim)',useBorder:x.use?ACC:'var(--border)',onUse:this.atUse(q.id,i),onSwap:this.atSwap(q.id,i)}})}});
    const takeSec=plan.sections.find(q=>q.role==='take'),take=takeSec&&takeSec.shots[0],takeM=take?this.md(take.media_id)||{}:{};
    const skipped=plan.skipped||{},warn=[skipped.flagged?skipped.flagged+' flagged moment'+(skipped.flagged>1?'s were':' was')+' skipped (not allowed in UEFN trailers)':'',skipped.idle?skipped.idle+' lobby / idle scene'+(skipped.idle>1?'s':'')+' skipped':''].filter(Boolean).join(' · ');
    const order=this.AT_STEPS.map(x=>x[0]),idx=order.indexOf(step);
    const stepper=this.AT_STEPS.map(([id,label],i)=>{const cur=id===step,seen=!!(s.atVisited||{})[id]&&id!=='plan';return{label:(i+1)+' · '+label,onClick:seen&&!cur?()=>this.atGo(id):()=>{},bg:cur?ACC:'transparent',color:cur?INK:seen?'var(--fg)':'var(--muted)',cursor:seen&&!cur?'pointer':'default'}});
    const plannerLabel=s.atPlanner?(s.atPlannerName||s.atPlanner):'Built-in planner (no AI)';
    const overview=[['Video',gp?'Gameplay video':'Trailer','video'],['Title',s.atTitle||'—','video'],['Idea',s.atIdea||'—','video'],['Island code',s.atCode||'—','video'],...(gp?[['Length',(s.atGpLen||30)+' s from '+tc(+s.atGpStart||0),'video']]:[['Style',[s.atType,s.atMood,s.atLook].join(' · '),'video'],['Length',(s.atTarget||24)+' s','video']]),
      ['Logo on the end card',gp?'— (no overlays in gameplay videos)':logoMedia?logoMedia.name:'none','artwork'],['Footage',gp?((vids.find(m=>m.id===s.atGpMedia)||{}).name||'—'):((s.atMedia||[]).length+' recording'+((s.atMedia||[]).length===1?'':'s')),'footage'],
      ...(gp?[['Sound','The game’s own sound','audio']]:[['Music',musicMedia?musicMedia.name:'none','audio'],['Voice-over',voiceMedia?voiceMedia.name:'none','audio']]),['Creates',s.atNewSeq?'a new '+(gp?'gameplay video':'trailer')+' in this project':'into the current, empty video','overview']].map(([k,v,st])=>({k,v,onEdit:()=>this.atGo(st)}));
    return{atOpen:true,atClose:()=>{if(s.atRecording)IMK.host('audio.recordCancel',{id:s.atRecording.id}).catch(()=>{});this.setState({atOpen:false,atRecording:null})},atTitleText:gp?'Generate a gameplay video':'Generate a trailer',atStepper:stepper,
      atIsVideo:step==='video',atIsArtwork:step==='artwork',atIsFootage:step==='footage',atIsAudio:step==='audio',atIsOverview:step==='overview',atIsPlan:step==='plan',atIsTrailer:!gp,atIsGameplay:gp,
      atInput:inp,atBtn:btn,atPrimary:primary,atSelect:inp,atRow:'display:flex;gap:6px;align-items:center;font-size:12px;flex-wrap:wrap',
      atKinds:kinds,atTitle:s.atTitle||'',atOnTitle:this.atField('atTitle'),atIdea:s.atIdea||'',atOnIdea:this.atField('atIdea'),atCode:s.atCode||'',atOnCode:this.atField('atCode'),atChips:chips,
      atTarget:String(s.atTarget||24),atTargetLabel:(s.atTarget||24)+' s',atOnTarget:this.atField('atTarget'),atGpLen:String(s.atGpLen||30),atGpLenLabel:(s.atGpLen||30)+' s',atOnGpLen:this.atField('atGpLen'),atGpStart:String(s.atGpStart||0),atOnGpStart:this.atField('atGpStart'),
      atAssets:assets,atGoThumbs:()=>this.setState({atOpen:false,tab:'thumbs'}),atLogoStatus:logoMedia?logoMedia.name+' goes on the end card':o.logo?'Your project logo is ready to use':'No logo yet · upload one, or make one in Thumbnails',atLogoColor:logoMedia?'var(--fg)':'var(--muted)',atHasProjectLogo:!!o.logo&&!logoMedia,atUseProjectLogo:this.atUseProjectLogo,atUploadLogo:this.atUploadLogo,atClearLogo:()=>this.setState({atLogo:''}),atHasLogo:!!logoMedia,
      atFootage:footage,atNoFootage:!vids.length,atAddFootage:this.atAddFootage,atFootageHint:gp?'Pick the one recording to use. Epic asks that it opens at the start of the capture (the lobby).':'Pick the recordings the trailer can cut from. Long recordings are fine: only their best moments are used.',
      atMusic:s.atMusic||'',atOnMusic:this.atField('atMusic'),atAudioOpts:audio.filter(m=>m.id!==s.atVoice).map(m=>({id:m.id,name:m.name})),atAddMusic:this.atAddMusic,
      atVoices:voices,atNoVoices:!voices.length,atVoiceId:s.atVoiceId||'',atOnVoiceId:this.atField('atVoiceId'),atScript:s.atScript||'',atOnScript:this.atField('atScript'),atGenerateVoice:this.atGenerateVoice,
      atRecordLabel:s.atRecording?'■ Stop recording':'● Record with microphone',atRecordStyle:s.atRecording?'border:0;background:var(--red);color:#fff;font:inherit;font-size:12px;font-weight:700;padding:6px 10px;border-radius:3px;cursor:pointer':btn,atRecord:this.atRecord,
      atHasVoice:!!voiceMedia,atVoiceName:voiceMedia?voiceMedia.name+' · '+tc(voiceMedia.duration||0):'',atVoiceUrl:voiceMedia?.url||'',atClearVoice:()=>this.setState({atVoice:''}),
      atOverview:overview,atPlannerLabel:plannerLabel,atPickModel:this.atPickModel,atModelSelect:!!s.atModelSelect,atPlanner:s.atPlanner||'builtin',atOnPlanner:this.atPlannerSelect,
      atModels:(s.atModels||[]).filter(m=>m.supports_vision!==false).map(m=>({id:m.provider_key?m.provider_key+':'+m.id:m.id,label:(m.name||m.id)+(m.provider?' ('+m.provider+')':'')})),atUseBuiltin:()=>this.setState({atPlanner:'',atPlannerName:''}),
      atBar:plan.sections.map(q=>({name:q.name,len:(+q.length||((q.shots||[])[0]?(q.shots[0].out-q.shots[0].in):0)).toFixed(1)+'s',flex:String(Math.max(.6,(+q.length||1)/total*10)),bg:colors[q.role||'feature']})),atHasWarn:!!warn,atWarn:warn,atSections:sections,atTransOpts:TRANS.map(([id,label])=>({id,label})),
      atHasTake:!!take,atTakeName:takeM.name||'',atTakeIn:String(take?take.in:0),atTakeLen:String(take?Math.round(take.out-take.in):30),atOnTakeIn:this.atTake('in'),atOnTakeLen:this.atTake('len'),atTakeThumb:(takeM.frames||[])[0]?'url("'+takeM.frames[0]+'")':'none',
      atPlanNote:(plan.planner||'built-in')+' planner · '+plan.sections.reduce((n,q)=>n+(q.shots||[]).filter(x=>x.use).length,0)+' shot'+(gp?'':'s')+' · '+(gp&&take?(take.out-take.in):total).toFixed(1)+' s',atRepick:this.atRepick,atBuild:this.atBuild,atCreateLabel:'✦ Create '+(gp?'gameplay video':'trailer'),
      atShowBack:idx>0,atBack:this.atBack,atNext:this.atNext,atShowNext:step!=='plan',atNextLabel:step==='overview'?'Plan my video ›':'Next ›',atShowRepick:step==='plan'&&!gp,
      atIsBusy:!!s.atBusy,atBusy:s.atBusy||'',atHasError:!!s.atError,atError:s.atError||''}}
};
