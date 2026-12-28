/* Generate video wizard (trailers and gameplay videos): steps, footage, audio, the AI team, overview,
   plan and Create. Mixed into the panel component (see logic.js: class Component extends ...).
   Nothing is created until Create on the last step. */
(function(){
const STEPS=[['video','Video'],['artwork','Artwork'],['footage','Footage'],['audio','Audio'],['overview','Overview'],['plan','Plan']];
const STYLE=[['atType','Type',[['discover','Discover (Epic)'],['gameplay','Gameplay'],['cinematic','Cinematic'],['short','Short']]],
  ['atMood','Mood',[['hype','Hype'],['chill','Chill'],['epic','Epic'],['funny','Funny']]],
  ['atLook','Look',[['vibrant','Vibrant'],['cinema','Cinema'],['warm','Warm'],['night','Night'],['noir','Noir'],['dream','Dream'],['original','Original']]]];
// Kinds of video beyond the short trailer: the recipes in backend/transact/recipes.py [id, name, usual seconds].
const RECIPES=[['montage','Montage or sports highlight',60],['youtube','Long-form YouTube',480],['vertical_short','Vertical short',30],['podcast','Podcast or interview',600],['tutorial','Tutorial or course',300],
  ['product','Product demo or ad',45],['documentary','Documentary',600],['explainer','Explainer or data story',180],['animated_short','Original animated short',90],['recap','Event, family or travel recap',120],
  ['visualizer','Music visualizer',180],['live_vod','Live to VOD',1200],['localization','Localization set',60]];
const STYLE_NAMES={discover:'Discover (Epic)',gameplay:'Gameplay',cinematic:'Cinematic',short:'Short',hype:'Hype',chill:'Chill',epic:'Epic',funny:'Funny',vibrant:'Vibrant',cinema:'Cinema',warm:'Warm',night:'Night',noir:'Noir',dream:'Dream',original:'Original look'};
const TRANS_FALLBACK=[['none','None'],['cross','Crossfade'],['dipBlack','Dip to black'],['dipWhite','Dip to white'],['wipe','Wipe'],['slide','Slide']];
const ROLE_COLOR={hook:'var(--accent)',feature:'var(--blue)',montage:'var(--amber)',end:'var(--green)',take:'var(--accent)'};
// Durations as people read them: 0:12, 4:05, 1:02:09.
const clock=t=>{t=Math.max(0,Math.round(+t||0));const h=Math.floor(t/3600),m=Math.floor(t%3600/60),s=t%60;return (h?h+':'+String(m).padStart(2,'0'):String(m))+':'+String(s).padStart(2,'0')};
const stamp=t=>{t=Math.max(0,+t||0);const m=Math.floor(t/60),s=t-m*60;return m+':'+(s<10?'0':'')+s.toFixed(1)};
const pic=u=>u?'url("'+String(u).replace(/"/g,'%22')+'")':'none';
const plural=(n,w)=>n+' '+w+(n===1?'':'s');
const errText=e=>{try{return IMK.errorSummary(e).message}catch(x){return String((e&&e.message)||e||'Something went wrong.')}};
const unknownMethod=e=>/unknown method/i.test(String((e&&e.message)||''));
const isVideoFile=f=>/^video\//.test(f.type||'')||/\.(mp4|mov|webm|avi|mkv|m4v)$/i.test(f.name||'');
const isAudioFile=f=>/^audio\//.test(f.type||'')||/\.(mp3|wav|ogg|oga|m4a|aac|flac|opus)$/i.test(f.name||'');
const isImageFile=f=>/^image\//.test(f.type||'')||/\.(png|jpe?g|webp)$/i.test(f.name||'');
const halt=e=>{if(e&&typeof e.stopPropagation==='function')e.stopPropagation()};
// The id Ducky's llm.complete takes: backend:model, as Ducky's own model picker returns it.
const qualify=m=>{const id=String((m&&m.id)||'');if(!id)return '';const pk=String(m.provider_key||'').trim().toLowerCase().replace(/-/g,'_');return pk&&!id.startsWith(pk+':')?pk+':'+id:id};

window.IMKWizardMixin=Base=>class extends Base{
  AT_STEPS=STEPS;
  openAutoTrailer=async opts=>{const s=this.state;if(!s.pid){this.toast('Open a project first');return}
    const o=opts&&typeof opts==='object'&&!opts.nativeEvent&&!opts.target?opts:{};const kind=o.kind||(s.vMode==='gameplay'?'gameplay_video':'trailer');
    const media=s.media||[],vids=media.filter(m=>m.kind==='video'&&!m.demo),cur=(s.clips||[]).filter(c=>c.track===this.mainId());
    const longest=(vids.slice().sort((a,b)=>(b.duration||0)-(a.duration||0))[0]||{}).id||'';
    this.setState({atOpen:true,atStep:'video',atVisited:{video:true},atBusy:'',atError:'',atKind:kind,atNewSeq:o.newSeq===true||cur.length>0,
      atTitle:s.atTitle??(s.projName||''),atIdea:s.atIdea??'',atCode:s.atCode??'',atType:s.atType||'gameplay',atMood:s.atMood||'hype',atLook:s.atLook||'vibrant',atTarget:s.atTarget||24,atRecipe:s.atRecipe||'',atChapters:s.atChapters||'',
      atGpMedia:s.atGpMedia&&vids.some(m=>m.id===s.atGpMedia)?s.atGpMedia:longest,atGpStart:s.atGpStart||0,atGpLen:s.atGpLen||30,
      atMusic:s.atMusic&&media.some(m=>m.id===s.atMusic&&m.kind==='audio'&&!m.vo)?s.atMusic:'',atLogo:s.atLogo??((media.find(m=>m.kind==='image'&&/logo/i.test(m.name||''))||{}).id||''),
      atMedia:s.atMedia&&s.atMedia.length?s.atMedia.filter(id=>vids.some(m=>m.id===id)):vids.map(m=>m.id),
      atPlanner:s.atPlanner||'',atPlannerName:s.atPlannerName||'',atScriptModel:s.atScriptModel||'',atScriptModelName:s.atScriptModelName||'',atImgModel:s.atImgModel||'',atAiVo:!!s.atAiVo,
      atPlan:null,atPick:null,atDrag:false,atHover:null,atScrub:null,atPlaying:null,atImgAsk:false,atVoNote:''});
    await this.atLoadLists()};
  atLoadLists=()=>Promise.all([this.atLoadVoices(),this.atLoadModels(),this.atLoadImageModels()]);
  atLoadVoices=async force=>{if(!force&&(this.state.atVoices||[]).length)return;
    try{const r=await IMK.rpc('imk_voices',{});const voices=Array.isArray(r&&r.voices)?r.voices:[];this.setState(st=>({atVoices:voices,atVoiceId:st.atVoiceId&&voices.some(v=>v.id===st.atVoiceId)?st.atVoiceId:((r&&r.default)||(voices[0]||{}).id||'')}))}
    catch(e){this.setState({atVoices:[]})}};
  // Ducky's own model list (the chat composer's). An empty list is fetched again next time.
  atLoadModels=async force=>{if(!force&&(this.state.atModels||[]).length)return;
    try{const r=await IMK.host('models.list',{});this.setState({atModels:Array.isArray(r&&r.models)?r.models.filter(m=>m&&m.id):[],atDefaultModel:(r&&r.default_model)||'',atModelsNote:''})}
    catch(e){this.setState({atModels:[],atModelsNote:unknownMethod(e)?'This version of Ducky cannot list its models yet. Update Ducky to pick one; until then the default model is used.':errText(e)})}};
  atLoadImageModels=async force=>{if(!force&&(this.state.atImgGateways||[]).length)return;
    try{const r=await IMK.rpc('imk_gateway_capabilities',{});const rows=(r&&Array.isArray(r.image_gateways)?r.image_gateways:[]).filter(g=>g&&g.available===true&&g.id);
      // The AI agent draws with its own image generation unless a paid image model is picked.
      this.setState(st=>({atImgGateways:rows,atImgModel:st.atImgModel==='none'||(st.atImgModel==='agent'&&IMK.agent)||rows.some(g=>g.id===st.atImgModel)?st.atImgModel:(IMK.agent?'agent':((rows[0]||{}).id||'none'))}))}
    catch(e){this.setState({atImgGateways:[]})}};

  // ---- steps
  atGo=step=>this.setState(s=>({atStep:step,atError:'',atVisited:{...(s.atVisited||{}),[step]:true},atPick:null,atPlaying:null,atHover:null,atScrub:null,atDrag:false,atImgAsk:false}));
  atNext=()=>{const order=STEPS.map(x=>x[0]),i=order.indexOf(this.state.atStep);const err=this.atStepError(this.state.atStep);if(err){this.setState({atError:err});return}if(order[i+1]==='plan'){this.atPlanRun();return}this.atGo(order[Math.min(order.length-1,i+1)])};
  atBack=()=>{const order=STEPS.map(x=>x[0]),i=order.indexOf(this.state.atStep);this.atGo(order[Math.max(0,i-1)])};
  atStepError(step){const s=this.state,gp=s.atKind==='gameplay_video';
    if(step==='footage'){const vids=(s.media||[]).filter(m=>m.kind==='video'&&!m.demo);if(!vids.length)return 'Add a recording first: drop it here or use "Add your own footage".';if(gp&&!s.atGpMedia)return 'Pick the recording for the gameplay video.';if(!gp&&!(s.atMedia||[]).length)return 'Pick at least one video for the trailer.'}
    return ''}
  atClose=()=>this.setState({atOpen:false,atPick:null,atPlaying:null,atHover:null,atScrub:null,atDrag:false,atImgAsk:false});
  atKey=e=>{if(e&&e.key==='Escape'&&this.state.atPick){if(e.preventDefault)e.preventDefault();halt(e);this.setState({atPick:null})}};
  atField=k=>e=>this.setState({[k]:e.target.type==='range'?+e.target.value:e.target.value});
  atMd(id){return (this.state.media||[]).find(m=>m.id===id)}

  // ---- footage
  atToggleMedia=id=>e=>{halt(e);this.setState(s=>({atMedia:(s.atMedia||[]).includes(id)?s.atMedia.filter(x=>x!==id):[...(s.atMedia||[]),id]}))};
  atPickGameplay=id=>e=>{halt(e);this.setState({atGpMedia:id})};
  atAddFootage=async()=>{try{this.setState({atBusy:'Opening the file picker…',atError:''});const m=await IMK.media.pick(this,'video');this.setState({atBusy:''});if(!m)return;
    this.setState(s=>({media:s.media.some(x=>x.id===m.id)?s.media:[...s.media,m],atMedia:[...new Set([...(s.atMedia||[]),m.id])],atGpMedia:s.atKind==='gameplay_video'?m.id:s.atGpMedia}));this.toast(m.name+' added · it is processed in the background')}
    catch(e){this.setState({atBusy:'',atError:errText(e)})}};
  atHoverIn=id=>()=>{if(this.state.atHover!==id)this.setState({atHover:id,atScrub:null})};
  atHoverOut=id=>()=>{if(this.state.atHover===id||this.state.atScrub)this.setState({atHover:null,atScrub:null})};
  atScrubMove=(id,n)=>e=>{const el=e&&e.currentTarget;if(!n||!el||!el.getBoundingClientRect)return;const r=el.getBoundingClientRect(),fi=Math.max(0,Math.min(n-1,Math.floor((e.clientX-r.left)/Math.max(1,r.width)*n)));const sc=this.state.atScrub;if(!sc||sc.id!==id||sc.fi!==fi)this.setState({atScrub:{id,fi}})};
  // A hovered card plays muted from a little way in, so a long capture does not open on its lobby.
  atVidStart=e=>{const v=e&&e.currentTarget;if(!v)return;try{v.muted=true;if(v.duration>40&&v.currentTime<1)v.currentTime=Math.min(v.duration*.15,120);const p=v.play&&v.play();if(p&&p.catch)p.catch(()=>{})}catch(x){}};
  atPosterSeek=e=>{const v=e&&e.currentTarget;try{if(v&&v.duration>4&&v.currentTime<.5)v.currentTime=Math.min(v.duration*.1,30)}catch(x){}};

  // ---- drag and drop: files from Explorer take the media bin's path (importFiles links videos in place)
  atDropStep(){const s=this.state;return s.atStep==='footage'||(s.atStep==='audio'&&s.atKind!=='gameplay_video')||(s.atStep==='artwork'&&s.atKind!=='gameplay_video')}
  atDragOver=e=>{const types=[...((e&&e.dataTransfer&&e.dataTransfer.types)||[])];if(!types.includes('Files')||!this.atDropStep())return;e.preventDefault();try{e.dataTransfer.dropEffect='copy'}catch(x){}if(!this.state.atDrag)this.setState({atDrag:true})};
  atDragLeave=e=>{const to=e&&e.relatedTarget,box=e&&e.currentTarget;if(to&&box&&box.contains&&box.contains(to))return;if(this.state.atDrag)this.setState({atDrag:false})};
  atDrop=async e=>{if(!this.atDropStep())return;if(e.preventDefault)e.preventDefault();const files=[...((e.dataTransfer&&e.dataTransfer.files)||[])];this.setState({atDrag:false});if(files.length)await this.atAddFiles(files)};
  atAddFiles=async files=>{const s=this.state,step=s.atStep;
    if(step==='artwork'){const im=files.find(f=>isImageFile(f)&&!isVideoFile(f));if(!im){this.setState({atError:'Drop a PNG, JPG or WebP picture for the end card.'});return}
      this.setState({atBusy:'Adding '+im.name+'…',atError:''});try{await this.atAddedImage([im])}catch(e){this.setState({atError:errText(e)})}this.setState({atBusy:''});return}
    const take=files.filter(f=>isVideoFile(f)||isAudioFile(f));
    if(!take.length){this.setState({atError:step==='audio'?'Drop audio files here: MP3, WAV, OGG or M4A.':'Drop video files here: MP4, MOV or WebM.'});return}
    const before=new Set((s.media||[]).map(m=>m.id));this.setState({atBusy:'Adding '+plural(take.length,'file')+'…',atError:''});
    try{if(typeof this.importFiles==='function')await this.importFiles(take)}catch(e){this.setState({atError:errText(e)})}
    // The updater sees every media row importFiles queued, even ones React has not applied yet.
    let n=0,nv=0;
    this.setState(st=>{const added=(st.media||[]).filter(m=>!before.has(m.id)),v=added.filter(m=>m.kind==='video'),a=added.filter(m=>m.kind==='audio');n=added.length;nv=v.length;
      return{atBusy:'',atMedia:[...new Set([...(st.atMedia||[]),...v.map(m=>m.id)])],atGpMedia:st.atKind==='gameplay_video'&&v[0]?v[0].id:st.atGpMedia,atMusic:a[0]&&(step==='audio'||!st.atMusic)?a[0].id:st.atMusic}},
      ()=>{if(n)this.toast(plural(n,'file')+' added'+(nv?' · videos are processed in the background':''))})};

  // ---- artwork and the end card
  atAddedImage=async files=>{const before=new Set(this.state.media.map(m=>m.id));await this.importFiles(files);await new Promise(r=>setTimeout(r,80));const added=this.state.media.find(m=>m.kind==='image'&&!before.has(m.id));if(added)this.setState({atLogo:added.id});return added};
  atUseProjectLogo=async()=>{const url=this.state.out?.logo;if(!url)return;try{const blob=await (await fetch(url)).blob();await this.atAddedImage([new File([blob],'island-logo.png',{type:blob.type||'image/png'})])}catch(e){this.toast(errText(e))}};
  atUploadLogo=async e=>{const files=[...(e.target.files||[])];e.target.value='';if(files.length)await this.atAddedImage(files)};
  atPicturePrompt(){const s=this.state,t=(s.atTitle||'').trim(),idea=(s.atIdea||'').trim().replace(/[\s.!?]+$/,'');
    return ['A bold, eye-catching picture for the end card of a Fortnite island trailer'+(t?' for the island "'+t+'"':'')+'.',idea?'The island is about: '+idea+'.':'',
      'Style: '+[STYLE_NAMES[s.atType]||s.atType,(STYLE_NAMES[s.atMood]||s.atMood)+' mood',(STYLE_NAMES[s.atLook]||s.atLook)+' look'].join(', ')+'.',
      'One clear subject in the centre on a simple dark background, with space around it.','No text, letters, numbers, logos or watermarks. Family friendly: no blood, no weapons aimed at the viewer.'].filter(Boolean).join(' ')}
  atMakePicture=()=>{const s=this.state;if(s.atBusy)return;if(!(s.atImgModel==='agent'&&IMK.agent)&&!(s.atImgGateways||[]).some(g=>g.id===s.atImgModel)){this.setState({atError:'Choose who makes pictures first.'});return}this.setState({atImgAsk:true,atError:''})};
  atPictureCancel=()=>this.setState({atImgAsk:false});
  atPictureGo=async()=>{const s=this.state,g=(s.atImgGateways||[]).find(x=>x.id===s.atImgModel),own=s.atImgModel==='agent'&&!!IMK.agent;if((!g&&!own)||s.atBusy)return;
    if(IMK.agent){this.setState({atImgAsk:false,atBusy:'Starting the AI agent for the picture…',atError:''});
      try{await IMK.agent.start(this,{job:'end_card_picture',brief:this.atBrief(),model:s.atPlanner==='default'?'':(s.atPlanner||''),gateway_id:g?g.id:''});this.setState({atBusy:'',atPicAgent:true});this.toast('An AI agent is making the end-card picture in a chat you can watch. It lands on the end card when it is done.')}
      catch(e){this.setState({atBusy:'',atError:errText(e)})}
      return}
    this.setState({atImgAsk:false,atBusy:'Making the end-card picture with '+(g.label||g.model||'the image model')+'…',atError:''});
    try{const r=await IMK.rpc('imk_gateway_generate',{prompt:this.atPicturePrompt(),gateway_id:g.id,confirm_spend:true,project_id:s.pid});
      const item=r&&Array.isArray(r.items)?r.items[0]:null;if(!item)throw Error('The image model returned no picture.');
      const src=await IMK.assets.hydrate(item,s.pid);if(typeof src!=='string'||!src)throw Error('The picture could not be read back.');
      const blob=await (await fetch(src)).blob(),type=blob.type||item.mime||'image/png';
      const added=await this.atAddedImage([new File([blob],'end-card-picture.'+(/jpe?g/i.test(type)?'jpg':'png'),{type})]);
      this.setState({atBusy:'',...(added?{}:{atError:'The picture was made but could not be added to the project.'})});if(added)this.toast('End-card picture ready')}
    catch(e){this.setState({atBusy:'',atError:errText(e)})}};

  // ---- audio
  atAddMusic=async()=>{try{this.setState({atBusy:'Opening the file picker…',atError:''});const m=await IMK.media.pick(this,'audio');this.setState({atBusy:''});if(!m)return;
    this.setState(s=>({media:s.media.some(x=>x.id===m.id)?s.media:[...s.media,m],atMusic:m.id}))}catch(e){this.setState({atBusy:'',atError:errText(e)})}};
  atPickMusic=id=>()=>this.setState({atMusic:id});
  atPreview=id=>e=>{halt(e);this.setState(s=>({atPlaying:s.atPlaying===id?null:id}))};
  atStopAudio=()=>{if(this.state.atPlaying)this.setState({atPlaying:null})};
  atToggleAiVo=()=>this.setState(s=>({atAiVo:!s.atAiVo}));
  atOpenVoicePanel=()=>this.setState({atOpen:false,atPick:null,atPlaying:null,tab:'video',lOpen:true,lTab:'voice'});

  // ---- the AI team: Ducky's model picker first, the in-panel list when this Ducky has none
  atChoose=role=>async e=>{const el=e&&e.currentTarget,rect=el&&el.getBoundingClientRect?el.getBoundingClientRect():null,body=el&&el.closest?el.closest('.wz-body'):null,sy=body?body.scrollTop:null;
    if(this.state.atPick&&this.state.atPick.role===role){this.setState({atPick:null});return}
    if(role==='plan'||role==='script'){const cur=role==='plan'?this.state.atPlanner:this.state.atScriptModel;
      try{const r=await IMK.host('ui.pickModel',{purpose:role==='plan'?'agent':'text',current:cur&&cur!=='default'?cur:'',title:role==='plan'?'Pick the AI agent that makes your video':'Pick the model that writes the voice-over'});
        if(r&&r.model)this.atSetModel(role,r.model,r.name||r.model);return}
      catch(err){if(!unknownMethod(err)){this.setState({atError:errText(err)});return}}
      if(!(this.state.atModels||[]).length)this.atLoadModels(true)}
    if(role==='images'&&!(this.state.atImgGateways||[]).length)this.atLoadImageModels(true);
    if(role==='voice'&&!(this.state.atVoices||[]).length)this.atLoadVoices(true);
    this.setState({atPick:{role,q:'',at:this.atAnchor(rect),sy}})};
  atAnchor(r){const W=(typeof window!=='undefined'&&window.innerWidth)||1200,H=(typeof window!=='undefined'&&window.innerHeight)||800,w=340;
    if(!r)return{left:Math.max(12,W/2-w/2),top:96,bottom:null,maxH:Math.min(460,H-120)};
    const left=Math.max(12,Math.min(W-w-12,r.right-w)),below=H-r.bottom-16,above=r.top-16;
    return below>=320||below>=above?{left,top:r.bottom+6,bottom:null,maxH:Math.max(180,Math.min(460,below))}:{left,top:null,bottom:H-r.top+6,maxH:Math.max(180,Math.min(460,above))}}
  atSetModel=(role,id,name)=>{const k={plan:['atPlanner','atPlannerName'],script:['atScriptModel','atScriptModelName'],images:['atImgModel'],voice:['atVoiceId']}[role];if(!k)return;
    this.setState({[k[0]]:id||'',...(k[1]?{[k[1]]:name||''}:{}),atPick:null})};
  atPickQuery=e=>{const q=e.target.value;this.setState(s=>s.atPick?{atPick:{...s.atPick,q}}:null)};
  atPickClose=()=>this.setState({atPick:null});
  atPickKey=e=>{if(!e)return;if(e.key==='Escape'){if(e.preventDefault)e.preventDefault();halt(e);this.setState({atPick:null})}
    else if(e.key==='Enter'){const pick=this.state.atPick;if(!pick)return;const d=this.atPickerData(pick),first=d.rows[0]||d.top[0];if(e.preventDefault)e.preventDefault();if(first)this.atSetModel(pick.role,first.id,first.name)}};
  // The list sits next to its button; once the step scrolls away from where it was when the list
  // opened, the button has moved, so the list closes.
  atOnScroll=e=>{const p=this.state.atPick,el=e&&e.currentTarget;if(!p)return;const y=el&&typeof el.scrollTop==='number'?el.scrollTop:null;if(p.sy==null||y==null||Math.abs(y-p.sy)>24)this.setState({atPick:null})};
  atModelName(id,fallback){if(!id)return '';const m=(this.state.atModels||[]).find(x=>qualify(x)===id||x.id===id);return (m&&(m.name||m.id))||fallback||id}
  // Options for one role: special choices on top, then models grouped by provider; filtered by the search box.
  atPickerData(pick){const s=this.state,q=String(pick.q||'').trim().toLowerCase(),match=(...t)=>!q||t.some(x=>String(x||'').toLowerCase().includes(q));
    const top=[],rows=[];let title='',note='',cur='';
    if(pick.role==='plan'||pick.role==='script'){const all=s.atModels||[],vision=all.some(m=>m.supports_vision===true);
      const list=pick.role==='plan'&&vision?all.filter(m=>m.supports_vision===true):all;const def=s.atDefaultModel?this.atModelName(s.atDefaultModel,s.atDefaultModel):'The model your chats use';
      if(pick.role==='plan'){title='Who makes it';cur=s.atPlanner||'';top.push({id:'',name:'Built-in planner',sub:'No AI · plans here, you review every part'},{id:'default',name:'AI agent · Ducky’s default model',sub:def})}
      else{title='Writes the voice-over';cur=s.atScriptModel||'';top.push({id:'',name:'Ducky’s default model',sub:def})}
      for(const m of list)rows.push({id:qualify(m),name:m.name||m.id,sub:m.id,group:m.provider||m.provider_key||'Other',tags:[m.supports_vision===true?'Sees pictures':'',m.is_local?'Local':''].filter(Boolean)});
      note=s.atModelsNote||(pick.role==='plan'&&vision?'Only models that can read pictures are listed.':'')}
    else if(pick.role==='images'){title='Makes pictures';cur=s.atImgModel||'';top.push({id:'agent',name:'The AI agent draws it',sub:'Its own image generation (Codex and ChatGPT models can)'},{id:'none',name:'No pictures',sub:'Nothing is drawn with AI'});
      for(const g of s.atImgGateways||[])rows.push({id:g.id,name:g.label||g.model||g.id,sub:g.model||'',group:g.provider||'Image models',tags:['Paid']});
      note=s.atPicAgent?'An AI agent is making the picture in its chat. It lands on the end card when it is done.':(s.atImgGateways||[]).length?'A picture is made only when you ask for it. An AI agent makes it in a chat you can watch.':'The AI agent draws with its own image generation. For a paid image model, turn on an image plugin in Ducky (for example OpenAI) and add its key.'}
    else if(pick.role==='voice'){title='Voice';cur=s.atVoiceId||'';
      for(const v of s.atVoices||[])rows.push({id:v.id,name:v.label||v.id,sub:v.lang||'',group:v.provider||'Voices',tags:[]});
      note=(s.atVoices||[]).length?'':'No voices found. Install a Windows voice (Settings › Time & language › Speech) or turn on a voice plugin such as ElevenLabs.'}
    return{title,cur,note,top:top.filter(o=>match(o.name,o.sub)),rows:rows.filter(o=>match(o.name,o.sub,o.group))}}

  // ---- plan and Create
  // A recipe or a length above 90 s: chapters, normal speed, no Discover limits.
  atPickRecipe=id=>()=>this.setState({atRecipe:id,atLongOn:false,atTarget:id?RECIPES.find(r=>r[0]===id)[2]:24});
  atLong(){const s=this.state;return s.atKind!=='gameplay_video'&&(!!s.atRecipe||!!s.atLongOn||+s.atTarget>90)}
  atKindName(){const s=this.state;return s.atKind==='gameplay_video'?'gameplay':(RECIPES.find(r=>r[0]===s.atRecipe)||[])[1]||'trailer'}
  // Another opening of the plan: only the hook's shots change.
  atOpening=id=>()=>this.setState(s=>{const plan=s.atPlan,o=((plan&&plan.openings)||[]).find(x=>x.id===id);if(!o)return null;
    const len=+o.shots.reduce((n,x)=>n+x.out-x.in,0).toFixed(3);
    return{atPlan:{...plan,openings:plan.openings.map(x=>({...x,current:x.id===id})),sections:plan.sections.map(q=>q.role==='hook'?{...q,opening:id,shots:o.shots.map(x=>({...x})),...(plan.story?{length:len}:{})}:q)}}});
  atBrief(){const s=this.state,gp=s.atKind==='gameplay_video',recipe=gp?'':(s.atRecipe||''),chapters=this.atLong()?String(s.atChapters||'').split('\n').map(x=>x.trim()).filter(Boolean):[];return{video_type:s.atKind,...(recipe?{recipe}:{}),...(chapters.length?{chapters}:{}),title:s.atTitle||'',idea:s.atIdea||'',island_code:s.atCode||'',style:{type:recipe?'gameplay':(s.atType||'gameplay'),mood:s.atMood||'hype',look:s.atLook||'vibrant'},
    music_media_id:gp?null:(s.atMusic||null),voice_media_id:null,logo_media_id:s.atLogo||null,gameplay_media_id:s.atGpMedia||null,gameplay_start:+s.atGpStart||0,
    ai_voiceover:!gp&&!!s.atAiVo,voice:s.atVoiceId||'',models:{plan:s.atPlanner||'',script:s.atScriptModel||'',images:gp?'none':(s.atImgModel||'')}}}
  atPlanRun=async seed=>{const s=this.state;if(s.atBusy)return;const gp=s.atKind==='gameplay_video';
    const chosen=(s.media||[]).filter(m=>m.kind==='video'&&!m.demo&&(gp?m.id===s.atGpMedia:(s.atMedia||[]).includes(m.id)));if(!chosen.length){this.setState({atError:'Pick footage first.',atStep:'footage'});return}
    const notReady=chosen.filter(m=>m.source_kind==='linked'&&m.ingest_status!=='ready');if(notReady.length){this.setState({atError:notReady.map(m=>m.name).join(', ')+' '+(notReady.length>1?'are':'is')+' still processing. Wait for it to finish (its card shows the progress), then plan.'});return}
    this.setState({atBusy:'Preparing footage…',atError:'',atPick:null,atPlaying:null});
    try{const missing=gp?[]:chosen.filter(m=>!m.scenes||!m.scenes.length);
      if(missing.length){this.setState({atBusy:'Finding the best moments in '+plural(missing.length,'clip')+'…'});const ok=await IMK.jobs.analyze(this,missing.map(m=>m.id));if(!ok)throw Error('Scene analysis did not complete.')}
      const brief=this.atBrief(),ids=chosen.map(m=>m.id),target=gp?(+s.atGpLen||30):(+s.atTarget||24),useSeed=seed??(s.atSeed||1);let draft=null;
      if(s.atPlanner){this.setState({atBusy:'Asking '+(s.atPlanner==='default'?'Ducky’s default model':this.atModelName(s.atPlanner,s.atPlannerName))+' for a plan…'});draft=await IMK.trailer.draft(this,brief,target,ids,s.atPlanner==='default'?'':s.atPlanner)}
      this.setState({atBusy:gp?'Placing the take…':'Picking shots…'});let plan=await IMK.trailer.plan(this,brief,target,useSeed,ids,draft),voNote='';
      if(brief.ai_voiceover){const write=IMK.voice&&IMK.voice.writeLines;
        if(typeof write==='function'){this.setState({atBusy:'Writing the voice-over…'});
          try{const out=await write.call(IMK.voice,this,{brief,plan,model:brief.models.script});if(out&&Array.isArray(out.sections))plan=out;else if(out&&Array.isArray(out.voiceover))plan={...plan,voiceover:out.voiceover};
            if(plan.voiceover_error)voNote='The model could not write the voice-over ('+String(plan.voiceover_error).replace(/[.\s]+$/,'')+'), so simple built-in lines are used. Change them below.'}
          catch(e){voNote='The voice-over could not be written: '+errText(e)+' Re-pick shots to try again, or write lines in the Voice-over panel after Create.'}}
        else voNote='AI voice-over needs the Voice-over panel update, so this video is made without it for now.'}
      this.setState(st=>({atPlan:plan,atStep:'plan',atVisited:{...(st.atVisited||{}),plan:true},atSeed:useSeed,atBusy:'',atVoNote:voNote}))}
    catch(e){this.setState({atBusy:'',atError:errText(e)})}};
  atRepick=()=>this.atPlanRun((this.state.atSeed||1)+1);
  atSection=(id,key)=>e=>{const v=['length','cut_every','energy'].includes(key)?+e.target.value:e.target.value;this.setState(s=>({atPlan:{...s.atPlan,sections:s.atPlan.sections.map(q=>q.id===id?{...q,[key]:v}:q)}}))};
  atTake=key=>e=>{const v=+e.target.value;this.setState(s=>({atPlan:{...s.atPlan,sections:s.atPlan.sections.map(q=>{if(q.role!=='take')return q;const shots=q.shots.map(x=>{const m=this.atMd(x.media_id)||{},dur=m.duration||1e9;let a=x.in,b=x.out;if(key==='in'){const len=b-a;a=Math.max(0,Math.min(v,dur-1));b=Math.min(dur,a+len)}else b=Math.min(dur,a+Math.max(5,v));return{...x,in:+a.toFixed(3),out:+b.toFixed(3)}});return{...q,shots:shots,length:+(shots[0]?shots[0].out-shots[0].in:0).toFixed(1)}})}}))};
  atUse=(id,i)=>()=>this.setState(s=>({atPlan:{...s.atPlan,sections:s.atPlan.sections.map(q=>q.id===id?{...q,shots:q.shots.map((x,j)=>j===i?{...x,use:!x.use}:x)}:q)}}));
  atSwap=(id,i)=>()=>{const s=this.state,plan=s.atPlan,sec=plan.sections.find(q=>q.id===id),shot=sec.shots[i],want=shot.out-shot.in;const usedKeys=new Set(plan.sections.flatMap(q=>q.shots.map(x=>x.media_id+':'+x.in)));const pool=[];
    for(const m of s.media.filter(x=>x.kind==='video'&&(s.atMedia||[]).includes(x.id)&&x.scenes))for(const sc of m.scenes){if(sc.flag||sc.tag==='Lobby'||sc.tag==='Idle / menus')continue;const span=sc.end-sc.start,n=Math.max(1,Math.ceil(span/2));
      for(let k=0;k<n;k++){const a0=sc.start+k*span/n,b0=sc.start+(k+1)*span/n,len=Math.min(want,b0-a0);if(len<.4)continue;const a=+Math.max(a0,Math.min((a0+b0)/2-len/2,b0-len)).toFixed(3);if(usedKeys.has(m.id+':'+a))continue;const energy=(sc.score>1?sc.score/100:sc.score)||0;
        pool.push({media_id:m.id,in:a,out:+(a+len).toFixed(3),score:energy,tag:sc.tag||'Scene',use:true,d:Math.abs(energy-sec.energy)+(m.id===shot.media_id&&Math.abs(a-shot.in)<20?.35:0)+Math.random()*.05})}}
    if(!pool.length){this.toast('No other shot to swap in');return}pool.sort((a,b)=>a.d-b.d);const next=pool[0];delete next.d;
    this.setState(st=>({atPlan:{...st.atPlan,sections:st.atPlan.sections.map(q=>q.id===id?{...q,shots:q.shots.map((x,j)=>j===i?next:x)}:q)}}))};
  atVoText=i=>e=>{const v=e.target.value;this.setState(s=>({atPlan:{...s.atPlan,voiceover:(s.atPlan.voiceover||[]).map((l,j)=>j===i?{...l,text:v}:l)}}))};
  atVoRemove=i=>()=>this.setState(s=>({atPlan:{...s.atPlan,voiceover:(s.atPlan.voiceover||[]).filter((l,j)=>j!==i)}}));
  atBuild=async()=>{const s=this.state;if(s.atBusy||!s.atPlan)return;const gp=s.atKind==='gameplay_video';this.setState({atBusy:'Creating the video…',atError:''});
    try{const name=(s.atTitle||'').trim()?(s.atTitle.trim()+' · '+this.atKindName()):'';const r=await IMK.trailer.build(this,s.atPlan,{newSequence:!!s.atNewSeq,name});
      this.setState({atOpen:false,atBusy:'',atPlan:null,tab:'video'});this.toast((gp?'Gameplay video':'Trailer')+' created · '+(r.clips||0)+' clip'+(r.clips===1?'':'s')+' · '+(+(r.duration||0)).toFixed(1)+' s. Everything stays editable.');this.tNow=0;this.setState({t:0},()=>this.zoomFit())}
    catch(e){this.setState({atBusy:'',atError:errText(e)})}};

  // ---- AI agent: the whole video, as a chat the person watches
  atAgentGo=async()=>{const s=this.state;if(s.atBusy)return;const gp=s.atKind==='gameplay_video';
    const chosen=(s.media||[]).filter(m=>m.kind==='video'&&!m.demo&&(gp?m.id===s.atGpMedia:(s.atMedia||[]).includes(m.id)));if(!chosen.length){this.setState({atError:'Pick footage first.',atStep:'footage'});return}
    const brief={...this.atBrief(),media_ids:chosen.map(m=>m.id),target:gp?(+s.atGpLen||30):(+s.atTarget||24)},gw=(s.atImgGateways||[]).find(g=>g.id===s.atImgModel);
    const name=(s.atTitle||'').trim()?(s.atTitle.trim()+' · '+this.atKindName()):'';
    this.setState({atBusy:'Starting the AI agent…',atError:''});
    try{await IMK.agent.start(this,{job:'make_video',brief,model:s.atPlanner==='default'?'':s.atPlanner,name,gateway_id:gp||!gw?'':gw.id});
      this.setState({atOpen:false,atBusy:'',atPlan:null,tab:'video'});this.toast('The AI agent is making your video. Its chat is open; this panel updates as it works.')}
    catch(e){this.setState({atBusy:'',atError:errText(e)})}};
  // An agent job ended: a picture it made goes on the end card.
  agentFinished(run){if(!run||run.job!=='end_card_picture')return;const pics=(this.state.media||[]).filter(m=>m.kind==='image'&&/^end[ -]card picture/i.test(m.name||''));const last=pics[pics.length-1];
    this.setState({atPicAgent:false,...(last?{atLogo:last.id}:{})});if(last)this.toast('The end-card picture is ready.')}
  // Regenerate: the wizard opens again with the brief this video was made from.
  regenerateVideo=async()=>{const s=this.state;if(!s.pid)return;let plan=null;try{plan=(await IMK.rpc('imk_trailer_get',{project_id:s.pid,sequence_id:s.seqCur})).item}catch(e){}
    const b=plan&&plan.brief;if(!b){this.toast('This video was not made with Generate video. Use Generate video to make one.');return}
    const st=b.style||{},kind=b.video_type==='gameplay_video'?'gameplay_video':'trailer';
    await this.openAutoTrailer({kind,newSeq:true});
    this.setState({atTitle:b.title||s.atTitle||'',atIdea:b.idea||'',atCode:b.island_code||'',atType:st.type||'gameplay',atMood:st.mood||'hype',atLook:st.look||'vibrant',atTarget:+plan.asked||+plan.target||s.atTarget||24,atRecipe:RECIPES.some(r=>r[0]===b.recipe)?b.recipe:'',atChapters:(b.chapters||[]).map(x=>typeof x==='string'?x:(x&&x.title)||'').filter(Boolean).join('\n'),
      ...(b.music_media_id?{atMusic:b.music_media_id}:{}),...(b.logo_media_id?{atLogo:b.logo_media_id}:{}),atAiVo:!!b.ai_voiceover,...(b.voice?{atVoiceId:b.voice}:{}),
      atVisited:{video:true,artwork:true,footage:true,audio:true,overview:true},atStep:'overview'})};

  // ---- every value the wizard markup binds to
  atView(){const s=this.state;if(!s.atOpen)return{atOpen:false};
    const gp=s.atKind==='gameplay_video',recipe=gp?'':(s.atRecipe||''),long=this.atLong(),clean=!gp&&!recipe&&s.atType==='discover',step=s.atStep||'video',order=STEPS.map(x=>x[0]),idx=Math.max(0,order.indexOf(step)),visited=s.atVisited||{};
    // Voice-over lines (audio rows with m.vo) belong to the Voice-over panel, not the music choice.
    const media=s.media||[],vids=media.filter(m=>m.kind==='video'&&!m.demo),audio=media.filter(m=>m.kind==='audio'&&!m.demo&&!m.vo),o=s.out||{},sel=s.atMedia||[];
    const stepper=STEPS.map(([id,label],i)=>{const cur=id===step,seen=!!visited[id]&&id!=='plan';return{num:String(i+1),label,cls:cur?'cur':seen?'seen':'',title:seen&&!cur?'Go to '+label:'',onClick:seen&&!cur?()=>this.atGo(id):()=>{}}});
    const kinds=[['trailer','Trailer','✦','15–30 seconds of your best moments. Pick the type Discover (Epic) for the Hero carousel and Epic’s Picks: Epic wants a clean picture without text, logo or end card. The other types are for sharing.'],
      ['gameplay_video','Gameplay video','▶','One unedited take of real gameplay with the game’s own sound, the way Epic asks for it in Discover.']].map(([id,label,icon,sub])=>({label,icon,sub,cls:s.atKind===id?'on':'',onClick:()=>this.setState({atKind:id})}));
    const recipes=[['','Island trailer'],...RECIPES].map(([id,label])=>({label,cls:recipe===id?'on':'',onClick:this.atPickRecipe(id)}));
    // Type and Mood shape the short trailer; a recipe brings its own parts.
    const styleGroups=STYLE.filter(([key])=>!recipe||key==='atLook').map(([key,label,opts])=>({label,pills:opts.map(([id,l])=>({label:l,cls:s[key]===id?'on':'',onClick:()=>this.setState({[key]:id})}))}));

    // footage cards: the video itself (poster frame, muted hover play or frame scrub), m:ss, status, add / remove
    const status=m=>{const linked=m.source_kind==='linked';if(linked&&m.ingest_status==='failed')return 'Not processed';if(linked&&m.ingest_status!=='ready')return 'Processing…';if(m.scenes&&m.scenes.length)return plural(m.scenes.length,'moment')+' found';return 'Ready'};
    const card=m=>{const on=gp?s.atGpMedia===m.id:sel.includes(m.id),frames=m.frames||[],sc=s.atScrub&&s.atScrub.id===m.id?s.atScrub.fi:-1;
      const failed=m.source_kind==='linked'&&m.ingest_status==='failed',processing=m.source_kind==='linked'&&!failed&&m.ingest_status!=='ready',p=Math.round(Math.max(0,Math.min(1,+m.ingest_progress||0))*100);
      const poster=(sc>=0&&frames[sc])||frames[frames.length>>1]||'',playable=!!m.url&&!processing&&!failed;
      return{id:m.id,name:m.name||'Recording',sub:status(m),dur:m.duration>0?clock(m.duration):'',hasDur:m.duration>0&&!processing,poster:pic(poster),posterVideo:!poster&&playable,playing:s.atHover===m.id&&playable,url:m.url||'',
        noPicture:!poster&&!playable&&!processing&&!failed,processing,pct:p+'%',pctLabel:'Processing '+p+'%',failed,onRetry:e=>{halt(e);if(typeof this.retryIngest==='function')this.retryIngest(m)},on,cls:on?'on':'off',
        onClick:gp?this.atPickGameplay(m.id):this.atToggleMedia(m.id),onEnter:this.atHoverIn(m.id),onLeave:this.atHoverOut(m.id),onMove:!playable&&frames.length>1?this.atScrubMove(m.id,frames.length):()=>{},
        actLabel:gp?(on?'✓ Selected':'Use this'):(on?'× Remove':'+ Add'),actCls:on?(gp?'on':'danger'):'',actTitle:gp?'Use this recording':(on?'Take this video out of the trailer':'Use this video in the trailer'),onAct:gp?this.atPickGameplay(m.id):this.atToggleMedia(m.id)}};
    const chosen=gp?vids:vids.filter(m=>sel.includes(m.id)),others=gp?[]:vids.filter(m=>!sel.includes(m.id)),chosenLen=chosen.reduce((n,m)=>n+(+m.duration||0),0);
    const gpMedia=vids.find(m=>m.id===s.atGpMedia);

    // audio
    const musicMedia=audio.find(m=>m.id===s.atMusic),voices=s.atVoices||[],voice=voices.find(v=>v.id===s.atVoiceId);
    const voiceLabel=voice?(voice.label||voice.id)+(voice.provider?' · '+voice.provider:''):voices.length?'Choose a voice':'No voices found';
    const musicCards=audio.map(m=>{const on=s.atMusic===m.id,playing=s.atPlaying===m.id,ready=!!m.url;return{name:m.name||'Audio',sub:[m.duration>0?clock(m.duration):'',on?'Music for this trailer':''].filter(Boolean).join(' · ')||'Audio file',
      cls:on?'on':'',on,onPick:this.atPickMusic(m.id),playIcon:playing?'■':'▶',playCls:playing?'on':'',playTitle:ready?(playing?'Stop':'Play a preview'):'Still loading',cantPlay:!ready,onPlay:this.atPreview(m.id),playing,url:m.url||'',wave:pic(m.wave),hasWave:!!m.wave}});

    // the AI team
    const imgs=s.atImgGateways||[],gw=imgs.find(g=>g.id===s.atImgModel),ownPic=s.atImgModel==='agent'&&!!IMK.agent,pick=s.atPick;
    const role=(key,icon,title,desc,value,alt,altLabel)=>({key,icon,title,desc,value,onChoose:this.atChoose(key),hasAlt:!!alt,altLabel:altLabel||'',onAlt:alt||(()=>{}),cls:pick&&pick.role===key?'open':''});
    const planRole=role('plan','✦',s.atPlanner?'AI agent':'Who makes it',s.atPlanner?'An AI agent does the whole job in a chat you can watch: studies your footage, plans the cut, writes the voice-over, makes the picture and builds the video. Every change shows here and can be undone.':'The built-in planner plans here without AI and you review every part before Create. Pick a model to hand the job to an AI agent instead.',
      s.atPlanner==='default'?'Ducky’s default model':s.atPlanner?this.atModelName(s.atPlanner,s.atPlannerName):'Built-in planner (no AI)',s.atPlanner?()=>this.atSetModel('plan','',''):null,'Use built-in');
    const scriptRole=role('script','✎','Writes the voice-over','Writes short lines from your title and idea and places each one at the right moment.',
      s.atScriptModel?this.atModelName(s.atScriptModel,s.atScriptModelName):'Ducky’s default model',s.atScriptModel?()=>this.atSetModel('script','',''):null,'Use default');
    const imgRole=role('images','◩','Makes pictures','Draws a picture for the end card from your footage, title and style.',gw?(gw.label||gw.model):ownPic?'The AI agent draws it':imgs.length||IMK.agent?'No pictures':'No image model connected',gw||ownPic?()=>this.atSetModel('images','none',''):null,'None');
    const roles=gp?[planRole]:[planRole,...(s.atAiVo&&!s.atPlanner?[scriptRole]:[]),...(clean?[]:[imgRole])];

    // artwork and end card
    const asset=(label,src,hint)=>({label,img:pic(src),noImg:!src,sub:src?'Ready':hint,cls:src?'':'missing'});
    const assets=[asset('Key art',s.src,'Add it in Thumbnails'),asset('Island logo',o.logo,'Made from your key art'),asset('Landscape',o.landLogo,'Rendered in Thumbnails'),asset('Portrait',o.portLogo,'Rendered in Thumbnails'),asset('Lobby background',o.lobby,'Optional')];
    const logoMedia=clean?null:media.find(m=>m.id===s.atLogo&&m.kind==='image'),logoSrc=logoMedia?(logoMedia.url||(logoMedia.frames||[])[0]||''):'';
    const code=(s.atCode||'').trim(),title=(s.atTitle||'').trim();

    // overview
    const firstFrame=((gp?gpMedia:chosen[0])||{}).frames,heroSrc=o.landArt||s.src||o.landLogo||(firstFrame&&firstFrame[firstFrame.length>>1])||'';
    const lenLabel=gp?(s.atGpLen||30)+' s, starting at '+clock(+s.atGpStart||0):+s.atTarget>90?clock(+s.atTarget)+' min':(s.atTarget||24)+' seconds';
    const creates=s.atNewSeq?(title?'New video “'+title+' · '+this.atKindName()+'”':'A new video'):'The current, empty video';
    const strip=(gp?(gpMedia?[gpMedia]:[]):chosen),thumbs=strip.slice(0,strip.length>4?3:4).map(m=>{const all=m.frames||[],f=all[all.length>>1];return{img:pic(f),text:f?'':'▶'}});if(strip.length>4)thumbs.push({img:'none',text:'+'+(strip.length-3)});

    // plan
    const plan=s.atPlan||{sections:[]},sections0=plan.sections||[],total=sections0.reduce((n,q)=>n+(+q.length||0),0)||1;
    const sections=sections0.filter(q=>q.role!=='take').map(q=>{const r=q.role||'feature';return{name:q.name,color:ROLE_COLOR[r]||'var(--blue)',length:String(q.length),cut:String(q.cut_every),energy:String(q.energy),transition:q.transition,text:q.text||'',
      textHint:clean?'No text in a Discover trailer':r==='montage'?'No text (leave empty)':r==='end'?'Island code or call to action':'A few punchy words',hasShots:r!=='end',
      onName:this.atSection(q.id,'name'),onLength:this.atSection(q.id,'length'),onCut:this.atSection(q.id,'cut_every'),onEnergy:this.atSection(q.id,'energy'),onTransition:this.atSection(q.id,'transition'),onText:this.atSection(q.id,'text'),
      shots:(q.shots||[]).map((x,i)=>{const m=this.atMd(x.media_id)||{},frames=m.frames||[],fi=frames.length?Math.min(frames.length-1,Math.floor((x.in/(m.duration||1))*frames.length)):-1;
        return{thumb:fi>=0?pic(frames[fi]):'none',at:clock(x.in),label:m.name||'?',cls:x.use?'':'skip',useLabel:x.use?'✓ Use':'Skipped',useCls:x.use?'on':'',onUse:this.atUse(q.id,i),onSwap:this.atSwap(q.id,i)}})}});
    const takeSec=sections0.find(q=>q.role==='take'),take=takeSec&&takeSec.shots[0],takeM=take?this.atMd(take.media_id)||{}:{};
    const skipped=plan.skipped||{},warn=[skipped.flagged?skipped.flagged+' flagged moment'+(skipped.flagged>1?'s were':' was')+' skipped (not allowed in UEFN trailers)':'',skipped.idle?skipped.idle+' lobby / idle scene'+(skipped.idle>1?'s':'')+' skipped':'',...(plan.missing||[]).map(m=>'“'+m.name+'” is '+m.seconds+' s short of footage')].filter(Boolean).join(' · ');
    const secName=id=>(sections0.find(q=>q.id===id)||{}).name||'';
    const voLines=(plan.voiceover||[]).map((l,i)=>({time:stamp(l.at),section:secName(l.section_id)||'—',text:l.text||'',onText:this.atVoText(i),onRemove:this.atVoRemove(i)}));
    const shotCount=sections0.reduce((n,q)=>n+(q.shots||[]).filter(x=>x.use).length,0);
    const trans=(typeof TRANS!=='undefined'&&Array.isArray(TRANS)?TRANS:TRANS_FALLBACK).map(([id,label])=>({id,label}));

    // the model / voice list that opens under a role card
    let pk={open:false,pos:'',title:'',q:'',top:[],groups:[],empty:false,note:''};
    if(pick){const d=this.atPickerData(pick),a=pick.at||this.atAnchor(null),opt=o2=>({...o2,cls:o2.id===d.cur?'on':'',mark:o2.id===d.cur?'✓':'',tags:o2.tags||[],onClick:()=>this.atSetModel(pick.role,o2.id,o2.name)});
      const groups=[];for(const r of d.rows){let g=groups.find(x=>x.name===r.group);if(!g)groups.push(g={name:r.group,items:[]});g.items.push(opt(r))}
      pk={open:true,pos:'left:'+Math.round(a.left)+'px;'+(a.top!=null?'top:'+Math.round(a.top)+'px':'bottom:'+Math.round(a.bottom)+'px')+';max-height:'+Math.round(a.maxH)+'px',title:d.title,q:pick.q||'',
        top:d.top.map(opt),groups:groups.map(g=>({name:g.name,count:String(g.items.length),items:g.items})),empty:!d.top.length&&!d.rows.length,note:d.note}}

    const dropText=step==='audio'?'Drop audio files to add them as music':step==='artwork'?'Drop a picture to put it on the end card':gp?'Drop a recording to use it':'Drop videos to add them to this trailer';
    const footNote=step==='plan'?(plan.planner||'built-in')+' planner · '+plural(shotCount,'shot')+' · '+(gp&&take?(take.out-take.in):total).toFixed(1)+' s':step==='footage'&&!gp&&vids.length?sel.filter(id=>vids.some(m=>m.id===id)).length+' of '+plural(vids.length,'video')+' in this trailer':step==='overview'?'Nothing is created until you press Create.':'';
    return{atOpen:true,atClose:this.atClose,atStop:halt,atKey:this.atKey,atTitleText:gp?'Generate a gameplay video':'Generate a trailer',atStepLabel:'Step '+(idx+1)+' of '+STEPS.length+' · '+STEPS[idx][1],atProgress:Math.round((idx+1)/STEPS.length*100)+'%',atStepper:stepper,
      atIsVideo:step==='video',atIsArtwork:step==='artwork',atIsFootage:step==='footage',atIsAudio:step==='audio',atIsOverview:step==='overview',atIsPlan:step==='plan',atIsTrailer:!gp,atIsGameplay:gp,
      atDragOver:this.atDragOver,atDragLeave:this.atDragLeave,atDrop:this.atDrop,atDragging:!!s.atDrag&&this.atDropStep(),atDropText:dropText,atOnScroll:this.atOnScroll,
      // video
      atKinds:kinds,atTitle:s.atTitle||'',atOnTitle:this.atField('atTitle'),atIdea:s.atIdea||'',atOnIdea:this.atField('atIdea'),atCode:s.atCode||'',atOnCode:this.atField('atCode'),atStyleGroups:styleGroups,
      atRecipes:recipes,atIsLong:long,atIsShort:!long,atChapters:s.atChapters||'',atOnChapters:this.atField('atChapters'),atMakeLong:()=>this.setState({atTarget:300,atLongOn:true}),atTarget:String(s.atTarget===''?'':s.atTarget||24),atTargetLabel:(s.atTarget||24)+' s',atOnTarget:this.atField('atTarget'),atGpLen:String(s.atGpLen||30),atGpLenLabel:(s.atGpLen||30)+' s',atOnGpLen:this.atField('atGpLen'),
      // artwork
      atAssets:assets,atGoThumbs:()=>this.setState({atOpen:false,atPick:null,atPlaying:null,tab:'thumbs'}),
      atHasEndImg:!!logoSrc,atNoEndImg:!logoSrc,atEndImg:pic(logoSrc),atEndText:code||title||'Play now',atEndTitle:title||'Play now',atEndCode:code,
      atLogoStatus:clean?'No end card in a Discover trailer':logoMedia?logoMedia.name+' is on the end card':'No picture on the end card yet',atLogoHint:clean?'Epic wants a clean picture: no text, logos or end slates. Pick another type in the first step for a trailer with an end card.':logoMedia?'It is shown above the island code.':o.logo?'Your project logo is ready to use, or upload a PNG.':'The end card shows your title and island code. Add a logo or make a picture to make it pop.',
      atHasProjectLogo:!!o.logo&&!logoMedia,atUseProjectLogo:this.atUseProjectLogo,atUploadLogo:this.atUploadLogo,atClearLogo:()=>this.setState({atLogo:''}),atHasLogo:!!logoMedia,
      atImageRole:[imgRole],atCantPicture:!(gw||ownPic)||!!s.atBusy,atMakePicture:this.atMakePicture,atPictureHint:gw?'Uses '+(gw.label||gw.model)+'. You confirm before anything is spent.':ownPic?'The AI agent looks at your footage and draws it in a chat you can watch.':imgs.length||IMK.agent?'Choose who makes pictures above.':'Connect an image plugin in Ducky to make pictures.',
      atPicLabel:(media.find(m=>m.id===s.atLogo)||{}).name&&/^end[ -]card picture/i.test((media.find(m=>m.id===s.atLogo)||{}).name)?'↻ Make another picture':'✦ Make an end-card picture',atImgAsk:!!s.atImgAsk&&(!!gw||ownPic),atImgAskText:gw?'Make an end-card picture with '+(gw.label||gw.model)+'? This calls a paid image model once. The picture is added to your project and put on the end card.':ownPic?'Have the AI agent make an end-card picture? It looks at your footage and draws one in a chat you can watch. The picture is added to your project and put on the end card.':'',atPictureGo:this.atPictureGo,atPictureCancel:this.atPictureCancel,
      // footage
      atFootageTitle:gp?'Pick your recording':'Footage',atFootageHint:gp?'One recording, used as one unedited take. Epic asks that it opens at the start of the capture (the lobby).':'Choose the videos the trailer can cut from. Long recordings are fine: their best moments are found when you plan. Hover a video to play it.',
      atAddFootage:this.atAddFootage,atNoFootage:!vids.length,atVidStart:this.atVidStart,atPosterSeek:this.atPosterSeek,
      atHasGridA:chosen.length>0,atGridATitle:gp?'Your recordings':'In this trailer',atGridACount:gp?String(vids.length):plural(chosen.length,'video')+(chosenLen?' · '+clock(chosenLen):''),atGridA:chosen.map(card),
      atNoneChosen:!gp&&!chosen.length&&vids.length>0,atHasGridB:others.length>0,atGridBTitle:'Also in this project',atGridBCount:String(others.length),atGridB:others.map(card),
      atGpStart:String(s.atGpStart||0),atOnGpStart:this.atField('atGpStart'),
      // audio
      atNoMusic:{cls:!s.atMusic?'on':'',on:!s.atMusic,onPick:this.atPickMusic('')},atMusicCards:musicCards,atNoAudio:!audio.length,atAddMusic:this.atAddMusic,atStopAudio:this.atStopAudio,
      atAiVo:!gp&&!!s.atAiVo,atAiVoCls:s.atAiVo?'on':'',atToggleAiVo:this.atToggleAiVo,atVoiceLabel:voiceLabel,atChooseVoice:this.atChoose('voice'),atVoiceOpen:pick&&pick.role==='voice'?'open':'',atScriptRole:[scriptRole],atOpenVoicePanel:this.atOpenVoicePanel,
      // overview
      atKindLabel:gp?'Gameplay video':recipe?this.atKindName():'Trailer',atHeroImg:pic(heroSrc),atHeroCls:heroSrc?'':'blank',atHeroTitle:title||'Untitled island',atHasIdea:!!(s.atIdea||'').trim(),atHasCode:!!code,
      atHeroChips:gp?[{label:'One take'},{label:'Game sound'}]:(recipe?[s.atLook]:[s.atType,s.atMood,s.atLook]).map(k=>({label:STYLE_NAMES[k]||k})),
      atMakeRows:[['Video',gp?'Gameplay video':recipe?this.atKindName():'Trailer'],['Length',lenLabel],['Frame',recipe==='vertical_short'?'9:16 · 1080×1920':'16:9 · 1920×1080'],['Creates',creates]].map(([k,v])=>({k,v})),atPlanCta:s.atBusy?'Working…':s.atPlanner?'✦ Start the AI agent ›':'Plan my video ›',atOverviewGo:s.atPlanner?this.atAgentGo:this.atNext,atPlanNote:s.atPlanner?'A chat opens where you watch the agent work. Every change shows in this panel and can be undone.':'You review the plan before anything is created.',
      atSumThumbs:thumbs,atHasSumThumbs:thumbs.length>0,atSumFootage:gp?(gpMedia?gpMedia.name+' · starts at '+clock(+s.atGpStart||0):'No recording picked'):chosen.length?plural(chosen.length,'video')+' · '+clock(chosenLen)+' of footage':'No videos picked',
      atSumMusic:gp?'The game’s own sound':musicMedia?musicMedia.name:'No music',atSumVo:gp?'No added voice (Epic’s rule)':s.atAiVo?'AI voice-over · '+(voice?voice.label||voice.id:'default voice'):'No AI voice-over',
      atSumLogoImg:pic(gp?'':logoSrc),atSumLogoGlyph:!gp&&logoSrc?'':'T',atSumLogo:gp?'No overlays in gameplay videos':clean?'No text, logo or end card (Epic’s rule)':logoMedia?logoMedia.name+' on the end card':'Title and code on the end card',
      atEditFootage:()=>this.atGo('footage'),atEditAudio:()=>this.atGo('audio'),atEditArtwork:()=>this.atGo('artwork'),atRoles:roles,
      // plan
      atBar:sections0.map(q=>{const c=ROLE_COLOR[q.role||'feature']||'var(--blue)';return{name:q.name,len:(+q.length||((q.shots||[])[0]?(q.shots[0].out-q.shots[0].in):0)).toFixed(1)+' s',flex:String(Math.max(.6,(+q.length||1)/total*10)),bg:'color-mix(in srgb, '+c+' 20%, var(--card))',border:'color-mix(in srgb, '+c+' 55%, var(--border))'}}),
      atHasWarn:!!warn,atWarn:warn,atSections:sections,atTransOpts:trans,
      atHasTake:!!take,atTakeName:takeM.name||'',atTakeIn:String(take?take.in:0),atTakeLen:String(take?Math.round(take.out-take.in):30),atOnTakeIn:this.atTake('in'),atOnTakeLen:this.atTake('len'),atTakeThumb:pic((takeM.frames||[])[(takeM.frames||[]).length>>1]),
      atHasVo:voLines.length>0,atVoLines:voLines,atVoCount:plural(voLines.length,'line'),atVoVoice:[plan.voiceover_writer==='built-in'?'Built-in lines':plan.voiceover_writer?'Written by AI':'',voice?'spoken by '+(voice.label||voice.id):''].filter(Boolean).join(' · ').replace(/^s/,'S'),atHasVoNote:!!s.atVoNote,atVoNote:s.atVoNote||'',
      atHasOpenings:(plan.openings||[]).length>1,atOpenings:(plan.openings||[]).map(x=>({label:x.name,cls:x.current?'on':'',onClick:this.atOpening(x.id)})),
      atRepick:this.atRepick,atBuild:this.atBuild,atCreateLabel:'✦ Create '+(gp?'gameplay video':'trailer'),
      // picker
      atPickOpen:pk.open,atPickPos:pk.pos,atPickTitle:pk.title,atPickQ:pk.q,atPickTop:pk.top,atPickGroups:pk.groups,atPickEmpty:pk.empty,atHasPickNote:!!pk.note,atPickNote:pk.note,
      atPickQuery:this.atPickQuery,atPickKey:this.atPickKey,atPickClose:this.atPickClose,
      // footer
      atShowBack:idx>0,atBack:this.atBack,atNext:this.atNext,atShowNext:step!=='plan'&&step!=='overview',atNextLabel:step==='audio'?'Review ›':'Next ›',atShowRepick:step==='plan'&&!gp,atHasFootNote:!!footNote,atFootNote:footNote,
      atIsBusy:!!s.atBusy,atBusy:s.atBusy||'',atHasError:!!s.atError,atError:s.atError||''}}
};
})();
