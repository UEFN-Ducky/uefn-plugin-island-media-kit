/* What the template shows: every value and handler of a screen, and the export dialog. Mixed into the panel component (logic.js). */
window.IMKViewMixin=Base=>class extends Base{
  // ---------- AI agent: a job runs as a Ducky chat the person watches; a pill shows it here ----------
  agentVals(s,checks){const run=s.agentRun,failing=(checks||[]).filter(c=>c.bg!==OK),busy=!!(run&&run.running),model=s.atPlanner==='default'?'':(s.atPlanner||'');
    const what={make_video:'making the video',fix_issues:'fixing the checks',end_card_picture:'making the end-card picture'}[run&&run.job]||'working';
    return{agentShown:!!run&&!s.agentDismissed,agentRunning:busy,agentDone:!!run&&!busy,agentDot:busy?ACC:run&&run.stopped?MUTED:OK,agentBorder:busy?ACC:'var(--border)',agentBg:busy?'color-mix(in srgb, var(--accent) 10%, var(--card))':'var(--card)',
      agentLabel:busy?'AI agent is '+what+'…':run&&run.stopped?'AI agent stopped':'AI agent finished '+what.replace(/^making/,'making').replace(/^fixing/,'fixing'),agentTitle:(run&&run.title)||'',
      agentWatch:()=>IMK.agent?.open(this),agentStop:()=>IMK.agent?.stop(this),agentDismiss:()=>this.setState({agentRun:null}),
      canFixWithAgent:failing.length>0&&!busy&&!!IMK.agent,fixWithAgent:async()=>{if(!IMK.agent)return;try{await IMK.agent.start(this,{job:'fix_issues',sequence_id:s.seqCur,checks:failing.map(c=>({label:c.label,detail:c.detail})),model});this.setState({exportOpen:false});this.toast('An AI agent is fixing the checks in a chat you can watch.')}catch(e){this.toast(IMK.errorSummary(e).message)}},
      fixAgentNote:busy?'An AI agent is already working; watch it from the pill above the stage.':'An AI agent fixes these in a chat you can watch. The General Audience rules stay yours to confirm.'}}
  recordWebM=()=>IMK.jobs.record(this);
  buildCmd(){const s=this.state,main=this.mainId(),v1=s.clips.filter(c=>c.track===main&&c.mediaId).sort((a,b)=>a.start-b.start);if(!v1.length)return'# Add clips to the main video track to generate the render command';
    const ins=[];v1.forEach(c=>{if(!ins.includes(c.mediaId))ins.push(c.mediaId)});const nm=id=>{const m=this.md(id);return m?m.name:'missing'};
    let f='';v1.forEach((c,i)=>{const k=ins.indexOf(c.mediaId),a=c.in.toFixed(2),b=c.out.toFixed(2),sp=c.speed;f+='['+k+':v]trim='+a+':'+b+',setpts=(PTS-STARTPTS)/'+sp+'[v'+i+'];['+k+':a]atrim='+a+':'+b+',asetpts=PTS-STARTPTS'+(sp!==1?',atempo='+clamp(sp,.5,2):'')+'[a'+i+'];'});
    f+=v1.map((c,i)=>'[v'+i+'][a'+i+']').join('')+'concat=n='+v1.length+':v=1:a=1[v][a]';
    const k=s.exportKind||'prores',codec=k==='mp4'?' -c:v h264 -pix_fmt yuv420p -c:a aac -b:a 256k -ac 2 -movflags +faststart':k==='webm'?' -c:v libvpx-vp9 -crf 18 -b:v 0 -c:a libopus -b:a 192k -ac 2':' -c:v prores_ks -profile:v 3 -c:a pcm_s16le -ac 2';return'ffmpeg '+ins.map(id=>'-i "'+nm(id)+'"').join(' ')+' -filter_complex "'+f+'" -map "[v]" -map "[a]"'+codec+' -fps_mode passthrough '+this.outFile()}
  outFile(){const k=this.state.exportKind||'prores';return (this.state.vMode==='trailer'?'trailer':'gameplay')+(k==='mp4'?'.mp4':k==='webm'?'.webm':'.mov')}
  copyCmd=()=>{navigator.clipboard&&navigator.clipboard.writeText(this.buildCmd());this.setState({copied:true});setTimeout(()=>this.setState({copied:false}),1500)};
  loadExportFolder=async()=>{try{const r=await IMK.rpc('imk_export_folder',{});this.setState({exportFolder:r.folder})}catch(e){}};
  setExportFolder=async folder=>{const f=String(folder||'').trim();if(!f)return;try{const r=await IMK.rpc('imk_export_folder',{folder:f});this.setState({exportFolder:r.folder,folderEditing:false,folderDraft:undefined});this.toast('Exports go to '+r.folder)}catch(e){this.toast(IMK.errorSummary(e).message)}};
  changeExportFolder=async()=>{try{const r=await IMK.host('files.pickFolder',{});if(r&&r.folder)await this.setExportFolder(r.folder)}catch(e){if(/unknown method/i.test(String(e?.message||'')))this.setState({folderEditing:true,folderDraft:this.state.exportFolder||''});else this.toast(IMK.errorSummary(e).message)}};
  revealSaved=async()=>{try{await IMK.rpc('imk_export_reveal',{path:this.state.savedPath})}catch(e){this.toast(IMK.errorSummary(e).message)}};
  saveExportNow=async()=>{const job=this.state.renderJob;if(!job||job.status!=='succeeded')return;try{const r=await IMK.rpc('imk_export_save',{job_id:job.id});this.setState({savedPath:r.path,savedJob:job.id});this.toast('Saved to '+r.path)}catch(e){this.toast(IMK.errorSummary(e).message)}};
  exportRes(){const s=this.state,k=s.exportKind||'prores';return Number(s.exportRes)||(k==='webm'?720:1080)}
  resDims(res){const b={'16:9':[1920,1080],'9:16':[1080,1920],'1:1':[1080,1080],'4:5':[1080,1350]}[this.state.aspect||'16:9']||[1920,1080],f=res/Math.min(...b),ev=v=>Math.max(2,Math.round(v*f/2)*2);return [ev(b[0]),ev(b[1])]}
  renderVid=()=>IMK.jobs.render(this,this.state.exportKind||'prores',this.exportRes());
  selectExportKind=e=>this.setState({exportKind:['webm','mp4'].includes(e.target.value)?e.target.value:'prores'});
  cancelRender=()=>IMK.jobs.cancel(this);
  downloadMaster=async()=>{try{const job=(await IMK.rpc('imk_render_get',{job_id:this.state.renderJob?.id})).item;if(job?.status!=='succeeded'||!job.outputs?.[0]?.asset_ref)throw Error('Verified export unavailable.');const blob=await IMK.assets.download(job.outputs[0].asset_ref),href=URL.createObjectURL(blob),link=document.createElement('a');link.href=href;link.download=job.outputs[0].filename||(job.request.sequence.vMode==='gameplay'?'gameplay':'trailer')+(job.kind==='webm'?'.webm':job.kind==='mp4'?'.mp4':'.mov');document.body.appendChild(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(href),60000);return true}catch(e){this.toast(e.message);return false}};
  renderVals(){const s=this.state,o=s.out||{},has=!!o.landArt,hasP=!!s.pid,tab=hasP?s.tab:'home',go=t=>async()=>{this.setState({tab:t});if(t==='submit'&&await this.save()===true)await IMK.readiness(this)};const adj={...ADJ0,...(s.adj||{})};
    const ex=s.exports||{},thumbsReady=['landLogo','landArt','portLogo','portArt','logo','lobby'].filter(k=>o[k]).length;
    const tabs=[['thumbs','Thumbnails',thumbsReady+'/6'],['video','Video',(ex.trailer?1:0)+(ex.gameplay?1:0)+'/2'],['submit','Submission',''],['rules','Rules','']].map(([k,l,c])=>({key:k,label:l,count:c,onClick:go(k),bg:tab===k?ACC:'transparent',color:tab===k?'var(--fg-inverse)':MUTED}));
    const days=Math.ceil((new Date('2026-10-22T00:00:00')-new Date())/864e5);
    const warn=r=>r!=null&&r<3;
    const vCur=s.vCur||'A',vars={...Object.fromEntries((s.variantKeys||[]).map(k=>[k,{}])),...(s.variants||{})},hasB=!!(vars.B||vCur==='B'),sizes=o.sizes||{};
    // The logo starts at the edge of the safe middle: an offset toward that edge puts it under Fortnite's own tags.
    const inBand=s.logoPos==='top'?adj.ly<0:adj.ly>0;
    const card=(fmt,key,title,file,logo)=>{const fp=this.focalPos(fmt),r=logo?(s.contrast||{})[fmt]:null,band=logo&&fmt!=='LB'&&inBand,sz=sizes[key],lim=key==='lobby'?10*1048576:5*1048576;return{title,onDownload:async e=>{e.preventDefault();await IMK.artwork.download(this,undefined,key)},file:this.fname(file),img:o[key]||'',has:!!o[key],empty:!o[key],safe:s.safe,onPick:this.pick(fmt),...fp,warn:band||warn(r),warnText:band?'Logo is in the '+s.logoPos+' 15% where Fortnite shows tags':'Low logo contrast '+(r?r.toFixed(1):'')+':1',sizeLabel:sz?fmtB(sz)+' / '+(lim/1048576)+' MB max':'',sizeColor:sz>lim?BAD:'var(--muted)'}};
    const outOf=k=>k===vCur?o:((vars[k]||{}).out||{});
    const abCards=['A','B'].map(k=>{const oo=outOf(k),cur=k===vCur;return{key:k,title:cur?'Editing now':'Variant '+k,img:oo.landLogo||'',has:!!oo.landLogo,empty:!oo.landLogo,badgeBg:cur?ACC:'var(--border-light)',badgeFg:cur?INK:'var(--fg)',border:cur?ACC:'var(--border-light)',editLabel:cur?'Editing':'Edit '+k,onEdit:()=>this.switchVariant(k)}});
    const va=vCur==='A'?this.snapVariant():vars.A||{},vb=vCur==='B'?this.snapVariant():vars.B||{},abDiffs=[];
    if(hasB){if(va.src!==vb.src)abDiffs.push('Different source art');if(va.logoPos!==vb.logoPos)abDiffs.push('Logo '+va.logoPos+' vs '+vb.logoPos);if(va.logoScaleL!==vb.logoScaleL)abDiffs.push('Logo size '+va.logoScaleL+'% vs '+vb.logoScaleL+'%');
      const aa={...ADJ0,...(va.adj||{})},ab={...ADJ0,...(vb.adj||{})};[['exp','Exposure'],['con','Contrast'],['sat','Saturation'],['warm','Warmth'],['vig','Vignette'],['zoomL','Zoom'],['shadow','Logo shadow'],['outline','Logo outline']].forEach(([k,l])=>{if(aa[k]!==ab[k])abDiffs.push(l+' '+aa[k]+' vs '+ab[k])});
      if(JSON.stringify(va.focalL)!==JSON.stringify(vb.focalL))abDiffs.push('Focal point');if(!abDiffs.length)abDiffs.push('Identical so far. Open B and change something')}
    const pol=s.policy||{},polN=POLICY.filter((p,i)=>pol[i]).length,polOk=polN===POLICY.length;
    const AF=(label,key,min,max,unit)=>({label,value:adj[key],val:adj[key]+unit,min,max,step:1,onChange:e=>this.setAdj(key,+e.target.value),onReset:()=>this.setAdj(key,ADJ0[key])});
    const adjGroups=[{title:'Art',fields:[AF('Exposure','exp',50,150,'%'),AF('Contrast','con',50,150,'%'),AF('Saturation','sat',0,200,'%'),AF('Warmth','warm',-100,100,''),AF('Vignette','vig',0,100,'%'),AF('Zoom · landscape','zoomL',100,200,'%'),AF('Zoom · portrait','zoomP',100,200,'%')]},
      {title:'Logo',fields:[AF('Drop shadow','shadow',0,60,'px'),AF('Outline','outline',0,24,'px'),AF('Nudge X','lx',-25,25,'%'),AF('Nudge Y','ly',-15,15,'%')]}];
    // video
    const media=s.media||[],clips=s.clips||[],lanes=s.lanes||LANES0(),pps=s.pps,dur=this.dur(),isT=s.vMode==='trailer',A=s.inPt!=null?s.inPt:0,B=s.outPt!=null?s.outPt:dur,plen=Math.max(0,B-A),mainId=this.mainId();
    const tiles=this.clipTiles(s,media,clips),{sc,scKind}=tiles;
    const {lt,LB,lShow,rShow,leftRail,seqL,leftOwn}=this.libraryVals(s,{media,clips,...tiles});
    const {rightBlocks,rightTitle,rightKey,rightRail}=this.inspectorVals(s,{media,clips,lanes,dur,isT,...tiles});
    const {laneRows,ticks,dots,total}=this.laneVals(s,{clips,lanes,pps,dur});
    // Checked as it is exported: nested videos opened, hidden tracks left out, captions and written effects counted as text.
    const open=this.nsOpen?.()||{clips,lanes},progClips=open.clips.filter(c=>c.start<B-1e-3&&cend(c)>A+1e-3),hiddenL=new Set(open.lanes.filter(l=>l.hide).map(l=>l.id)),shownClips=progClips.filter(c=>!hiddenL.has(c.track)&&this.kindOf(c)!=='audio');
    const wordN=shownClips.filter(c=>this.kindOf(c)==='text'||(c.fx||[]).some(e=>TEXT_FX.includes(e.id)&&e.on!==false)).length+(this.cpTracks?.(s)||[]).filter(t=>t.show&&this.cpLooks(t,s).list.some(r=>r[0]<B&&r[1]>A)).length;
    const usedV=[...new Set(progClips.map(c=>c.mediaId).filter(Boolean))].map(id=>this.md(id)).filter(m=>m&&m.kind==='video');
    const arOk=usedV.length>0&&usedV.every(m=>m.demo||(m.h&&Math.abs(m.w/m.h-16/9)<.02));
    const flaggedN=progClips.reduce((n,c)=>{const m=this.md(c.mediaId);if(!m||!m.scenes)return n;return n+m.scenes.filter(q=>q.flag&&q.end>c.in&&q.start<c.out).length},0);
    const analyzed=usedV.length>0&&usedV.every(m=>m.scenes);
    const chk=(ok,label,detail)=>({bg:ok?OK:BAD,mark:ok?'✓':'!',label,detail});
    const autoChecks=[chk(plen>=15&&plen<=30,'Length 15–30 seconds',plen.toFixed(1)+'s'),chk((s.aspect||'16:9')==='16:9','Project size 16:9',s.aspect||'16:9'),chk(arOk,'16:9 sources',usedV.length?usedV.length+' source'+(usedV.length>1?'s':''):'none')];
    if(isT){autoChecks.push(chk(flaggedN===0,'No GA-flagged moments',analyzed?flaggedN+' flagged by scene analysis':'Manual review · confirm the GA rules below'));
      const over=wordN+shownClips.filter(c=>this.kindOf(c)==='image').length;autoChecks.push(chk(!over,'No text, logos or pictures',over?over+' to remove for Discover':'Clean picture'))}
    else{const v1=shownClips.filter(c=>c.track===mainId),others=shownClips.length>v1.length,changed=v1.some(retouched),single=v1.length===1&&!others&&!changed;
      autoChecks.push(chk(single,'Single unedited take',v1.length+' clip'+(v1.length===1?'':'s')+(others?' + overlays':'')+(changed?' · edited':'')));autoChecks.push(chk(!!(v1[0]&&v1[0].in<1),'Opens at start of capture (lobby)',v1[0]?tc(v1[0].in):'—'));autoChecks.push(chk(!wordN,'No text overlays',wordN?wordN+' to remove':''))}
    const list=isT?GA:GP,ga=s.ga||{},confirms=list.map((l,i)=>{const on=!!ga[i];return{label:l,mark:on?'✓':'',bg:on?ACC:'var(--input-bg)',border:on?ACC:'var(--border-light)',onClick:()=>this.setState(st=>({ga:{...st.ga,[i]:!st.ga[i]}}))}});
    const allConf=list.every((l,i)=>ga[i]),autoOk=autoChecks.every(c=>c.bg===OK),canExport=!!progClips.length&&(s.exportKind!=='prores'||(autoOk&&allConf))&&!s.rendering,fails=autoChecks.filter(c=>c.bg!==OK).length;
    const done=ex[s.vMode];
    const ek=s.exportKind||'prores';
    const TL=(glyph,label,fn,title,on)=>({glyph,label,onClick:fn,title,bg:on?ACC:'transparent',color:on?'var(--fg-inverse)':'var(--fg-dim)'});
    const [cvW,cvH]=ASPECTS[s.aspect||'16:9']||ASPECTS['16:9'];
    const IMG=[['Landscape · art + logo','1920×1080','landLogo'],['Landscape · art only','1920×1080','landArt'],['Portrait · art + logo','1440×1920','portLogo'],['Portrait · art only','1440×1920','portArt'],['Island name logo','1440×608 PNG','logo']];
    const req=[...(hasB?['A','B'].flatMap(k=>IMG.map(([l,sp,key])=>[l+' · '+k,sp,!!outOf(k)[key],'thumbs',k])):IMG.map(([l,sp,key])=>[l,sp,!!o[key],'thumbs']))];
    let subRows=[...req.map(([l,sp,ok,t,vk])=>({label:l,spec:sp,sub:ok?'Ready':'Required',bg:ok?OK:'var(--border-light)',mark:ok?'✓':'',action:ok?'View':'Create',onGo:()=>{this.setState({tab:t});if(vk)this.switchVariant(vk);if(l==='Gameplay video')this.setMode('gameplay')}})),
      {label:'Gameplay video',spec:'MOV · ProRes',sub:ex.gameplay?'Ready':'Optional · island details page; needed for a Discover feature request',bg:ex.gameplay?OK:'var(--border-light)',mark:ex.gameplay?'✓':'',action:ex.gameplay?'View':'Create',onGo:()=>{this.setState({tab:'video'});this.setMode('gameplay')}},
      {label:'Trailer video',spec:'MOV · ProRes',sub:ex.trailer?'Ready · GA-checked':"Optional · needed for Hero carousel & Epic's Picks",bg:ex.trailer?OK:'var(--border-light)',mark:ex.trailer?'✓':'',action:ex.trailer?'View':'Create',onGo:()=>{this.setState({tab:'video'});this.setMode('trailer')}},
      ...(hasB?['A','B']:['']).map(k=>{const lo=(k?outOf(k):o).lobby;return{label:'Lobby background'+(k?' · '+k:''),spec:'2048×1024 · ≤10 MB',sub:lo?'Ready':'Recommended',bg:lo?OK:'var(--border-light)',mark:lo?'✓':'',action:lo?'View':'Create',onGo:()=>{this.setState({tab:'thumbs'});if(k)this.switchVariant(k)}}}),
      ...(hasB?[]:[{label:'A/B variant B',spec:'All thumbnail sizes',sub:hasB?'Ready to test':'Optional · test a second look',bg:hasB?OK:'var(--border-light)',mark:hasB?'✓':'',action:hasB?'View':'Create',onGo:()=>{this.setState({tab:'thumbs'});if(!hasB)this.switchVariant('B')}}])];
    // Submission readiness comes only from inspected backend artwork/video artifacts.
    if(s.submission?.items){
      const labels={landLogo:'Landscape · art & logo',landArt:'Landscape · art only',portLogo:'Portrait · art & logo',portArt:'Portrait · art only',logo:'Island name logo',lobby:'Lobby background',gameplay:'Gameplay video',trailer:'Trailer video'};
      subRows=s.submission.items.map(row=>({label:(labels[row.key]||row.key)+(hasB&&row.variant?' · '+row.variant:''),spec:row.kind==='video'?'MOV · ProRes':row.asset?row.asset.width+'×'+row.asset.height:row.key==='logo'?'1440×608':row.key==='lobby'?'2048×1024':row.key.startsWith('land')?'1920×1080':'1440×1920',sub:row.ready?'Ready · verified':row.required?'Required':'Optional',bg:row.ready?OK:'var(--border-light)',mark:row.ready?'✓':'',action:row.ready?'View':'Create',onGo:async()=>{this.setState({tab:row.kind==='video'?'video':'thumbs'});if(row.variant)await this.switchVariant(row.variant);if(row.kind==='video')this.setMode(row.key)}}));
    }else subRows=subRows.map(row=>({...row,sub:'Verification pending',bg:'var(--border-light)',mark:'',action:'Create'}));
    const rt=s.rightTab||'inspect',tv=s.playing?this.tNow:s.t;
    const added=side=>EXT.lists.tools.filter(t=>t.side===side&&(!t.show||t.show(this,s))).map(t=>TL(t.glyph,t.label||'',()=>t.run(this,this.state),t.title,!!t.on?.(this,s)));
    const vals={
      phDotRef:this.phDotRef,phTagRef:this.phTagRef,phLineRef:this.phLineRef,tcRef:this.tcRef,tcFloatRef:this.tcFloatRef,
      ...this.atView(),
      hasConfirmation:!!s.confirmation,confirmation:s.confirmation||'',acceptConfirmation:()=>this.answerConfirmation(true),cancelConfirmation:()=>this.answerConfirmation(false),isOpening:!!s.projectLoading,openingText:'Opening '+((s.projects||[]).find(p=>p.id===s.projectLoading)?.name||'project')+'…',hasPanelError:!!s.panelError,panelError:s.panelError||'',dismissPanelError:()=>this.setState({panelError:''}),hasProject:hasP,noProject:!hasP,projName:s.projName||'',onRename:e=>this.setState({projName:e.target.value}),isHome:tab==='home',
      menuOpen:!!s.menuOpen,toggleMenu:()=>this.setState({menuOpen:!s.menuOpen,histOpen:false,seqMenu:false}),closeMenu:()=>this.setState({menuOpen:false}),goHome:()=>this.setState({tab:'home',menuOpen:false}),
      newProject:()=>this.newProject(),newSample:()=>this.newProject(true),saveState:s.saveState||'',saveNow:()=>{clearTimeout(this.st);this.commitHistory();return this.save(true)},...this.histVals(s),saveLabel:s.saveState==='Saving…'?'Saving…':s.saveState==='Unsaved'?'Save':s.saveState==='Save failed'?'Retry save':'Saved',saveDot:s.saveState==='Unsaved'?ACC:s.saveState==='Save failed'?BAD:OK,
      projCountLabel:(s.projects||[]).length?(s.projects.length+' project'+(s.projects.length===1?'':'s')):'Projects',noProjects:!(s.projects||[]).length,
      projList:(s.projects||[]).map(p=>{const t=p.thumbs||{},v=p.video||{},pe=v.exports||{},sm=p.summary||{};const verified=sm.previews??Object.values(t.out||{}).filter(Boolean).length,media=sm.media??(Array.isArray(v.media)?v.media.length:0),videos=sm.videos??(Array.isArray(v.seqs)?v.seqs.length:0);const bits=[verified?verified+' artwork previews':(sm.art??t.src)?'Source art':'No art'];if(videos)bits.push(videos+' video'+(videos===1?'':'s'));if(media)bits.push(media+' file'+(media===1?'':'s'));if(pe.trailer)bits.push('trailer');if(pe.gameplay)bits.push('gameplay');
        return{name:p.name,meta:bits.join(' · ')+' · '+ago(p.updated),preview:p.preview||'',hasPreview:!!p.preview,noPreview:!p.preview,current:p.id===s.pid,bg:p.id===s.pid?'var(--blue-dim)':'transparent',onOpen:()=>this.openProject(p),onDup:this.dupProject(p),onDelete:this.delProject(p)}}),
      tabs,daysLeft:days>0?days+' day'+(days===1?'':'s')+' left':'now required',isThumbs:tab==='thumbs',isVideo:tab==='video',isSubmit:tab==='submit',isRules:tab==='rules',
      prevent:this.prevent,noSrc:!s.src,hasSrc:!!s.src,src:s.src||'',srcName:s.srcName,srcDims:s.srcW+'×'+s.srcH,onSrcFile:this.onSrcFile,onSrcDrop:this.onSrcDrop,loadSample:this.loadSample,clearSrc:this.clearSrc,
      boxWrap:this.boxWrap,onWrapDown:this.onWrapDown,onBoxDown:this.onBoxDown,onHandleDown:this.onHandleDown,
      boxL:s.box.x*100+'%',boxT:s.box.y*100+'%',boxW:s.box.w*100+'%',boxH:s.box.h*100+'%',
      keyBg:s.keyBg,keyTrack:s.keyBg?ACC:'var(--border-light)',keyKnob:s.keyBg?'16px':'2px',toggleKey:()=>this.setState({keyBg:!s.keyBg},this.queue),
      threshold:s.threshold,onThreshold:e=>this.setState({threshold:+e.target.value},this.queue),
      onOwnLogo:this.onOwnLogo,onOwnArt:this.onOwnArt,ownLogoLabel:s.ownLogo?'Logo PNG ✓':'Have a logo PNG?',ownArtLabel:s.ownArt?'Art-only ✓':'Have clean art?',hasOverrides:!!(s.ownLogo||s.ownArt),clearOverrides:this.clearOverrides,
      posOpts:seg([['top','Logo on top'],['bottom','Logo on bottom']],s.logoPos,k=>this.setState({logoPos:k},this.queue)),
      logoScaleL:s.logoScaleL,logoScaleP:s.logoScaleP,onScaleL:e=>this.setState({logoScaleL:+e.target.value},this.queue),onScaleP:e=>this.setState({logoScaleP:+e.target.value},this.queue),
      adjGroups,resetAdj:this.resetAdj,
      outStatus:s.artworkError?'Artwork unavailable: '+s.artworkError:!s.src&&!(s.ownArt&&s.ownLogo)?'Upload a source, or your own artwork and logo, to generate 6 assets':s.busy?'Rendering…':thumbsReady+'/6 assets · rendered locally',
      safe:s.safe,safeTrack:s.safe?ACC:'var(--border-light)',safeKnob:s.safe?'16px':'2px',toggleSafe:()=>this.setState({safe:!s.safe}),downloadAll:this.downloadAll,noOut:!has,
      variantOpts:['A','B'].map(k=>({label:k==='B'&&!hasB?'+ Variant B':'Variant '+k,title:k==='B'&&!hasB?'Create variant B from A':'Edit variant '+k,onClick:()=>this.switchVariant(k),bg:vCur===k?ACC:'transparent',color:vCur===k?INK:'var(--fg-dim)'})),hasB,removeB:this.removeB,abCards,abDiffs:abDiffs.map(t=>({t})),
      dlAllLabel:'Download all 6'+(hasB?' · '+vCur:''),downloadAB:async()=>{for(const k of ['A','B'])await IMK.artwork.download(this,k)},logoSize:fmtB(sizes.logo),
      lobby:card('LB','lobby','Custom lobby background','lobby_background_2048x1024.jpg',s.lobbyLogo),lobbyTrack:s.lobbyLogo?ACC:'var(--border-light)',lobbyKnob:s.lobbyLogo?'14px':'2px',toggleLobbyLogo:()=>this.setState({lobbyLogo:!s.lobbyLogo},this.queue),
      specTable:[['Landscape · art + logo','1920×1080','16:9','PNG / JPG','5 MB',o.landLogo],['Landscape · art only','1920×1080','16:9','PNG / JPG','5 MB',o.landArt],['Portrait · art + logo','1440×1920','3:4','PNG / JPG','5 MB',o.portLogo],['Portrait · art only','1440×1920','3:4','PNG / JPG','5 MB',o.portArt],['Island name logo','1440×608','2.37:1','Transparent PNG','—',o.logo],['Lobby background','2048×1024','2:1','PNG / JPG','10 MB',o.lobby],['Trailer · gameplay','16:9','16:9','MOV · ProRes','15–30 s',null]].map(([a,sz,r,f,m,ok])=>({a,s:sz,r,f,m,dot:ok?OK:'var(--border-light)'})),
      policyItems:POLICY.map((l,i)=>{const on=!!pol[i];return{label:l,mark:on?'✓':'',bg:on?ACC:'var(--input-bg)',border:on?ACC:'var(--border-light)',onClick:()=>this.setState(st=>({policy:{...(st.policy||{}),[i]:!(st.policy||{})[i]}}))}}),policyStatus:polN+'/'+POLICY.length+' confirmed',policyColor:polOk?OK:MUTED,
      landCards:[card('L','landLogo','With art & logo','landscape_art-logo_1920x1080.jpg',true),card('L','landArt','Art only','landscape_art-only_1920x1080.jpg',false)],
      portCards:[card('P','portLogo','With art & logo','portrait_art-logo_1440x1920.jpg',true),card('P','portArt','Art only','portrait_art-only_1440x1920.jpg',false)],
      hasLogo:!!o.logo,noLogo:!o.logo,logoImg:o.logo||'',downloadLogo:async e=>{e.preventDefault();await IMK.artwork.download(this,undefined,'logo')},
      // video
      // The Voice-over tab (voiceover.js) shows its title and how many lines the project has.
      leftRail,leftKey:lt,rightKey,lOpen:lShow,leftTitle:leftOwn?leftOwn.title||leftOwn.label:{media:'Your media',voice:'Voice-over',motion:'Motion',text:'Text',effects:'Effects',transitions:'Transitions',filters:'Filters',record:'Record',live:'Go Live'}[lt],leftCount:leftOwn?.count?String(leftOwn.count(this,s)??''):lt==='media'?String(media.filter(m=>!m.vo).length):lt==='voice'&&this.voCount?this.voCount(s):'',leftBlocks:LB[lt]||[],closeLeft:()=>this.setState({lOpen:false}),
      rOpen:rShow,rightTitle,rightBlocks,rightRail:sc?rightRail:[],closeRight:()=>this.setState({rOpen:false}),hasSel:!!sc,noSel:!sc,selChip:sc?(scKind==='text'?'T':scKind==='audio'?'♪':'▶')+' '+s.sel.length:'',
      undo:this.undo,redo:this.redo,aspectOpts:seg([['16:9','16:9'],['9:16','9:16'],['1:1','1:1'],['4:5','4:5']],s.aspect||'16:9',k=>this.setState({aspect:k})),
      seqName:(seqL.find(q=>q.id===s.seqCur)||{}).name||'',modeOpts:seg([['trailer','Trailer'],['gameplay','Gameplay']],s.vMode,k=>this.tagSeq(s.seqCur,k)),target:s.target,onTarget:this.onTarget,
      checksDot:fails?BAD:(allConf?OK:ACC),...this.agentVals(s,autoChecks),checksLabel:fails?fails+' issue'+(fails>1?'s':''):(allConf?'Ready':'Confirm rules'),exportOpen:!!s.exportOpen,openExport:()=>{this.setState({exportOpen:true});this.loadExportFolder()},closeExport:()=>this.setState({exportOpen:false}),stop:e=>e.stopPropagation(),
      viewerRef:this.viewerRef,canvasRef:this.canvasRef,cvW:String(cvW),cvH:String(cvH),fullscreen:this.fullscreen,hasToast:!!s.toast,toast:s.toast||'',
      analyzing:s.analyzing,aStageLabel:s.aStage||'Analyzing',aProgPct:s.aProg+'%',recording:!!s.recording,recPct:(s.recProg||0)+'%',recPctLabel:Math.round(s.recProg||0)+'%',
      tlTools:[...added('left'),TL('✦','Generate video',()=>this.openAutoTrailer(),'Plan and create a trailer or gameplay video from your footage'),TL('↻','Regenerate',()=>this.regenerateVideo?.(),'Make this video again from the brief it was made with'),TL('✂','',this.split,'Split at playhead (S)'),TL('⌫','',()=>this.del(s.ripple),'Delete (⌫)'),TL('⧉','',this.dup,'Duplicate (⌘D)'),TL('◆','',this.addMarker,'Add marker (M)'),TL('[','In',this.setIn,'Set in point (I)',s.inPt!=null),TL(']','Out',this.setOut,'Set out point (O)',s.outPt!=null),...((s.inPt!=null||s.outPt!=null||(s.markers||[]).length)?[TL('×','Clear',()=>this.setState({inPt:null,outPt:null,markers:[]}),'Clear in/out and markers')]:[])],
      tlToggles:[...added('right'),TL('↖','',()=>this.setState({tool:'select'}),'Select tool (V)',s.tool==='select'),TL('⌇','',()=>this.setState({tool:'blade'}),'Blade tool (B)',s.tool==='blade'),TL('⊹','Snap',()=>this.setState({snap:!s.snap}),'Snapping (N)',s.snap),TL('⇤','Ripple',()=>this.setState({ripple:!s.ripple}),'Ripple edits close gaps',s.ripple),TL('⧉','Float',this.toggleFloat,'Float the preview and give the timeline the full height',!!s.float)],
      transport:[{label:'|◀',title:'Previous edit (↑)',onClick:this.prevEdit},{label:'↺',title:'Back 5s',onClick:()=>this.seek(this.tNow-5)},{label:s.playing?'❚❚':'▶',title:'Play / pause (Space)',onClick:this.togglePlay,primary:true},{label:'↻',title:'Forward 5s',onClick:()=>this.seek(this.tNow+5)},{label:'▶|',title:'Next edit (↓)',onClick:this.nextEdit}].map(b=>({...b,bg:b.primary?'var(--fg)':'transparent',color:b.primary?'var(--bg)':'var(--fg-dim)',w:b.primary?'34px':'28px'})),
      tcNow:tc(tv),tcDur:tc(dur),zoomLo:Math.log(ZOOM[0]).toFixed(2),zoomHi:Math.log(ZOOM[1]).toFixed(2),zoomAtNow:+Math.log(pps).toFixed(3),onZoom:e=>this.setZoom(Math.exp(+e.target.value)),zoomIn:()=>this.setZoom(pps*1.25),zoomOut:()=>this.setZoom(pps/1.25),zoomFit:this.zoomFit,
      tlRef:this.tlRef,tlWidth:(HW+total*pps)+'px',onRulerDown:this.rulerDown,onLaneDown:this.laneDown,onTlMove:this.onTlMove,onTlLeave:this.onTlLeave,ticks,dots,
      markerList:(s.markers||[]).map(m=>({left:m*pps+'px'})),inOutBand:(s.inPt!=null||s.outPt!=null)?[{left:A*pps+'px',width:Math.max(0,plen*pps)+'px'}]:[],
      playheadX:tv*pps+'px',playheadLineX:(HW+tv*pps)+'px',phLabel:tv.toFixed(2)+'s',hasHover:s.hoverT!=null,hoverX:(s.hoverT||0)*pps+'px',hoverLineX:(HW+(s.hoverT||0)*pps)+'px',hoverLabel:tc(s.hoverT||0),
      mainRef:this.mainRef,notFloat:!s.float,isFloat:!!s.float,tlFlex:s.float?'1 1 auto':'0 0 '+(s.tlH||this.defTlH())+'px',onSplitDown:this.onSplitDown,
      fwL:((s.fw||{}).x||24)+'px',fwT:((s.fw||{}).y||24)+'px',fwW:((s.fw||{}).w||400)+'px',cvAR:cvW+' / '+cvH,playGlyph:s.playing?'❚❚':'▶',dockPreview:this.dockPreview,onFwDrag:this.onFwDrag,onFwResize:this.onFwResize,
      onTlDown:this.onTlDown,hasMarq:!!s.marq,mqL:(s.marq||{}).l+'px',mqT:(s.marq||{}).t+'px',mqW:(s.marq||{}).w+'px',mqH:(s.marq||{}).h+'px',
      hasHScroll:!!(s.scr&&s.scr.sw>s.scr.cw+2),thumbL:(s.scr?s.scr.sx/s.scr.sw*100:0)+'%',thumbW:(s.scr?s.scr.cw/s.scr.sw*100:100)+'%',onThumbDown:this.onThumbDown,onTrackDown:this.onTrackDown,
      hasSnap:s.snapX!=null,snapLineX:(HW+(s.snapX||0)*pps)+'px',laneRows,
      autoChecks,confirms,confirmTitle:isT?'Confirm GA rules':'Confirm gameplay rules',checksTitle:(isT?'Trailer':'Gameplay video')+' checks',
      modeBlurb:isT?"15–30s, General Audience-safe to qualify for the Hero carousel and Epic's Picks.":'One unedited take of real gameplay with UI. No cuts, overlays or outside audio.',
      rangeLabel:tc(A)+' → '+tc(B)+'  ('+plen.toFixed(1)+'s)',recordWebM:this.recordWebM,cantRecord:!clips.length||!!s.recording,recLabel:s.recording?'Recording… '+Math.round(s.recProg||0)+'%':'Render WebM preview',
      hasRec:!!s.recUrl,recUrl:s.recUrl||'',recFile:(isT?'trailer':'gameplay')+'_preview.webm',
      outFile:this.outFile(),
      formatOpts:seg([['prores','ProRes MOV'],['mp4','MP4'],['webm','WebM']],ek,k=>{if(!this.state.rendering)this.setState({exportKind:k})}),
      resOpts:seg(RESOLUTIONS,this.exportRes(),k=>{if(!this.state.rendering)this.setState({exportRes:k})}),
      formatNote:ek==='prores'?'Epic Discover master: ProRes 422 HQ, uncompressed audio.':ek==='mp4'?'Plays everywhere: Discord, socials, YouTube, your phone.':'Small review copy for sharing a draft.',
      hasResNote:(ek==='prores'&&this.exportRes()!==1080)||this.exportRes()===2160,resNote:ek==='prores'&&this.exportRes()!==1080?'Epic Discover expects 1920×1080; other sizes are for your own use.':'4K takes about four times as long as 1080p to render and verify.',cmd:this.buildCmd(),copyCmd:this.copyCmd,copyLabel:s.copied?'Copied':'Copy',showCmd:!!s.showCmd,toggleCmd:()=>this.setState({showCmd:!s.showCmd}),cmdToggleLabel:s.showCmd?'Hide ffmpeg command':'Show ffmpeg command',
      exportKind:s.exportKind||'prores',selectExportKind:this.selectExportKind,downloadExportLabel:s.renderJob?.kind==='webm'?'Download verified WebM':s.renderJob?.kind==='mp4'?'Download verified MP4':'Download verified MOV',cancelRender:this.cancelRender,canCancelRender:['queued','running'].includes(s.renderJob?.status)&&!s.renderJob?.cancel_requested,renderStatus:s.renderError?s.renderError:s.renderJob?.cancel_requested?'Cancellation requested':({queued:'Waiting to start…',running:'Rendering…',succeeded:'Rendered and verified',failed:'Failed',cancelled:'Cancelled'})[s.renderJob?.status]||'',renderStatusColor:s.renderError?'var(--red)':'var(--muted)',
      exportFolder:s.exportFolder||'Videos\\Island Media Kit',changeExportFolder:this.changeExportFolder,folderEditing:!!s.folderEditing,folderDraft:s.folderDraft??(s.exportFolder||''),onFolderDraft:e=>this.setState({folderDraft:e.target.value}),useFolderDraft:()=>this.setExportFolder(this.state.folderDraft),cancelFolderDraft:()=>this.setState({folderEditing:false}),
      hasSavedPath:!!s.savedPath&&s.savedJob===s.renderJob?.id,savedPath:s.savedPath||'',revealSaved:this.revealSaved,saveAgain:this.saveExportNow,canSaveNow:s.renderJob?.status==='succeeded'&&s.savedJob!==s.renderJob?.id,downloadMaster:this.downloadMaster,hasMaster:s.renderJob?.status==='succeeded'&&!!s.renderJob.outputs?.[0]?.asset_ref,renderVid:this.renderVid,cantExport:!canExport,exportBg:canExport?ACC:'var(--border-light)',exportFg:canExport?INK:'var(--fg-dim)',
      exportLabel:s.rendering?'Rendering '+Math.round(s.rProg)+'%':s.exportKind==='webm'?'Export WebM · '+this.exportRes()+'p':s.exportKind==='mp4'?'Export MP4 · '+this.exportRes()+'p':done?'Rendered ✓ · Re-render MOV · '+this.exportRes()+'p':'Render ProRes MOV · '+this.exportRes()+'p',rendering:s.rendering,rProgPct:s.rProg+'%',
      exportBlocked:!canExport&&!s.rendering&&progClips.length>0,blockReason:!autoOk?'Fix the failing checks on the left first.':'Confirm every rule on the left to enable.',
      readyCount:s.submission?s.submission.ready_count+'/'+s.submission.required_count:'Checking…',subRows
    };
    return EXT.lists.values.length?Object.assign(vals,EXT.values(this,s,{Bk,TI,seg,...tiles,media,clips,lanes,pps,dur})):vals}
  // The pickers of the selected clip: effects, transitions, animations, outros, looks and title styles.
  clipTiles(s,media,clips){
    const sc=clips.find(c=>c.id===s.sel[0]),scKind=sc?this.kindOf(sc):null,scM=sc?this.md(sc.mediaId):null;
    // From the middle of the footage: a first picture is often black.
    const mid=m=>m&&m.frames&&m.frames[m.frames.length>>1],fr=mid(scM)||mid(media.find(m=>m.frames&&m.frames[0]));
    const thumb=fr?'url('+fr+')':'linear-gradient(135deg,var(--purple-dim),var(--blue-dim))';
    const fxTiles=EFFECTS.map(([id,label,css,z])=>TI({label,img:thumb,hasImg:id!=='none',filter:css||'none',tf:z?'scale('+z+')':'none',hasGlyph:id==='none',glyph:'⌀',ring:sc&&(sc.effect||'none')===id?RING:'none',onClick:()=>this.applyEffect(id)}));
    const trTiles=TRANS.map(([id,label,g])=>TI({label,hasGlyph:true,glyph:g,ring:sc&&(sc.trans||'none')===id?RING:'none',onClick:()=>this.applyTrans(id)}));
    const anTiles=(window.IMKAnim?window.IMKAnim.NAMES:[]).map(([id,label])=>TI({label,hasGlyph:true,glyph:'✧',ring:sc&&id==='none'&&!(sc.anim&&sc.anim.length)?RING:'none',onClick:()=>this.applyAnim(id)}));
    const outTiles=OUTROS.map(([id,label,g])=>TI({label,hasGlyph:true,glyph:g,ring:sc&&(sc.transOut||'none')===id?RING:'none',onClick:()=>this.applyOutro(id)}));
    const flTiles=FILTERS.map(([id,label,v])=>TI({label,img:thumb,hasImg:true,filter:fcss(v),ring:sc&&sc.exp===v.exp&&sc.con===v.con&&sc.sat===v.sat&&(sc.temp||0)===v.temp?RING:'none',onClick:()=>this.applyFilter(v)}));
    const txTiles=TEXTP.map(p=>TI({label:p.name,hasSample:true,sample:p.text,font:fontCss(p.font),weight:String(p.weight||800),color:p.color,stroke:p.outline?'1px '+p.outlineColor:'0',sbg:p.bg||'transparent',bgc:'var(--bg)',onClick:()=>this.addText(p),onDragStart:e=>{e.dataTransfer.setData('text/plain','text:'+p.id);e.dataTransfer.effectAllowed='copy'}}));
    return{sc,scKind,scM,fxTiles,trTiles,anTiles,outTiles,flTiles,txTiles}}
};
